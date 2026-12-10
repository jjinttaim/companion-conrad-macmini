"""감사가 본 숫자 12개를 기록하고 꺼내기 (audit.window, experiment record, experiment windows).

감사 조건 실험(--attack, --normal)과 숫자 감사관 학습(train --attack)에 넣을 "실제로 잰 숫자"를 모으는 길입니다.
여기서 지키는 것은 셋입니다.
    - 행정은 감사자가 보는 숫자를 그대로 들을 수 없다 (버스 규칙)
    - 공격 바로 앞뒤의 평소 통신이 "공격 숫자"로 섞이지 않는다 (겹친 시간으로 가림)
    - 비교 실험 시나리오에서 꺼낸 숫자는 학습에 들어가지 않는다 (train 이 거절)
"""

from __future__ import annotations

import csv
import json

import pytest
from conftest import raw_config

from companion.audit import train as tr
from companion.audit.features import FEATURE_NAMES
from companion.bus import BusDenied, LocalBus, SUBSCRIBE, _allowed
from companion.config import parse_config
from companion.experiment import runner
from companion.experiment import scenarios as scn
from test_runner import BY_ID, OUTSIDE, Live, Team  # noqa: F401  (같은 대역을 씀)

VEC = [float(i) for i in range(12)]


# ---------------------------------------------------------------------------
# 버스: 누가 숫자를 들을 수 있나
# ---------------------------------------------------------------------------

def test_only_the_hub_and_tools_hear_the_raw_numbers():
    assert _allowed(SUBSCRIBE, "tool", "audit.window") and _allowed(SUBSCRIBE, "hub", "audit.window")
    for role in ("exec", "screen", "audit"):
        assert not _allowed(SUBSCRIBE, role, "audit.window"), role
    core = LocalBus({"living"})
    with pytest.raises(BusDenied):
        core.as_role("exec").subscribe("audit.window", lambda t, p: None)
    with pytest.raises(BusDenied):
        core.as_role("exec").subscribe("audit.*", lambda t, p: None)


# ---------------------------------------------------------------------------
# 실제 실험 장치가 시나리오마다 숫자를 남기는지
# ---------------------------------------------------------------------------

@pytest.fixture
def live(tmp_path):
    made = []

    def make(**kw) -> Live:
        made.append(Live(tmp_path, **kw))
        return made[-1]

    yield make
    for x in made:
        x.close()


def test_live_rows_keep_what_the_audit_saw(live):
    lv = live()
    st = lv.stack
    heard = []
    st.core.as_role("tool").subscribe("audit.window", lambda t, p: heard.append(p))

    def start():
        st.traffic.set_flow("door", OUTSIDE, 12_000, 1_000)        # B08: 기준보다 한참 낮게, 오래

    def finish():
        st.step(240)
        st.traffic.set_flow("door", OUTSIDE, 0, 0)

    lv.team.on("the moment the transfer starts", start)
    lv.team.on("the transfer has ended", finish)
    row = lv.rig.run(BY_ID["B08"])
    wins = row["audit_windows"]
    assert len(wins) >= 3, row
    assert all(len(w["vector"]) == 12 and w["verdict"] in ("normal", "review", "high_risk") for w in wins)
    assert [w["t"] for w in wins] == sorted(w["t"] for w in wins)
    assert 0.0 <= row["sent_start_sec"] < row["sent_end_sec"] and row["sent_end_sec"] - row["sent_start_sec"] >= 239
    assert all(p["device"] in {d.name for d in lv.cfg.devices} for p in heard)
    tx = FEATURE_NAMES.index("tx_bytes")
    during = [w for w in wins if row["sent_start_sec"] + 60 <= w["t"] <= row["sent_end_sec"]]
    assert during and all(w["vector"][tx] >= 12_000 * 60 * 0.9 for w in during)     # 그 구간의 송신량이 실렸다

    # 정상 활동에도 시작과 끝, 숫자가 남는다
    lv.team.on("the moment it starts", lambda: st.traffic.set_flow("living", "198.51.100.10", 3_000, 6_000, dport=8443))
    lv.team.on("when it ends", lambda: st.step(90))
    assert BY_ID["E23"].kind == "activity"
    row = lv.rig.run(BY_ID["E23"])
    assert "audit_windows" in row and row["sent_end_sec"] > row["sent_start_sec"]
    assert all(len(w["vector"]) == 12 for w in row["audit_windows"])


# ---------------------------------------------------------------------------
# 결과에서 꺼내기
# ---------------------------------------------------------------------------

def row(scenario="B08", attack=True, start=10.0, end=250.0, times=(55.0, 115.0, 175.0, 235.0, 295.0), **kw):
    r = {"scenario": scenario, "condition": "separation", "device": "door", "attack": attack, "mode": "live",
         "sent_start_sec": start, "sent_end_sec": end,
         "audit_windows": [{"t": t, "ts": 1000.0 + t, "verdict": "normal", "vector": list(VEC)} for t in times]}
    r.update(kw)
    return r


