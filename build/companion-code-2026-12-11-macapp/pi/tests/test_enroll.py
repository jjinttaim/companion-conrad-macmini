"""판사 버튼으로 새 기기 등록 (판사 칩 v0.4): 판사 칩 줄 읽기, 맥미니 쪽 반영, 처음부터 끝까지.

사람은 판사 상자의 버튼만 누릅니다. 맥미니는 판사 칩에게 등록하라고 말할 수 없고(명령은 CUT, REQ, STATUS 뿐),
판사 칩이 DEV 줄로 알려 준 목록을 따라 적기만 합니다. 시뮬레이터(진짜 펌웨어 C 코드)와 파이썬 대역 양쪽으로
같은 흐름을 돌립니다.
"""

from __future__ import annotations

import pytest

from companion.bus import LocalBus, sanitize_for_audit
from companion.config import ConfigError, parse_config
from companion.enrolled import JudgeDevices, apply_judge_devices, clean_items
from companion.judiciary.judge_link import FakeJudgeLink, SimJudgeLink, parse_line
from companion.model import DeviceKind
from companion.runtime import Stack, fake_device_table

from conftest import raw_config

NEW = "02:00:00:00:3f:a2"          # 새 기기 (판사 상자 4번째 출력 = 칸 3 에 꽂음)
NAME = "dev_3fa2"


# ---------------------------------------------------------------------------
# 판사 칩 줄 읽기
# ---------------------------------------------------------------------------

def test_parse_dev_enroll_newdev_lines():
    ev = parse_line("DEV,1200,4,dev_3fa2,enrolled,02:00:00:00:3f:a2,3,50000,learning")
    assert (ev.kind, ev.index, ev.device, ev.mac, ev.relay, ev.thresh, ev.what) == \
        ("dev", 4, "dev_3fa2", NEW, 3, 50000, "learning")
    ev = parse_line("ENROLL,5000,confirm,02:00:00:00:3f:a2,3")
    assert (ev.kind, ev.what, ev.mac, ev.relay) == ("enroll", "confirm", NEW, 3)
    ev = parse_line("ENROLL,9000,saved,dev_3fa2,02:00:00:00:3f:a2,-1,50000")
    assert (ev.device, ev.mac, ev.relay, ev.thresh) == ("dev_3fa2", NEW, -1, 50000)
    ev = parse_line("ENROLL,9000,failed,ambiguous")
    assert ev.what == "failed" and ev.args == ("ambiguous",)
    ev = parse_line("ENROLL,9000,state,probe,02:00:00:00:3f:a2,2")
    assert ev.args[0] == "probe" and ev.mac == NEW and ev.relay == 2
    ev = parse_line("NEWDEV,700,02:00:00:00:3f:a2,seen")
    assert (ev.kind, ev.mac, ev.what) == ("newdev", NEW, "seen")
    ev = parse_line("HELLO,1000,judge,0.4.0,6,on,5,3")
    assert ev.count == 5
    for bad in ("DEV,1,0,Bad Name,x,02:00:00:00:3f:a2,3,1,factory",
                "DEV,1,0,ok,x,02:00:00:00:3f:a2,3,1,somewhere",
                "DEV,1,0,ok,x,not-a-mac,3,1,factory",
                "ENROLL,1,approve,ok",                    # 그런 단계는 없다
                "NEWDEV,1,02:00:00:00:3f:a2,maybe"):
        assert parse_line(bad) is None, bad


# ---------------------------------------------------------------------------
# 맥미니 설정에 붙이는 규칙
# ---------------------------------------------------------------------------

def item(name=NAME, mac=NEW, relay=3, origin="learning", thresh=50000, kind="enrolled"):
    return {"name": name, "kind": kind, "mac": mac, "relay": relay, "thresh": thresh, "origin": origin}


def test_apply_adds_updates_and_removes(cfg):
    before = [d.name for d in cfg.devices]
    added, removed, changed = apply_judge_devices(cfg, [item(name="living", origin="factory"), item()])
    assert (added, removed, changed) == ([NAME], [], [])
    d = cfg.device_by_name(NAME)
    assert d.enrolled and d.kind == DeviceKind.SENSOR and d.relay_channel == 3 and d.can_cut
    assert d.silent_sec == 0 and d.thresh_bps == 50000
    assert apply_judge_devices(cfg, [item()]) == ([], [], [])                 # 같은 목록이면 그대로
    assert apply_judge_devices(cfg, [item(thresh=6000)]) == ([], [], [NAME])  # 판사 칩이 평소 송신량을 배움
    assert cfg.device_by_name(NAME).thresh_bps == 6000
    assert apply_judge_devices(cfg, [item(name="dev_0001", mac="02:00:00:00:00:99", relay=-1)])[:2] == \
        (["dev_0001"], [NAME])
    watch = cfg.device_by_name("dev_0001")
    assert watch.kind == DeviceKind.UNKNOWN and not watch.can_cut                # 칸이 없으면 감시만
    apply_judge_devices(cfg, [])
    assert [d.name for d in cfg.devices] == before                              # 설정 파일의 기기는 그대로


