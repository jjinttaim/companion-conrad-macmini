# CompAnIon for iPhone

A native SwiftUI app that lets you **talk to the executive AI by voice from your phone** ("turn on the desk lamp") and see what your CompAnIon is doing, wherever the Mac mini edition runs.

It follows the same rule as the Mac app: **it can watch and talk, never command.**

| This app can | This app cannot |
| --- | --- |
| Show the three powers, the devices, the hologram's sentence, live | Change the audit's settings or its cut lines |
| Send your voice or typed words to the executive AI | Send any command to the judge chip |
| Show command history, the event log and statistics | Approve a device or bring back a cut device (only the button on the judge box can) |
| Answer through Siri ("Tell CompAnIon") | Read the audit's raw numbers window or the hub's signed records |

The limits are enforced on the Mac mini, not only in the app: the iPhone gateway runs inside the app service (its own hidden user, bus role `app`), and the hub lets that role publish exactly one topic, `user.say`.

## How it fits together

```
iPhone app ──HTTPS 8443 (pinned certificate, Bearer key)──> iPhone gateway ┐
Mac app    ──HTTP 8090 (cookie, this Mac only)────────────> Mac app gateway ┤ app service (_companion_app)
                                                                            │   one process, one code, one session table
                                                                            └──> hub ──user.say──> executive
```

- `pi/companion/appgate/phone.py`: certificate, pairing proof, QR link.
- `pi/companion/appgate/server.py`: the same `/api` as the Mac app, served a second time over HTTPS for phones.
- `pi/companion/appgate/pairing.py`: one connection code for both apps, `pair_bound` for phones.
- `deploy/router/router_ctl.sh phone-port on` (and `off`), `deploy/macos/companionctl.sh phone-qr`.
- `ios/`: this app.

### Network

The Mac mini sits behind the small OpenWrt router (`192.168.8.2`), and the phone is usually on the home Wi-Fi above it.

| Where the phone is | What to do |
| --- | --- |
| Home Wi-Fi (upper network) | `sudo bash deploy/router/router_ctl.sh phone-port on` once. The QR then carries the router's home address. |
| Same network as the Mac mini | Nothing. |
| Away from home | Optional: Tailscale on the Mac mini and the phone, then `companionctl.sh phone-qr ADDRESS` with the Mac mini's Tailscale address. There is no CompAnIon cloud relay on purpose. |

### Security

1. **HTTPS only.** The gateway makes its own P-256 certificate (`/var/lib/companion/app/tls`, key `0600`). There is no public certificate authority for a box at home, so the app **pins** the certificate it saw when it first connected and refuses any other.
2. **The code binds the certificate.** On first connection the phone signs the certificate fingerprint it saw with the connection code: `HMAC-SHA256(code, "companion-pair-v1|client|<fingerprint>|<nonce>")`. A machine in the middle shows a different certificate, so the proof does not match, and it cannot forge one because it does not know the code. The Mac mini answers with the `server` proof, and the app saves nothing unless that matches too. The code itself is never sent. Nonces are single use, and five wrong tries lock pairing for a minute (shared with the Mac app).
3. **The session key lives in the iOS Keychain** (`AfterFirstUnlockThisDeviceOnly`), sent as `Authorization: Bearer`. Cookies and browser origins are refused on the phone gateway, and it serves no web page.
4. `sudo bash deploy/macos/companionctl.sh app-code --new` disconnects every app, phones included.

### Voice

