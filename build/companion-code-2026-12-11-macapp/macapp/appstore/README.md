# CompAnIon for Mac, App Store edition

The same app as the notarized `.dmg` (`../src/main.c`), rebuilt so that it can go through the Mac App Store.
It shares the App Store record of the iPhone app (bundle ID `io.github.jjinttaim.companion`, name "CompAnIon Home").

| | `.dmg` edition | App Store edition |
|---|---|---|
| Where it runs | Outside the sandbox | App Sandbox, outgoing connections only |
| First launch | Connect screen | Choose: look around the demo home, or connect to your own CompAnIon |
| Without a Mac mini | Nothing to see | The demo home shows every screen, stamped as simulated |
| Before the first message | Asks for consent to pass text to the cloud AI | Same |
| Removal | "Remove CompAnIon…" deletes the app and its data | macOS removes it (drag to the Trash) |
| Updates | New `.dmg` | App Store |

The screens are the app gateway's own (`../../pi/companion/appgate/static`), bundled as they are. When the app is connected to a hub,
the hub serves the page, as in the `.dmg` edition. No code is downloaded for the demo home.

## Files

- `CompAnIonMac/` Swift shell: window, menus, menu bar status, the `companion-app://` scheme that serves the bundled pages.
  `Snapshots.swift` exists in DEBUG builds only (CI pictures and hub checks).
- `web/` first screen (`start.*`) and the demo home (`demo.js`, a stand-in for the gateway's API written in the page).
- `Config/` Info.plist and entitlements. The Debug entitlements add one folder for the CI pictures; Release has the sandbox and `network.client` only.
- `tools/make_demo_lines.py` event sentences for the demo, from `pi/companion/messages.py`. `tools/make_appicon.py` the icon.
- `tools/check_web.py` clicks through the first screen and the demo home in headless Chrome (no Mac needed).

## Build

```bash
open CompAnIonMac.xcodeproj          # Xcode 16 or later, macOS 13 or later
```

Upload to App Store Connect (on a Mac signed in to the developer account; raise `CURRENT_PROJECT_VERSION` for every upload):

```bash
xcodebuild -project CompAnIonMac.xcodeproj -scheme CompAnIonMac -destination "generic/platform=macOS" \
  -archivePath /tmp/CompAnIonMac.xcarchive -allowProvisioningUpdates DEVELOPMENT_TEAM=<team id> archive
xcodebuild -exportArchive -archivePath /tmp/CompAnIonMac.xcarchive -exportOptionsPlist AppStore/ExportOptions.plist -allowProvisioningUpdates
```

CI (`.github/workflows/mac-appstore.yml`) builds both configurations on macOS, walks through the demo home in the real app,
connects to a real Python hub over `127.0.0.1` and the LAN address, and publishes logs and pictures to the `mac-ci-output` branch.
