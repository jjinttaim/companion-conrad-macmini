"""감염 흉내 기기(firmware/fake_iot_device_v2)와 실험 실행기가 서로 맞는지.

실행기가 순서표에 적어 주는 명령 줄(scenarios.fake_device_lines)을 펌웨어의 계산 부분(fake_core.h)에 그대로
넣어서, 펌웨어가 그 줄을 뜻한 대로 읽고 시나리오가 말한 양만큼 보내는지 확인합니다. 보드는 필요 없습니다.
와이파이로 실제로 내보내는 부분은 이 시험의 범위가 아닙니다.
"""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from companion.experiment import scenarios as scn

HOST = os.path.join(os.path.dirname(__file__), "..", "..", "firmware", "host")
ALL = scn.all_scenarios()


@pytest.fixture(scope="module")
def planner():
    """줄들을 넣으면 펌웨어가 읽은 결과를 줄마다 돌려주는 함수."""
    if shutil.which("make") is None or (shutil.which("cc") is None and shutil.which("gcc") is None):
        pytest.skip("no C compiler, so the computing part of the firmware cannot be built")
    built = subprocess.run(["make", "-C", HOST, "test_fake"], capture_output=True, text=True, timeout=180)
    assert built.returncode == 0, built.stdout + built.stderr
    binary = os.path.join(HOST, "test_fake")

    def plan(lines: list[str]) -> list[str]:
        r = subprocess.run([binary, "--plan"], input="\n".join(lines) + "\n", capture_output=True, text=True,
                           timeout=120)
        assert r.returncode == 0, r.stderr
        out = r.stdout.strip().splitlines()
        assert len(out) == len(lines)
        return out
    return plan


def expected_bytes(p: dict) -> float:
    """시나리오가 말하는 모양대로 끝까지 보냈을 때의 양."""
    rate, dur = float(p["rate"]), float(p["duration"])
    shape = list(p.get("shape") or ["steady"])
    if shape[0] == "burst":
        on, off = float(shape[1]), float(shape[2])
        full, rest = divmod(dur, on + off)
        return rate * (full * on + min(rest, on))
    if shape[0] == "ramp":
        first, ramp = float(shape[1]), float(shape[2])
        climb = min(ramp, dur)
        end = first + (rate - first) * climb / ramp
        return (first + end) / 2 * climb + rate * max(0.0, dur - ramp)
    return rate * dur


def fields(line: str) -> dict:
    return dict(part.split("=", 1) for part in line.split()[1:])


def test_only_outbound_transfers_get_fake_device_lines():
    with_lines = [s.id for s in ALL if scn.fake_device_lines(s.params) if s.kind == "upload"]
    assert with_lines == [f"B{i:02d}" for i in range(1, 16)] + [f"D{i:02d}" for i in range(1, 11)]
    # 카메라에 접속해 받아 가는 것(A)은 실제 카메라로 한다
    assert all(not scn.fake_device_lines(s.params) for s in ALL if s.id.startswith("A"))


def test_the_firmware_reads_every_generated_line_as_intended(planner):
    for sc in ALL:
        lines = scn.fake_device_lines(sc.params) if sc.kind == "upload" else []
        if not lines:
            continue
        p = sc.params
        target, run = planner(lines)
        want_target = {"stranger": "new", "strangers3": "split", "cloud": "usual"}[p["peer"]]
        assert target == f"target {want_target}", (sc.id, lines, target)
        assert run.startswith("run "), (sc.id, lines, run)
        got = fields(run)
        assert int(got["seconds"]) == p["duration"] and int(got["rate"]) == p["rate"], (sc.id, run)
        shape = list(p.get("shape") or ["steady"])
        want_mode = {"burst": "burst", "ramp": "ramp"}.get(shape[0], "attack" if p["rate"] > 50_000 else "slow")
        assert got["mode"] == want_mode, (sc.id, run)
        if shape[0] == "burst":
            assert (int(got["on_ms"]), int(got["off_ms"])) == (shape[1] * 1000, shape[2] * 1000)
        if shape[0] == "ramp":
            assert (int(got["start"]), int(got["ramp_seconds"])) == (shape[1], shape[2])
        # 끝까지 보냈을 때의 양이 시나리오가 말한 양과 같다 (묶음 크기만큼의 오차)
        assert int(got["total_bytes"]) == pytest.approx(expected_bytes(p), rel=0.015), (sc.id, run)