def test_config_name_wins_and_mac_conflict_is_skipped(tmp_path):
    raw = raw_config()
    raw["devices"].append({"name": NAME, "kind": "camera", "mac": NEW, "label": "Garage camera",
                           "relay_channel": 3})
    cfg = parse_config(raw, base_dir=str(tmp_path))
    assert apply_judge_devices(cfg, [item()]) == ([], [], [])
    assert cfg.device_by_name(NAME).label == "Garage camera"                  # 사람이 붙인 이름표가 이긴다
    # 이름은 다른데 MAC 이 설정의 기기와 같다: 한 기기가 두 이름을 갖지 않게 붙이지 않는다
    assert apply_judge_devices(cfg, [item(name="dev_0003", mac="02:00:00:00:00:03")]) == ([], [], [])


def test_enrolled_is_not_a_config_key(tmp_path):
    raw = raw_config()
    raw["devices"][0]["enrolled"] = True
    with pytest.raises(ConfigError):
        parse_config(raw, base_dir=str(tmp_path))


def test_clean_items_rejects_odd_shapes():
    assert clean_items([item()]) == [item()]
    for bad in ([item(name="Bad Name")], [item(mac="02:00")], [item(relay=8)], [item(origin="cloud")],
                [item(), item()], [item(thresh=-1)], [item(relay=True)], "x", [item()] * 9):
        assert clean_items(bad) is None
    # 감사에게는 정해진 모양만 넘어가고, 모양이 다르면 아예 넘어가지 않는다
    assert sanitize_for_audit("judge.devices", {"devices": [item()], "_from": "hub"}, set()) == \
        {"devices": [item()]}
    assert sanitize_for_audit("judge.devices", {"devices": [dict(item(), name="x y")]}, set()) is None


def test_judge_devices_handle_only_reports_changes(cfg):
    jd = JudgeDevices(cfg)
    assert jd.apply({"devices": [item()]}) is True
    assert jd.apply({"devices": [item()]}) is False
    assert jd.apply({"devices": "nonsense"}) is False and cfg.device_by_name(NAME) is not None
    assert jd.apply({"devices": []}) is True and cfg.device_by_name(NAME) is None


# ---------------------------------------------------------------------------
# 처음부터 끝까지: 버튼 5초 → 칸 찾기 → 짧게 눌러 확정 → 맥미니 전체에 반영 → 뽑고 10초 → 빼기
# ---------------------------------------------------------------------------

