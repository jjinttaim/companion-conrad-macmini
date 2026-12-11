"""기준값 재기 도구(tools/measure_judge.py)의 시험."""

from __future__ import annotations

import csv
import importlib.util
import os
import random
import subprocess
import sys

import pytest

TOOL = os.path.join(os.path.dirname(__file__), "..", "tools", "measure_judge.py")
spec = importlib.util.spec_from_file_location("measure_judge_tool", TOOL)
mj = importlib.util.module_from_spec(spec)
sys.modules["measure_judge_tool"] = mj
spec.loader.exec_module(mj)


def stat(ms, dev, bps, frames=None, rssi=-52, state="normal", kind="camera", ampdu=0, wide=0, foreign=0):
    frames = (max(1, bps // 200) if bps else 0) if frames is None else frames
    return f"STAT,{ms},{dev},{bps},{frames},{rssi},{state},{kind},{ampdu},{wide},{foreign}"


def idle_lines(n=300, seed=1):
    rng = random.Random(seed)
    lines = ["HELLO,1000,judge,0.3.0,6,off,2,7"]
    for i in range(n):
        ms = 2000 + 1000 * i
        lines.append(stat(ms, "living", rng.randint(4000, 8000)))
        # 플러그는 5초에 한 번쯤만 짧게 말한다
        lines.append(stat(ms, "fakeplug", 120 if i % 5 == 0 else 0, rssi=-60, kind="fake_plug"))
        lines.append(f"RADIO,{ms},6,10,ok,0,1000")
    return lines


def stream_lines(n=120, seed=2):
    rng = random.Random(seed)
    return [stat(400000 + 1000 * i, "living", rng.randint(150_000, 250_000), ampdu=300) for i in range(n)]


# ---------------------------------------------------------------- 계산
def test_percentile():
    assert mj.percentile([], 0.5) == 0.0
    assert mj.percentile([7], 0.99) == 7
    assert mj.percentile([1, 2, 3, 4, 5], 0.5) == 3
    assert mj.percentile([10, 20], 0.5) == 15
    assert mj.percentile(list(range(101)), 0.95) == 95


def test_only_stat_lines_become_rows_even_with_a_timestamp_in_front():
    lines = ["garbage", "", "EVENT,5000,living,approved_by_button", "1765180000.123 " + stat(6000, "living", 5800),
             stat(7000, "door", 0, frames=0), "STAT,broken,line", "STAT,8000,living,notanumber,1,-50,normal,camera,0,0,0"]
    rows = mj.rows_from_lines(lines, "idle")
    assert [(r["device"], r["bps"], r["label"]) for r in rows] == [("living", 5800, "idle"), ("door", 0, "idle")]
    assert set(rows[0]) == set(mj.FIELDS)


def test_summary_numbers():
    rows = mj.rows_from_lines(idle_lines(), "idle")
    s = mj.summarize(rows)
    assert set(s) == {"living", "fakeplug"}
    assert s["living"]["seconds"] == 300 and s["living"]["heard_seconds"] == 300
    assert 4000 <= s["living"]["median"] <= 8000 and s["living"]["max"] <= 8000
    assert s["living"]["longest_silence"] == 0 and s["living"]["rssi"] == -52
    assert s["fakeplug"]["heard_seconds"] == 60 and s["fakeplug"]["longest_silence"] == 4
    assert s["fakeplug"]["max"] == 120 and s["fakeplug"]["median"] == 0


def test_suggestion_sits_between_idle_and_use():
    idle = mj.summarize(mj.rows_from_lines(idle_lines(), "idle"))["living"]
    busy = mj.summarize(mj.rows_from_lines(stream_lines(), "stream"))["living"]
    s = mj.suggest(idle, busy)
    assert s["ok"] and idle["max"] < s["thresh_bps"] < busy["p05"]
    assert 30_000 <= s["thresh_bps"] <= 40_000                  # sqrt(8,000 × 약 155,000)
    assert s["thresh_bps"] % 1000 == 0                          # 앞의 두 자리만 남긴 수
    assert s["above_idle"] >= 2 and s["below_busy"] >= 2
    assert s["sustain_sec"] == 3 and s["silent_sec"] == 10      # 조용한 적이 없어도 10초보다 짧게 잡지 않는다
    plug = mj.summarize(mj.rows_from_lines(idle_lines(), "idle"))["fakeplug"]
    assert mj.suggest(plug, busy)["silent_sec"] == 15           # 4초 조용했으면 (4 + 1) × 3


def test_overlap_is_reported_instead_of_guessed():
    idle = mj.summarize([{"device": "cam", "bps": b, "frames": 5, "rssi": -50, "ampdu": 0, "wide40": 0, "foreign": 0}
                         for b in (5000, 6000, 90_000)])["cam"]       # 대기 중에도 큰 덩어리가 나온 기기
    busy = mj.summarize([{"device": "cam", "bps": b, "frames": 50, "rssi": -50, "ampdu": 0, "wide40": 0, "foreign": 0}
                         for b in (60_000, 80_000, 100_000)])["cam"]
    s = mj.suggest(idle, busy)
    assert s["ok"] is False and "overlaps" in s["why"]


def test_summary_warns_about_things_that_make_the_judge_miss_frames():
    said: list[str] = []
    rows = mj.rows_from_lines([stat(1000, "living", 200_000, ampdu=900, wide=40, foreign=3),
                               stat(1000, "door", 0, frames=0)], "stream")
    mj.print_summary("stream", mj.summarize(rows), said.append)
    text = "\n".join(said)
    assert "40MHz" in text and "fix the hotspot to 20MHz" in text
    assert "a router that is not ours" in text and "aggregated" in text
    assert "Never heard" in text                                # door
    said.clear()
    mj.print_summary("idle", {}, said.append)
    assert "No measurements were received" in said[1]


# ---------------------------------------------------------------- 명령으로
def run(*args, timeout=60):
    return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, timeout=timeout)


def test_from_log_then_report(tmp_path):
    idle_log, stream_log, out = tmp_path / "idle.txt", tmp_path / "stream.txt", tmp_path / "measure.csv"
    idle_log.write_text("\n".join(idle_lines()), encoding="utf-8")
    stream_log.write_text("\n".join(stream_lines()), encoding="utf-8")

    r = run("--from-log", str(idle_log), "--label", "idle", "--out", str(out))
    assert r.returncode == 0 and "Appended 600 rows" in r.stdout and "[idle]" in r.stdout
    r = run("--report", str(out))
    assert r.returncode == 1 and "must be measured" in r.stdout       # 아직 한쪽뿐

    r = run("--from-log", str(stream_log), "--label", "stream", "--out", str(out))
    assert r.returncode == 0
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert len(rows) == 720 and rows[0]["label"] == "idle" and rows[-1]["label"] == "stream"

    r = run("--report", str(out))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "living: thresh_bps " in r.stdout and "sustain_sec 3" in r.stdout
    thresh = int(r.stdout.split("living: thresh_bps ")[1].split()[0])
    assert 30_000 <= thresh <= 40_000
    assert "Devices measured in only one state: fakeplug" in r.stdout
    assert "Traceback" not in r.stderr


def test_command_line_mistakes_are_explained(tmp_path):
    r = run()
    assert r.returncode == 2 and "is required" in r.stderr
    r = run("--report", str(tmp_path / "none.csv"))
    assert r.returncode == 2 and "File not found" in r.stderr
    r = run("--from-log", os.devnull, "--label", "bad label!")
    assert r.returncode == 2
    r = run("--port", str(tmp_path / "no-such-port"), "--seconds", "1")
    assert r.returncode != 0 and "Could not open" in r.stderr and "Traceback" not in r.stderr
    empty = tmp_path / "empty.txt"
    empty.write_text("nothing here\n", encoding="utf-8")
    r = run("--from-log", str(empty))
    assert r.returncode == 1 and "No measurements were received" in r.stdout


def test_reads_a_judge_chip_over_its_serial_port(sim_binary, cfg, tmp_path):
    """가짜 시리얼 포트 뒤의 판사 칩(보드의 C 코드 그대로)에서 직접 읽는다."""
    from companion.judiciary.virtual_board import VirtualBoard
    from companion.runtime import sim_device_table

    board = VirtualBoard(devices=sim_device_table(cfg), realtime=True, grace=1)
    out = tmp_path / "live.csv"
    try:
        board.command("air living 6000")
        r = run("--port", board.port, "--label", "idle", "--seconds", "4.5", "--out", str(out), timeout=60)
    finally:
        board.close()
    assert r.returncode == 0, r.stdout + r.stderr
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    living = [int(x["bps"]) for x in rows if x["device"] == "living"]
    assert len(living) >= 3 and all(4000 <= b <= 8000 for b in living[1:])
    assert {x["device"] for x in rows} >= {"living", "door", "fakeplug"}
    assert "living:" in r.stdout and "Traceback" not in r.stderr


def test_listens_on_the_bus_of_a_running_system(tmp_path):
    """켜져 있는 시스템에서는 포트 대신 버스에서 듣는다 (도구 역할)."""
    import json
    import socket
    import threading
    import time

    from conftest import raw_config

    from companion.bus import BusServer, LocalBus

    raw = raw_config()
    raw["bus"] = {"socket": str(tmp_path / "bus.sock"), "users": {}}
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(raw), encoding="utf-8")
    core = LocalBus({"living"})
    server = BusServer(core, raw["bus"]["socket"], None)        # 노트북 설정: 사용자 확인 없음
    server.start()
    hub = core.as_role("hub")
    stop = threading.Event()

    def talk():
        ms = 0
        while not stop.is_set():
            ms += 1000
            hub.publish("judge.stat", {"device": "living", "bps": 5800, "frames": 30, "rssi": -51, "state": "normal",
                                       "kind": "camera", "ampdu": 0, "wide40": 0, "foreign": 0, "ms": ms})
            time.sleep(0.25)

    t = threading.Thread(target=talk, daemon=True)
    t.start()
    try:
        r = run("--bus", "--config", str(cfg_path), "--label", "idle", "--seconds", "2", timeout=60)
    finally:
        stop.set()
        t.join(timeout=2)
        server.stop()
    assert r.returncode == 0, r.stdout + r.stderr
    assert "living:" in r.stdout and "median 5.8 kB/s" in r.stdout
    assert socket  # (가져오기만 하고 안 쓰면 린터가 싫어한다)
