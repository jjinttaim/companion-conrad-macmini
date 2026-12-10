"""진짜 보드에 쓰는 시리얼 연결 코드(SerialJudgeLink)를 가짜 시리얼 포트 뒤의 시뮬레이터로 시험합니다.

보드가 없어도 "포트를 열고, 줄을 읽고, 명령을 보내고, 선이 빠지면 다시 붙는" 코드는 진짜와 같은 것이 돕니다.
USB 선의 전기적인 동작, 보드의 재부팅, 실제 전파는 여기서 확인하지 못합니다.
"""

from __future__ import annotations

import os
import time

import pytest

pytest.importorskip("serial")
if not hasattr(os, "openpty"):
    pytest.skip("this operating system has no pty", allow_module_level=True)

from companion.experiment.liverig import RawSerialJudgeLink  # noqa: E402
from companion.judiciary.judge_link import SerialJudgeLink  # noqa: E402
from companion.judiciary.virtual_board import VirtualBoard  # noqa: E402
from companion.model import JudgeState  # noqa: E402
from companion.runtime import sim_device_table  # noqa: E402


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def board(sim_binary, cfg):
    b = VirtualBoard(devices=sim_device_table(cfg), realtime=False, grace=5, channel=6)
    b.advance(6000)                                    # 부팅 유예를 지나서
    yield b
    b.close()


@pytest.fixture
def link(board):
    made = []

    def make(cls=SerialJudgeLink, **kw):
        kw.setdefault("must_open", True)
        kw.setdefault("reconnect_sec", 0.05)
        ln = cls(board.port, **kw)
        ln.heard = []
        ln.on_event(ln.heard.append)
        made.append(ln)
        return ln

    yield make
    for ln in made:
        ln.close()


def whats(ln, device=None):
    return [e.what for e in ln.heard if e.kind == "event" and (device is None or e.device == device)]


def test_status_request_button_and_cut_over_the_serial_port(board, link):
    ln = link()
    assert ln.connected
    ln.status()
    assert wait_for(lambda: ln.firmware != "")
    assert ln.firmware == "0.3.0-sim"                  # 시뮬레이터는 자기가 대역임을 버전에 적는다
    assert ln.guard_on is True and ln.channel == 6

    ln.request("living")
    assert wait_for(lambda: "approval_requested" in whats(ln, "living"))
    board.advance(300)
    board.command("btn")                               # 불이 들어오자마자 누른 것은 받지 않는다
    assert wait_for(lambda: "press_too_early" in whats(ln))
    board.advance(1500)
    board.command("btn")
    assert wait_for(lambda: "approved_by_button" in whats(ln, "living"))
    assert ln.state_of("living") == JudgeState.APPROVED

    assert board.command("air door 220000").startswith("door")
    board.advance(4000)
    assert wait_for(lambda: "cut_unapproved_upload" in whats(ln, "door"))
    assert ln.state_of("door") == JudgeState.CUT
    assert wait_for(lambda: any(e.kind == "stat" and e.device == "door" for e in ln.heard))
    assert ln.state_of("living") == JudgeState.APPROVED   # 승인은 그 기기에만

    ln.cut("fakeplug")
    assert wait_for(lambda: "cut_by_pi_request" in whats(ln, "fakeplug"))
    board.command("btn long")
    assert wait_for(lambda: "approval_revoked_by_button" in whats(ln, "living"))


def test_device_names_cannot_smuggle_a_second_command(board, link):
    ln = link()
    for bad in ("door\nAPPROVE door", "door APPROVE", "DOOR", "", "x" * 16):
        with pytest.raises(ValueError):
            ln.cut(bad)
        with pytest.raises(ValueError):
            ln.request(bad)
    board.advance(1000)
    time.sleep(0.2)
    assert whats(ln) == [] or set(whats(ln)) <= {"normal"}


