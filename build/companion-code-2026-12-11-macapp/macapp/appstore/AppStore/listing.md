# Mac App Store listing text (English and Korean)

The Mac app is the macOS platform of the iPhone app's record (Apple ID 6848419269, bundle ID `io.github.jjinttaim.companion`).
Name, subtitle, category, price, availability, age rating and App Privacy are shared with the iPhone app and are not repeated here.
Limits are Apple's: promotional text 170 characters, keywords 100 (comma separated), description 4000. Screenshots 2880 x 1800.
Keywords leave out "Mac mini" because Apple's trademarks don't belong in keywords.

| Field | Value |
| --- | --- |
| Version | 1.0 (its own build numbers, apart from the iPhone app's) |
| Support URL | https://github.com/jjinttaim/companion-conrad-macmini |
| Marketing URL | https://companion-conrad.vercel.app |
| Copyright | 2026 the CompAnIon team |
| Version release | Manually release this version |

Once the macOS version is on sale, Macs with Apple silicon get this app instead of the iPhone app.

## English

**Promotional text:**
See everything your home AI does, what the auditor checked and what the judge chip cut. No hardware yet? Look around the demo home.

**Keywords:**
home,smart home,AI,assistant,privacy,security,camera,plug,lamp,audit,monitor,menu bar,hub,IoT

**Description:**
CompAnIon is a home AI that cannot act alone. An executive AI runs your devices, a separate auditor watches how much data they send, and a small judge chip cuts any device that breaks the rules. Only a physical button on the judge box can bring a cut device back.

This app is the window onto your own CompAnIon hub (a Mac mini at home).

- One map of the three powers and every device, live: who asked, who checked, who cut.
- Type to the executive AI: "Turn on the desk lamp", "Good night", "What is the status?"
- Command history and an event log you can search and filter.
- Charts of traffic per device, audit scores, protection events and uptime, over an hour or up to 30 days.
- The state of your home in the menu bar, even with the window closed.

What the app cannot do, by design: change the audit settings, command the judge chip, or bring back a cut device. Those stay with the box in your home.

No hub yet? Open the demo home. It shows every screen with simulated data, needs no hardware and no account, and runs only on your Mac. The hub software and build files are public on GitHub: github.com/jjinttaim/companion-conrad-macmini.

Private by design: the app talks only to your own hub on your home network. There is no account, no cloud of ours and no tracking. If you connect a cloud AI service to your hub, the hub sends your messages to that service, and the app asks for your permission first.

Languages: English and Korean (한국어). You can switch any time in Preferences.

## 한국어

**프로모션 텍스트:**
집 AI 가 한 일, 감사가 본 것, 판사 칩이 끊은 것을 맥에서 한눈에 봐요. 기기가 아직 없어도 데모 집을 둘러볼 수 있어요.

**키워드:**
스마트홈,홈AI,집,비서,개인정보,보안,카메라,플러그,조명,감사,모니터,메뉴막대,허브,IoT

**설명:**
CompAnIon 은 혼자서는 마음대로 못 하는 집 AI 입니다. 행정 AI 가 기기를 움직이고, 따로 있는 감사가 기기가 보내는 데이터의 양을 지켜보고, 작은 판사 칩이 규칙을 어긴 기기를 끊습니다. 끊긴 기기는 판사 상자의 실제 버튼으로만 되살릴 수 있어요.

이 앱은 내 CompAnIon 허브(집에 있는 맥미니)를 보는 창입니다.

- 삼권과 모든 기기를 한 장의 지도로, 실시간으로: 누가 시켰고, 누가 살폈고, 누가 끊었는지
- 글로 행정 AI 에게 말하기: "책상 조명 켜 줘", "잘 자", "지금 상태 알려 줘"
- 찾아보고 걸러 볼 수 있는 명령 기록과 사건 로그
- 기기별 송신량, 감사 점수, 보호 사건, 가동 시간 그래프를 1시간부터 30일까지
- 창을 닫아도 메뉴 막대에서 보이는 집의 상태

일부러 못 하게 만든 것: 감사 설정 바꾸기, 판사 칩에 명령하기, 끊긴 기기 되살리기. 이건 집에 있는 상자에만 맡깁니다.

아직 허브가 없나요? 데모 집을 열어 보세요. 흉내 낸 자료로 모든 화면을 보여 주고, 기기도 계정도 필요 없고, 내 맥 안에서만 돕니다. 허브 소프트웨어와 만드는 파일은 GitHub 에 공개되어 있어요: github.com/jjinttaim/companion-conrad-macmini

개인정보를 지키도록 만들었어요: 앱은 집 네트워크에서 내 허브하고만 이야기합니다. 계정도, 우리 서버도, 추적도 없습니다. 허브에 클라우드 AI 를 연결하면 허브가 메시지를 그 서비스로 보내고, 앱은 그 전에 먼저 허락을 물어요.

언어: 영어와 한국어. 환경설정에서 언제든 바꿀 수 있어요.

## Review notes (App Review Information, Notes)

This is the Mac version of our iPhone app on the same record. It is a window onto a home hub called CompAnIon that runs on the user's own Mac mini on their home network. There is no account and no server of ours. The hub software and build files are public at https://github.com/jjinttaim/companion-conrad-macmini. You need no hardware to review the app.

How to review: on the first screen, click "Open the demo home", then click Next through the short setup. The demo imitates a home with five devices inside the app, and every page is stamped "Simulated data". To come back to the first screen later, choose "Choose a Home…" in the CompAnIon menu.

Things to try on the Talk page. The first message shows a consent dialog explaining that messages go to the user's hub, whose executive AI may pass them to a cloud AI service the user connected there (guideline 5.1.2(i)). Click "Allow". It can be withdrawn in Preferences, AI.
- "Turn on the desk lamp" (the lamp turns on)
- "Good night" (runs a routine)
- "Turn the camera back on" (refused by design: only the physical button on the judge box can restore a cut device)
About 30 seconds after the demo opens, and then every 3 minutes, the front door camera uploads without approval and the judge chip cuts it.

Sandbox: the app uses only com.apple.security.network.client, to reach the user's hub on the local network. Hubs answer over plain HTTP on the home network, so Info.plist sets NSAllowsLocalNetworking. Closing the window keeps the app in the Dock and the menu bar, where it shows the state of the home; Quit ends it completely.

## Screenshots

Taken in the real app by the DEBUG snapshot runner (CI, `mac-ci-output` branch, `shots/`), 2880 x 1800. Order: overview, cut, talk, stats, log, start.
