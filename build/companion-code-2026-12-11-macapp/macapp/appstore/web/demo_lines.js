/* tools/make_demo_lines.py 가 만든 파일. 손으로 고치지 마세요 (원본: pi/companion/messages.py). */
window.__companionDemoLines = {
 "alert_unapproved_upload": {
  "en": "{dev} is sending more data than usual. I cannot cut mains power, so please check it.",
  "ko": "{dev}{이/가} 평소보다 많은 데이터를 보내고 있어요. 220V 기기라 제가 끊을 수 없으니 확인해 주세요.",
  "mood": "alert"
 },
 "ap_back": {
  "en": "The home Wi-Fi is back.",
  "ko": "집 와이파이 신호가 돌아왔어요.",
  "mood": "calm"
 },
 "ap_lost": {
  "en": "The home Wi-Fi signal is gone. Looking for it.",
  "ko": "집 와이파이 신호가 사라졌어요. 찾는 중이에요.",
  "mood": "alert"
 },
 "ap_moved": {
  "en": "The home Wi-Fi moved to another channel. I followed it.",
  "ko": "집 와이파이가 다른 채널로 옮겨 가서 따라갔어요.",
  "mood": "alert"
 },
 "ap_never_seen": {
  "en": "I cannot hear the home Wi-Fi. Check the channel setting.",
  "ko": "집 와이파이 신호가 안 들려요. 채널 설정을 확인해 주세요.",
  "mood": "alert"
 },
 "approval_cancelled": {
  "en": "I dropped the request for {dev}. Something else needs you first.",
  "ko": "{dev} 요청은 취소했어요. 먼저 봐야 할 일이 생겼어요.",
  "mood": "alert"
 },
 "approval_expired": {
  "en": "The approval for {dev} has ended.",
  "ko": "{dev}의 승인 시간이 끝났어요.",
  "mood": "calm"
 },
 "approval_requested": {
  "en": "Allow {dev}? Press the button on the judge box.",
  "ko": "{dev}{을/를} 허락할까요? 판사 박스의 버튼을 눌러 주세요.",
  "mood": "asking"
 },
 "approval_revoked_by_button": {
  "en": "All approvals are cleared.",
  "ko": "승인을 모두 취소했어요.",
  "mood": "calm"
 },
 "approval_timeout": {
  "en": "No press, so I did not allow {dev}.",
  "ko": "버튼을 누르지 않아서 {dev}{을/를} 허락하지 않았어요.",
  "mood": "calm"
 },
 "approved_by_button": {
  "en": "Approved. {dev} is allowed for a few minutes.",
  "ko": "승인했어요. {dev}{을/를} 몇 분 동안 허락할게요.",
  "mood": "calm"
 },
 "audit_high_risk": {
  "en": "{dev} looks unsafe. Asking the judge to cut it.",
  "ko": "{dev}{이/가} 위험해 보여요. 판사에게 차단을 요청했어요.",
  "mood": "alert"
 },
 "audit_high_risk_no_relay": {
  "en": "{dev} looks unsafe, and I cannot cut mains power. Please switch it off at the wall.",
  "ko": "{dev}{이/가} 위험해 보이는데, 제가 끊을 수 없는 기기예요. 직접 전원을 꺼 주세요.",
  "mood": "alert"
 },
 "audit_review": {
  "en": "{dev} is behaving differently than usual.",
  "ko": "{dev}의 통신이 평소와 달라요.",
  "mood": "alert"
 },
 "cut_by_pi_request": {
  "en": "{dev} looked unsafe, so its power is cut. Press the button to bring it back.",
  "ko": "{dev}{이/가} 위험해 보여서 전원을 끊었어요. 되돌리려면 버튼을 눌러 주세요.",
  "mood": "blocked"
 },
 "cut_channel_hopping": {
  "en": "The home Wi-Fi keeps changing channels, so I cut {dev}.",
  "ko": "집 와이파이가 채널을 계속 바꿔서 {dev}{을/를} 끊었어요.",
  "mood": "blocked"
 },
 "cut_channel_moved": {
  "en": "The home Wi-Fi moved to another channel without warning, so I cut {dev}.",
  "ko": "집 와이파이가 갑자기 다른 채널로 옮겨 가서 {dev}{을/를} 끊었어요.",
  "mood": "blocked"
 },
 "cut_latched_at_boot": {
  "en": "{dev} is still cut from before the restart. Press the button to bring it back.",
  "ko": "{dev}{은/는} 다시 켜지기 전부터 끊겨 있었어요. 되돌리려면 버튼을 눌러 주세요.",
  "mood": "blocked"
 },
 "cut_left_network": {
  "en": "{dev} joined a Wi-Fi that is not ours, so I cut its power.",
  "ko": "{dev}{이/가} 우리 것이 아닌 와이파이에 붙어서 전원을 끊었어요.",
  "mood": "blocked"
 },
 "cut_no_saved_state": {
  "en": "The judge chip started with empty memory, so {dev} stays off until you press the button.",
  "ko": "판사 칩의 기억이 비어 있어서, 버튼을 누를 때까지 {dev}{을/를} 꺼 둘게요.",
  "mood": "blocked"
 },
 "cut_silent": {
  "en": "I could not hear {dev} anywhere, so I cut its power to be safe.",
  "ko": "{dev}의 신호를 어디서도 찾지 못해서, 안전하게 전원을 끊었어요.",
  "mood": "blocked"
 },
 "cut_unapproved_upload": {
  "en": "{dev} started sending a lot of data without approval, so I cut its power. If that was you, press the button.",
  "ko": "{dev}{이/가} 승인 없이 많은 데이터를 보내서 전원을 끊었어요. 직접 하신 일이면 버튼을 눌러 주세요.",
  "mood": "blocked"
 },
 "device_back": {
  "en": "{dev} is back.",
  "ko": "{dev}의 신호가 돌아왔어요.",
  "mood": "calm"
 },
 "device_never_seen": {
  "en": "I have not heard {dev} since I started.",
  "ko": "켜진 뒤로 {dev}의 신호를 한 번도 듣지 못했어요.",
  "mood": "alert"
 },
 "device_on_foreign_ap": {
  "en": "{dev} is talking to a Wi-Fi that is not ours.",
  "ko": "{dev}{이/가} 우리 것이 아닌 와이파이와 통신하고 있어요.",
  "mood": "alert"
 },
 "device_silent": {
  "en": "I cannot hear {dev}. Looking on other channels.",
  "ko": "{dev}의 신호가 안 들려요. 다른 채널을 찾아볼게요.",
  "mood": "alert"
 },
 "enroll_ambiguous": {
  "en": "More than one new device showed up. Add them one at a time.",
  "ko": "새 기기가 둘 이상 보여요. 한 대씩 등록해 주세요.",
  "mood": "alert"
 },
 "enroll_cancelled": {
  "en": "Stopped adding the new device.",
  "ko": "새 기기 등록을 그만뒀어요.",
  "mood": "calm"
 },
 "enroll_confirm": {
  "en": "Found it. Press the button once to add the new device.",
  "ko": "찾았어요. 버튼을 짧게 한 번 누르면 새 기기를 등록해요.",
  "mood": "asking"
 },
 "enroll_confirm_watch": {
  "en": "Found it. It is not on a judge box port, so I can only watch it. Press the button once to add it.",
  "ko": "찾았어요. 판사 상자 칸에 꽂힌 기기가 아니라 지켜보기만 할 수 있어요. 버튼을 짧게 한 번 누르면 등록해요.",
  "mood": "asking"
 },
 "enroll_failed": {
  "en": "The new device was not added. Hold the button for five seconds to try again.",
  "ko": "새 기기를 등록하지 못했어요. 버튼을 5초 눌러 다시 해 보세요.",
  "mood": "alert"
 },
 "enroll_no_new_device": {
  "en": "I did not hear a new device. Check that it joined the home Wi-Fi.",
  "ko": "새 기기의 신호를 듣지 못했어요. 집 와이파이에 연결됐는지 확인해 주세요.",
  "mood": "alert"
 },
 "enroll_probe": {
  "en": "Found a new device. Checking which port it is on, so it may restart once.",
  "ko": "새 기기를 찾았어요. 어느 칸에 꽂혔는지 확인하느라 한 번 다시 켜질 수 있어요.",
  "mood": "asking"
 },
 "enroll_refused_device_cut": {
  "en": "A device is cut right now. Bring it back with the button first.",
  "ko": "지금 끊긴 기기가 있어요. 먼저 버튼으로 되살려 주세요.",
  "mood": "alert"
 },
 "enroll_refused_full": {
  "en": "The judge chip's list is full. It holds eight devices.",
  "ko": "판사 칩 목록이 가득 찼어요 (8대).",
  "mood": "alert"
 },
 "enroll_remove_confirm": {
  "en": "Press the button once to remove {dev} from the list.",
  "ko": "버튼을 짧게 한 번 누르면 {dev}{을/를} 목록에서 빼요.",
  "mood": "asking"
 },
 "enroll_remove_failed": {
  "en": "Nothing was removed. Unplug the device, wait a minute, then hold the button for ten seconds.",
  "ko": "아무것도 빼지 않았어요. 기기를 뽑고 1분 뒤에 버튼을 10초 눌러 주세요.",
  "mood": "alert"
 },
 "enroll_scan": {
  "en": "Looking for the new device. Plug it into a free port on the judge box, or switch it on.",
  "ko": "새 기기를 찾고 있어요. 판사 상자의 빈 칸에 꽂거나 기기를 켜 주세요.",
  "mood": "asking"
 },
 "enrolled_by_button": {
  "en": "{dev} is added. The judge chip watches it now.",
  "ko": "{dev}{을/를} 등록했어요. 이제 판사 칩이 지켜봐요.",
  "mood": "calm"
 },
 "hunt_stop_not_found": {
  "en": "I searched every channel and could not find it.",
  "ko": "모든 채널을 찾아봤지만 신호를 찾지 못했어요.",
  "mood": "alert"
 },
 "judge_channel_mismatch": {
  "en": "The judge chip listens on a different Wi-Fi channel than my settings say.",
  "ko": "판사 칩이 듣는 와이파이 채널이 제 설정과 달라요.",
  "mood": "alert"
 },
 "judge_device_mismatch": {
  "en": "The judge chip and my settings list different devices.",
  "ko": "판사 칩과 제 설정의 기기 목록이 달라요.",
  "mood": "alert"
 },
 "judge_learn_mode": {
  "en": "The judge chip is in learning mode. It records but does not cut.",
  "ko": "판사 칩이 학습 모드예요. 기록만 하고 끊지는 않아요.",
  "mood": "alert"
 },
 "judge_log_signature_problem": {
  "en": "A record from the judge chip failed its signature check.",
  "ko": "판사 칩 기록 하나가 서명 확인을 통과하지 못했어요.",
  "mood": "alert"
 },
 "judge_offline": {
  "en": "I lost contact with the judge chip. It still guards on its own.",
  "ko": "판사 칩과 연결이 끊겼어요. 판사 칩은 혼자서도 계속 지켜요.",
  "mood": "alert"
 },
 "judge_online": {
  "en": "The judge chip is connected.",
  "ko": "판사 칩이 연결됐어요.",
  "mood": "calm"
 },
 "judge_pubkey_changed": {
  "en": "The judge chip shows a different signing key than before. Check the box.",
  "ko": "판사 칩의 서명 키가 전과 달라요. 판사 박스를 확인해 주세요.",
  "mood": "alert"
 },
 "newdev_seen": {
  "en": "A new device joined the home Wi-Fi. If it is yours, hold the judge box button for five seconds to add it.",
  "ko": "새 기기가 집 와이파이에 들어왔어요. 우리 기기면 판사 상자 버튼을 5초 눌러 등록하세요.",
  "mood": "alert"
 },
 "relay_fault_still_transmitting": {
  "en": "I cut {dev}, but it is still sending. Check the relay wiring.",
  "ko": "{dev}{을/를} 끊었는데 아직 신호가 나와요. 릴레이 배선을 확인해 주세요.",
  "mood": "alert"
 },
 "removed_by_button": {
  "en": "{dev} is removed from the list.",
  "ko": "{dev}{을/를} 목록에서 뺐어요.",
  "mood": "calm"
 },
 "req_busy": {
  "en": "Finish the current request first.",
  "ko": "지금 요청부터 먼저 처리해 주세요.",
  "mood": "alert"
 },
 "req_rate_limited": {
  "en": "Too many requests for {dev}. Try again later.",
  "ko": "{dev} 요청이 너무 잦아요. 잠시 뒤에 다시 해 주세요.",
  "mood": "alert"
 },
 "restored_by_button": {
  "en": "{dev} is back on.",
  "ko": "{dev}{을/를} 다시 켰어요.",
  "mood": "calm"
 },
 "would_cut_unapproved_upload": {
  "en": "Learning mode: {dev} would have been cut just now.",
  "ko": "학습 모드: 방금 {dev}{은/는} 차단 대상이었어요.",
  "mood": "alert"
 }
};
