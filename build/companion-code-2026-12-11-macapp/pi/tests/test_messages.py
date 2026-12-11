"""사건 코드 → 화면에 띄울 정해진 문장."""

from __future__ import annotations

from companion.messages import MOODS, _LINES, describe, mood_of, normalize


def test_every_line_has_a_valid_mood_and_both_languages():
    for code, (mood, en, ko) in _LINES.items():
        assert mood in MOODS, code
        assert en and ko, code
        assert "·" not in en + ko and "—" not in en + ko, code        # 디자인 규칙: 중간점, 긴 줄표 금지
        assert not any(ch.isdigit() for ch in en), code               # 화면 안내문에는 숫자를 넣지 않는다 (220V 는 한국어에만)


def test_english_sentence():
    text, mood = describe("cut_unapproved_upload", "Living room camera")
    assert text.startswith("Living room camera started sending") and mood == "blocked"
    assert describe("approval_requested", "Front door camera")[1] == "asking"


def test_korean_particles_follow_the_last_letter():
    assert describe("cut_unapproved_upload", "거실 카메라", "ko")[0].startswith("거실 카메라가 ")
    assert describe("cut_unapproved_upload", "현관", "ko")[0].startswith("현관이 ")
    assert "현관을 허락" in describe("approval_requested", "현관", "ko")[0]
    assert "거실 카메라를 허락" in describe("approval_requested", "거실 카메라", "ko")[0]
    assert "{" not in describe("cut_latched_at_boot", "living", "ko")[0]


def test_numbered_events_share_one_line():
    assert normalize("ap_moved_ch_11") == "ap_moved"
    assert normalize("following_ch_3") == "ap_moved"
    assert normalize("device_on_foreign_ap_ch_1") == "device_on_foreign_ap"
    assert normalize("would_cut_learn_mode") == "would_cut_unapproved_upload"
    assert normalize("cut_something_new") == "cut_by_pi_request"
    assert mood_of("cut_something_new") == "blocked"
    assert mood_of("alert_unapproved_upload") == "alert"


def test_unknown_or_quiet_events_say_nothing():
    assert describe("ignored_command") == ("", "")
    assert describe("hunt_start") == ("", "")
    assert mood_of("totally_unknown") == ""


def test_missing_label_still_reads_naturally():
    assert describe("device_back")[0] == "A device is back."
    assert describe("device_back", "", "ko")[0].startswith("기기의 ")
