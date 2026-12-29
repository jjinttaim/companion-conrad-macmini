# CompAnIon for Mac

A Mac app that opens CompAnIon in its own window. With it a person can:

- type to the executive AI and read its answers;
- read the history of earlier commands (typed in the app, on the screen, or with `say`) and what the executive did about them;
- see the three powers right now (executive, audit, judiciary), each device, and the judge chip's state;
- read the event log: audit flags, judge chip cuts, button approvals, the hub's notices;
- look at graphs: traffic per device, audit scores against the threshold, protection events, executive activity,
  when people give commands, who decided, how healthy each power was, how long the audit took;
- connect the executive's AI by signing in, with no key to copy (Preferences > AI): Claude through OpenRouter, or GPT on the
  person's own ChatGPT Plus or Pro plan, and pick which model it uses;
- see the three powers and a small map of the home in the Mac's menu bar, even with the window closed.

The app can only **look, talk to the executive, and hand the executive an AI sign-in**. It cannot change the audit's settings, give the
judge chip a command or bring a cut device back. Bringing a device back stays with the button on the judge box.

On-screen text is in English or Korean (chosen on the first run, changeable in Settings).

Pictures from the headless Chrome check, with simulated data: `macapp/previews/` (overview in Korean, talk and statistics in English,
`ai_connect_ko.png`: Preferences > AI before, while waiting for the sign-in, connected, and after Disconnect, `chatgpt_connect_ko.png`:
the same with ChatGPT, including the paste box an app on another Mac shows, `ai_model_ko.png`: the model list and the page the browser
shows after signing in, `menubar_map.png`: the picture in the menu bar's menu in three states, `ion_talk_ko.png`: the talk page
with the character's name, and `enroll_confirm_ko.png`, `enroll_saved_ko.png`: the New devices card while the judge box waits for the
confirming press and after the device was added).

## Installing

1. On the Mac mini, after `deploy/macos/setup_mac.sh` and `companionctl.sh start`, show the connection code:

   ```bash
   sudo bash /opt/companion/deploy/macos/companionctl.sh app-code
   ```

2. Open `CompAnIon.dmg`. The window shows the app on the left, the Applications folder on the right and an arrow between
   them: drag CompAnIon onto the folder. (If the disk image does not open, use `CompAnIon-mac.zip`: double-click it and drag
   the app out.)
3. Open CompAnIon. The app is signed with a Developer ID and notarized by Apple, so macOS only asks once whether to open an app
   from the internet: click **Open**. (A copy you build yourself without a certificate is signed "ad hoc" and macOS stops it. Then:
   System Settings > Privacy & Security > **Open Anyway**, or on macOS 14 and earlier Control-click the app > Open > Open.)
4. The first run asks four things: language, your name, display (text size, motion, clock), and the code from step 1.

Once CompAnIon opens from Applications, it ejects the installer disk by itself (only the disk that holds this same app, byte for byte;
a disk with another version is left alone). If you open it straight from the disk, it asks you to drag it to Applications first.

To use it from another Mac, see `deploy/macos/README.md` section 16.

## Connecting the AI

Preferences > AI has two buttons. Only one connection is active at a time; connecting the other one replaces it.

| Button | Model | Who pays |
|---|---|---|
| Connect with OpenRouter | Claude (`anthropic/claude-haiku-5.5` first; any Claude model OpenRouter lists with tools) | the credit on your OpenRouter account |
| Connect with ChatGPT | GPT (a light model your ChatGPT account offers first; any model it lists) | your ChatGPT Plus or Pro plan limits, no extra charge |

