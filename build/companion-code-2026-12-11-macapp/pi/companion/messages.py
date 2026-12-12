"""사건 코드를 캐릭터가 화면에서 할 짧은 말로 바꿉니다.

보안 사건의 안내문은 LLM 이 짓지 않고 여기 적힌 문장을 그대로 씁니다. 클라우드가 끊겨도,
행정 AI 가 속았어도, 사람은 판사 칩이 한 일을 정해진 문장으로 정확히 듣게 됩니다.

문장은 짧게 씁니다 (디자인 원칙: 화면에는 꼭 필요한 말만). 숫자는 넣지 않습니다.
"""

from __future__ import annotations

import re

# 코드 → (기분, 영어, 한국어). {dev} 자리에 기기 이름이 들어갑니다.
# 기분: calm(평소), asking(버튼을 기다림), alert(주의), blocked(차단함)
_LINES: dict[str, tuple[str, str, str]] = {
    # 차단
    "cut_unapproved_upload": ("blocked",
        "{dev} started sending a lot of data without approval, so I cut its power. If that was you, press the button.",
        "{dev}{이/가} 승인 없이 많은 데이터를 보내서 전원을 끊었어요. 직접 하신 일이면 버튼을 눌러 주세요."),
    "cut_by_pi_request": ("blocked",
        "{dev} looked unsafe, so its power is cut. Press the button to bring it back.",
        "{dev}{이/가} 위험해 보여서 전원을 끊었어요. 되돌리려면 버튼을 눌러 주세요."),
    "cut_latched_at_boot": ("blocked",
        "{dev} is still cut from before the restart. Press the button to bring it back.",
        "{dev}{은/는} 다시 켜지기 전부터 끊겨 있었어요. 되돌리려면 버튼을 눌러 주세요."),
    "cut_no_saved_state": ("blocked",
        "The judge chip started with empty memory, so {dev} stays off until you press the button.",
        "판사 칩의 기억이 비어 있어서, 버튼을 누를 때까지 {dev}{을/를} 꺼 둘게요."),
    "cut_channel_moved": ("blocked",
        "The home Wi-Fi moved to another channel without warning, so I cut {dev}.",
        "집 와이파이가 갑자기 다른 채널로 옮겨 가서 {dev}{을/를} 끊었어요."),
    "cut_channel_hopping": ("blocked",
        "The home Wi-Fi keeps changing channels, so I cut {dev}.",
        "집 와이파이가 채널을 계속 바꿔서 {dev}{을/를} 끊었어요."),
    "cut_left_network": ("blocked",
        "{dev} joined a Wi-Fi that is not ours, so I cut its power.",
        "{dev}{이/가} 우리 것이 아닌 와이파이에 붙어서 전원을 끊었어요."),
    "cut_silent": ("blocked",
        "I could not hear {dev} anywhere, so I cut its power to be safe.",
        "{dev}의 신호를 어디서도 찾지 못해서, 안전하게 전원을 끊었어요."),
    # 승인
    "approval_requested": ("asking",
        "Allow {dev}? Press the button on the judge box.",
        "{dev}{을/를} 허락할까요? 판사 박스의 버튼을 눌러 주세요."),
    "approved_by_button": ("calm", "Approved. {dev} is allowed for a few minutes.",
                           "승인했어요. {dev}{을/를} 몇 분 동안 허락할게요."),
    "restored_by_button": ("calm", "{dev} is back on.", "{dev}{을/를} 다시 켰어요."),
    "approval_timeout": ("calm", "No press, so I did not allow {dev}.",
                         "버튼을 누르지 않아서 {dev}{을/를} 허락하지 않았어요."),
    "approval_cancelled": ("alert", "I dropped the request for {dev}. Something else needs you first.",
                           "{dev} 요청은 취소했어요. 먼저 봐야 할 일이 생겼어요."),
    "approval_expired": ("calm", "The approval for {dev} has ended.", "{dev}의 승인 시간이 끝났어요."),
    "approval_revoked_by_button": ("calm", "All approvals are cleared.", "승인을 모두 취소했어요."),
    # 알림 (끊지는 않음)
    "alert_unapproved_upload": ("alert",
        "{dev} is sending more data than usual. I cannot cut mains power, so please check it.",
        "{dev}{이/가} 평소보다 많은 데이터를 보내고 있어요. 220V 기기라 제가 끊을 수 없으니 확인해 주세요."),
    "would_cut_unapproved_upload": ("alert",
        "Learning mode: {dev} would have been cut just now.",
        "학습 모드: 방금 {dev}{은/는} 차단 대상이었어요."),
    "device_silent": ("alert", "I cannot hear {dev}. Looking on other channels.",
                      "{dev}의 신호가 안 들려요. 다른 채널을 찾아볼게요."),
    "device_never_seen": ("alert", "I have not heard {dev} since I started.",
                          "켜진 뒤로 {dev}의 신호를 한 번도 듣지 못했어요."),
    "device_back": ("calm", "{dev} is back.", "{dev}의 신호가 돌아왔어요."),
    "ap_lost": ("alert", "The home Wi-Fi signal is gone. Looking for it.",
                "집 와이파이 신호가 사라졌어요. 찾는 중이에요."),
    "ap_never_seen": ("alert", "I cannot hear the home Wi-Fi. Check the channel setting.",
                      "집 와이파이 신호가 안 들려요. 채널 설정을 확인해 주세요."),
    "ap_back": ("calm", "The home Wi-Fi is back.", "집 와이파이 신호가 돌아왔어요."),
    "ap_moved": ("alert", "The home Wi-Fi moved to another channel. I followed it.",
                 "집 와이파이가 다른 채널로 옮겨 가서 따라갔어요."),
    "device_on_foreign_ap": ("alert", "{dev} is talking to a Wi-Fi that is not ours.",
                             "{dev}{이/가} 우리 것이 아닌 와이파이와 통신하고 있어요."),
    "hunt_stop_not_found": ("alert", "I searched every channel and could not find it.",
                            "모든 채널을 찾아봤지만 신호를 찾지 못했어요."),
    "relay_fault_still_transmitting": ("alert",
        "I cut {dev}, but it is still sending. Check the relay wiring.",
        "{dev}{을/를} 끊었는데 아직 신호가 나와요. 릴레이 배선을 확인해 주세요."),
    "req_busy": ("alert", "Finish the current request first.", "지금 요청부터 먼저 처리해 주세요."),
    "req_rate_limited": ("alert", "Too many requests for {dev}. Try again later.",
                         "{dev} 요청이 너무 잦아요. 잠시 뒤에 다시 해 주세요."),
    # 판사 버튼으로 새 기기 등록 (v0.4). {dev} 는 판사 칩이 붙인 이름 (dev_3fa2 같은)
    "enroll_scan": ("asking",
        "Looking for the new device. Plug it into a free port on the judge box, or switch it on.",
        "새 기기를 찾고 있어요. 판사 상자의 빈 칸에 꽂거나 기기를 켜 주세요."),
    "enroll_probe": ("asking",
        "Found a new device. Checking which port it is on, so it may restart once.",
        "새 기기를 찾았어요. 어느 칸에 꽂혔는지 확인하느라 한 번 다시 켜질 수 있어요."),
    "enroll_confirm": ("asking",
        "Found it. Press the button once to add the new device.",
        "찾았어요. 버튼을 짧게 한 번 누르면 새 기기를 등록해요."),
    "enroll_confirm_watch": ("asking",
        "Found it. It is not on a judge box port, so I can only watch it. Press the button once to add it.",
        "찾았어요. 판사 상자 칸에 꽂힌 기기가 아니라 지켜보기만 할 수 있어요. 버튼을 짧게 한 번 누르면 등록해요."),
    "enrolled_by_button": ("calm", "{dev} is added. The judge chip watches it now.",
                           "{dev}{을/를} 등록했어요. 이제 판사 칩이 지켜봐요."),
    "enroll_failed": ("alert", "The new device was not added. Hold the button for five seconds to try again.",
                      "새 기기를 등록하지 못했어요. 버튼을 5초 눌러 다시 해 보세요."),
    "enroll_ambiguous": ("alert", "More than one new device showed up. Add them one at a time.",
                         "새 기기가 둘 이상 보여요. 한 대씩 등록해 주세요."),
    "enroll_no_new_device": ("alert", "I did not hear a new device. Check that it joined the home Wi-Fi.",
                             "새 기기의 신호를 듣지 못했어요. 집 와이파이에 연결됐는지 확인해 주세요."),
    "enroll_refused_device_cut": ("alert", "A device is cut right now. Bring it back with the button first.",
                                  "지금 끊긴 기기가 있어요. 먼저 버튼으로 되살려 주세요."),
    "enroll_refused_full": ("alert", "The judge chip's list is full. It holds eight devices.",
                            "판사 칩 목록이 가득 찼어요 (8대)."),
    "enroll_cancelled": ("calm", "Stopped adding the new device.", "새 기기 등록을 그만뒀어요."),
    "enroll_remove_confirm": ("asking", "Press the button once to remove {dev} from the list.",
                              "버튼을 짧게 한 번 누르면 {dev}{을/를} 목록에서 빼요."),
    "removed_by_button": ("calm", "{dev} is removed from the list.", "{dev}{을/를} 목록에서 뺐어요."),
    "enroll_remove_failed": ("alert",
        "Nothing was removed. Unplug the device, wait a minute, then hold the button for ten seconds.",
        "아무것도 빼지 않았어요. 기기를 뽑고 1분 뒤에 버튼을 10초 눌러 주세요."),
    "newdev_seen": ("alert",
        "A new device joined the home Wi-Fi. If it is yours, hold the judge box button for five seconds to add it.",
        "새 기기가 집 와이파이에 들어왔어요. 우리 기기면 판사 상자 버튼을 5초 눌러 등록하세요."),
    # 허브가 만드는 것
    "judge_offline": ("alert", "I lost contact with the judge chip. It still guards on its own.",
                      "판사 칩과 연결이 끊겼어요. 판사 칩은 혼자서도 계속 지켜요."),
    "judge_online": ("calm", "The judge chip is connected.", "판사 칩이 연결됐어요."),
    "judge_device_mismatch": ("alert", "The judge chip and my settings list different devices.",
                              "판사 칩과 제 설정의 기기 목록이 달라요."),
    "judge_learn_mode": ("alert", "The judge chip is in learning mode. It records but does not cut.",
                         "판사 칩이 학습 모드예요. 기록만 하고 끊지는 않아요."),
    "judge_channel_mismatch": ("alert", "The judge chip listens on a different Wi-Fi channel than my settings say.",
                               "판사 칩이 듣는 와이파이 채널이 제 설정과 달라요."),
    "judge_pubkey_changed": ("alert", "The judge chip shows a different signing key than before. Check the box.",
                             "판사 칩의 서명 키가 전과 달라요. 판사 박스를 확인해 주세요."),
    "judge_log_signature_problem": ("alert", "A record from the judge chip failed its signature check.",
                                    "판사 칩 기록 하나가 서명 확인을 통과하지 못했어요."),
    "audit_review": ("alert", "{dev} is behaving differently than usual.",
                     "{dev}의 통신이 평소와 달라요."),
    "audit_high_risk": ("alert", "{dev} looks unsafe. Asking the judge to cut it.",
                        "{dev}{이/가} 위험해 보여요. 판사에게 차단을 요청했어요."),
    "audit_high_risk_no_relay": ("alert",
        "{dev} looks unsafe, and I cannot cut mains power. Please switch it off at the wall.",
        "{dev}{이/가} 위험해 보이는데, 제가 끊을 수 없는 기기예요. 직접 전원을 꺼 주세요."),
}