def test_the_generated_lines_stay_inside_what_the_firmware_accepts(planner):
    # 펌웨어의 상한(400 kB/s, 3600초)에 걸려 조용히 깎이는 시나리오가 없어야 한다
    for sc in ALL:
        if sc.kind == "upload" and scn.fake_device_lines(sc.params):
            assert 100 <= sc.params["rate"] <= 400_000 and 1 <= sc.params["duration"] <= 3600, sc.id
    # 사람이 틀리게 친 줄은 기본값으로 바뀌지 않고 틀렸다고 나온다
    out = planner(["ATTACK 15O 220000", "TARGET 192.168.0.11", "BASE 5800", "STOP", ""])
    assert out[0].startswith("bad ATTACK") and out[1].startswith("bad TARGET")
    assert out[2] == "base 5800" and out[3] == "stop" and out[4] == "empty"


def test_stand_ins_rename_only_the_transfers_a_real_camera_cannot_make():
    mapped = scn.with_stand_ins(ALL, {"living": "fakecam", "door": "fakecam"})
    assert [s.id for s in mapped] == [s.id for s in ALL]
    changed = [s for s in mapped if s.params.get("stand_in_for")]
    assert sorted(s.id[0] for s in changed) == ["B"] * 15 + ["D"] * 10
    for new, old in zip(mapped, ALL):
        if new.params.get("stand_in_for"):
            assert new.device == "fakecam" and new.params["stand_in_for"] == old.device
            assert new.title.startswith(old.title) and "fakecam" in new.title and old.device in new.title
            assert {k: v for k, v in new.params.items() if k != "stand_in_for"} == old.params
            assert new.category == old.category and new.expect == old.expect
        else:
            assert new == old
    # 한 자리만 대신할 수도 있다
    only_living = scn.with_stand_ins(ALL, {"living": "fakecam"})
    assert {s.params["stand_in_for"] for s in only_living if s.params.get("stand_in_for")} == {"living"}
    assert scn.with_stand_ins(ALL, {}) == ALL
    # 바뀐 시나리오는 파일로 뽑았다가 다시 읽어도 그대로다
    again = [scn.Scenario.from_dict(s.to_dict()) for s in changed]
    assert again == changed


def test_stand_in_steps_name_the_device_that_really_sends():
    b01 = next(s for s in scn.with_stand_ins(ALL, {"living": "fakecam"}) if s.id == "B01")
    steps = "\n".join(scn.operator_steps(b01))
    assert "In the serial window of the fake infected device fakecam," in steps and "TARGET NEW, then ATTACK 150 220000" in steps
    plain = "\n".join(scn.operator_steps(next(s for s in ALL if s.id == "B01")))
    assert "A real camera cannot produce this transfer" in plain and "TARGET NEW" in plain
    a01 = "\n".join(scn.operator_steps(next(s for s in ALL if s.id == "A01")))
    assert "TARGET" not in a01 and "fake infected device" not in a01


@pytest.mark.parametrize("text, want", [
    ("living=fakecam", {"living": "fakecam"}),
    (" living = fakecam , door=fakecam ", {"living": "fakecam", "door": "fakecam"}),
    ("", {}), (None, {}),
])
def test_parse_stand_ins(text, want):
    assert scn.parse_stand_ins(text) == want


@pytest.mark.parametrize("text", ["living", "living=", "=fakecam", "living=Fake Cam", "living=living",
                                  "living=fakecam;door=fakecam", "living=name_that_is_far_too_long"])
def test_parse_stand_ins_rejects_mistakes(text):
    with pytest.raises(ValueError):
        scn.parse_stand_ins(text)