Anthropic does not let other apps offer a "sign in with Claude" button (since February 2026, Claude Free, Pro and Max logins are for
Anthropic's own apps; other apps must use an API key), so Claude comes through OpenRouter. OpenAI does offer "Sign in with ChatGPT"
with plan usage for open-source projects and personal projects that run locally (announced at OpenAI DevDay, 29 September 2026).
CompAnIon on the team's own Mac mini is that. A paid or hosted version would need OpenAI's approval first (their waitlist).

### OpenRouter

1. Preferences > AI > **Connect with OpenRouter**. Your browser opens OpenRouter's sign-in page.
2. Sign in (or make an account) and press Allow. OpenRouter makes a key labelled "CompAnIon" on your account.
3. The browser comes back to a CompAnIon page that says "Signed in to OpenRouter". Close the tab. In a few seconds Preferences shows
   "Claude through OpenRouter" with the key's last four characters, and the executive says so.

Answers use the credit on your OpenRouter account; add some on openrouter.ai before you start. **Disconnect AI** deletes the key on the
CompAnIon side; you can also delete it on OpenRouter's key page.

How the key travels: the app gateway asks OpenRouter for nothing. It makes the sign-in link (PKCE), receives the one-time code from the
browser, and seals the code for the executive with the executive's public key (X25519, then ChaCha20-Poly1305). Only the executive can
open it. The executive trades the code for the key, checks the key, keeps it in `/var/lib/companion/exec/openrouter.key` (mode 600,
readable only by the executive's user) and switches to Claude through OpenRouter. The bus carries the sealed box and, afterwards, only
the key's last four characters. The code works once and only for 10 minutes.

When the app runs on another Mac, the browser cannot come back to the Mac mini's own address, so OpenRouter shows the code on the page
instead, and you paste it into the box that appears under the button.

### ChatGPT

1. Preferences > AI > **Connect with ChatGPT**. Your browser opens OpenAI's sign-in page (`auth.openai.com`).
2. Sign in with a ChatGPT Plus or Pro account and allow CompAnIon to use your plan. A free account cannot share its plan.
3. The browser comes back to `http://127.0.0.1:8090/ai/chatgpt/callback`, a CompAnIon page with the CompAnIon face that says "Signed
   in to ChatGPT" and what happens next. Close the tab. In a few seconds Preferences shows "GPT on your ChatGPT plan" with the model
   list, and the executive says so.

Each answer counts against your ChatGPT plan's usage limits (you can see them in ChatGPT Settings > Usage, and limit or disconnect
CompAnIon there). When the limit is reached the executive's status reads "ChatGPT plan limit reached" and simple commands fall back to
the stand-in. **Disconnect AI** revokes the sign-in at OpenAI and deletes it on the CompAnIon side.

How it travels: the same as OpenRouter, with OpenAI's rules. The gateway makes the sign-in link (PKCE S256, `state`, `nonce`, the
scopes `openid profile email offline_access resource.invoke chatgpt.tokens.use.direct`, `resource=https://api.openai.com/v1`, and
`ext_agent_host_id`, a fixed name for the executive in the form `urn:uuid:` plus a random UUIDv4, which is a format OpenAI
accepts). The first sign-in registers CompAnIon with `client_id=dynamic_agent_client`;
OpenAI returns a client id that later sign-ins reuse. The gateway seals the returned code for the executive. The executive trades it
at `auth.openai.com`, checks the ID token's signature against OpenAI's published keys, its issuer, audience, expiry and nonce, checks
that plan use was allowed, lists the account's models, and keeps the client id and the refresh token in
`/var/lib/companion/exec/chatgpt.json` (mode 600). The access token lasts an hour and stays in memory; the executive renews it with the
refresh token, which OpenAI replaces on each renewal. Requests go to `https://api.openai.com/v1/responses` with `store: false` and
`stream: true`, as OpenAI requires for plan usage. The model is `executive.chatgpt_model` if your account has it, otherwise a light one
from your account's list (looked for in this order: a name with `terra`, `mini`, `haiku`, `luna`, `flash`, `lite`, `nano`, `fast`),
otherwise the first one listed.

OpenAI accepts only `http://127.0.0.1:<port>/ai/chatgpt/callback` as the return address. When the app runs on another Mac, the browser
goes to that Mac's own 127.0.0.1, where nothing answers, and shows an error page. That is expected: copy the whole address from the
browser's address bar and paste it into the box under the button.

### Picking the model