_PREFIXES = ("ap_moved", "device_on_foreign_ap", "following_ch")
MOODS = ("calm", "asking", "alert", "blocked")


def normalize(code: str) -> str:
    """채널 번호처럼 뒤에 숫자가 붙는 사건 이름을 표의 이름으로 줄입니다."""
    for p in _PREFIXES:
        if code.startswith(p):
            return "ap_moved" if p == "following_ch" else p
    if code.startswith("cut_") and code not in _LINES:
        return "cut_by_pi_request"
    if code.startswith("would_cut_"):
        return "would_cut_unapproved_upload"
    if code.startswith("alert_"):
        return "alert_unapproved_upload"
    return code


_JOSA = re.compile(r"\{(이/가|을/를|은/는)\}")


def _has_batchim(word: str) -> bool:
    """마지막 글자에 받침이 있는가 (한글이 아니면 없다고 봅니다)."""
    if not word:
        return False
    ch = word[-1]
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 != 0
    return ch.lower() in "lmnr" or ch in "136780"      # 영어, 숫자로 끝날 때의 어림


def _apply_josa(text: str, label: str) -> str:
    batchim = _has_batchim(label)
    return _JOSA.sub(lambda m: m.group(1).split("/")[0 if batchim else 1], text)


def fill(en: str, ko: str, device_label: str = "", lang: str = "en") -> str:
    """{dev} 자리에 기기 이름을 넣습니다. 한국어는 이름의 받침에 맞춰 조사를 고릅니다."""
    if lang == "ko":
        label = device_label or "기기"
        return _apply_josa(ko.replace("{dev}", label), label)
    return en.replace("{dev}", device_label or "the device")


def describe(code: str, device_label: str = "", lang: str = "en") -> tuple[str, str]:
    """(문장, 기분). 사람에게 알릴 필요가 없는 사건이면 ("", "")."""
    entry = _LINES.get(normalize(code))
    if entry is None:
        return "", ""
    mood, en, ko = entry
    if lang == "ko":
        label = device_label or "기기"
        return _apply_josa(ko.replace("{dev}", label), label), mood
    return en.format(dev=device_label or "A device"), mood


def mood_of(code: str) -> str:
    entry = _LINES.get(normalize(code))
    return entry[0] if entry else ""
