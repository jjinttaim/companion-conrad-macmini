"""집 상태 한 장(HomeState): 얼굴 표정과 삼권 상태가 사건에 맞게 바뀌는지."""

from __future__ import annotations

from companion.state import ALERT_HOLD_SEC, SAY_FRESH_SEC, VERDICT_HOLD_SEC, HomeState


def make(cfg, clock) -> HomeState:
    s = HomeState(cfg, clock)
    s.on_judge_link(True)
    s.on_judge_line()
    s.on_judge_hello({"firmware": "0.3.0", "channel": 6, "guard": True})
    return s


def ev(s: HomeState, device: str, what: str) -> None:
    s.on_judge_line()
    s.on_judge_event({"device": device, "what": what})


def test_starts_calm_and_offline_until_the_judge_speaks(cfg, clock):
    s = HomeState(cfg, clock)
    assert s.powers()["judge"]["state"] == "offline"
    s = make(cfg, clock)
    snap = s.snapshot()
    assert snap["mode"] == "calm" and snap["warnings"] == []
    assert snap["powers"]["judge"] == {"state": "normal", "device": ""}
    assert snap["judge"]["firmware"] == "0.3.0" and snap["judge"]["guard"] is True
    assert {d["name"] for d in snap["devices"]} == cfg.device_names


def test_cut_makes_the_face_blocked_and_says_the_fixed_line(cfg, clock):
    s = make(cfg, clock)
    ev(s, "living", "cut_unapproved_upload")
    snap = s.snapshot()
    assert snap["mode"] == "blocked"
    assert snap["powers"]["judge"] == {"state": "cut", "device": "living"}
    assert snap["say"]["mood"] == "blocked" and snap["say"]["source"] == "judge"
    assert snap["say"]["text"].startswith("Living room camera started sending")
    assert snap["events"][-1]["code"] == "cut_unapproved_upload"
    # 버튼으로 복구하면 승인 상태가 되고 얼굴이 돌아온다
    ev(s, "living", "restored_by_button")
    ev(s, "living", "approved_by_button")
    snap = s.snapshot()
    assert snap["mode"] == "calm" and snap["powers"]["judge"] == {"state": "approved", "device": "living"}
    ev(s, "living", "approval_expired")
    assert s.snapshot()["powers"]["judge"]["state"] == "normal"


def test_approval_request_shows_asking_until_it_ends(cfg, clock):
    s = make(cfg, clock)
    ev(s, "door", "approval_requested")
    snap = s.snapshot()
    assert snap["mode"] == "asking" and snap["pending"]["device"] == "door"
    assert snap["powers"]["judge"] == {"state": "asking", "device": "door"}
    assert "button" in snap["say"]["text"]
    ev(s, "door", "approval_timeout")
    assert s.snapshot()["mode"] == "calm" and s.snapshot()["pending"] is None

    ev(s, "door", "approval_requested")
    ev(s, "living", "cut_unapproved_upload")          # 차단이 생기면 요청은 밀려난다
    assert s.snapshot()["pending"] is None and s.snapshot()["mode"] == "blocked"


def test_alert_fades_but_cut_does_not(cfg, clock):
    s = make(cfg, clock)
    ev(s, "desk_plug", "alert_unapproved_upload")
    assert s.mode() == "alert"
    clock.tick(ALERT_HOLD_SEC + 1)
    s.on_judge_line()
    s.tick()
    assert s.mode() == "calm"
    ev(s, "living", "cut_by_pi_request")
    clock.tick(3600)
    s.on_judge_line()
    s.tick()
    assert s.mode() == "blocked"                      # 차단은 사람이 버튼을 누를 때까지 그대로


def test_audit_verdict_shows_and_expires(cfg, clock):
    s = make(cfg, clock)
    s.on_audit_verdict({"device": "door", "verdict": "review", "auditor": "number", "score": 0.4})
    p = s.powers()["audit"]
    assert p["state"] == "review" and p["device"] == "door" and p["auditor"] == "number"
    assert s.mode() == "alert" and s.say["source"] == "audit"
    s.on_audit_verdict({"device": "door", "verdict": "high_risk", "auditor": "llm_b", "score": 0.9})
    assert s.powers()["audit"]["state"] == "high_risk"
    # 감사가 멈춰서 판정이 갱신되지 않으면 정상으로 되돌린다 (오래된 경고가 영원히 남지 않게)
    clock.tick(VERDICT_HOLD_SEC + 1)
    s.on_judge_line()
    s.tick()
    assert s.powers()["audit"]["state"] == "normal"
    # 모르는 판정 값이나 모르는 기기는 무시
    s.on_audit_verdict({"device": "door", "verdict": "fine"})
    s.on_audit_verdict({"device": "nope", "verdict": "review"})
    assert s.powers()["audit"]["state"] == "normal"