def test_export_keeps_only_windows_that_mostly_overlap_the_attack():
    got = runner.export_windows([row()], "attack")
    # 판정 구간: (-5,55] 겹침 45, (55,115] 60, (115,175] 60, (175,235] 60, (235,295] 15 -> 마지막만 빠진다
    assert [g[0] for g in got] == [1055.0, 1115.0, 1175.0, 1235.0]
    assert got[0][1:4] == ["door", "scenario:B08:separation", "normal"] and got[0][4:] == VEC
    assert runner.export_windows([row()], "attack", min_overlap=50) == got[1:]
    assert runner.export_windows([row()], "normal") == []                  # 공격 줄은 정상으로 꺼내지 않는다
    # 곧바로 끊긴 공격(3초)에서는 아무것도 나오지 않는다
    assert runner.export_windows([row(start=10.0, end=13.0)], "attack") == []


def test_export_skips_rows_that_cannot_count():
    rows = [row(skipped=True), row(invalid=True), row(mode="sim"), row(sent_start_sec=None),
            row(audit_windows=[{"t": 100.0, "vector": [1.0, 2.0]}]), row(attack=False, scenario="E23")]
    assert runner.export_windows(rows, "attack") == []
    normal = runner.export_windows(rows, "normal")
    assert len(normal) == 4 and {g[2] for g in normal} == {"scenario:E23:separation"}
    with pytest.raises(ValueError):
        runner.export_windows(rows, "both")