Once connected, Preferences > AI shows a **Model** list: the models your ChatGPT account offers, or the Claude models OpenRouter lists
that can use tools. The executive starts on a light, fast model, because a lighter model answers sooner and uses less of the plan or
credit, and that is enough for running the home and for conversation. Pick another one from the list and the executive switches at
once and says so in the event log. The choice is kept: in `chatgpt.json` for ChatGPT, and next to the OpenRouter key
(`openrouter.key.model`, mode 600, or the Keychain account `openrouter-model` in `demo`) for OpenRouter. Connecting again starts from
the light model. A ChatGPT sign-in made before this version has no list; on its next start the executive reads the list and moves
from the first model to the light one. The app sends only the model's id, sealed for the executive like the sign-in; the executive takes it only if it is on
the list it got from OpenAI or OpenRouter.

### What the executive talks about

The character on the face is called Ion (이온 in Korean). The executive answers to that name, also through the stand-in when no
AI is connected; the app labels its replies "Ion", the first run introduces it, and the sign-in return page shows the name under
the face.

With a model connected the executive is also a general assistant: it answers everyday questions, explains things, helps with plans and
makes small talk. The separation of powers stays: it still cannot change the audit, command the judge chip or bring back a cut device,
and it says so. It reads the date, the time and the time zone from the Mac mini's clock with every message, so "what time is it?"
works, and it answers in the language of the message (Korean in polite 해요체), whatever the app's language. It cannot look things up
on the web, so it says so for weather, news or prices.

### Both

`app.allow_ai_connect: false` in the config turns the buttons off. `companionctl.sh set-key` (an Anthropic key in `exec.env`) still
works; a connection made from the app comes first.

## Menu bar

A small group of squares sits in the menu bar while the app runs: green for the executive, purple for the audit, white (black on a light
menu bar) for the judge chip. A filled square is healthy; an empty one is down or not connected. A red square appears while any device
is cut. Click it for a dark menu with:

- a small map: the three powers on the left, each joined to the home's devices by a cable in its own color (solid green for the
  executive, dashed purple for the audit, white for the judge chip; dotted gray while that power is down), and one square per device
  (gray, red with a slash when cut);
- the same in words, each line with its power's colored square (filled when healthy, empty when not) and the home's mode first;
- **Open CompAnIon** and **Quit CompAnIon**.

The page in the window draws the map and sends it to the menu as a picture with the lines; the native side only checks its size and
shows it. Closing the window keeps the app and its squares running; click the Dock icon or Open CompAnIon to bring the window back.

## Removing it

CompAnIon menu > **Remove CompAnIon…** (or Settings > This Mac > Remove CompAnIon from this Mac…). After one confirmation the app
deletes what it saved on this Mac and moves itself to the Trash, then quits:

- web data (the saved connection cookie, local storage, cache) through WebKit's own data store,
- its settings (`org.companion.mac` defaults, which hold the gateway address and the window size),
- the folders that are left: `~/Library/WebKit/org.companion.mac`, `~/Library/Caches/org.companion.mac`,
  `~/Library/HTTPStorages/org.companion.mac` (and `.binarycookies`), `~/Library/Cookies/org.companion.mac.binarycookies`,
  `~/Library/Saved Application State/org.companion.mac.savedState`, `~/Library/Preferences/org.companion.mac.plist`.

The CompAnIon device at home and its records are not touched; the app's session on the Mac mini simply stops being used
(Settings > Disconnect this app ends it on the Mac mini too, if you want that first). If the app runs from the disk image itself, it cannot
move itself, so it deletes the data and asks you to drag it to the Trash. Dragging the app to the Trash by hand also works, but leaves
those folders behind.

Removing the Mac mini side is a different step: `sudo bash /opt/companion/deploy/macos/setup_mac.sh --uninstall`
(`deploy/macos/README.md` section 14).

## Trying it without the Mac mini

The demo runs the whole home with stand-ins (no judge board, no cameras) and starts the app gateway with imitated history.
It needs Python 3.11 or newer. The `python3` that comes with Xcode on macOS is 3.9, which is too old (`pip` then cannot find
`anthropic>=2.18`). Install a newer one first, for example `brew install python@3.13`.

