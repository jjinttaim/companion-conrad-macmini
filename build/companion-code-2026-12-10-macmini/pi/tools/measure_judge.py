#!/usr/bin/env python3
"""기준값 재기: 판사 칩이 1초마다 알려 주는 측정값(STAT 줄)을 모아, 기기마다 기준값을 정할 근거를 만듭니다.

판사 칩은 "승인 없이 기준(thresh_bps)을 몇 초 연속 넘으면 끊는다"는 규칙 하나로 움직입니다. 그 기준은
기기마다 다르고, 재 보기 전에는 알 수 없습니다. 판사 칩을 학습 모드(JUDGE_GUARD_ENABLED 0)로 두고 잽니다.

    1. 아무것도 안 하는 상태를 넉넉히 (10분 이상. 밤낮이 다르면 둘 다)
       python tools/measure_judge.py --port /dev/ttyACM0 --label idle --seconds 600 --out measure.csv
    2. 정상적으로 영상을 보는 상태를 (2분 이상)
       python tools/measure_judge.py --port /dev/ttyACM0 --label stream --seconds 120 --out measure.csv
    3. 둘을 견주어 기준값 제안 보기
       python tools/measure_judge.py --report measure.csv

읽는 곳은 셋 중 하나입니다.
    --port 포트        판사 칩의 USB 시리얼을 직접 (허브가 꺼져 있을 때. 한 포트는 한 프로그램만 읽을 수 있습니다)
    --bus              켜져 있는 CompAnIon 의 버스에서 (--config 필요. 도구 역할로 듣기만 합니다)
    --from-log 파일    시리얼 모니터로 받아 둔 글 파일에서

판사 칩이 재는 것은 공중에 나간 와이파이 프레임의 길이입니다. 받는 쪽 프로그램이 센 바이트(tools/sink.py)보다
조금 큽니다(프레임 머리와 다시 보낸 것까지 세므로). 기준값은 반드시 이 도구의 숫자로 정하세요.
팀 소유 기기만 잽니다 (판사 칩은 설정에 적힌 MAC 만 봅니다).
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import sys
import threading
import time
from pathlib import Path
from typing import Iterable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from companion import hostos  # noqa: E402
from companion.judiciary.judge_link import parse_line  # noqa: E402

FIELDS = ["label", "ms", "device", "bps", "frames", "rssi", "state", "ampdu", "wide40", "foreign"]


def percentile(values: list[float], q: float) -> float:
    """작은 쪽에서 q(0~1) 자리의 값 (사이 값은 이어서 계산)."""
    if not values:
        return 0.0
    v = sorted(values)
    pos = (len(v) - 1) * q
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def rows_from_lines(lines: Iterable[str], label: str) -> list[dict]:
    """글 줄들에서 STAT 줄만 골라 표의 줄로. 앞에 시각이 붙은 줄(허브의 기록 모양)도 받습니다."""
    rows = []
    for raw in lines:
        raw = raw.strip()
        at = raw.find("STAT,")
        if at < 0:
            continue
        ev = parse_line(raw[at:])
        if ev is None or ev.kind != "stat":
            continue
        rows.append({"label": label, "ms": ev.ms, "device": ev.device, "bps": ev.bytes_per_sec,
                     "frames": ev.frames, "rssi": ev.rssi, "state": ev.state, "ampdu": ev.ampdu,
                     "wide40": ev.wide40, "foreign": ev.foreign})
    return rows


def summarize(rows: list[dict]) -> dict[str, dict]:
    """기기마다: 잰 초, 송신량의 중간값과 위쪽 값들, 가장 길게 조용했던 초, 신호 세기."""
    out: dict[str, dict] = {}
    by_dev: dict[str, list[dict]] = {}
    for r in rows:
        by_dev.setdefault(str(r["device"]), []).append(r)
    for dev, rs in by_dev.items():
        bps = [float(r["bps"]) for r in rs]
        quiet = longest = 0
        for r in rs:
            quiet = quiet + 1 if int(r["frames"]) == 0 else 0
            longest = max(longest, quiet)
        heard = [r for r in rs if int(r["frames"]) > 0]
        frames = sum(int(r["frames"]) for r in rs)
        out[dev] = {
            "seconds": len(rs), "heard_seconds": len(heard),
            "p05": percentile(bps, 0.05), "median": percentile(bps, 0.5), "p95": percentile(bps, 0.95),
            "p99": percentile(bps, 0.99), "max": max(bps) if bps else 0.0,
            "longest_silence": longest,
            "rssi": round(sum(int(r["rssi"]) for r in heard) / len(heard)) if heard else 0,
            "ampdu_share": (sum(int(r["ampdu"]) for r in rs) / frames) if frames else 0.0,
            "wide40": sum(int(r["wide40"]) for r in rs), "foreign": sum(int(r["foreign"]) for r in rs),
        }
    return out


def _round2(x: float) -> int:
    """앞의 두 자리만 남긴 수 (기준값은 대강의 수면 충분합니다)."""
    if x < 100:
        return int(round(x))
    digits = int(math.floor(math.log10(x)))
    step = 10 ** (digits - 1)
    return int(round(x / step) * step)


def suggest(idle: dict, busy: dict, sustain_sec: int = 3) -> dict:
    """대기와 정상 사용의 숫자로 기준값을 제안합니다.

    기준은 "대기 중 가장 컸던 1초"와 "정상 사용 중 작은 쪽 1초(5%)" 사이, 두 값의 기하 평균에 둡니다.
    두 값이 겹치면(대기 최대 >= 사용 5%) 한 줄의 기준으로는 가를 수 없다고 알립니다.
    """
    low, high = max(idle["max"], 1.0), busy["p05"]
    if high <= low:
        return {"ok": False, "idle_max": int(low), "busy_p05": int(high),
                "why": "The idle maximum overlaps the in-use values. Measure for longer, or consider raising the seconds in a row (sustain_sec)."}
    thresh = _round2(math.sqrt(low * high))
    return {"ok": True, "thresh_bps": thresh, "idle_max": int(low), "busy_p05": int(high),
            "above_idle": round(thresh / low, 1), "below_busy": round(high / thresh, 1),
            "sustain_sec": sustain_sec,
            "silent_sec": max(10, 3 * (idle["longest_silence"] + 1))}


def _kb(x: float) -> str:
    return f"{x / 1000:.1f} kB/s" if x >= 1000 else f"{int(round(x))} B/s"


def print_summary(label: str, stats: dict[str, dict], out=print) -> None:
    out(f"[{label}]")
    if not stats:
        out("  No measurements were received. Check that the judge chip is plugged in, that the port name is right, and that the hub is not holding the port.")
        return
    for dev in sorted(stats):
        s = stats[dev]
        out(f"  {dev}: measured {s['seconds']} s (signal heard in {s['heard_seconds']} of them)  "
            f"median {_kb(s['median'])}  95% {_kb(s['p95'])}  99% {_kb(s['p99'])}  max {_kb(s['max'])}  "
            f"longest silence {s['longest_silence']} s  signal {s['rssi']} dBm")
        if s["heard_seconds"] == 0:
            out("     Never heard. Check the MAC address and the Wi-Fi channel (JUDGE_WIFI_CHANNEL).")
        if s["wide40"]:
            out(f"     Warning: frames that were 40MHz wide: {s['wide40']}. The judge chip can miss some of them, so fix the hotspot to 20MHz.")
        if s["foreign"]:
            out(f"     Warning: frames that went to a router that is not ours: {s['foreign']}.")
        if s["ampdu_share"] > 0.5:
            out(f"     Note: {s['ampdu_share'] * 100:.0f}% of the frames are aggregated (A-MPDU). Compare with the bytes counted by the receiver to see how much the judge chip misses.")


def report(path: str, idle_label: str, busy_label: str, out=print) -> int:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    labels = sorted({r["label"] for r in rows})
    by_label = {lab: summarize([r for r in rows if r["label"] == lab]) for lab in labels}
    for lab in labels:
        print_summary(lab, by_label[lab], out)
    idle, busy = by_label.get(idle_label), by_label.get(busy_label)
    if not idle or not busy:
        out(f"\nTo suggest a threshold, both '{idle_label}' and '{busy_label}' must be measured (present now: {', '.join(labels) or 'none'}).")
        return 1
    out("\nSuggested thresholds (put the same value in two places: judge_config.h on the judge chip and config.yaml "
        f"on the {hostos.brain()})")
    code = 0
    for dev in sorted(set(idle) & set(busy)):
        s = suggest(idle[dev], busy[dev])
        if s["ok"]:
            out(f"  {dev}: thresh_bps {s['thresh_bps']}  ({s['above_idle']} times the idle max {_kb(s['idle_max'])}, "
                f"1/{s['below_busy']} of the low end in use {_kb(s['busy_p05'])})  sustain_sec {s['sustain_sec']}  "
                f"silent_sec {s['silent_sec']} or more")
            if s["above_idle"] < 2 or s["below_busy"] < 2:
                out("     The margin is under 2 times. Measure for longer to confirm.")
        else:
            out(f"  {dev}: no suggestion. {s['why']} (idle max {_kb(s['idle_max'])}, low end in use {_kb(s['busy_p05'])})")
            code = 1
    only = sorted(set(idle) ^ set(busy))
    if only:
        out(f"  Devices measured in only one state: {', '.join(only)}")
    out("\nThese numbers hold for the day and the place of the measurement. Measure again if you change the camera's quality setting or where it stands.")
    return code


def append_csv(path: str, rows: list[dict]) -> None:
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)


def collect_live(args, label: str, out=print) -> list[dict]:
    """포트나 버스에서 args.seconds 초 동안 받습니다."""
    rows: list[dict] = []
    lock = threading.Lock()

    def add(device, bps, frames, rssi, state, ampdu, wide40, foreign, ms) -> None:
        with lock:
            rows.append({"label": label, "ms": ms, "device": device, "bps": bps, "frames": frames, "rssi": rssi,
                         "state": state, "ampdu": ampdu, "wide40": wide40, "foreign": foreign})

    closer = None
    if args.bus:
        from companion.bus import SocketBus
        from companion.config import load_config

        bus = SocketBus(load_config(args.config).bus.socket, "tool")
        if not bus.wait_connected(5.0):
            bus.close()
            raise SystemExit("Could not reach the hub. Check that CompAnIon is running and that this user can get the tool role.")
        bus.subscribe("judge.stat", lambda _t, p: add(p.get("device", ""), p.get("bps", 0), p.get("frames", 0),
                                                      p.get("rssi", 0), p.get("state", ""), p.get("ampdu", 0),
                                                      p.get("wide40", 0), p.get("foreign", 0), p.get("ms", 0)))
        closer = bus.close
    else:
        from companion.judiciary.judge_link import SerialJudgeLink

        try:
            link = SerialJudgeLink(args.port, args.baud, must_open=True)
        except Exception as e:
            raise SystemExit(f"Could not open {args.port} ({e}). If the hub is running, stop it or use --bus.") from None
        link.on_event(lambda ev: add(ev.device, ev.bytes_per_sec, ev.frames, ev.rssi, ev.state, ev.ampdu,
                                     ev.wide40, ev.foreign, ev.ms) if ev.kind == "stat" else None)
        closer = link.close
    out(f"Measuring '{label}' for {args.seconds:.0f} seconds. Ctrl+C to end early.")
    end = time.time() + args.seconds
    try:
        while time.time() < end:
            time.sleep(min(1.0, max(0.05, end - time.time())))
    except KeyboardInterrupt:
        out("Ended early.")
    finally:
        closer()
    with lock:
        return list(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="collect the judge chip's measurements as the basis for per-device thresholds")
    ap.add_argument("--report", metavar="CSV", help="show suggested thresholds from a collected file")
    ap.add_argument("--port", help="serial port of the judge chip (e.g. /dev/ttyACM0, /dev/cu.usbmodem... on a Mac, COM3 on Windows)")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--bus", action="store_true", help="listen on the bus of a running CompAnIon (together with --config)")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--from-log", metavar="FILE", help="read STAT lines from a saved text file")
    ap.add_argument("--label", default="idle", help="name of the situation being measured (default idle. Use stream while watching video)")
    ap.add_argument("--seconds", type=float, default=600.0)
    ap.add_argument("--out", metavar="CSV", help="file to append the measurements to")
    ap.add_argument("--idle", default="idle", help="name to treat as idle in --report")
    ap.add_argument("--busy", default="stream", help="name to treat as normal use in --report")
    a = ap.parse_args(argv)
    if a.report:
        if not os.path.exists(a.report):
            print(f"File not found: {a.report}", file=sys.stderr)
            return 2
        return report(a.report, a.idle, a.busy)
    if not all(c.isalnum() or c in "_-" for c in a.label) or not a.label:
        ap.error("--label uses only letters, digits, underscores and hyphens")
    if a.from_log:
        with open(a.from_log, encoding="utf-8", errors="replace") as f:
            rows = rows_from_lines(f, a.label)
    elif a.port or a.bus:
        rows = collect_live(a, a.label)
    else:
        ap.error("one of --port, --bus, --from-log, --report is required")
    if a.out and rows:
        append_csv(a.out, rows)
        print(f"Appended {len(rows)} row{'' if len(rows) == 1 else 's'} to {a.out}.")
    print_summary(a.label, summarize(rows))
    return 0 if rows else 1


if __name__ == "__main__":
    sys.exit(main())
