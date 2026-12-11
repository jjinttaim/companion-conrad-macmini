"""FakeJudgeLink(순수 파이썬)가 진짜 펌웨어 로직(시뮬레이터)과 같은 결과를 내는지 확인.

같은 각본을 양쪽에 돌려서 사건의 시각, 기기, 이름이 모두 같은지 비교합니다.
전파 기능(채널 훑기, 침묵 규칙)은 FakeJudgeLink 에 없으므로 여기서는 끕니다.
"""

from __future__ import annotations

import random

import pytest

from companion.judiciary.judge_link import FakeJudgeLink, SimJudgeLink, parse_line

DEVICES = [
    # 이름, 종류, MAC, 릴레이, 기준, 연속 초, 침묵 초(0 = 안 봄)
    ("living", "camera", "02:00:00:00:00:01", 0, 50_000, 3, 0),
    ("fakeplug", "fake_plug", "02:00:00:00:00:02", 1, 5_000, 2, 0),
    ("desk_plug", "plug", "02:00:00:00:00:04", -1, 20_000, 3, 0),
]


def make_pair(sim_binary, guard=True, scope="scoped", **kw):
    sim = SimJudgeLink(sim_binary, devices=DEVICES, guard=guard, scope=scope, hunt=False,
                       ap_watch=False, silence="off", **kw)
    fake_kw = {}
    if "approve_sec" in kw:
        fake_kw["approve_sec"] = kw["approve_sec"]
    if "request_timeout" in kw:
        fake_kw["request_timeout_sec"] = kw["request_timeout"]
    if "req_limit" in kw:
        fake_kw["req_limit"] = kw["req_limit"]
    fake = FakeJudgeLink({d[0]: (d[4], d[5], d[3] >= 0) for d in DEVICES},
                         guard_enabled=guard, scope=scope, **fake_kw)
    return sim, fake


def events_with_time(link):
    out = []
    for line in link.lines:
        ev = parse_line(line)
        if ev and ev.kind == "event":
            out.append((ev.ms, ev.device, ev.what))
    return out


def run(link, script):
    for op in script:
        name, args = op[0], op[1:]
        if name == "air":
            link.set_air(*args)
        elif name == "t":
            link.advance(*args)
        elif name == "btn":
            link.press_button(*args)
        elif name == "cut":
            link.cut(*args)
        elif name == "req":
            link.request(*args)
        elif name == "raw":
            link.send_raw_line(*args)
        elif name == "reboot":
            link.reboot()
        else:
            raise ValueError(name)


SCRIPTS = {
    "cut_and_restore": [
        ("air", "living", 2000), ("t", 3000), ("air", "living", 120_000), ("t", 5000),
        ("btn",), ("t", 2000), ("air", "living", 2000), ("t", 3000),
    ],
    "request_flow": [
        ("req", "living"), ("req", "fakeplug"), ("btn",), ("t", 1500), ("btn",),
        ("air", "living", 120_000), ("t", 4000), ("air", "fakeplug", 9_000), ("t", 3000),
        ("req", "living"), ("btn",), ("btn",),
    ],
    "timeout_and_long_press": [
        ("req", "fakeplug"), ("t", 6000), ("req", "living"), ("t", 1200), ("btn",),
        ("btn", True), ("air", "living", 120_000), ("t", 4000), ("btn", True), ("t", 1000),
    ],
    "ignored_commands": [
        ("raw", "APPROVE living"), ("raw", "RESTORE living"), ("raw", "CUT nosuch"),
        ("raw", "hello"), ("raw", "x"), ("t", 1000), ("raw", "REQ nosuch"),
        ("cut", "desk_plug"), ("cut", "living"), ("cut", "living"), ("raw", "STATUS"),
    ],
    "relayless_alert": [
        ("air", "desk_plug", 60_000), ("t", 8000), ("air", "desk_plug", 0), ("t", 2000),
        ("air", "desk_plug", 60_000), ("t", 4000),
    ],
    "reboot_latch": [
        ("cut", "fakeplug"), ("reboot",), ("t", 2000), ("btn",), ("reboot",), ("t", 1000),
    ],
}


@pytest.mark.parametrize("name", sorted(SCRIPTS))
@pytest.mark.parametrize("guard", [True, False])
def test_same_events(sim_binary, name, guard):
    sim, fake = make_pair(sim_binary, guard=guard, approve_sec=5, request_timeout=5)
    try:
        run(sim, SCRIPTS[name])
        run(fake, SCRIPTS[name])
        assert events_with_time(fake) == events_with_time(sim)
        assert {k: v.value for k, v in fake.states.items()} == {k: v.value for k, v in sim.states.items()}
    finally:
        sim.close()


def test_same_events_scope_all(sim_binary):
    sim, fake = make_pair(sim_binary, scope="all", approve_sec=5, request_timeout=5)
    try:
        for script in ("cut_and_restore", "request_flow"):
            run(sim, SCRIPTS[script])
            run(fake, SCRIPTS[script])
        assert events_with_time(fake) == events_with_time(sim)
    finally:
        sim.close()


@pytest.mark.parametrize("seed", range(12))
def test_random_scripts_agree(sim_binary, seed):
    """아무렇게나 섞은 각본 12가지에서도 두 구현의 사건이 같다."""
    rng = random.Random(seed)
    names = [d[0] for d in DEVICES]
    script = []
    for _ in range(120):
        r = rng.random()
        dev = rng.choice(names)
        if r < 0.30:
            script.append(("air", dev, rng.choice([0, 1200, 6000, 24_000, 60_000, 120_000])))
        elif r < 0.65:
            script.append(("t", rng.choice([1000, 1000, 2000, 3000, 7000])))
        elif r < 0.75:
            script.append(("btn", rng.random() < 0.2))
        elif r < 0.85:
            script.append(("req", dev))
        elif r < 0.92:
            script.append(("cut", dev))
        elif r < 0.97:
            script.append(("raw", rng.choice(["APPROVE " + dev, "RESTORE", "STATUS", "REQ", "CUT zzz"])))
        else:
            script.append(("reboot",))
    sim, fake = make_pair(sim_binary, guard=seed % 3 != 0, approve_sec=6, request_timeout=4,
                          req_limit=3)
    try:
        run(sim, script)
        run(fake, script)
        assert events_with_time(fake) == events_with_time(sim)
    finally:
        sim.close()