```bash
cd pi
python3.13 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python -m companion demo --port 8081
```

- `--port` is the demo's device screen. 8080 is the default; pick another one if a program on the Mac already uses it.
  The app gateway stays on 8090 (`--app-port` to change it, then type the same address in the app).
- Look for the line `App gateway: http://127.0.0.1:8090   code for the Mac app: XXXX-XXXX-XXXX` and type that code in the app.
  The demo makes a new code each time it starts.
- If you connected the AI from the app before, the demo uses that connection from the Keychain (item "CompAnIon", account
  `chatgpt-session` for ChatGPT or `openrouter-api-key` for OpenRouter) and asks nothing. Otherwise it asks for an Anthropic API key;
  press Enter to skip it and use Preferences > AI > Connect with OpenRouter or Connect with ChatGPT in the app instead.
- When it asks for an Anthropic API key (nothing shows while you paste it) and you give one, what you type in the app or
  on the screen goes to the real model; the scenes' own lines still go to the stand-in, so the scenes stay the same and do not use
  the model. On a Mac it offers to keep the key in the Keychain (item "CompAnIon"), so the next start does not ask.
  `--no-key` skips the question and the saved connections, `--forget-key` removes the saved keys and ChatGPT sign-in, and an `ANTHROPIC_API_KEY` in the environment
  is used without asking.
- Without an API key the executive is a stand-in that knows fixed phrases only. It understands device names ("Turn on the desk lamp",
  "Show me the living room camera"), kinds ("the camera", "조명"), "back on" for a cut device (it answers that only the judge box button
  can do that), the status, and the routines. On the Mac mini, put the key in with `sudo bash /opt/companion/deploy/macos/companionctl.sh set-key`.
- The app shows SIMULATION while it is connected to the demo.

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
- **The `app` role on the bus** may publish only `user.say` (what a person typed) and `user.ai_connect` (the sealed sign-in box, which only
  the `exec` role may hear). It may listen to the state, the executive's replies and action codes,
  the audit's verdicts and health, the judge chip's measurements and events, and the hub's notices. It may not listen to
  `audit.window` (the numbers the auditor sees) and may not send `judge.cmd`. The hub enforces this by the macOS user of the
  connecting process (`bus.users`).
- **The connection code** (12 letters) is made by the gateway on its first start. A correct code gives the app a long session
  key as a cookie (HttpOnly, SameSite=Strict); only its hash is stored. Five wrong tries in a minute pause pairing.
  `companionctl.sh app-code --new` makes a new code and disconnects every app.
- **Requests that change something** (pair, unpair, say, AI connect, paste code, disconnect AI) must come from the same origin with the header the page adds;
  unknown host names are refused (DNS rebinding). The page loads nothing from the internet (fonts are in the folder).

## Building

The results go to `dist/`: `CompAnIon.app`, `CompAnIon.dmg`, `CompAnIon-mac.zip`, `SHA256SUMS`.

On a Mac (Xcode command line tools):

```bash
bash macapp/build.sh
```

This uses `clang` (one binary for Apple silicon and Intel), `codesign` (ad hoc) and `hdiutil` (compressed disk image).

To make a copy for other people, sign it with a Developer ID and have Apple notarize it. `dist/` holds such a copy (1.0.0, build 2, made on a
Mac on 2026-12-29). Certificate names and passwords stay in the keychain, never in a file:

```bash
SIGN_ID=<SHA-1 of the Developer ID Application certificate> NOTARY_PROFILE=<name given to notarytool store-credentials> BUILD=3 bash macapp/build.sh
```