def test_judge_silence_raises_offline_warning(cfg, clock):
    s = make(cfg, clock)
    clock.tick(cfg.judge.silent_alarm_sec + 1)
    s.tick()
    snap = s.snapshot()
    assert "judge_offline" in snap["warnings"] and snap["powers"]["judge"]["state"] == "offline"
    assert snap["mode"] == "alert"
    s.on_judge_line()
    s.tick()
    assert "judge_offline" not in s.snapshot()["warnings"]


def test_learn_mode_is_a_visible_warning(cfg, clock):
    s = HomeState(cfg, clock)
    s.on_judge_link(True)
    s.on_judge_hello({"firmware": "0.3.0", "channel": 6, "guard": False})
    assert "judge_learn_mode" in s.snapshot()["warnings"]
    s.on_judge_hello({"firmware": "0.3.0", "channel": 6, "guard": True})
    assert "judge_learn_mode" not in s.snapshot()["warnings"]


def test_reboot_clears_states_then_latched_cuts_come_back(cfg, clock):
    s = make(cfg, clock)
    ev(s, "living", "cut_unapproved_upload")
    ev(s, "-", "boot_channel_6_guard_on")
    assert s.devices["living"]["judge_state"] == "normal"
    ev(s, "living", "cut_latched_at_boot")
    assert s.mode() == "blocked"


def test_status_reply_and_stat_update_states_without_speaking(cfg, clock):
    s = make(cfg, clock)
    before = dict(s.say)
    ev(s, "living", "cut")                            # STATUS 응답
    assert s.devices["living"]["judge_state"] == "cut" and s.say == before
    s.on_judge_stat({"device": "living", "bps": 1234, "state": "normal"})
    assert s.devices["living"]["judge_state"] == "normal" and s.devices["living"]["bps"] == 1234
    v = s.version
    s.on_judge_stat({"device": "living", "bps": 1234, "state": "normal"})
    assert s.version == v                             # 같은 값이면 화면을 다시 그리지 않는다


def test_exec_activity_and_speech(cfg, clock):
    s = make(cfg, clock)
    s.on_exec_intent({"action": "turn_on", "device": "desk_lamp"})
    assert s.powers()["exec"] == {"state": "acting", "action": "turn_on", "device": "desk_lamp",
                                  "brain": "", "home": ""}
    s.on_exec_health({"code": "home_unreachable", "brain": "scripted", "home": "unreachable"})
    assert s.powers()["exec"]["brain"] == "scripted" and s.powers()["exec"]["home"] == "unreachable"
    clock.tick(7)
    s.on_judge_line()
    s.tick()
    assert s.powers()["exec"]["state"] == "idle"
    s.on_exec_say({"text": "The desk lamp is on.", "mood": "calm"})
    assert s.say["text"] == "The desk lamp is on." and s.say["source"] == "exec"
    s.on_exec_say({"text": "x" * 1000, "mood": "weird"})
    assert len(s.say["text"]) == 400 and s.say["mood"] == "calm"
    s.on_home_entities({"states": {"light.desk_lamp": "on", "camera.living": "idle"}})
    assert s.devices["desk_lamp"]["ha_state"] == "on"


def test_radio_trouble_is_an_alert(cfg, clock):
    s = make(cfg, clock)
    s.on_judge_radio({"channel": 6, "ap_state": "ok", "hunting": False})
    assert s.mode() == "calm"
    s.on_judge_radio({"channel": 6, "ap_state": "lost", "hunting": True})
    assert s.mode() == "alert" and s.snapshot()["judge"]["hunting"] is True


def test_snapshot_is_json_and_has_no_internal_timestamps(cfg, clock):
    import json
    s = make(cfg, clock)
    ev(s, "living", "cut_unapproved_upload")
    snap = json.loads(json.dumps(s.snapshot()))
    assert all(not k.endswith("_ts") for d in snap["devices"] for k in d)
    assert "last_line_ts" not in snap["judge"]


def test_korean_screen_language(cfg, clock):
    cfg.screen.language = "ko"
    s = make(cfg, clock)
    ev(s, "living", "cut_unapproved_upload")
    assert "전원을 끊었어요" in s.say["text"]