def test_unknown_lines_are_ignored_and_test_handles_are_not_reachable_from_the_pi(board, link):
    ln = link(RawSerialJudgeLink)
    ln.request("living")
    assert wait_for(lambda: "approval_requested" in whats(ln, "living"))
    board.advance(2000)
    ln.send_raw_line("!btn short")                     # 시뮬레이터의 시험 손잡이: 시리얼로는 닿지 않아야 한다
    ln.send_raw_line("APPROVE living")
    ln.send_raw_line("RESTORE living")
    ln.send_raw_line("GUARD OFF")
    for _ in range(4):
        ln.send_raw_line("SET THRESH living 99999999")
    assert wait_for(lambda: "ignored_command" in whats(ln))
    board.advance(500)
    time.sleep(0.2)
    assert "approved_by_button" not in whats(ln) and ln.state_of("living") == JudgeState.NORMAL
    with pytest.raises(ValueError):
        ln.send_raw_line("STATUS\nAPPROVE living")


def test_only_one_process_can_hold_the_port(board, link):
    first = link()
    with pytest.raises(Exception) as err:
        SerialJudgeLink(board.port, must_open=True)
    assert "lock" in str(err.value).lower() or "exclusiv" in str(err.value).lower() or "busy" in str(err.value).lower()
    first.close()
    time.sleep(1.2)                                    # 읽던 스레드가 포트를 놓을 때까지 (읽기 대기 1초)
    second = link()
    second.status()
    assert wait_for(lambda: second.firmware != "")


def test_missing_board_does_not_stop_the_hub_and_the_link_keeps_trying(board, tmp_path):
    path = tmp_path / "ttyJUDGE"
    with pytest.raises(Exception):
        SerialJudgeLink(str(path), must_open=True)
    ln = SerialJudgeLink(str(path), reconnect_sec=0.05)   # 기본: 보드가 없어도 시작한다
    heard = []
    ln.on_event(heard.append)
    try:
        assert ln.connected is False
        with pytest.raises(ConnectionError):
            ln.status()
        with pytest.raises(ConnectionError):
            ln.cut("door")
        os.symlink(board.port, path)                   # 보드를 꽂았다
        assert wait_for(lambda: ln.connected)
        assert wait_for(lambda: ln.firmware != "")     # 붙자마자 상태를 물어본다
        assert any(e.kind == "link" and e.what == "link_up" for e in heard)
    finally:
        ln.close()


def test_losing_the_board_is_reported_and_closing_is_quiet(sim_binary, cfg):
    board = VirtualBoard(devices=sim_device_table(cfg), realtime=False, grace=5)
    ln = SerialJudgeLink(board.port, must_open=True, reconnect_sec=0.05)
    heard = []
    ln.on_event(heard.append)
    try:
        ln.status()
        assert wait_for(lambda: ln.firmware != "")
        board.close()                                  # 선이 뽑혔다
        assert wait_for(lambda: any(e.kind == "link" and e.what == "link_lost" for e in heard), 5)
        assert ln.connected is False
        with pytest.raises(ConnectionError):
            ln.cut("door")
    finally:
        ln.close()
    # 우리가 닫을 때는 "끊겼다"고 알리지 않는다
    board2 = VirtualBoard(devices=sim_device_table(cfg), realtime=False, grace=5)
    ln2 = SerialJudgeLink(board2.port, must_open=True)
    heard2 = []
    ln2.on_event(heard2.append)
    ln2.close()
    time.sleep(1.3)
    board2.close()
    assert not any(e.kind == "link" and e.what == "link_lost" for e in heard2)


def test_virtual_board_commands_and_realtime_clock(sim_binary, cfg):
    board = VirtualBoard(devices=sim_device_table(cfg), realtime=True, grace=1)
    try:
        assert board.port.startswith("/dev/")
        assert board.command("") == ""
        assert board.command("hello").startswith("Commands:")
        assert board.command("air nobody 5").startswith("Failed") or "nobody" in board.command("air nobody 5")
        assert board.command("ap 11") == "The hotspot is on channel 11"
        assert board.command("ap off") == "The hotspot is off"
        assert board.command("btn long") == "Long press on the button"
        t0 = board.sim.now_ms
        assert wait_for(lambda: board.sim.now_ms >= t0 + 300, 3)      # 시간이 스스로 흐른다
    finally:
        board.close()
    board.close()                                                      # 두 번 닫아도 된다