`SIGNED_APP=/path/CompAnIon.app` starts from an app that is already signed, notarized and stapled (for example through Xcode's account)
and only makes the disk image and the zip. In both cases the installer window and the zip's note say that macOS asks once, not that it blocks.
Do not hand out the image made on Linux: `xorriso` puts Finder information on the app's files, and a strict signature check refuses it.

On Linux (how `dist/` was made until build 1):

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
  executable kept its execute permission inside the HFS+ part. The Linux image is not compressed (about 0.7 MB).
- The disk image window: `macapp/tools/make_dmg_background.py` draws the background at every build (a TIFF with a 640x488 picture and
  a 1280x976 Retina copy; the same input gives the same bytes). `resources/dmg-background.png`, `dmg-preview.png` (dark mode) and
  `dmg-preview-light.png` (light mode) are for looking at it. Finder writes icon names in white in dark mode and in black in light mode,
  so each name sits on a gray plate (#767676, 4.5:1 against both). Needs `pip install fonttools brotli` for the fonts. `macapp/tools/make_dsstore.py`
  writes the Finder settings (`.DS_Store`: window size, no toolbar or sidebar, 104 pt icons, where the two icons sit, the background).
  The background is pointed to by an alias that carries the file's HFS+ catalog number, so on Linux the image is made twice: the first
  pass gives the number, the second pass carries the real `.DS_Store`, and `--verify` reads it back. Needs `pip install ds_store mac_alias`.
  On a Mac, `build.sh` writes the same file on a mounted read-write image and converts it, the way dmgbuild does.
- `macapp/tools/make_icon.py` draws the icon (the hologram face on black, executive green and audit purple eyes) and writes `AppIcon.icns`.

The version is `VERSION=1.0.0 BUILD=1` by default; set them in the environment to change.

## What was checked, and what was not

Checked (on Linux):

- Both architectures compile with `-Wall -Wextra` and no warnings; the universal binary has both slices; the signature is in place
  (`_CodeSignature/CodeResources`, code directory with the Info.plist and resources hashes).
- The disk image contains the app, the Applications link, the background and the Finder settings; the executable is mode 755 inside
  HFS+. The `.DS_Store` and the background were read back out of the built image: same bytes as the source, the alias points at
  catalog number 17, which is the background's number in that image.
- The remove flow compiles for both architectures with no warnings (the WebKit completion handler is a hand-made global block).
- The gateway and the page: 25 automated tests (`pi/tests/test_appgate.py`) for the bus permissions, the code, the records and graphs,
  every HTTP route, refusals (no code, wrong origin, wrong host, text input off), the live event stream, both languages having every word.
  The whole suite passes on Python 3.13 and 3.11 (counts in `docs/VERIFICATION.md` 15.2 and 15.4).
- The page in headless Chrome at 1440x900 and narrow widths, in English and Korean: first-run steps, overview, talk, history, log, graphs,
  settings. With simulated data from `python -m companion demo`.
- AI connection (`pi/tests/test_aiconnect.py`, 18 tests): the seal opens only with the executive's key; the sign-in link (PKCE S256,
  callback, key label); the key file is mode 600 in a 700 folder; only the executive hears the sealed box; the executive swaps to
  Claude through OpenRouter, keeps the key, never puts it on the bus, reports refusals, and goes back on Disconnect; the request to
  OpenRouter's Messages endpoint carries only `Authorization: Bearer` (no Anthropic key from the environment); the gateway's routes
  (session, app header, one use per link, 10 minutes, at most four waiting, paste mode for another Mac, the off switch).
  In headless Chrome, English and Korean: the button, the wait, the return page, "connected", the event log line, Disconnect.
  OpenRouter itself was replaced by a stand-in: this computer cannot reach openrouter.ai.
- ChatGPT connection (`pi/tests/test_chatgpt.py`, 22 tests): the sign-in link has exactly the parameters OpenAI's docs list, with the
  executive's name in the `urn:uuid:` form (first
  registration and reuse of the issued client id); the returned values are checked (state, cancel, missing or different client id);
  the ID token is checked with RS256 and ES256 keys (wrong key, nonce, audience, issuer, expiry); the code exchange and the refresh
  send the documented form with no client secret; refresh tokens are replaced and saved; a sign-in without plan use is refused; the
  saved file is mode 600 and holds no access token, and the Keychain item is one space-free line on standard input; the GPT brain sends
  `store: false`, `stream: true`, `instructions`, function tools, and none of the fields OpenAI rejects, passes reasoning and tool calls
  back without ids, keeps earlier turns in `input`, retries once after a 401, and maps plan limits, sign-in loss and outages; the real
  streaming reader against a local server; the executive switches to ChatGPT, drops the OpenRouter key, never puts tokens on the bus,
  revokes on Disconnect or when switching to OpenRouter, and starts from the saved sign-in; the gateway's routes on the same Mac and in
  paste mode for another Mac, one use per link, no crossing between the OpenRouter and ChatGPT links.
  OpenAI itself was replaced by a stand-in built from its documentation: this computer cannot reach auth.openai.com or api.openai.com.
