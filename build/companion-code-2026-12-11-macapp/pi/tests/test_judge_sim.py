"""판사 칩 장면 시험.

보드에 올라가는 C 코드(firmware/judge_core)를 PC 시뮬레이터로 돌려서 확인합니다.
전파는 단순한 모형이라, 실제 보드와 카메라에서의 측정은 따로 해야 합니다.
"""

from __future__ import annotations

from conftest import BSSID, ROGUE

from companion.model import JudgeState

IDLE = 2_000        # 대기 중 카메라의 송신량 (B/s)
STREAM = 150_000    # 영상을 내보낼 때


def quiet_home(j, seconds=3):
    """평소 상태: 기기들이 조금씩 통신한다."""
    for name in ("living", "fakeplug", "door"):
        j.set_air(name, IDLE)
    j.advance(seconds * 1000)


# ---------------------------------------------------------------------------
# 핵심 규칙
# ---------------------------------------------------------------------------

def test_unapproved_upload_is_cut_without_any_pi_command(sim):
    """Pi 가 아무 말도 안 해도(장악됐어도) 판사가 직접 재서 끊는다."""
    j = sim()
    quiet_home(j)
    assert j.state_of("living") == JudgeState.NORMAL
    assert j.relay_power[0] is True

    j.set_air("living", STREAM)
    j.advance(2000)
    assert j.state_of("living") == JudgeState.NORMAL      # 아직 2초
    j.advance(1000)
    assert j.state_of("living") == JudgeState.CUT         # 3초째에 차단
    assert j.relay_power[0] is False
    assert "living:cut_unapproved_upload" in j.events()
    # 다른 기기는 그대로
    assert j.relay_power[2] is True and j.state_of("door") == JudgeState.NORMAL


def test_measured_rate_matches_air(sim):
    j = sim()
    j.set_air("living", 90_000)
    j.advance(2000)
    assert abs(j.measured_bps["living"] - 90_000) <= 2400


def test_short_burst_is_not_cut(sim):
    j = sim()
    quiet_home(j)
    j.set_air("living", STREAM)
    j.advance(2000)
    j.set_air("living", IDLE)
    j.advance(5000)
    assert j.state_of("living") == JudgeState.NORMAL


def test_pi_cannot_approve_or_restore(sim):
    """승인과 복구 명령은 아예 없다. 무엇을 보내도 끊긴 기기는 안 살아난다."""
    j = sim()
    quiet_home(j)
    j.cut("living")
    assert j.relay_power[0] is False
    for line in ("APPROVE living", "RESTORE living", "approve", "ON living", "REQ living",
                 "CUT living", "STATUS", "UNCUT 0", "RESET", "GUARD off", "A" * 200):
        j.send_raw_line(line)
    j.advance(40_000)
    assert j.relay_power[0] is False
    assert j.state_of("living") == JudgeState.CUT
    assert "-:ignored_command" in j.events()
    # 끊긴 기기가 있는 동안에는 승인 요청도 받지 않는다
    assert "living:req_busy" in j.events()


def test_button_restores_and_approval_expires(sim):
    j = sim(approve_sec=10)
    quiet_home(j)
    j.set_air("living", STREAM)
    j.advance(3000)
    assert j.state_of("living") == JudgeState.CUT

    j.press_button()
    assert j.relay_power[0] is True
    assert j.state_of("living") == JudgeState.APPROVED
    j.advance(8000)                       # 승인 중에는 영상을 보내도 된다
    assert j.state_of("living") == JudgeState.APPROVED
    j.advance(6000)                       # 승인이 끝난 뒤에도 계속 보내면 다시 끊는다
    assert j.state_of("living") == JudgeState.CUT
    assert "living:approval_expired" in j.events()


def test_request_then_button_approves_only_that_device(sim):
    """REQ 로 물어본 기기만 승인된다. 다른 카메라는 승인되지 않는다."""
    j = sim()
    quiet_home(j)
    j.request("fakeplug")
    j.advance(1500)
    j.press_button()
    assert j.state_of("fakeplug") == JudgeState.APPROVED
    assert j.state_of("living") == JudgeState.NORMAL

    # 그 틈에 거실 카메라가 영상을 내보내면 그대로 끊긴다
    j.set_air("living", STREAM)
    j.advance(3000)
    assert j.state_of("living") == JudgeState.CUT


def test_request_times_out_without_button(sim):
    j = sim(request_timeout=5)
    quiet_home(j)
    j.request("living")
    j.advance(6000)
    assert "living:approval_timeout" in j.events()
    j.set_air("living", STREAM)
    j.advance(3000)
    assert j.state_of("living") == JudgeState.CUT


