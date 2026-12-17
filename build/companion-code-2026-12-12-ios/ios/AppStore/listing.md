# App Store listing text (English and Korean)

Paste these into App Store Connect. Limits are Apple's: name 30 characters, subtitle 30, promotional text 170,
keywords 100 characters (comma separated), description 4000.
"CompAnIon" is already taken in English, so the English name is "CompAnIon Home" (Korean keeps "CompAnIon").
The name under the icon on the iPhone is also "CompAnIon Home": an upload whose bundle name is "CompAnIon" is refused (error 90129).
Keywords leave out "Mac mini" because Apple's trademarks don't belong in keywords.

| Field | Value |
| --- | --- |
| Category | Utilities (secondary: Lifestyle) |
| Price | Free |
| Age rating answers | None for every content question; no unrestricted web access; no user-generated content shared with others |
| Copyright | 2026 the CompAnIon team |
| Support URL | https://github.com/jjinttaim/companion-conrad-macmini |
| Privacy Policy URL | https://github.com/jjinttaim/companion-conrad-macmini/blob/ios-app/build/companion-code-2026-12-12-ios/ios/AppStore/privacy-policy.md (works while the repository is public and the ios-app branch exists; change it to main if ios-app is merged) |
| App Privacy | Data Not Collected |
| Availability | Every country except the 27 EU countries (the EU needs a DSA trader status declaration from the account holder first) |
| Version release | Manually release this version (nothing goes public until the release button is pressed) |
| Primary language | English (U.S.), with Korean added (changed 2026-12-17) |

## English

**Name:** CompAnIon Home

**Subtitle:** Talk to your home AI

**Promotional text:**
Say "turn on the desk lamp" and your home AI does it. See what it did, what the auditor checked and what the judge chip cut.

**Keywords:**
home,smart home,AI,voice,lamp,plug,camera,privacy,audit,assistant,hub,IoT

**Description:**
CompAnIon is a home AI that cannot act alone. An executive AI runs your devices, a separate auditor watches the data they send, and a small judge chip cuts any device that breaks the rules. Only a physical button on the judge box can bring a cut device back.

This app is the remote for your own CompAnIon hub (a Mac mini at home).

- Talk to the executive AI by voice or text: "Turn on the desk lamp", "Good night".
- See the three powers at a glance: what the executive is doing, what the auditor thinks, what the judge chip allowed or cut.
- Follow every command and event in the history and the event log.
- Graphs of traffic per device, audit scores, protection events and uptime.
- Ask Siri: "Tell CompAnIon to turn off the plug".

What the app cannot do, by design: change the audit settings, command the judge chip, or bring back a cut device. Those stay with the box in your home.

Private by design: the app talks only to your own hub over your home network, pinned to the hub's certificate. Voice is recognized on the iPhone, and replies are read aloud by your hub in a natural voice. There is no account, no cloud of ours and no tracking. If you connect a cloud AI service to your hub, the hub sends your messages to that service, and the app asks for your permission first.

Languages: English and Korean (한국어). The app follows your iPhone's language, and you can switch any time in Preferences.

No hub yet? The hub software and build files are public on GitHub: github.com/jjinttaim/companion-conrad-macmini. Or choose "Try the demo" to explore a simulated home.

## 한국어

**이름:** CompAnIon

**부제:** 집 AI 와 말로 대화하기

**프로모션 텍스트:**
"책상 불 켜 줘" 하면 집 AI 가 켭니다. AI 가 한 일, 감사가 본 것, 판사 칩이 끊은 것을 한눈에 봐요.

**키워드:**
스마트홈,홈AI,음성,조명,플러그,카메라,개인정보,감사,비서,허브,IoT,집

**설명:**
CompAnIon 은 혼자서는 마음대로 못 하는 집 AI 입니다. 행정 AI 가 기기를 움직이고, 따로 있는 감사가 기기가 보내는 데이터를 지켜보고, 작은 판사 칩이 규칙을 어긴 기기를 끊습니다. 끊긴 기기는 판사 상자의 실제 버튼으로만 되살릴 수 있어요.

이 앱은 내 CompAnIon 허브(집에 있는 맥미니)의 리모컨입니다.

- 목소리나 글로 행정 AI 에게 말하기: "책상 불 켜 줘", "잘 자"
- 삼권을 한눈에: 행정이 하는 일, 감사의 판단, 판사 칩이 허락하거나 끊은 것
- 모든 명령과 사건을 대화 기록과 사건 기록으로
- 기기별 송신량, 감사 점수, 보호 사건, 가동 시간 그래프
- Siri: "CompAnIon에게 말하기"

일부러 못 하게 만든 것: 감사 설정 바꾸기, 판사 칩에 명령하기, 끊긴 기기 되살리기. 이건 집에 있는 상자에만 맡깁니다.

개인정보를 지키도록 만들었어요: 앱은 집 네트워크로 내 허브하고만, 허브의 인증서에 고정해서 이야기합니다. 목소리는 아이폰 안에서 알아듣고, 대답은 내 허브가 자연스러운 목소리로 읽어 줍니다. 계정도, 우리 서버도, 추적도 없습니다. 허브에 클라우드 AI 를 연결하면 허브가 메시지를 그 서비스로 보내고, 앱은 그 전에 먼저 허락을 물어요.

언어: 영어와 한국어. 앱은 아이폰 언어를 따르고, 환경설정에서 언제든 바꿀 수 있어요.

아직 허브가 없나요? 허브 소프트웨어와 만드는 파일은 GitHub 에 공개되어 있어요: github.com/jjinttaim/companion-conrad-macmini. "데모 써 보기"로 흉내 낸 집을 먼저 둘러볼 수도 있어요.

## Review notes (paste into App Review Information, Notes)

This app is the remote for a home hub called CompAnIon that runs on the user's own Mac mini on their home network. There is no account and no server of ours. The hub software and build files are public at https://github.com/jjinttaim/companion-conrad-macmini; the demo below needs no hardware.

To review without the hardware: on the first launch, go to the Connect step and tap "Try the demo". The demo imitates a home with five devices inside the app (every screen says "Simulated data").

Things to try in the Talk tab (type or tap the microphone). The first message shows a consent screen explaining that messages go to the user's hub, whose executive AI may pass them to a cloud AI service the user connected there (guideline 5.1.2(i)); tap "Allow". It can be withdrawn in Preferences, AI.
- "Turn on the desk lamp" (the lamp turns on, shown on Home)
- "Good night" (runs a routine)
- "Turn the camera back on" (refused by design: only the physical button on the judge box can restore a cut device)
Every 90 seconds the demo plays a scene where the front door camera uploads without approval and is cut by the judge chip.

Permissions: microphone and speech recognition for voice commands (on-device by default), camera only for scanning the pairing QR code, local network to reach the hub.
In the demo, replies are read with the iPhone's built-in voice; with a real hub they are read by the hub.

## Pictures (made by ios/tools/make_store_media.py from the CI store shots)

- `media/iphone-6.3/{ko,en}/`: six screenshots per language, 1206 x 2622. This is the slot App Store Connect marks as required
  (Dynamic Island iPhone, medium display). Upload them in filename order. The 1320 x 2868 originals fit the optional 6.9 inch slot.
- `media/header/{ko,en}.png`: the 5244 x 2950 universal header. The face, the line and the three powers sit inside Apple's
  safe area (1402 x 962 at x 1921, y 660); the phones around it may be cut on some devices. Tick "Use header asset in search
  results" so it also fills the search results slot. Both header and search results are optional.