- The menu bar, the disk eject and the "open from Applications" notice compile for both architectures with no warnings.
- Picking the model (`pi/tests/test_ai_models.py`, 8 tests): OpenRouter's model list is read down to Claude models with tools; the
  choice is kept next to the key and cleared on reconnect; the executive switches the ChatGPT and the OpenRouter model, refuses a model
  not on its list or with nothing connected; the gateway passes only listed models and logs the change; a ChatGPT sign-in saved without a list gets one on start and the
  light model. The executive's instructions
  carry the date, time and time zone (`test_executive.py`). In headless Chrome, English and Korean: the list after connecting with the
  light model chosen, switching to another, the new return page with the face. The menu's map was drawn in headless Chrome in three
  states (all three powers up with one device cut, the audit down, the hub not reachable).
- The Mac mini install: `setup_mac.sh`, `companionctl.sh` (including `app-code`) and `check_install_mac.sh` against stand-ins for the
  macOS tools, with the real gateway answering the install check.

Not checked (needs a real Mac):

- The app itself on macOS beyond starting up (checked on macOS 27.2.1, `docs/VERIFICATION.md` 15.9): the menus, the web view, the
  connect page, the local network prompt when connecting to another Mac.
- That Finder shows the background, the window size and the icon places on this image (the `.DS_Store` follows dmgbuild's keys; only a real
  Finder can say), and that the icon names land on their gray plates (the plates cover about 6 pt above and below where the names
  should fall).
- The remove flow on a real Mac (WebKit data removal, moving the running app to the Trash).
- A real OpenRouter sign-in: the sign-in page, the return to `http://localhost:8090/ai/callback/...`, trading the code for a key, and
  Claude answering through OpenRouter's Messages endpoint with tools. The model name `anthropic/claude-haiku-5.5` is from OpenRouter's
  model list; if OpenRouter renames it, change `executive.openrouter_model`.
- A real ChatGPT sign-in: OpenAI's sign-in and consent pages, the return to `http://127.0.0.1:8090/ai/chatgpt/callback`, the token
  exchange, ID token keys, the model list's shape and order, and GPT answering through the Responses API with tools on a real plan.
  OpenAI's docs name the endpoints and fields but not every response shape (for example the JWKS address comes from OpenAI's
  OpenID configuration, and which model comes first). The Keychain item's length limit for `security -i` with a long refresh token.
- The menu bar squares (drawn with `NSImage lockFocus`), the menu with its map picture and colored squares (an `NSImageView` inside a
  menu item, the dark appearance), keeping the window's page alive while the window is closed (WebKit may slow a hidden page down),
  and the disk eject (`unmountAndEjectDeviceAtURL:error:`) on a real Mac.
- The real model lists: which models OpenAI lists for a given plan and in what order, OpenRouter's current Claude ids, and how well each
  model answers in Korean.
- WebKit (Safari's engine) drawing the page: only Chrome was used here.
- The gateway as a launchd service under `_companion_app` on real macOS.

## Limits

- No voice input exists in CompAnIon yet, so the history has no spoken commands; the "Voice" filter is there for when it does.
- Between another Mac and the Mac mini the page is plain HTTP on the router's LAN (see `deploy/macos/README.md` section 16).
- The app is notarized, the disk image around it is not. The notarization ticket is stapled to the app inside.