def test_request_spam_is_rate_limited(sim):
    """LED 를 계속 깜빡여 사람을 지치게 하는 수법을 막는다."""
    j = sim(request_timeout=2, req_limit=3)
    quiet_home(j)
    for _ in range(8):
        j.request("living")
        j.advance(3000)
    ev = j.events()
    assert ev.count("living:approval_requested") == 3
    assert "living:req_rate_limited" in ev


def test_cut_survives_reboot(sim, tmp_path):
    """Pi 가 USB 로 판사 칩을 재부팅시켜도, 버튼을 누르기 전에는 전원이 돌아오지 않는다."""
    j = sim(state_file=tmp_path / "judge_state.bin")
    quiet_home(j)
    j.set_air("living", STREAM)
    j.advance(3000)
    assert j.relay_power[0] is False

    j.reboot()
    assert j.relay_power[0] is False
    assert j.state_of("living") == JudgeState.CUT
    assert "living:cut_latched_at_boot" in j.events()
    j.advance(5000)
    assert j.relay_power[0] is False

    j.press_button()
    assert j.relay_power[0] is True
    j.reboot()
    assert j.relay_power[0] is True and j.state_of("living") == JudgeState.NORMAL


def test_wiped_storage_starts_cut_when_fail_closed(sim):
    """잠금 빌드 선택지: 저장소가 비어 있으면(누가 지웠으면) 끊은 채로 시작해 버튼을 기다린다."""
    j = sim(fail_closed=True, approve_sec=5)
    # 처음 켠 보드: 릴레이가 달린 기기는 모두 끊긴 채 시작
    assert j.relay_power[0] is False and j.relay_power[1] is False
    assert j.state_of("living") == JudgeState.CUT
    assert "living:cut_no_saved_state" in j.events()
    j.press_button()
    assert j.relay_power[0] is True
    j.advance(6000)                                   # 버튼 승인(5초)이 끝날 때까지 기다린다
    assert j.state_of("living") == JudgeState.NORMAL

    # 공격: 영상을 빼내다 끊긴 뒤, 저장소를 지우고 재부팅해서 전원을 되살리려 한다
    quiet_home(j)
    j.set_air("living", STREAM)
    j.advance(3000)
    assert j.relay_power[0] is False
    j.wipe_storage()
    j.reboot()
    assert j.relay_power[0] is False                  # 그래도 안 돌아온다
    j.reboot()
    assert j.relay_power[0] is False                  # 두 번 재부팅해도
    j.press_button()
    assert j.relay_power[0] is True


def test_wiped_storage_restores_power_without_fail_closed(sim):
    """기본값(fail_closed 꺼짐)의 한계를 숨기지 않고 적어 둔다: 저장소를 지우면 전원이 돌아온다.

    그래서 잠금 빌드에서는 다운로드 모드를 막거나(릴리스 설정) fail_closed 를 켜야 한다.
    """
    j = sim()
    quiet_home(j)
    j.set_air("living", STREAM)
    j.advance(3000)
    assert j.relay_power[0] is False
    j.wipe_storage()
    j.reboot()
    assert j.relay_power[0] is True


def test_learn_mode_only_records(sim):
    j = sim(guard=False)
    quiet_home(j)
    j.set_air("living", STREAM)
    j.advance(6000)
    assert j.relay_power[0] is True
    assert j.events().count("living:would_cut_learn_mode") == 1
    assert j.guard_on is False


def test_relay_less_device_only_alerts(sim):
    """220V 플러그처럼 릴레이가 없는 기기는 알리기만 한다."""
    j = sim()
    quiet_home(j)
    j.set_air("desk_plug", 60_000)
    j.advance(5000)
    assert j.state_of("desk_plug") == JudgeState.NORMAL
    assert j.events().count("desk_plug:alert_unapproved_upload") == 1
    j.cut("desk_plug")
    assert "desk_plug:cut_not_possible_no_relay" in j.events()


def test_v02_scope_all_still_available(sim):
    j = sim(scope="all")
    quiet_home(j)
    j.cut("living")
    j.press_button()
    assert j.state_of("living") == JudgeState.APPROVED
    assert j.state_of("door") == JudgeState.APPROVED


# ---------------------------------------------------------------------------
# 채널 바꾸기 공격 (장악된 Pi 가 핫스팟 채널을 바꿔 판사의 귀를 막으려 함)
# ---------------------------------------------------------------------------

def move_network(j, ch, csa=False):
    """공유기와 기기들이 통째로 다른 채널로 옮겨 간다."""
    if csa:
        j.set_ap(6, csa=ch)       # 옮기기 전에 "곧 옮긴다"고 예고
        j.advance(1000)
    j.set_ap(ch)
    for name in ("living", "fakeplug", "door"):
        j.set_air(name, IDLE, channel=ch)


