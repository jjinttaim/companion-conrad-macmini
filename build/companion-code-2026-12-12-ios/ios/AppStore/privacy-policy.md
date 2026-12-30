# CompAnIon for iPhone and Mac: Privacy Policy

Last updated: 2026-12-30

[한국어는 아래에 있습니다.](#개인정보처리방침-한국어)

CompAnIon for iPhone and CompAnIon for Mac are remotes for a CompAnIon home hub that the user owns (a Mac mini at home).
Each app talks only to that hub. The makers of the apps run no server for them.
Unless a section names one of them, it applies to both.

## What the apps collect

Nothing. There is no account, no analytics, no advertising, no tracking and no crash reporting service.

## What stays on the iPhone or the Mac

- The language, the name shown in greetings, the display settings and, on the iPhone, the voice settings, kept in the app's settings.
- The connection to the user's hub. On the iPhone: its addresses, its certificate fingerprint and a session key kept in the iOS Keychain. On the Mac: its address and a session cookie kept inside the app's own storage.

The name is never sent anywhere. On the iPhone, deleting the app removes all of this.
On the Mac, "Disconnect this app" in Preferences ends the session, and deleting the app and its container folder removes the rest.

## What goes to the user's own hub

- The text of what the user types or says to the executive AI, and whether it was typed or spoken.
- Requests to read the hub's state, history, event log and statistics.
- When a spoken reply is read aloud by the hub: the number of that reply and the chosen voice (the hub already has the reply's text).

From the iPhone, this travels over the user's home network, or over a VPN the user sets up, encrypted with TLS and pinned to the hub's own certificate.
From the Mac, it stays inside the Mac when the app runs on the hub itself. From another Mac it travels over the user's home network as plain HTTP, without encryption, so use it only on a network you trust.
The apps never send anything to the makers of the apps.

## Demo home

The demo runs entirely inside the app. What is typed there is answered by a fixed script and never leaves the iPhone or the Mac.

## Voice (iPhone)

The Mac app does not use the microphone.
By default, speech is turned into text on the iPhone with Apple's on-device speech recognition, and the audio never leaves the iPhone.
If the user turns off "Only on this iPhone", Apple's speech recognition service receives the audio to turn it into text.
The app never stores or sends audio itself.
Spoken replies are read aloud by the user's own hub, which turns the reply's text into sound on the hub and sends the sound back to the iPhone.
If the hub has no voice model, the iPhone's built-in voices are used. In both cases nothing leaves the user's home network for this.

## Camera (iPhone)

The camera is used only to scan the pairing QR code that the hub shows. No picture is stored or sent. The Mac app does not use the camera.

## The hub and cloud AI

The hub's executive AI may send the user's message to a cloud AI service that the user connected on the hub (for example through OpenRouter or ChatGPT).
That happens between the user's hub and that service under the user's own account, and is not done by this app.
Before the first message, the app explains this and asks for permission. Until the user allows it, the app sends no messages.
The permission can be withdrawn in Preferences, AI ("Send my messages to the AI").

## Children

The app is a remote for a device owned by the household. It does not collect data from anyone, including children.

## Deleting data

Preferences, "Disconnect this app" ends the session on the hub and disconnects the app.
History kept on the hub is deleted after the number of days set on the hub (30 by default) or by the hub's owner.

## Contact

Questions about this policy: open an issue at https://github.com/jjinttaim/companion-conrad-macmini/issues.

---

## 개인정보처리방침 (한국어)

마지막 수정: 2026-12-30

CompAnIon 아이폰 앱과 맥 앱은 사용자가 가진 CompAnIon 집 허브(집에 있는 맥미니)의 리모컨입니다.
앱은 그 허브하고만 이야기하고, 앱을 만든 사람은 이 앱들을 위한 서버를 운영하지 않습니다.
따로 적지 않은 내용은 두 앱에 모두 해당합니다.

### 앱이 모으는 정보

없습니다. 계정, 분석, 광고, 추적, 충돌 보고 서비스가 없습니다.

### 아이폰이나 맥에만 남는 것

- 언어, 인사에 쓰는 이름, 화면 설정, 아이폰의 목소리 설정 (앱 설정에 저장)
- 내 허브와의 연결. 아이폰: 주소, 인증서 지문, iOS 키체인에 저장한 세션 열쇠. 맥: 주소, 앱의 저장 공간에 든 세션 쿠키

이름은 어디에도 보내지 않습니다. 아이폰에서는 앱을 지우면 모두 지워집니다.
맥에서는 환경설정의 연결 끊기로 세션을 끝내고, 앱과 앱의 컨테이너 폴더를 지우면 나머지도 지워집니다.

### 내 허브로 가는 것

- 행정 AI 에게 친 글이나 말한 내용의 글, 그리고 말로 했는지 글로 쳤는지
- 허브의 상태, 대화 기록, 사건 기록, 통계를 읽는 요청
- 대답을 허브의 목소리로 읽을 때: 그 대답의 번호와 고른 목소리 (대답 글은 허브에 이미 있음)

아이폰에서는 집 네트워크(또는 사용자가 만든 VPN)로, TLS 로 암호화하고 허브의 인증서에 고정해서 보냅니다.
맥 앱을 허브인 맥미니에서 쓰면 그 맥 안에만 머뭅니다. 다른 맥에서 쓰면 집 네트워크를 암호화하지 않은 HTTP 로 지나가니, 믿을 수 있는 네트워크에서만 쓰세요.
앱을 만든 사람에게는 아무것도 보내지 않습니다.

### 데모 집

데모는 앱 안에서만 돕니다. 데모에서 친 글은 정해진 대본이 대답하고, 아이폰이나 맥 밖으로 나가지 않습니다.

### 목소리 (아이폰)

맥 앱은 마이크를 쓰지 않습니다.
기본으로 Apple 의 기기 안 음성 인식으로 아이폰 안에서 글로 바꾸고, 소리는 아이폰 밖으로 나가지 않습니다.
'이 아이폰에서만'을 끄면 Apple 의 음성 인식 서비스가 소리를 받아 글로 바꿉니다. 앱 자체는 소리를 저장하거나 보내지 않습니다.
대답 읽기는 사용자의 허브가 대답 글을 허브 안에서 소리로 만들어 아이폰에 돌려줍니다.
허브에 목소리 모델이 없으면 아이폰에 들어 있는 목소리를 씁니다. 어느 쪽이든 이 일로 집 네트워크 밖으로 나가는 것은 없습니다.

### 카메라 (아이폰)

허브가 보여 주는 연결용 QR 코드를 찍을 때만 씁니다. 사진은 저장하거나 보내지 않습니다. 맥 앱은 카메라를 쓰지 않습니다.

### 허브와 클라우드 AI

허브의 행정 AI 는 사용자가 허브에 연결한 클라우드 AI 서비스(예: OpenRouter, ChatGPT)로 사용자의 말을 보낼 수 있습니다.
이것은 사용자의 허브와 그 서비스 사이에서 사용자 계정으로 일어나는 일이고, 이 앱이 하는 일이 아닙니다.
앱은 처음 말하기 전에 이 내용을 보여 주고 허락을 받으며, 허락하기 전에는 아무 말도 보내지 않습니다.
허락은 환경설정 > AI 의 '내 말을 AI 에 보내기'에서 언제든 거둘 수 있습니다.

### 어린이

이 앱은 가정이 가진 기기의 리모컨이며, 어린이를 포함해 누구의 정보도 모으지 않습니다.

### 지우기

환경설정에서 '이 앱 연결 끊기'를 누르면 허브의 세션이 끝나고 앱의 연결이 끊깁니다.
허브에 남은 기록은 허브에서 정한 날 수(기본 30일)가 지나거나 허브 주인이 지우면 사라집니다.

### 문의

https://github.com/jjinttaim/companion-conrad-macmini/issues 에 남겨 주세요.