- Speech is recognized **on the iPhone** by default (`requiresOnDeviceRecognition`). The app never saves audio, and by default audio never leaves the iPhone (if "Only on this iPhone" is turned off, Apple's speech service hears it). Only the text goes to the Mac mini, labelled `voice` in the history (typed text from the phone is `phone`).
- It stops by itself after 1.4 s of silence. Device names are given to the recognizer as hints.
- The answer is read aloud (only when you spoke, can be turned off) in one of two voices:
  - **The Mac mini's voice** (default when available). The Mac mini reads the reply with Supertonic 3, an on-device speech model, and the phone plays the sound (`GET /api/speech?n=<reply>&style=F1`, a WAV). The phone sends only the reply's number, never text to be read, and holds no model or key. When you speak to it from the phone, the Mac mini starts reading the reply as soon as it appears, so the sound is usually ready when the phone asks. Ten voices: F1 to F5 and M1 to M5 (Preferences, Voice). The model is about 400 MB and is fetched once on the Mac mini: `sudo bash deploy/macos/companionctl.sh voice-model` (or, for the demo, `python -m companion voice-model fetch`).
  - **The iPhone's own voice**, used when the Mac mini has no model, does not answer in time, or the switch is off. The app picks the best voice installed for the language (Premium, then Enhanced, then the default), ignores the Accessibility "Spoken Content" voice setting, and leaves novelty and Personal Voices out. Better voices are downloaded in Settings, Accessibility, Spoken Content (or Read & Speak), Voices. Siri's own voices are not available to apps.
- One audio session for listening and speaking (`Voice/AudioLine.swift`): the category is `.playAndRecord` with the speaker, set once while the session is inactive, and every listen gets a fresh `AVAudioEngine`. Switching to `.playback` for the answer and back used to leave the microphone silent from the second time on ("Abandoning I/O cycle because reconfig pending"). All session work runs off the main thread.
- Siri: "Tell CompAnIon" (Korean: "컴패니언에게 말하기"), then say the request. Siri reads the executive's answer. The app does not open.

### Demo mode

"Try the demo" on the Connect step imitates a home with five devices inside the phone (`Demo/DemoGateway.swift`): it understands lamp and plug commands in English and Korean, refuses to bring back a cut camera or to change the audit, and every 90 seconds plays the "front door camera uploads without approval, gets cut, comes back by the button" scene. The charts use the 30 days the Mac mini's own simulator makes (`Resources/Data/demo_stats.json`). Every screen says **Simulated data**. This is also what App Review uses, because reviewers have no Mac mini.

## Project layout

```
ios/
  CompAnIon.xcodeproj        made by ios/tools/make_project.py (Xcode 16+ folder-synced groups)
  Config/Info.plist          fonts, URL scheme companion://, ATS local networking, usage texts
  CompAnIon/
    App/                     entry point, AppModel (all state), L10n (strings, Korean particles)
    Net/                     models, SSE parser, pinning + pairing proof + Keychain, HTTPS gateway
    Demo/                    the in-phone demo
    Voice/                   speech to text, the audio session (AudioLine), reading replies (Mac mini voice or iPhone voice)
    Intents/                 Siri and Shortcuts
    UI/                      Face, Overview (power circuit), Talk, Records, Stats (Swift Charts), Settings, first setup, QR scanner
    Resources/               IBM Plex fonts (OFL), strings.json, demo data, en/ko .lproj
    Assets.xcassets          app icon (ios/tools/make_icon.py), accent colour
    PrivacyInfo.xcprivacy    no tracking, no data collected, UserDefaults reason CA92.1
  CompAnIonTests/            proof vector shared with pi/tests/test_phone_gateway.py, parsing, demo, live gateway
  CompAnIonUITests/          screenshot tour in English and Korean, first setup
  tools/                     make_project.py, make_strings.mjs (+ ios_strings.json), make_demo_data.py, make_icon.py
  ci/export_results.py       used by .github/workflows/ios-app.yml
  ci/duo_shots.sh            photographs every tab on the iPhone Duo simulator, folded, open and rotated
```

Design follows the CompAnIon design system: black, executive green `#2CFF05`, audit purple `#BF00FF`, judge white, red only for a cut; no bubbles, no glow, no gradients; corners 2, 6 or 12; IBM Plex Sans, Mono and Sans KR. Motion follows the system "Reduce Motion" setting.
One deliberate exception: the bottom bar is the system tab bar, so iOS 26 draws it in Liquid Glass (a floating glass bar whose selection slides between tabs), and iOS 17 and 18 show the ordinary tab bar. Switching tabs fades the new screen in with a short spring and a light selection tap; a cut device shows a red count on Overview.

## Build and run

Requirements: a Mac with **Xcode 26** or later, an iPhone with **iOS 17** or later. Build with **Xcode 27.1 or later** (CI uses 27.2) so the app also fits the iPhone Duo (below).

1. Open `ios/CompAnIon.xcodeproj`.
2. Target CompAnIon, Signing & Capabilities: choose your Team and change the bundle identifier (default `io.github.jjinttaim.companion`) if it is taken. Or regenerate: `python3 ios/tools/make_project.py --bundle-id com.you.companion --team ABCDE12345`.
3. Run on the simulator or your iPhone. A free Apple Account can run it on your own iPhone (the profile expires after 7 days).
4. To talk to a real gateway from the simulator, start the demo on the same Mac:
   ```
   cd pi && venv/bin/python -m companion demo --no-key --phone
   ```
   then choose "Type it in" with address `127.0.0.1` and the code it prints.
5. On the Mac mini: `sudo bash deploy/macos/companionctl.sh phone-qr` shows the QR and code (see `deploy/macos/README.md`, section 17).

Regenerate generated files after changing their sources:

```
node ios/tools/make_strings.mjs          # after editing pi/companion/appgate/static/i18n.js or ios/tools/ios_strings.json
python3 ios/tools/make_demo_data.py      # demo charts and devices (needs the pi venv)
python3 ios/tools/make_icon.py           # icon and colour assets (Pillow)
python3 ios/tools/make_project.py        # project file and shared scheme
```

## iPhone Duo

Built with the iOS 27.1 SDK or later, the app uses the whole of both displays of the foldable iPhone Duo:

- **Folded (outer display, about 466 × 678 pt).** The system moves the tab bar into a glass column on the side, under the clock and the camera. The screens are the ordinary phone layouts, a little narrower.
- **Open (inner display, about 951 × 669 pt, held like a book).** The portrait lock does not apply here, so the app opens wide. Above 700 pt (`UI/WideLayout.swift`): Overview splits into two columns (now, the three powers and recent events on the left; the power circuit and the devices on the right), Statistics puts four numbers in a row, and Talk, Records, Preferences and first setup stay at a readable width (760 pt, first setup 600 pt) in the middle.
- **Open and turned (about 669 × 951 pt).** The ordinary layouts with the floating tab bar at the bottom.

Folding and unfolding changes the width while the app runs; the layout follows it. Nothing reads the screen size, the device model or the orientation. CI photographs every tab in all three postures on the iPhone Duo simulator (`ci/duo_shots.sh`, using [hinge](https://github.com/artemnovichkov/hinge) pinned to v0.3.1 to fold it, because `simctl` has no fold command) and runs the Korean screenshot tour on the outer display. Not tried on a real iPhone Duo.

## Tests

- `xcodebuild test -project ios/CompAnIon.xcodeproj -scheme CompAnIon -destination 'platform=iOS Simulator,name=iPhone 17 Pro'`
- Live gateway test: set `TEST_RUNNER_COMPANION_LIVE_ADDR=127.0.0.1:8443` and `TEST_RUNNER_COMPANION_LIVE_CODE=<code>` with the demo above running. It pairs, checks that a wrong code and a different certificate are refused, talks by "voice", reads the history and unpairs.
- Server side: `cd pi && venv/bin/python -m pytest tests/test_phone_gateway.py`.
- CI: `.github/workflows/ios-app.yml` runs all of this on the GitHub Xcode 27.2 runner (macOS 27, iPhone 18 Pro on iOS 27.2) on every push to the `ios-app` branch, builds a Release for a real iPhone without signing, photographs the app on the iPhone Duo simulator, fetches the reply voice model and checks it (a Linux job reads sentences aloud and Whisper hears them back), and publishes screenshots, Duo pictures (`duo/`), voice samples (`speech/`), the test summary and the build log to the `ios-ci-output` branch.
- Reply voice check by hand: `cd pi && venv/bin/pip install faster-whisper && venv/bin/python tools/voice_check.py --dir ~/.companion/voice/supertonic-3 --out /tmp/speech`.

## Releasing on the App Store

1. **Apple Developer Program** (99 USD a year). The account holder must be of legal age where they live (19 in Korea); otherwise a parent or guardian enrolls, and that account is added in Xcode, Settings, Accounts to sign the app. Xcode 26 or later is required for uploads.
2. In App Store Connect, create the app with your bundle identifier. Name, subtitle, keywords, category (Utilities).
3. **Privacy**: the privacy policy is `AppStore/privacy-policy.md` (English and Korean); its GitHub address works as the Privacy Policy URL while the repository is public. App Privacy answers: *Data Not Collected* (the app talks only to the user's own Mac mini; there is no server of ours). Enter the EU trader status (or leave out EU storefronts).
4. **Export compliance**: `ITSAppUsesNonExemptEncryption` is already `NO` (only Apple's standard HTTPS and HMAC).
5. **Screenshots**: the UI test tour makes them on an iPhone 17 Pro simulator (1206 × 2622, the required "medium display" size). Use the English and Korean sets.
6. **Review notes** (App Review has no Mac mini): the text to paste is in `AppStore/listing.md`, with the store description, keywords and the privacy policy (`AppStore/privacy-policy.md`). It points the reviewer to *Try the demo* on the Connect step. Attach a short video of a real device if you have one.
7. **Third-party AI (guideline 5.1.2(i))**: the first message shows a consent screen (`AIConsentSheet` in `UI/RootView.swift`): what you say goes to your Mac mini, whose executive AI may pass it to the cloud AI connected there (OpenRouter or ChatGPT, signed in from the Mac app). Nothing is sent before *Allow*; Preferences, AI turns it off again. Siri asks you to open the app first.
8. Xcode, Product, Archive, then Distribute App, App Store Connect. Test with TestFlight first.

## Not verified yet

Everything above was built and tested on a GitHub macOS runner with the iOS simulator and the Python demo gateway. Not yet tried: a real iPhone (microphone, on-device recognition of Korean, the local network permission prompt), Siri phrases in Korean, the router's `phone-port` forward on real hardware, Tailscale, and an App Review submission.