# ---------------------------------------------------------------------------
# 화면에 띄울 한 문장 (headline)
# ---------------------------------------------------------------------------

def test_headline_is_empty_when_calm_and_nothing_was_said(cfg, clock):
    s = make(cfg, clock)
    assert s.snapshot()["headline"] == {"text": "", "mood": "calm", "source": ""}


def test_headline_returns_to_the_cut_after_other_talk(cfg, clock):
    """카메라가 끊긴 채로 다른 대화를 해도, 조금 뒤 화면은 다시 끊긴 사실을 알려 준다."""
    s = make(cfg, clock)
    ev(s, "living", "cut_unapproved_upload")
    cut_line = s.snapshot()["headline"]
    assert cut_line["mood"] == "blocked" and cut_line["text"].startswith("Living room camera started sending")
    clock.tick(5)
    s.on_exec_say({"text": "Desk lamp is on.", "mood": "calm"})
    h = s.snapshot()["headline"]
    assert h["text"] == "Desk lamp is on." and h["mood"] == "blocked"      # 표정은 계속 차단
    clock.tick(SAY_FRESH_SEC + 1)
    assert s.snapshot()["headline"] == {"text": cut_line["text"], "mood": "blocked", "source": "judge"}


def test_headline_while_asking_and_for_alerts(cfg, clock):
    s = make(cfg, clock)
    ev(s, "door", "approval_requested")
    clock.tick(SAY_FRESH_SEC + 1)
    h = s.snapshot()["headline"]
    assert h["mood"] == "asking" and "Front door camera" in h["text"] and "button" in h["text"]
    ev(s, "door", "approval_timeout")
    clock.tick(SAY_FRESH_SEC + 1)
    assert s.snapshot()["headline"]["text"] == ""

    s.on_audit_verdict({"device": "desk_plug", "verdict": "high_risk", "auditor": "number_auditor", "score": 0.9})
    clock.tick(SAY_FRESH_SEC + 1)
    h = s.snapshot()["headline"]
    assert h["mood"] == "alert" and h["source"] == "audit" and "switch it off at the wall" in h["text"]


def test_headline_for_hub_warnings_and_fresh_calm_speech(cfg, clock):
    s = HomeState(cfg, clock)
    s.on_judge_link(True)
    s.on_judge_line()
    s.on_judge_hello({"firmware": "0.3.0", "channel": 6, "guard": False})      # 학습 모드
    clock.tick(SAY_FRESH_SEC + 1)
    s.on_judge_line()
    h = s.snapshot()["headline"]
    assert h["mood"] == "alert" and h["source"] == "hub" and "learning mode" in h["text"]

    calm = make(cfg, clock)
    calm.on_exec_say({"text": "Checking the cameras.", "mood": "asking"})
    assert calm.snapshot()["headline"]["mood"] == "asking"          # 평소에는 말의 기분을 따른다


def test_cut_keeps_the_measurement_that_caused_it(cfg, clock):
    """끊긴 뒤에는 기기가 조용해지므로, 끊기기 직전에 잰 값을 따로 남긴다 (세부 화면의 "왜 끊겼나")."""
    s = make(cfg, clock)
    for bps in (5000, 380000, 410000, 395000):
        s.on_judge_stat({"device": "living", "state": "normal", "bps": bps})
    ev(s, "living", "cut_unapproved_upload")
    s.on_judge_stat({"device": "living", "state": "cut", "bps": 0})
    living = [d for d in s.snapshot()["devices"] if d["name"] == "living"][0]
    assert living["bps"] == 0 and living["evidence_bps"] == 410000
    ev(s, "living", "cut_by_pi_request")                     # 이미 끊긴 뒤의 사건은 증거를 덮지 않는다
    assert s.devices["living"]["evidence_bps"] == 410000
    ev(s, "living", "restored_by_button")
    assert s.devices["living"]["evidence_bps"] == 0


def test_repeated_view_intent_is_not_a_new_action(cfg, clock):
    """열어 둔 화면을 30초마다 다시 알리는 신호는 화면의 기록과 '행정이 움직이는 중' 표시를 건드리지 않는다."""
    s = make(cfg, clock)
    s.on_exec_intent({"action": "remote_view", "device": "living", "approved": True})
    v, n = s.version, len(s.events)
    clock.tick(30)
    s.on_exec_intent({"action": "remote_view", "device": "living", "approved": True, "again": True})
    assert s.version == v and len(s.events) == n
    assert s.exec_power["ts"] == clock() - 30