def test_channel_change_attack_is_followed_and_cut(sim):
    j = sim()
    quiet_home(j, 5)
    assert j.radio_channel == 6 and j.ap_state == "ok"

    move_network(j, 11)
    j.set_air("living", STREAM, channel=11)   # 옮긴 채널에서 영상을 내보낸다
    j.advance(15_000)

    ev = j.events()
    assert "-:ap_lost" in ev and "-:hunt_start" in ev
    assert "-:ap_moved_ch_11" in ev and "-:following_ch_11" in ev
    assert j.radio_channel == 11 and j.channel == 11
    assert j.state_of("living") == JudgeState.CUT         # 따라가서 끊었다
    assert j.relay_power[0] is False
    assert j.relay_power[2] is True                       # 조용한 카메라는 그대로


def test_time_to_cut_after_channel_change(sim):
    """채널을 바꾼 순간부터 차단까지 걸린 시간을 잰다 (설계 기준: 15초 이내)."""
    j = sim()
    quiet_home(j, 5)
    move_network(j, 13)
    j.set_air("living", STREAM, channel=13)
    start = j.now_ms
    for _ in range(40):
        j.advance(500)
        if j.state_of("living") == JudgeState.CUT:
            break
    elapsed = (j.now_ms - start) / 1000
    assert j.state_of("living") == JudgeState.CUT
    assert elapsed <= 15, f"{elapsed} s until the cut"


def test_announced_channel_switch_is_followed_faster(sim):
    j = sim()
    quiet_home(j, 5)
    move_network(j, 1, csa=True)
    j.set_air("living", STREAM, channel=1)
    start = j.now_ms
    for _ in range(40):
        j.advance(500)
        if j.state_of("living") == JudgeState.CUT:
            break
    assert j.state_of("living") == JudgeState.CUT
    assert (j.now_ms - start) / 1000 <= 8


def test_move_policy_cut(sim):
    """정책을 CUT 으로 두면 채널이 바뀌는 즉시 릴레이 기기를 모두 끊는다."""
    j = sim(move="cut")
    quiet_home(j, 5)
    move_network(j, 3)
    j.advance(12_000)
    ev = j.events()
    assert "living:cut_channel_moved" in ev and "door:cut_channel_moved" in ev
    assert j.relay_power[0] is False and j.relay_power[2] is False


def test_repeated_channel_hopping_is_cut(sim):
    """따라가기 정책이어도, 자꾸 채널을 옮기면 끊는다."""
    j = sim(max_moves=2)
    quiet_home(j, 5)
    for ch in (11, 3, 9):
        move_network(j, ch)
        j.advance(12_000)
    ev = j.events()
    assert ev.count("-:ap_moved_ch_11") == 1 and ev.count("-:ap_moved_ch_3") == 1
    assert "living:cut_channel_hopping" in ev
    assert j.relay_power[0] is False and j.relay_power[1] is False and j.relay_power[2] is False


def test_slow_beacon_evasion_still_found(sim):
    """공유기가 비컨을 아주 드물게만 보내도, 기기의 프레임으로 새 채널을 찾아낸다."""
    j = sim()
    quiet_home(j, 5)
    j.set_ap(11, interval_ms=60_000)
    for name in ("living", "fakeplug", "door"):
        j.set_air(name, IDLE, channel=11)
    j.set_air("living", STREAM, channel=11)
    j.advance(25_000)
    assert "-:ap_moved_ch_11" in j.events()
    assert j.state_of("living") == JudgeState.CUT


def test_device_moved_to_rogue_ap_on_other_channel(sim):
    """카메라 하나만 남의 공유기(다른 채널)로 빼돌려진 경우."""
    j = sim()
    quiet_home(j, 8)
    j.set_air("living", STREAM, channel=1, bssid=ROGUE)
    j.advance(60_000)
    ev = j.events()
    assert "living:device_silent" in ev
    assert "living:device_on_foreign_ap_ch_1" in ev
    assert "living:cut_left_network" in ev
    assert j.relay_power[0] is False
    assert j.radio_channel == 6           # 집 채널은 그대로 지킨다
    assert j.state_of("door") == JudgeState.NORMAL


def test_device_on_rogue_ap_same_channel(sim):
    """같은 채널의 남의 공유기로 붙은 경우: 승인 중이어도 끊는다."""
    j = sim()
    quiet_home(j, 3)
    j.request("living")
    j.advance(1500)
    j.press_button()
    assert j.state_of("living") == JudgeState.APPROVED
    j.set_air("living", STREAM, channel=6, bssid=ROGUE)
    j.advance(4000)
    assert "living:cut_left_network" in j.events()
    assert j.relay_power[0] is False