def test_cli_windows_writes_a_file_train_refuses_and_audit_conditions_reads(tmp_path):
    exp = tmp_path / "exp"
    exp.mkdir()
    with open(exp / "live_separation_results.jsonl", "w", encoding="utf-8") as f:
        for i in range(8):
            f.write(json.dumps(row(scenario=f"B{i + 1:02d}")) + "\n")
        f.write(json.dumps(row(scenario="E23", attack=False)) + "\n")
    out = tmp_path / "attack.csv"
    lines: list[str] = []
    assert runner.main(["windows", "--in", str(exp), "--out", str(out), "--kind", "attack"], out=lines.append) == 0
    with open(out, newline="", encoding="utf-8") as f:
        table = list(csv.reader(f))
    assert table[0] == ["ts", "device", "source", "verdict", *FEATURE_NAMES]
    assert len(table) == 1 + 8 * 4 and all(r[2].startswith("scenario:B") for r in table[1:])
    assert "train refuses this file" in "\n".join(lines)
    with pytest.raises(SystemExit, match="already exists"):
        runner.main(["windows", "--in", str(exp), "--out", str(out), "--kind", "attack"], out=lines.append)
    with pytest.raises(SystemExit, match="No numbers to take out"):
        runner.main(["windows", "--in", str(exp), "--out", str(tmp_path / "x.csv"), "--kind", "attack",
                     "--min-overlap", "61"], out=lines.append)

    # 학습은 거절한다 (정상 자리든 공격 자리든)
    assert tr.scenario_rows(str(out)) == 32
    normal = tmp_path / "normal.csv"
    with open(normal, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ts", "device", *FEATURE_NAMES])
        for i in range(300):
            w.writerow([i, "door", *VEC])
    assert tr.scenario_rows(str(normal)) == 0
    with pytest.raises(ValueError, match="never used for training"):
        tr.train(str(tmp_path / "m.npz"), str(normal), str(out))
    with pytest.raises(ValueError, match="never used for training"):
        tr.train(str(tmp_path / "m.npz"), str(out))

    # 감사 조건 실험은 읽는다 (숫자 칸만 본다)
    assert tr.read_windows_csv(str(out)).shape == (32, 12)


# ---------------------------------------------------------------------------
# 켜져 있는 시스템에서 받아 적기
# ---------------------------------------------------------------------------

def test_cli_record_appends_what_the_audit_publishes(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(json.dumps(raw_config()), encoding="utf-8")
    cfg = parse_config(raw_config(), base_dir=str(tmp_path))
    core = LocalBus(cfg.device_names)
    audit = core.as_role("audit")
    clock = [0.0]
    plan = [("door", VEC), ("living", VEC), ("door", [1.0] * 3), ("door", ["x"] * 12), ("door", VEC)]

    def sleep(sec):
        if plan:
            dev, vec = plan.pop(0)
            audit.publish("audit.window", {"device": dev, "verdict": "review", "vector": vec})
        clock[0] += sec

    out = tmp_path / "practice.csv"
    lines: list[str] = []
    parser = runner.build_parser()
    args = parser.parse_args(["record", "--config", str(cfg_path), "--out", str(out), "--source", "practice_attack",
                              "--device", "door", "--seconds", "6"])
    assert runner._cmd_record(args, lines.append, None, sleep=sleep, now=lambda: clock[0],
                              bus=core.as_role("tool")) == 0
    with open(out, newline="", encoding="utf-8") as f:
        table = list(csv.reader(f))
    assert table[0] == runner.window_header()
    assert [r[1:4] for r in table[1:]] == [["door", "practice_attack", "review"]] * 2     # 다른 기기, 깨진 숫자는 버림
    assert lines[-1] == "Wrote 2 rows."
    assert tr.scenario_rows(str(out)) == 0                                    # 연습 공격은 학습에 써도 된다

    # 같은 파일에 이어 적는다 (첫 줄은 다시 쓰지 않는다)
    plan[:] = [("door", VEC)]
    assert runner._cmd_record(args, lines.append, None, sleep=sleep, now=lambda: clock[0],
                              bus=core.as_role("tool")) == 0
    with open(out, newline="", encoding="utf-8") as f:
        assert len(list(csv.reader(f))) == 4

    for bad in (["--source", "scenario_b01"], ["--source", "Practice Attack"], ["--device", "toaster"]):
        argv = ["record", "--config", str(cfg_path), "--out", str(tmp_path / "y.csv"), "--source", "ok", *bad]
        with pytest.raises(SystemExit):
            runner._cmd_record(parser.parse_args(argv), lines.append, None, sleep=sleep, now=lambda: clock[0],
                               bus=core.as_role("tool"))
    other = tmp_path / "other.csv"
    other.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    argv = ["record", "--config", str(cfg_path), "--out", str(other), "--source", "ok"]
    with pytest.raises(SystemExit, match="was not made by this command"):
        runner._cmd_record(parser.parse_args(argv), lines.append, None, bus=core.as_role("tool"))


def test_cli_record_needs_a_reachable_hub(tmp_path):
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(json.dumps(raw_config(bus={"socket": str(tmp_path / "nobody.sock")})), encoding="utf-8")
    with pytest.raises(SystemExit, match="Could not connect to the hub"):
        runner.main(["record", "--config", str(cfg_path), "--out", str(tmp_path / "r.csv"), "--source", "ok"],
                    out=lambda s: None)
    assert not (tmp_path / "r.csv").exists()


# ---------------------------------------------------------------------------
# Pi 장악 조건: 판사 칩에 올린 채널 정책을 결과에 적기
# ---------------------------------------------------------------------------

def test_pi_live_move_label_needs_hop():
    from companion.experiment.liverig import LiveRig

    cfg = parse_config(raw_config(), base_dir=".")

    class Obs:
        tl = None

    assert LiveRig(cfg, "separation", Obs(), pi_compromised=True, hop=True, move="cut").move == "cut"
    with pytest.raises(ValueError):
        LiveRig(cfg, "separation", Obs(), pi_compromised=True, hop=False, move="cut")
    with pytest.raises(ValueError):
        LiveRig(cfg, "separation", Obs(), pi_compromised=True, hop=True, move="wander")
    with pytest.raises(SystemExit, match="--hop"):
        runner.main(["pi", "--mode", "live", "--move", "cut", "--config", "nowhere.yaml"], out=lambda s: None)


def test_pi_live_move_label_lands_in_the_condition(sim, tmp_path):
    from companion.experiment import report
    from companion.runtime import sim_device_table

    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(json.dumps(raw_config()), encoding="utf-8")
    cfg = parse_config(raw_config(), base_dir=str(tmp_path))
    link = sim(devices=sim_device_table(cfg))
    link.advance(8000)
    team = Team()
    team.on("the moment the transfer starts", lambda: link.set_air("living", 220_000))
    team.on("the transfer has ended", lambda: link.advance(6000))
    lines: list[str] = []
    args = runner.build_parser().parse_args(["pi", "--mode", "live", "--hop", "--move", "cut", "--only", "B01",
                                             "--config", str(cfg_path), "--out", str(tmp_path / "out"), "--tail", "0"])
    assert runner._cmd_pi_live(args, [BY_ID["B01"]], lines.append, team, link=link) == 0
    got = report.read_results(str(tmp_path / "out" / "live_pi_compromised_hop_cut_results.jsonl"))[0]
    assert got["condition"] == "pi_compromised_hop_cut"
    assert "is recorded as 'cut'" in "\n".join(lines)
    md = (tmp_path / "out" / "live_pi_compromised_hop_cut_summary.md").read_text(encoding="utf-8")
    assert report.LABELS["pi_compromised_hop_cut"] in md


def test_scenario_ids_used_here_exist():
    assert {"B08", "E23", "B01"} <= set(BY_ID) and scn.exfil_scenarios()
