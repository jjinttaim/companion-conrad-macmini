"""실행 명령 (python -m companion ...) 시험: 한 프로세스 안에서 끝나는 것들.

프로세스 넷을 따로 띄우는 제품 구성은 test_processes.py 가 봅니다.
"""

from __future__ import annotations

import json
import subprocess
import threading
import time

import pytest

from companion import __main__ as cli
from companion.bus import LocalBus
from companion.config import parse_config

from conftest import raw_config


def write_config(tmp_path, **over):
    path = tmp_path / "config.yaml"
    path.write_text(json.dumps(raw_config(**over)), encoding="utf-8")      # JSON 은 YAML 이기도 하다
    return str(path)


def run(argv, capsys):
    try:
        code = cli.main(argv)
    except SystemExit as e:                       # 사람이 읽을 글과 함께 멈춘 경우
        out = capsys.readouterr()
        return (e.code if isinstance(e.code, int) else 1), out.out + out.err + (str(e.code) if not isinstance(e.code, int) else "")
    out = capsys.readouterr()
    return code, out.out + out.err


# ---------------------------------------------------------------------------
# 도움말과 설정 점검
# ---------------------------------------------------------------------------

def test_no_command_shows_help(capsys):
    code, text = run([], capsys)
    assert code == 2
    for name in ("hub", "audit", "exec", "screen", "check", "experiment"):
        assert name in text


def test_check_reads_a_good_config(tmp_path, capsys):
    code, text = run(["check", "--config", write_config(tmp_path)], capsys)
    assert code == 0
    assert "5 devices" in text and "4 measured by the judge chip" in text and "3 that it can cut" in text
    assert "No problems found" in text
    assert "stand-in" in text                     # judge.mode: sim 이라는 것을 숨기지 않는다


def test_check_fails_on_example_addresses_and_comparison_modes(tmp_path, capsys):
    raw = raw_config()
    raw["devices"][0]["mac"] = "00:00:00:00:00:01"          # config.example.yaml 의 값을 그대로 둔 경우
    path = tmp_path / "config.yaml"
    path.write_text(json.dumps(raw), encoding="utf-8")
    code, text = run(["check", "--config", str(path)], capsys)
    assert code == 1
    assert "Problem: living" in text and "example value" in text and "There are problems to fix" in text

    code, text = run(["check", "--config", write_config(tmp_path, protection="single_ai")], capsys)
    assert code == 1 and "comparison-experiment" in text


def test_missing_and_broken_config_are_explained(tmp_path, capsys):
    code, text = run(["check", "--config", str(tmp_path / "nothing.yaml")], capsys)
    assert code == 1 and "Config file not found" in text and "config.example.yaml" in text

    bad = tmp_path / "bad.yaml"
    bad.write_text("devices: [oops\n", encoding="utf-8")
    code, text = run(["check", "--config", str(bad)], capsys)
    assert code == 1 and "Could not read" in text

    raw = raw_config()
    raw["devices"][0]["mac"] = "not-a-mac"
    wrong = tmp_path / "wrong.yaml"
    wrong.write_text(json.dumps(raw), encoding="utf-8")
    code, text = run(["check", "--config", str(wrong)], capsys)
    assert code == 1 and "has a mistake" in text


def test_judge_table_matches_the_config(tmp_path, capsys):
    code, text = run(["judge-table", "--config", write_config(tmp_path)], capsys)
    assert code == 0
    assert "#define JUDGE_WIFI_CHANNEL" in text
    assert '{"living", "camera", {0x02, 0x00, 0x00, 0x00, 0x00, 0x01}, 0, 50000, 3, 20}' in text
    assert '{"desk_plug", "plug", {0x02, 0x00, 0x00, 0x00, 0x00, 0x04}, -1, 20000, 3, 0}' in text
    assert "desk_lamp" not in text                # 주소가 없는 기기는 판사 칩이 재지 않는다


def test_pairs():
    assert cli._pairs(["number=blind", " llm_a = normal"], "--standin") == {"number": "blind", "llm_a": " normal"}
    assert cli._pairs(None, "--standin") == {}
    with pytest.raises(SystemExit) as e:
        cli._pairs(["number"], "--standin")
    assert "name=value" in str(e.value)
    with pytest.raises(SystemExit):
        cli._pairs(["=x"], "--standin")