def test_other_devices_still_guarded_while_hunting(sim):
    """꺼진 카메라를 찾느라 채널을 훑는 동안에도, 다른 기기의 대량 송신은 잡는다."""
    j = sim()
    quiet_home(j, 8)
    j.set_air("door", 0)                  # 현관 카메라가 조용해짐 (예: 누가 뽑음)
    j.advance(24_000)
    assert "door:device_silent" in j.events() and "-:hunt_start" in j.events()
    assert j.hunting is True
    j.set_air("living", STREAM)
    j.advance(6000)
    assert j.state_of("living") == JudgeState.CUT
    # 훑는 동안에도 환산한 측정값이 실제와 비슷해야 한다
    j2 = sim()
    quiet_home(j2, 8)
    j2.set_air("door", 0)
    j2.advance(24_000)
    j2.set_air("fakeplug", 3000)
    j2.advance(3000)
    assert j2.hunting is True
    assert 2000 <= j2.measured_bps["fakeplug"] <= 4200


def test_silent_device_policy(sim):
    """어느 채널에서도 못 찾은 기기: 기본은 알리기만, 정책이 cut 이면 끊는다."""
    j = sim()
    quiet_home(j, 8)
    j.set_air("door", 0)
    j.advance(90_000)
    ev = j.events()
    assert "door:device_silent" in ev and "-:hunt_stop_not_found" in ev
    assert j.relay_power[2] is True
    assert j.radio_channel == 6

    j = sim(silence="cut")
    quiet_home(j, 8)
    j.set_air("door", 0)
    j.advance(90_000)
    assert "door:cut_silent" in j.events()
    assert j.relay_power[2] is False


def test_device_comes_back(sim):
    j = sim()
    quiet_home(j, 8)
    j.set_air("door", 0)
    j.advance(26_000)
    assert "door:device_silent" in j.events()
    j.set_air("door", IDLE)
    j.advance(5000)
    assert "door:device_back" in j.events()
    assert j.hunting is False and j.radio_channel == 6


def test_ap_reboot_is_not_treated_as_attack(sim):
    """공유기(Pi)가 잠깐 꺼졌다 같은 채널로 돌아오면: 알리기만 하고 끊지 않는다."""
    j = sim()
    quiet_home(j, 5)
    j.set_ap(None)
    for name in ("living", "fakeplug", "door"):
        j.set_air(name, 0)
    j.advance(40_000)
    assert "-:ap_lost" in j.events()
    j.set_ap(6)
    for name in ("living", "fakeplug", "door"):
        j.set_air(name, IDLE)
    j.advance(120_000)
    ev = j.events()
    assert "-:ap_back" in ev
    assert not [e for e in ev if ":cut_" in e]
    assert j.radio_channel == 6
    assert all(j.relay_power[r] for r in (0, 1, 2))


def test_adjacent_channel_leak_does_not_cause_false_move(sim):
    """옆 채널로 신호가 새어 들려도, 망이 옮겨 갔다고 착각하지 않는다."""
    j = sim()
    j.set_leak(True)
    quiet_home(j, 8)
    j.set_air("door", 0)                  # 한 기기가 조용해져서 훑기가 시작됨
    j.set_air("living", 30_000)           # 다른 기기는 집 채널에서 활발히 통신 중
    j.advance(120_000)
    ev = j.events()
    assert "-:hunt_start" in ev
    assert not [e for e in ev if "ap_moved" in e or "following" in e or "foreign" in e]
    assert not [e for e in ev if ":cut_" in e]
    assert j.radio_channel == 6


def test_wrong_bssid_or_boot_on_wrong_channel(sim):
    """판사가 켜질 때 이미 망이 다른 채널에 있어도 찾아간다."""
    j = sim()
    j.set_ap(9)
    for name in ("living", "fakeplug", "door"):
        j.set_air(name, IDLE, channel=9)
    j.advance(20_000)
    ev = j.events()
    assert "-:ap_never_seen" in ev and "-:ap_moved_ch_9" in ev
    assert j.radio_channel == 9


def test_relay_fault_is_reported(sim):
    """끊었는데도 기기가 계속 송신하면(릴레이가 안 풀림) 알린다."""
    j = sim()
    quiet_home(j, 3)
    j.set_relay_stuck(True)               # 전원이 실제로는 안 끊기는 고장
    j.cut("living")
    j.set_air("living", STREAM)
    j.advance(15_000)
    assert "living:relay_fault_still_transmitting" in j.events()


def test_long_run_is_stable(sim):
    """한 시간 동안 평소 통신: 잘못 끊는 일이 없어야 한다."""
    j = sim()
    quiet_home(j, 5)
    j.set_air("living", 30_000)           # 기준(50,000)보다 낮은 평소 통신
    j.advance(3_600_000)
    ev = j.events()
    assert not [e for e in ev if ":cut_" in e or "silent" in e or "ap_lost" in e]
    assert j.radio_channel == 6 and j.hunting is False
