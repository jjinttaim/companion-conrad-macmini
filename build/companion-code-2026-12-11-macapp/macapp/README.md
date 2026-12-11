# CompAnIon for Mac

A Mac app that opens CompAnIon in its own window. With it a person can:

- type to the executive AI and read its answers;
- read the history of earlier commands (typed in the app, on the screen, or with `say`) and what the executive did about them;
- see the three powers right now (executive, audit, judiciary), each device, and the judge chip's state;
- read the event log: audit flags, judge chip cuts, button approvals, the hub's notices;
- look at graphs: traffic per device, audit scores against the threshold, protection events, executive activity,
  when people give commands, who decided, how healthy each power was, how long the audit took.

The app can only **look and talk to the executive**. It cannot change the audit's settings, give the judge chip a command or bring a
cut device back. Bringing a device back stays with the button on the judge box.

On-screen text is in English or Korean (chosen on the first run, changeable in Settings).

Pictures from the headless Chrome check, with simulated data: `macapp/previews/` (overview in Korean, talk and statistics in English).

## Installing

1. On the Mac mini, after `deploy/macos/setup_mac.sh` and `companionctl.sh start`, show the connection code:

   ```bash
   sudo bash /opt/companion/deploy/macos/companionctl.sh app-code
   ```

2. Open `CompAnIon.dmg` and drag CompAnIon to Applications. (If the disk image does not open, use `CompAnIon-mac.zip`:
   double-click it and drag the app out.)
3. The app is signed only "ad hoc", without an Apple developer certificate, so macOS stops the first open.
   - macOS 15 or later: open it once and close the message. Then System Settings > Privacy & Security, scroll down to
     "CompAnIon was blocked", click **Open Anyway**, and confirm with your password.
   - macOS 14 or earlier: Control-click the app > Open > Open.
4. The first run asks four things: language, your name, display (text size, motion, clock), and the code from step 1.

To use it from another Mac, see `deploy/macos/README.md` section 16.

## How it fits together

```
 CompAnIon.app (this folder)              Mac mini
 +---------------------------+            +------------------------------------------------+
 | window (WKWebView)        |  HTTP      | app gateway (launchd job com.companion.app)    |
 | menus, connect page       | ---------> | user _companion_app, port 8090                 |
 +---------------------------+  cookie    |   web page, REST, live events (SSE)            |
                                          |   history, log, graph numbers in               |
                                          |   /var/lib/companion/app                       |
                                          |        |  bus role "app"                       |
                                          |        v                                       |
                                          | hub  <->  executive, audit, screen, judge chip |
                                          +------------------------------------------------+
```

- **The app** is a small native shell (`macapp/src/main.c`): one window with a web view, the usual menus, and a connect page
  (`macapp/resources/connect.html`) for when the gateway cannot be reached. It keeps one setting, the gateway address
  (default `http://127.0.0.1:8090/`). No CompAnIon data is stored in the app.
- **The app gateway** (`pi/companion/appgate/`) is the fifth service on the Mac mini. It listens on the bus as the `app` role,
  keeps the history and the per-minute numbers for the graphs, and serves the page the app shows.
- **The `app` role on the bus** may publish only `user.say`. It may listen to the state, the executive's replies and action codes,
  the audit's verdicts and health, the judge chip's measurements and events, and the hub's notices. It may not listen to
  `audit.window` (the numbers the auditor sees) and may not send `judge.cmd`. The hub enforces this by the macOS user of the
  connecting process (`bus.users`).
- **The connection code** (12 letters) is made by the gateway on its first start. A correct code gives the app a long session
  key as a cookie (HttpOnly, SameSite=Strict); only its hash is stored. Five wrong tries in a minute pause pairing.
  `companionctl.sh app-code --new` makes a new code and disconnects every app.
- **Requests that change something** (pair, unpair, say) must come from the same origin with the header the page adds;
  unknown host names are refused (DNS rebinding). The page loads nothing from the internet (fonts are in the folder).

## Building

The results go to `dist/`: `CompAnIon.app`, `CompAnIon.dmg`, `CompAnIon-mac.zip`, `SHA256SUMS`.

On a Mac (Xcode command line tools):

```bash
bash macapp/build.sh
```

This uses `clang` (one binary for Apple silicon and Intel), `codesign` (ad hoc) and `hdiutil` (compressed disk image).

On Linux, as the files in this folder were made:

```bash
python3 -m pip install ziglang pillow
sudo apt install xorriso
RCODESIGN=/path/to/rcodesign bash macapp/build.sh
```

- `zig cc` cross-compiles `macapp/src/main.c` for `aarch64-macos.11.0` and `x86_64-macos.11.0` against the macOS SDK stubs that ship with zig.
  The shell needs only the Objective-C runtime (`objc_msgSend`), so no Xcode headers are needed.
- `macapp/tools/fatmacho.py` joins the two into one universal binary.
- `rcodesign` (apple-codesign 0.29 or later) signs the bundle ad hoc, as `codesign -s -` would.
- `xorriso` writes the disk image as an ISO 9660 / HFS+ hybrid with the Applications link, and `macapp/tools/check_dmg.py` checks that the
  executable kept its execute permission inside the HFS+ part. The image is not compressed (about 0.7 MB).
- `macapp/tools/make_icon.py` draws the icon (the hologram face on black, executive green and audit purple eyes) and writes `AppIcon.icns`.

The version is `VERSION=1.0.0 BUILD=1` by default; set them in the environment to change.

## What was checked, and what was not

Checked (on Linux):

- Both architectures compile with `-Wall -Wextra` and no warnings; the universal binary has both slices; the signature is in place
  (`_CodeSignature/CodeResources`, code directory with the Info.plist and resources hashes).
- The disk image contains the app, the Applications link and the first-open note; the executable is mode 755 inside HFS+.
- The gateway and the page: 25 automated tests (`pi/tests/test_appgate.py`) for the bus permissions, the code, the records and graphs,
  every HTTP route, refusals (no code, wrong origin, wrong host, text input off), the live event stream, both languages having every word.
  The whole suite (786 tests) passes on Python 3.13 and 3.11.
- The page in headless Chrome at 1440x900 and narrow widths, in English and Korean: first-run steps, overview, talk, history, log, graphs,
  settings. With simulated data from `python -m companion demo`.
- The Mac mini install: `setup_mac.sh`, `companionctl.sh` (including `app-code`) and `check_install_mac.sh` against stand-ins for the
  macOS tools, with the real gateway answering the install check.

Not checked (needs a real Mac):

- The app itself on macOS: that it opens, the Gatekeeper "Open Anyway" path for an ad hoc signed app, the menus, the web view, the
  connect page, the local network prompt when connecting to another Mac.
- That `hdiutil` / Finder mount the ISO/HFS+ hybrid image. If not, use the zip.
- WebKit (Safari's engine) drawing the page: only Chrome was used here.
- The gateway as a launchd service under `_companion_app` on real macOS.

## Limits

- No voice input exists in CompAnIon yet, so the history has no spoken commands; the "Voice" filter is there for when it does.
- Between another Mac and the Mac mini the page is plain HTTP on the router's LAN (see `deploy/macos/README.md` section 16).
- The app is not notarized. Distributing it outside the team would need an Apple Developer ID and notarization.