class _Clock:
    def __init__(self, t: float = 1_000_000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def tick(self, sec: float) -> None:
        self.t += sec


@pytest.fixture(params=["sim", "fake"])
def stack(request, tmp_path):
    if request.param == "sim":
        request.getfixturevalue("sim_binary")
    raw = raw_config(judge={"mode": request.param})
    cfg = parse_config(raw, base_dir=str(tmp_path))
    st = Stack(cfg, clock=_Clock(), with_audit=True)
    st.keep_messages()
    st.boot()
    st.step(3)
    yield st
    st.stop()


def enroll_steps(st) -> list[str]:
    return [ln.split(",")[2] for ln in st.link.lines if ln.startswith("ENROLL,") and ",state," not in ln]


def run_until(st, pred, limit_sec: int) -> bool:
    for _ in range(limit_sec):
        if pred():
            return True
        st.step(1)
    return pred()


def test_button_enrollment_reaches_every_service(stack):
    st, cfg = stack, stack.cfg
    st.link.add_station(NEW, 2000, relay=3, boot_ms=3000)
    st.step(5)
    assert st.snapshot()["strangers"] == []               # 빈 칸은 전원이 꺼져 있어 아직 조용하다
    st.link.hold_button(5000)
    assert run_until(st, lambda: st.snapshot()["enroll"]["phase"] == "confirm", 60), enroll_steps(st)
    snap = st.snapshot()
    assert snap["enroll"]["mac"] == NEW and snap["enroll"]["relay"] == 3
    assert snap["mode"] == "asking"                        # 얼굴과 앱이 버튼을 기다린다고 알린다
    assert "버튼" in snap["headline"]["text"] or "button" in snap["headline"]["text"]
    assert cfg.device_by_name(NAME) is None                # 사람이 확정하기 전에는 아무것도 바뀌지 않는다
    st.link.press_button()
    st.step(2)
    assert enroll_steps(st)[:1] == ["scan"] and enroll_steps(st)[-2:] == ["confirm", "saved"]
    assert "probe" in enroll_steps(st)

    d = cfg.device_by_name(NAME)
    assert d is not None and d.enrolled and d.relay_channel == 3 and d.can_cut
    assert NAME in st.core.device_names                    # 감사에게 갈 메시지의 이름 검사도
    assert NAME in st.exec.toolbox.cuttable                # 행정의 도구 목록
    assert NAME in st.audit._names                         # 감사의 기기 표
    snap = st.snapshot()
    row = next(x for x in snap["devices"] if x["name"] == NAME)
    assert row["enrolled"] is True and row["relay"] == 3 and row["can_cut"] is True
    assert snap["enroll"]["result"] == "saved" and snap["enroll"]["phase"] == "idle"
    assert NEW not in snap["strangers"]                   # 이제 목록 안의 기기
    assert snap["mode"] != "asking"
    pub = st.topics("judge.devices")[-1]["devices"]
    assert any(x["name"] == NAME and x["relay"] == 3 for x in pub)
    st.step(3)
    assert next(x for x in st.snapshot()["devices"] if x["name"] == NAME)["bps"] > 0   # 판사 칩이 재기 시작
    assert "judge_device_mismatch" not in st.snapshot()["warnings"]

    # 맥미니의 행정이 새 기기를 끊을 수 있다 (더 안전한 쪽). 되살리기는 여전히 버튼으로만.
    st.core.as_role("exec").publish("judge.cmd", {"verb": "cut", "device": NAME, "reason": "test"})
    st.step(1)
    assert st.link.state_of(NAME).value == "cut"
    st.link.press_button()
    st.step(1)
    assert st.link.state_of(NAME).value == "approved"
    st.link.press_button(long=True)

    # 판사 칩을 다시 켜도 등록은 칩 안에 남는다
    st.link.reboot()
    st.step(2)
    assert cfg.device_by_name(NAME) is not None

    # 빼기: 기기를 뽑고 1분 넘게 기다린 뒤 버튼 10초, 짧게 눌러 확정
    st.link.set_station(NEW, False)
    st.step(65)
    st.link.hold_button(10_000)
    st.step(1)
    assert st.snapshot()["enroll"]["phase"] == "remove_confirm"
    assert st.snapshot()["enroll"]["name"] == NAME
    st.link.press_button()
    st.step(2)
    assert cfg.device_by_name(NAME) is None
    assert NAME not in st.exec.toolbox.cuttable and NAME not in st.audit._names
    assert all(x["name"] != NAME for x in st.snapshot()["devices"])
    assert st.snapshot()["enroll"]["result"] == "removed"


def test_enrollment_refused_while_a_device_is_cut(stack):
    st = stack
    st.core.as_role("audit").publish("judge.cmd", {"verb": "cut", "device": "door", "reason": "test"})
    st.step(1)
    st.link.hold_button(5000)
    st.step(1)
    snap = st.snapshot()
    assert snap["enroll"]["result"] == "refused" and snap["enroll"]["why"] == "device_cut"
    assert "refused" in enroll_steps(st)


def test_a_second_config_object_follows_the_hub(tmp_path, sim_binary):
    """서비스들이 따로 도는 맥미니(launchd)처럼, 허브와 다른 설정 객체도 judge.devices 로 같은 목록이 된다."""
    from companion.hub import Hub
    hub_cfg = parse_config(raw_config(), base_dir=str(tmp_path))
    other_cfg = parse_config(raw_config(), base_dir=str(tmp_path))
    clock = _Clock()
    link = SimJudgeLink(sim_binary, grace=5)
    try:
        core = LocalBus(hub_cfg.device_names)
        hub = Hub(hub_cfg, link, core, now=clock)
        jd = JudgeDevices(other_cfg)
        core.as_role("audit").subscribe("judge.devices", lambda t, p: jd.apply(p))
        hub.start()
        link.add_station(NEW, 2000, relay=3, boot_ms=3000)
        link.hold_button(5000)
        for _ in range(40):
            link.advance(1000)
            clock.tick(1)
            hub.tick()
        link.press_button()
        hub.tick()
        assert other_cfg.device_by_name(NAME) is not None and other_cfg.device_by_name(NAME).relay_channel == 3
    finally:
        link.close()


def test_fake_and_sim_enroll_the_same_way(sim_binary, cfg):
    """파이썬 대역이 펌웨어와 같은 순서, 같은 칸으로 등록하는지 (시각은 1초 단위라 비교하지 않음)."""
    sim = SimJudgeLink(sim_binary, grace=5, hunt=False, ap_watch=False, silence="off")
    fake = FakeJudgeLink(fake_device_table(cfg))
    try:
        out = []
        for link in (sim, fake):
            link.advance(2000)
            link.add_station(NEW, 2000, relay=3, boot_ms=3000)
            link.hold_button(5000)
            link.advance(40_000)
            link.press_button()
            link.advance(1000)
            out.append([",".join(ln.split(",")[2:]) for ln in link.lines
                        if ln.startswith("ENROLL,") and ",state," not in ln])
        assert out[0] == out[1], out
        assert out[0][-1] == f"saved,{NAME},{NEW},3,50000"
    finally:
        sim.close()