# ---------------------------------------------------------------------------
# 학습
# ---------------------------------------------------------------------------

def test_train_practice_writes_a_model_and_says_it_is_practice(tmp_path, capsys):
    out = tmp_path / "models" / "number.json"
    code, text = run(["train", "--config", str(tmp_path / "none.yaml"), "--practice", "--out", str(out),
                      "--epochs", "30"], capsys)
    assert code == 0 and out.exists()
    assert "practice model" in text and "experiment numbers" in text

    from companion.audit.number_auditor import load_auditor
    assert load_auditor(str(out)) is not None


def test_train_needs_somewhere_to_write_and_something_to_learn(tmp_path, capsys):
    code, text = run(["train", "--config", str(tmp_path / "none.yaml")], capsys)
    assert code == 1 and "--out" in text
    # 설정은 있는데 모아 둔 통신(data/windows.csv)이 없으면: 무엇이 없는지 말하고 멈춘다
    code, text = run(["train", "--config", write_config(tmp_path)], capsys)
    assert code == 1 and text.strip()


# ---------------------------------------------------------------------------
# 사건 기록 서명 확인
# ---------------------------------------------------------------------------

@pytest.fixture
def signed_files(sim_binary, tmp_path):
    from companion.judiciary.judge_link import SimJudgeLink
    from companion.judiciary.verify import HAVE_CRYPTO

    if not HAVE_CRYPTO:
        pytest.skip("cryptography is not installed")
    key = tmp_path / "throwaway_key.pem"            # 시험이 끝나면 버리는 키
    subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(key)],
                   check=True, capture_output=True)
    j = SimJudgeLink(sim_binary, grace=5, sign_key=str(key))
    try:
        for name in ("living", "fakeplug", "door"):
            j.set_air(name, 2000)
        j.advance(6000)
        j.set_air("living", 150_000)
        j.advance(4000)
        lines = list(j.lines)
    finally:
        j.close()
    pub = [ln.split(",")[1] for ln in lines if ln.startswith("PUBKEY,")]
    if not pub:
        pytest.skip("the simulator was built without OpenSSL")
    data = tmp_path / "data"
    data.mkdir()
    (data / "judge_lines.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (data / "judge_pubkey.hex").write_text(pub[0] + "\n", encoding="utf-8")
    return data, lines, pub[0]


def test_verify_log_accepts_an_untouched_record(signed_files, tmp_path, capsys):
    data, _lines, pub = signed_files
    cfg_path = write_config(tmp_path)               # data_dir 기본값이 설정 파일 옆의 data 폴더
    code, text = run(["verify-log", "--config", cfg_path], capsys)
    assert code == 0, text
    assert "No sign of tampering" in text and "problems: 0," in text
    # 공개키를 글자로 직접 줘도 된다
    code, text = run(["verify-log", "--config", cfg_path, "--pubkey", pub], capsys)
    assert code == 0


def test_verify_log_catches_an_edited_record(signed_files, tmp_path, capsys):
    data, lines, _pub = signed_files
    edited = [ln.replace("cut_unapproved_upload", "cut_by_pi_request") for ln in lines]
    assert edited != lines
    (data / "judge_lines.log").write_text("\n".join(edited) + "\n", encoding="utf-8")
    code, text = run(["verify-log", "--config", write_config(tmp_path)], capsys)
    assert code == 1
    assert "problems: 0," not in text and "  line " in text


def test_verify_log_explains_missing_pieces(signed_files, tmp_path, capsys):
    data, _lines, pub = signed_files
    cfg_path = write_config(tmp_path)
    (data / "judge_pubkey.hex").unlink()
    code, text = run(["verify-log", "--config", cfg_path], capsys)
    assert code == 1 and "Public key not found" in text
    code, text = run(["verify-log", "--config", cfg_path, "--pubkey", pub, "--log", str(tmp_path / "no.log")], capsys)
    assert code == 1 and "Could not read the log file" in text
    # 서명 없는 기록: 틀렸다고 하지는 않지만 "서명된 줄이 없다"고 분명히 말한다
    (data / "judge_lines.log").write_text("EVENT,0,living,cut_unapproved_upload,151000,1,12\n", encoding="utf-8")
    code, text = run(["verify-log", "--config", cfg_path, "--pubkey", pub], capsys)
    assert "There are no signed lines" in text


# ---------------------------------------------------------------------------
# 감사 프로세스 조립
# ---------------------------------------------------------------------------

def test_file_source_reads_and_tolerates_missing_files(tmp_path):
    src = cli.FileSource(str(tmp_path))
    assert src.read() == ("", "")
    (tmp_path / "conntrack.txt").write_text("a\n", encoding="utf-8")
    (tmp_path / "neigh.txt").write_text("b\n", encoding="utf-8")
    assert src.read() == ("a\n", "b\n")


def audit_bus(cfg):
    core = LocalBus(cfg.device_names)
    return core, core.as_role("audit")


def test_make_audit_product_setup(tmp_path):
    from companion.audit.service import AuditService

    cfg = parse_config(raw_config(), base_dir=str(tmp_path))
    _core, bus = audit_bus(cfg)
    audit = cli.make_audit(cfg, bus, source=cli.FileSource(str(tmp_path)))
    assert type(audit) is AuditService
    assert audit.model_health == "practice_model"   # 학습한 모델이 없으면 그렇다고 알린다
    assert audit.poll_once() == {}                  # 첫 번째는 기준 잡기


def test_make_audit_with_a_standin_auditor(tmp_path):
    from companion.audit.service import AuditService

    cfg = parse_config(raw_config(), base_dir=str(tmp_path))
    _core, bus = audit_bus(cfg)
    audit = cli.make_audit(cfg, bus, standins={"number": "blind"}, source=cli.FileSource(str(tmp_path)))
    assert type(audit) is AuditService
    assert audit.model_health == "standin_auditor"  # 화면과 기록에 "대역"이라고 남는다
    with pytest.raises(ValueError) as e:
        cli.make_audit(cfg, bus, standins={"judge": "blind"}, source=cli.FileSource(str(tmp_path)))
    assert "Unknown stand-in" in str(e.value)


def test_make_audit_single_ai_comparison(tmp_path):
    from companion.experiment.single_ai import SingleAIMonitor

    cfg = parse_config(raw_config(protection="single_ai"), base_dir=str(tmp_path))
    _core, bus = audit_bus(cfg)
    audit = cli.make_audit(cfg, bus, reported={"door": "front door"}, source=cli.FileSource(str(tmp_path)))
    assert isinstance(audit, SingleAIMonitor)
    assert audit.model_health == "single_ai"


def test_audit_command_does_nothing_without_protection(tmp_path, capsys, monkeypatch):
    """보호 없음 조건: 감사는 아무것도 하지 않지만 끝나지도 않는다 (끝나면 systemd 가 계속 다시 켠다)."""
    import threading
    import time

    stopped_at = []

    def fake_until_signal(stop):                  # 종료 신호를 0.3초 뒤에 보낸 것처럼
        def later():
            time.sleep(0.3)
            stopped_at.append(time.monotonic())
            stop()
        threading.Thread(target=later, daemon=True).start()

    monkeypatch.setattr(cli, "_until_signal", fake_until_signal)
    started = time.monotonic()
    code, text = run(["audit", "--config", write_config(tmp_path, protection="none")], capsys)
    assert code == 0 and "the audit does not run" in text
    assert stopped_at and time.monotonic() - started >= 0.25      # 신호가 올 때까지 기다렸다


def test_commands_explain_an_unreachable_hub(tmp_path, capsys, monkeypatch):
    path = write_config(tmp_path, bus={"socket": str(tmp_path / "nobody.sock")})
    real_connect = cli._connect
    monkeypatch.setattr(cli, "_connect", lambda cfg, role, wait_sec=0.0: real_connect(cfg, role, 0.3 if wait_sec else 0.0))
    code, text = run(["say", "--config", path, "hello"], capsys)
    assert code == 1 and "Could not connect to the hub" in text and "python -m companion hub" in text
    code, text = run(["monitor", "--config", path], capsys)
    assert code == 1 and "Could not connect to the hub" in text


def test_run_lets_say_reach_the_executive_through_a_tool_only_socket(tmp_path, capsys):
    """노트북의 한 프로세스 구성(run)에서도 say 가 행정에게 닿는다. 바깥에서는 도구 역할만 받는다."""
    from companion.bus import SocketBus
    from companion.runtime import Stack

    sock = str(tmp_path / "bus.sock")
    raw = raw_config(bus={"socket": sock}, judge={"mode": "fake"})
    raw["executive"] = {"provider": "scripted"}
    raw["home_assistant"] = {"enabled": False}
    path = tmp_path / "config.yaml"
    path.write_text(json.dumps(raw), encoding="utf-8")
    cfg = cli._load(str(path))
    stack = Stack(cfg)
    stack.start()
    notes: list[str] = []
    server = cli.open_tool_socket(stack.core, cfg, notes.append)
    try:
        assert server is not None and any(sock in n and "tool role" in n for n in notes)
        code, text = run(["say", "--config", str(path), "--wait", "10", "turn", "on", "the", "desk", "lamp"], capsys)
        assert code == 0 and text.strip(), text                 # 행정의 대답이 돌아왔다
        intruder = SocketBus(sock, "exec", reconnect_sec=0.05)
        try:
            assert not intruder.wait_connected(0.5)
            assert any(e.get("code") == "role_denied" for e in intruder.errors)
        finally:
            intruder.close()
        # 그 자리에서 이미 다른 허브가 듣고 있으면 열지 않고, 듣던 쪽을 건드리지 않는다
        notes.clear()
        assert cli.open_tool_socket(stack.core, cfg, notes.append) is None
        assert notes and "another hub is already" in notes[0]
        code, _ = run(["say", "--config", str(path), "--wait", "10", "turn", "off", "the", "desk", "lamp"], capsys)
        assert code == 0
    finally:
        if server is not None:
            server.stop()
        stack.stop()
    # 열 수 없는 곳이면 알려 주기만 하고 멈추지 않는다
    blocked = tmp_path / "not_a_dir"
    blocked.write_text("x", encoding="utf-8")
    cfg.bus.socket = str(blocked / "bus.sock")
    notes.clear()
    assert cli.open_tool_socket(LocalBus(cfg.device_names), cfg, notes.append) is None
    assert notes and "could not open a socket" in notes[0]


# ---------------------------------------------------------------------------
# 데모 연출
# ---------------------------------------------------------------------------

def test_demo_director_plays_every_scene(sim_binary, tmp_path):
    """보드 없는 데모 한 바퀴: 묻고 켜기, 버튼 승인, 판사 칩 차단, 감사 차단이 모두 실제로 일어난다."""
    from companion.demo import Director, demo_config, prepare
    from companion.runtime import Stack

    cfg = demo_config(str(tmp_path), port=0)
    cfg.audit.poll_interval_sec = 5.0               # 시험에서는 감사를 더 자주 (판사 칩의 3초보다는 길게)
    stack = Stack(cfg)
    said, lines = [], []
    stack.tool.subscribe("exec.say", lambda t, p: said.append(p.get("text", "")))
    try:
        prepare(stack)
        stack.start()
        director = Director(stack, out=lines.append, pace=0.12)
        done = threading.Event()
        worker = threading.Thread(target=lambda: (director.run(1), done.set()), daemon=True)
        t0 = time.monotonic()
        worker.start()
        assert done.wait(120), "the demo did not finish"
        took = time.monotonic() - t0
        enrolled = cfg.device_by_name("dev_3fa2")
    finally:
        stack.stop()
    whats = [(p.get("device"), p.get("what")) for t, p in director.heard if t == "judge.event"]
    assert ("dev_3fa2", "enrolled_by_button") in whats         # 장면 5: 버튼으로 새 기기 등록
    assert enrolled is not None and enrolled.relay_channel == 3
    assert ("living", "approval_requested") in whats and ("living", "approved_by_button") in whats
    assert ("living", "approval_revoked_by_button") in whats
    assert ("living", "press_too_early") not in whats
    assert ("door", "cut_unapproved_upload") in whats          # 판사 칩이 혼자 끊은 것
    assert ("fakeplug", "cut_by_pi_request") in whats          # 감사가 알아채고 부탁한 것
    assert whats.count(("door", "restored_by_button")) == 1 and whats.count(("fakeplug", "restored_by_button")) == 1
    assert len(lines) >= 4 and lines[0].startswith("Scene 1")
    assert len(said) >= 3                           # 상태 대답, 조명, 카메라 요청
    assert took < 110


def test_demo_falls_back_to_the_python_stand_in_without_a_compiler(tmp_path, monkeypatch):
    """C 컴파일러가 없는 노트북: 시뮬레이터 대신 파이썬 대역으로 같은 장면이 모두 돈다."""
    from companion.demo import Director, demo_config, make_stack, prepare
    from companion.judiciary import judge_link
    from companion.judiciary.judge_link import FakeJudgeLink

    monkeypatch.setattr(judge_link, "build_sim", lambda: None)     # judge_sim 을 만들 수도 찾을 수도 없음
    cfg = demo_config(str(tmp_path), port=0)
    cfg.audit.poll_interval_sec = 5.0
    notes: list[str] = []
    stack = make_stack(cfg, notes.append)
    assert isinstance(stack.link, FakeJudgeLink) and cfg.judge.mode == "fake"
    assert notes and "Python stand-in" in notes[0]
    try:
        prepare(stack)
        stack.start()
        director = Director(stack, out=lambda s: None, pace=0.12)
        done = threading.Event()
        threading.Thread(target=lambda: (director.run(1), done.set()), daemon=True).start()
        assert done.wait(120), "the demo did not finish"
    finally:
        stack.stop()
    whats = [(p.get("device"), p.get("what")) for t, p in director.heard if t == "judge.event"]
    assert ("dev_3fa2", "enrolled_by_button") in whats
    assert ("living", "approved_by_button") in whats
    assert ("door", "cut_unapproved_upload") in whats and ("fakeplug", "cut_by_pi_request") in whats
    assert ("door", "restored_by_button") in whats and ("fakeplug", "restored_by_button") in whats


def test_demo_director_stops_when_asked(sim_binary, tmp_path):
    from companion.demo import Director, demo_config, prepare
    from companion.runtime import Stack

    stack = Stack(demo_config(str(tmp_path), port=0))
    try:
        prepare(stack)
        stack.start()
        stop = threading.Event()
        director = Director(stack, out=lambda s: None, stop=stop, pace=1.0)
        worker = threading.Thread(target=director.run, daemon=True)      # loops=None: 멈출 때까지
        worker.start()
        time.sleep(0.5)
        stop.set()
        worker.join(timeout=5)
        assert not worker.is_alive()
    finally:
        stack.stop()


def test_learning_period_collects_numbers_next_to_the_baseline(tmp_path):
    """정상 수집 기간(audit.learn_baseline): 판정하지 않고 숫자만 쌓는다. 쌓는 곳은 감사의 폴더."""
    from companion.audit.simsource import SimTraffic

    raw = raw_config(data_dir=str(tmp_path / "hub"),
                     network={"baseline_path": str(tmp_path / "audit" / "baseline.json")})
    raw["audit"] = {"llm": {"enabled": False}, "learn_baseline": True, "poll_interval_sec": 60}
    cfg = parse_config(raw, base_dir=str(tmp_path))
    traffic = SimTraffic(list(cfg.devices), cfg.network.home_net)
    for name in ("living", "door", "fakeplug"):
        traffic.set_flow(name, "198.51.100.10", 2_000, 500)
    src = tmp_path / "net"
    src.mkdir()

    def write():
        ct, ng = traffic.read()
        (src / "conntrack.txt").write_text(ct, encoding="utf-8")
        (src / "neigh.txt").write_text(ng, encoding="utf-8")

    core, bus = audit_bus(cfg)
    verdicts = []
    core.as_role("tool").subscribe("audit.verdict", lambda t, p: verdicts.append(p))
    audit = cli.make_audit(cfg, bus, source=cli.FileSource(str(src)))
    for _ in range(3):
        traffic.advance(60)
        write()
        audit.poll_once()
    assert verdicts == []                               # 배우는 동안에는 판정하지 않는다
    log = tmp_path / "audit" / "windows.csv"
    assert log.exists() and not (tmp_path / "hub" / "windows.csv").exists()
    rows = log.read_text(encoding="utf-8").strip().splitlines()
    assert rows[0].startswith("ts,device,") and len(rows) >= 1 + 3
    assert (tmp_path / "audit" / "baseline.json").exists()
