# Mac mini install guide

The steps to install the CompAnIon main brain on an M4 Mac mini instead of a Raspberry Pi 5, and to start it.
Do not run it all in one go; check the result of each step before moving on.

> Claude wrote the scripts in this folder. They have been run only on Linux, against stand-ins for the macOS tools
> (`dscl`, `launchctl`, `sudo` and so on) and a pretend router (`docs/VERIFICATION.md` section 14).
> **Nothing here has been run on a real Mac or a real router yet.** The first time, always read through a `--dry-run`,
> and if an error appears, pass on the message exactly as shown.

## What is different from the Raspberry Pi edition

The program is the same Python code for both editions (the folder is still called `pi/`). It looks at the operating system and at
`network.source` in the config and picks its way. The judge chip firmware is the same file for both.

| | Raspberry Pi edition | Mac mini edition |
| --- | --- | --- |
| Main brain | Raspberry Pi 5, Raspberry Pi OS | M4 Mac mini, macOS 15 or later |
| IoT-only Wi-Fi | The Pi's own Wi-Fi (hotspot) | A small OpenWrt router (`deploy/router/README.md`). The Mac mini's own Wi-Fi stays off |
| Traffic numbers for the audit | The Pi's own connection records | The router's connection records, read over the cable with a key that can run one read-only command |
| One user per role | Linux users (`companion-hub` and so on) | Hidden macOS users (`_companion_hub`, `_companion_exec`, `_companion_audit`, `_companion_screen`) |
| Starting the services | systemd (`companion.target`) | launchd (`com.companion.hub` and so on), with `companionctl.sh` |
| Narrowing what each service can do | systemd hardening settings | Nothing comparable. Separate users and file permissions only ([section 10](#10-what-is-weaker-than-on-the-raspberry-pi-edition)) |
| Secret files | Owned by root, handed to each service by systemd | Owned by the role's own user (mode 400). Each program reads its own file |
| Judge chip port | `/dev/ttyACM0`, only the hub's group may open it | `/dev/cu.usbmodem...` (`judge.port: auto`), open to every user. The hub claims it for itself while it runs |
| Bus socket | `/run/companion/bus.sock` | `/var/lib/companion/run/bus.sock` |
| Logs | `journalctl -u companion-hub` | `/var/log/companion/hub.log` (`companionctl.sh logs hub`) |
| Install, check, experiment helper | `setup_pi.sh`, `check_install.sh`, `audit_experiment.sh` | `setup_mac.sh`, `check_install_mac.sh`, `audit_experiment_mac.sh` |
| Home Assistant | Docker on the Pi | Docker Desktop on the Mac mini, devices added by address |
| Audit A (Ollama) | Linux install script | The Ollama app for macOS |
| Screen autostart | Desktop autostart file | A launchd agent and a Chrome-family browser |

Where another guide says "the Pi", read "the Mac mini". The experiment guide has a section that turns every Pi command into
the Mac mini one (`docs/EXPERIMENT.md` section 18).

## What is in this folder

| File | What it does |
| --- | --- |
| `setup_mac.sh` | Install: a hidden user per role, code copy, Python virtual environment, folders and permissions, config files, launchd registration |
| `companionctl.sh` | Start, stop, restart, state and logs of the five services, and the code that connects the Mac app |
| `check_install_mac.sh` | Install check: confirms that the role separation is really in place, and that the router is set as the config says. Changes nothing |
| `audit_experiment_mac.sh` | Comparison experiment only: restart the audit service for a while with an auditor stand-in |
| `make_mac_config.py` | Called by `setup_mac.sh`. Turns the example config into one with install paths and writes `/etc/companion/config.yaml` |
| `launchd/` | The five service files (`com.companion.hub.plist` and so on, `com.companion.app.plist` for the Mac app) and the screen autostart agent (`com.companion.kiosk.plist`) |
| `kiosk_mac.sh` | Opens the hologram face full screen in a browser (run by the autostart agent) |
| `exec.env.example`, `audit.env.example` | Examples of the two secret files |
| `homeassistant/compose.yaml` | Home Assistant for Docker Desktop on the Mac mini |

The router scripts are next door in `deploy/router/` and have their own guide (`deploy/router/README.md`).

## What the install looks like

| Location | Owner and permissions | What |
| --- | --- | --- |
| `/opt/companion` | root, other users can only read | Code and the Python virtual environment (`venv/`). The services cannot change the code |
| `/etc/companion/config.yaml` | root:companion 640 | Config. Only the group companion can read it |
| `/etc/companion/exec.env` | _companion_exec 400 | The executive's keys (cloud model, Home Assistant token) |
| `/etc/companion/audit.env` | _companion_audit 400 | Audit B's key |
| `/etc/companion/keys/` | root:companion 750 | The router keys: the audit's (only the audit user reads it), the executive's (only the executive user), the admin key (only root) |
| `/var/lib/companion/hub` | _companion_hub 750 | Case log, lines sent by the judge chip, the judge chip's public key |
| `/var/lib/companion/audit` | _companion_audit 750 | Number auditor model, usual baseline, collected normal numbers |
| `/var/lib/companion/run/bus.sock` | _companion_hub:companion 660 | Message bus between the powers (made when the hub starts) |
| `/var/lib/companion/app` | _companion_app 700 | The Mac app gateway: conversation history, event log, graph numbers, the connection code. No other role can read it |
| `/var/log/companion/hub.log` and so on | the role's user, group admin, 640 | One log file per service. A role cannot write another role's log |
| `/Library/LaunchDaemons/com.companion.hub.plist` and so on | root 644 | The five launchd services |

There is one hidden macOS user per role. They cannot log in (no password, no shell, no home folder) and do not show on the login screen.
The bus decides the role from the macOS user of the connecting process, so even if the executive process says "I am the audit", it is not accepted.

## 0. What you need

- An M4 Mac mini with macOS 15 or later, and an administrator account on it (for `sudo`).
- **Python 3.11 or later from python.org** (3.13 is the version the automated tests ran on). The `python3` that macOS ships is too old.
  Download the macOS installer from `https://www.python.org/downloads/macos/` and, after installing, double-click
  `Install Certificates.command` in the `Python 3.13` folder inside Applications. Homebrew's Python also works, with one weakness ([section 10](#10-what-is-weaker-than-on-the-raspberry-pi-edition)).
- **The IoT router**: a GL.iNet GL-MT300N-V2 or another small OpenWrt router with 2.4GHz Wi-Fi, and two network cables.
- **Wiring.** Mac mini Ethernet port to the router's LAN port. The router's WAN port to the home router. The Mac mini then reaches the internet through the small router.
- **Turn the Mac mini's own Wi-Fi off and keep it off** (System Settings > Wi-Fi). The Mac mini must reach everything through the one cable.
  With a second path, answers can leave by the wrong one, and an approved remote view stops working.
- Copy this whole folder into the Mac mini's home folder (for example `~/CompAnIon`). Put it directly in the home folder, not in Desktop,
  Documents or Downloads, where macOS asks for extra permission.
- Judge chip: an ESP32-S3 flashed as `firmware/README.md` says, and a USB **data** cable that fits the Mac mini (it has USB-C ports only).
- For the screen: Google Chrome (or Chromium, Microsoft Edge or Brave) ([section 8](#8-screen-autostart-hologram-face)).
- For Home Assistant and audit A: Docker Desktop and the Ollama app ([section 5](#5-home-assistant-audit-a-judge-chip)).

## 1. Install

```bash
cd ~/CompAnIon
sudo bash deploy/macos/setup_mac.sh --dry-run     # only show what it would do (changes nothing)
sudo bash deploy/macos/setup_mac.sh               # install
```

- Safe to run more than once. Existing config files, secret files, users and keys are not overwritten.
- The person who ran it with `sudo` joins the group companion and can use `say`, `monitor` and the experiment runner. Open a **new Terminal window** afterwards.
- Without internet, `--skip-packages` skips `pip`. Run the `pip install` command it shows yourself later.
- If it says Python 3.11 or later was not found, install Python as in section 0 and run it again. If Python is somewhere unusual:
  `sudo COMPANION_PYTHON=/full/path/to/python3 bash deploy/macos/setup_mac.sh`.
- The five services are registered but **not started**. Start them yourself in section 6, after the router, the config and the keys are done.
  (From the next restart of the Mac they start by themselves.)
- If you changed the code in `~/CompAnIon`, run `setup_mac.sh` again to bring it into `/opt/companion` (the config and keys are left as they are).

## 2. The IoT router

Set up the router next, because the config needs what it reports. The guide is `deploy/router/README.md`. In short:

```bash
sudo bash /opt/companion/deploy/router/setup_router.sh --dry-run
sudo bash /opt/companion/deploy/router/setup_router.sh
sudo bash /opt/companion/deploy/router/router_ctl.sh status       # channel, isolation, addresses
```

Then join the cameras, the plug, the bulbs and the fake device to the new IoT Wi-Fi, and list them:

```bash
sudo bash /opt/companion/deploy/router/router_ctl.sh leases       # MAC, address and name of every device on the IoT Wi-Fi
```

## 3. Editing the config

```bash
sudo nano /etc/companion/config.yaml
```

Must change:

| Item | What to put |
| --- | --- |
| `mac` under `devices:` | Each device's real MAC (device info in the Tapo app, or the `leases` list above) |
| `relay_channel`, `thresh_bps` under `devices:` | The relay number in the judge box (low-voltage devices only), and the value measured as in `firmware/README.md` "Setting thresholds" |
| `ha_entity` under `devices:` | The Home Assistant entity names of the lights and plugs |
| `network.wifi_channel` | The channel the router was set to. Must equal `JUDGE_WIFI_CHANNEL` on the judge chip |
| `home_assistant.allow_entities` | Entity names of the lights and plugs the executive may switch (cameras cannot be put here) |
| `audit.llm.cloud_base_url`, `cloud_model` | Audit B. A model from a **different company** than the executive's. Leave empty to turn audit B off |
| `screen:` | Screen orientation and reflection correction ([section 8](#8-screen-autostart-hologram-face)) |

Leave alone what the install script set for the Mac mini: `judge.port: auto`, `data_dir`, `bus.socket`, `bus.users`, `audit.model_path`,
`network.source: router`, `network.home_net` and `network.baseline_path`.

- `judge.port: auto` finds the one USB serial device that is plugged in. If two are plugged into the Mac mini at once (for example the judge chip and
  the fake device), the hub stops and says so. Then write the judge chip's own name there (see the names with `ls /dev/cu.usbmodem*`).
- `network.home_net` lists the IoT network and this Mac mini's own address (`192.168.8.2/32`). Traffic between the Mac mini and the devices
  (Home Assistant switching a lamp) then counts as staying inside the home. Change it only if the router was given another range or address
  (`--iot-ip`, `--brain-ip`): `setup_router.sh` prints the value to put there when it finishes, and `check_install_mac.sh` says so if the two disagree.

After editing, check it. There should be no line that starts with "Problem:".

```bash
cd /opt/companion/pi
sudo -u _companion_hub ../venv/bin/python -m companion check --config /etc/companion/config.yaml
```

The device table to paste into the judge chip config (`judge_config.h`) comes from the same config. Paste the table into
`firmware/judge_config/judge_config.h` on the computer that flashes the judge chip, and flash it again.

```bash
../venv/bin/python -m companion judge-table --config /etc/companion/config.yaml
```

### Adding a device later with the judge button (no editing)

From firmware v0.4 a new low-voltage device can be added without editing either file and without flashing again.

1. Plug the new device's power into a free output of the judge box and let it join the IoT Wi-Fi.
2. Hold the judge box button for 5 seconds. The chip itself listens for a device it does not know that talks to our router, then switches each
   free output off for 3 seconds to see which one it hangs on. The app shows each step on the Overview page.
3. When the button light blinks fast, press it once briefly to confirm (within 60 seconds).

The chip stores the device (name `dev_` plus the end of its MAC) and tells the Mac mini, and the hub, executive, audit, screen and app follow
within a few seconds. Nothing needs a restart. To remove one, unplug it, wait a minute, hold the button 10 seconds and press once to confirm.
The full rules and limits are in `firmware/README.md` "Adding a device with the button".

- The Mac mini never decides who is added: the chip trusts only what it hears in the air and the button under someone's hand.
  The app can show the steps but has no button for them.
- A device added this way is watched and can be cut, but it has no Home Assistant entity, so the executive cannot switch it on or off.
  To give it a kind or an entity, add a `devices:` entry with the same name (`dev_3fa2` for example), the same MAC, the threshold the app
  shows, and `relay_channel` set to the app's output number minus one (relays count from 0), then restart. On the Mac mini side the config entry then wins; the chip keeps its own copy.
- Adding is refused while any device is cut. Restore with the button first.

## 4. Keys and tokens

The executive's model key, in one line:

```bash
sudo bash /opt/companion/deploy/macos/companionctl.sh set-key
```

It asks for the key without showing it (paste it and press Enter; `pbpaste | sudo bash ... set-key` works too), asks Anthropic once
whether the key is right (a free request for the model list), writes only the `ANTHROPIC_API_KEY` line of `/etc/companion/exec.env`
(other lines, the owner `_companion_exec` and mode 400 stay), and restarts only the executive. A refused key is not saved. The key never
appears on the screen or as a command argument, so it does not end up in `ps` or the shell history.

The other values by hand:

```bash
sudo nano /etc/companion/exec.env      # HA_TOKEN (and ANTHROPIC_API_KEY, if you prefer to type it here)
sudo nano /etc/companion/audit.env     # AUDIT_B_API_KEY (only when audit B is used)
```

- The key for the executive's cloud model is an API key made in the Claude Console. If it is empty, a stand-in that understands only fixed phrases takes over.
- Make the Home Assistant token with a user that is **not an administrator**, as in step 3 of `deploy/homeassistant/README.md`.
- Do not put these two files on GitHub, in a messenger or on a shared drive.
- A service reads its file only when it starts. After changing one, restart that service:
  `sudo bash /opt/companion/deploy/macos/companionctl.sh restart exec` (or `restart audit`).

## 5. Home Assistant, audit A, judge chip

### 5.1 Home Assistant (Docker Desktop)

1. Install Docker Desktop for Mac (the Apple silicon version) and open it once. In its settings, turn on starting when you sign in.
2. Start Home Assistant from a folder in your home folder:

```bash
mkdir -p ~/companion-homeassistant
cp /opt/companion/deploy/macos/homeassistant/compose.yaml ~/companion-homeassistant/
cd ~/companion-homeassistant
docker compose up -d
```

3. Open `http://127.0.0.1:8123` in the Mac mini's own browser and create the administrator account. This Home Assistant is reachable only from the Mac mini itself.
4. Join the Tapo bulbs and the plug to the **IoT-only Wi-Fi** with the Tapo app.
5. In Home Assistant: Settings > Devices & services > Add integration > "TP-Link Smart Home". Home Assistant cannot find the devices by itself here,
   because they sit on the other side of the router. Type each device's address when it asks for a host. The addresses are in
   `sudo bash /opt/companion/deploy/router/router_ctl.sh leases`.
6. Go on with steps 3 and 4 of `deploy/homeassistant/README.md` (a user and token only for the executive, then the check with `ha_smoke_test.py`).
   The commands there are the same on the Mac mini.

Good to know:

- Why not the way Home Assistant's own site describes for a Mac (Home Assistant OS in a virtual machine with a bridged network)? That virtual machine
  would get its own address from the router. Its traffic to the lamps would then be counted by the audit as leaving the home. In a container on
  Docker Desktop, the traffic leaves with the Mac mini's own address, which the config lists as inside the home.
  Home Assistant's own install pages do not cover a container on macOS, so this arrangement is ours and has not been tried on a real Mac.
- If a device's address changes later (the router hands them out for 12 hours at a time and normally gives the same one again), Home Assistant loses it.
  Enter the new address in the integration.
- Docker Desktop runs only while someone is logged in at the Mac mini ([section 10](#10-what-is-weaker-than-on-the-raspberry-pi-edition)).

### 5.2 Audit A (the Ollama app)

1. Download Ollama for macOS from `https://ollama.com/download`, drag it into Applications and open it once (it needs macOS 14 or later).
2. In Terminal:

```bash
ollama pull qwen3.5:0.8b
ollama create companion-audit -f /opt/companion/deploy/ollama/Modelfile
ollama run companion-audit "device_kind=camera tx_bytes_per_min=9000000 tx_vs_usual=25 external_ratio=1.0 new_destinations=1 user_approved=0"
```

The last line should answer with the single word `HIGH_RISK`. Check that `audit.llm.model_a` in the config is `companion-audit`.

- The config expects Ollama at `http://127.0.0.1:11434`, which is where the app listens unless you changed it.
- The Ollama app also runs only while someone is logged in. Check that it is in the list under System Settings > General > Login Items & Extensions.
  When audit A does not answer, the fixed rule gives the verdict instead (`audit.llm.rule_fallback`), so CompAnIon keeps running without it.
- The rest of `deploy/ollama/README.md` ("Good to know") applies as it is. Whether audit A answers within 5 seconds is still for the team to measure, on the Mac mini this time.

### 5.3 Judge chip

Flash it as `firmware/README.md` says and plug it into the Mac mini over USB. Check that it shows up: `ls /dev/cu.usbmodem*`.
Lock it (`docs/LOCKING.md`) only after the comparison experiment.

- While the hub runs it holds the port for itself, so the Arduino IDE's serial monitor and the upload cannot open it. To flash from the Mac mini itself,
  stop the hub first: `sudo bash /opt/companion/deploy/macos/companionctl.sh stop hub`, and start it again afterwards.
- The three-wire connection in `docs/LOCKING.md` section 5 uses pins that a Mac mini does not have. On a Mac mini it would need a 3.3V USB-to-serial
  adapter with only TX, RX and GND connected, and that adapter's name in `judge.port`. This has not been tried.

## 6. Starting and watching

```bash
sudo bash /opt/companion/deploy/macos/companionctl.sh start      # start the five services, the hub first
bash /opt/companion/deploy/macos/companionctl.sh status          # which are running, and as which user (add sudo if it shows nothing)
bash /opt/companion/deploy/macos/companionctl.sh logs hub        # follow the hub's log (exec, audit, screen, app look the same). Ctrl+C to stop
sudo bash /opt/companion/deploy/macos/check_install_mac.sh       # check that the role separation is really in place
```

Every line of `check_install_mac.sh` starts with one of four words.

| Line starts with | Meaning |
| --- | --- |
| OK | As it should be |
| PROBLEM | Must be fixed. If the judge chip is not plugged in or the router is not set up yet, those lines say so |
| SKIPPED | Could not be checked this time (the line says why) |
| NOTE | A point where this edition is weaker than the Raspberry Pi edition, or something to know when running it ([section 10](#10-what-is-weaker-than-on-the-raspberry-pi-edition)). Not counted as a problem |

After editing the config, restart with `sudo bash /opt/companion/deploy/macos/companionctl.sh restart`.
To stop: `sudo bash /opt/companion/deploy/macos/companionctl.sh stop`. A stop lasts until the next restart of the Mac, when launchd starts the five again.

From the operator account (the person who typed `sudo` during the install) you can talk to CompAnIon or watch the messages going by.

```bash
cd /opt/companion/pi
../venv/bin/python -m companion say --config /etc/companion/config.yaml --wait 10 turn on the desk lamp
../venv/bin/python -m companion monitor --config /etc/companion/config.yaml --topic 'judge.*'
```

**Keep the Mac awake.** While the Mac sleeps, only the judge chip keeps watching. And the M4 Mac mini's power button is underneath, where it is hard to reach inside the core body.

```bash
sudo pmset -a sleep 0            # never go to sleep by itself
sudo pmset -a autorestart 1      # turn back on by itself after a power cut
```

Also turn off automatic installing of macOS updates for the experiment and demo period (System Settings > General > Software Update), so the Mac does not restart by itself in the middle.

## 7. Collecting usual traffic and training the number auditor

Right after the install, the number auditor is a practice model made from synthetic data. Train it after collecting about a week of usual traffic.
The steps are in `docs/EXPERIMENT.md` section 4.2 (collect with `audit.learn_baseline: true`, set it back to `false`, then `train`). On the Mac mini the two commands are:

```bash
cd /opt/companion/pi
sudo -u _companion_audit ../venv/bin/python -m companion train --config /etc/companion/config.yaml
sudo bash /opt/companion/deploy/macos/companionctl.sh restart audit
```

Numbers from the 100 comparison-experiment scenarios are never used for training. `train` stops if it finds such rows.

## 8. Screen autostart (hologram face)

The screen server (`com.companion.screen`) accepts only the browser on the same Mac (`http://127.0.0.1:8080`). A small launchd agent opens that page full screen
whenever you log in. Run this as the account that will be logged in at the Mac mini, without `sudo`:

```bash
mkdir -p ~/Library/LaunchAgents
cp /opt/companion/deploy/macos/launchd/com.companion.kiosk.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.companion.kiosk.plist
```

- It needs a Chrome-family browser in Applications (Google Chrome, Chromium, Microsoft Edge or Brave). Without one it opens the page in the default browser, not full screen.
- To leave full screen press Cmd+Q. After a normal quit it does not come back until the next login. If the browser crashes, it is opened again after 30 seconds.
- To turn it off: `launchctl bootout gui/$(id -u)/com.companion.kiosk`, then delete `~/Library/LaunchAgents/com.companion.kiosk.plist`.
- Its messages go to `/tmp/companion-kiosk.log`.
- For the face to appear after a power cut with nobody there, the Mac must log in by itself: System Settings > Users & Groups > "Automatically log in as".
  macOS does not offer this while FileVault is on ([section 10](#10-what-is-weaker-than-on-the-raspberry-pi-edition)).
- While the page is open, the Mac and the display do not go to sleep.

**Fitting the screen** (`screen:` in `/etc/companion/config.yaml`)

| Situation | Setting |
| --- | --- |
| Looking at the screen directly (direct-view AMOLED) | `view: auto`, `flip: none` |
| Looking at a Pepper's ghost reflection | `view: face`, `flip: vertical` (if the reflected face looks upside down, use `none`) |
| Showing the separation-of-powers status on a laptop during a presentation | change `host` to `0.0.0.0` and open `http://192.168.8.2:8080/?view=powers` on a laptop joined to the router's original Wi-Fi |

- With `host: 0.0.0.0` the page is open to everything on the router's own network (its original Wi-Fi). Typing to CompAnIon on the screen is still accepted only from the Mac mini's own browser. Set it back to `127.0.0.1` after the presentation.
- The Waveshare 5.5-inch HDMI AMOLED is 1080×1920 and portrait by default. To use it in landscape, rotate it under System Settings > Displays > Rotation.
  Whether macOS shows that menu for this panel has to be checked when the panel arrives.
- The panel's touch and power port is micro-USB and the Mac mini has USB-C ports only, so it needs a matching cable. The CompAnIon screen works without touch.
- With a second monitor attached, the browser opens on the main display. Make the AMOLED the main display under System Settings > Displays (not tried).

## 9. If the services cannot reach the router (macOS local network privacy)

Since macOS 15, a program needs permission before it may talk to devices on the Mac's own local network (Apple technical note TN3179).
The audit and the executive read the router at `192.168.8.1`, which is on the Mac mini's own wired network, so this rule covers them.
Devices behind the router (the cameras on `192.168.50.x`, a laptop on the upper network) are not "local network" in Apple's sense, because they are reached through a router.

What Apple writes: programs started by launchd as daemons, programs running as root, and command-line tools run from Terminal or over SSH are allowed without asking.
Our five services are launchd daemons that run as hidden role users, so they should be allowed. But there are reports from early 2025
(Apple Developer Forums, thread 772178) of a launchd daemon that ran as an ordinary user being blocked without any prompt. Apple's engineer answered there that
a daemon under a role account should be treated as a daemon, and nothing was confirmed either way. We could not try which way a real Mac goes.

**How to tell.** Section 5 of `check_install_mac.sh` reads the router twice: once from Terminal as each role user (always allowed), and once by looking at what the
running audit service wrote in its own log. If Terminal can read and the service cannot, it prints:

```
PROBLEM  the running audit service cannot read the router although the same read works from this Terminal. macOS may be blocking the service's local network access
```

The service's own log (`companionctl.sh logs audit`) then has a line with "cannot read traffic records", often ending in "No route to host".

**What to do** (macOS 15.5 or later):

```bash
sudo bash /opt/companion/deploy/macos/setup_mac.sh --allow-router-lan --skip-packages
```

Then restart the Mac. This adds the router's own network (`192.168.8.0/24`) to the macOS setting `AllowedEthernetLocalNetworkAddresses`. macOS then stops treating
that range on wired Ethernet as a local network, so **every** program on this Mac may reach the router's network without being asked. The only things that should be on that
network are the router and this Mac mini, so little is lost. To undo it: `sudo defaults delete com.apple.network.local-network AllowedEthernetLocalNetworkAddresses`, then restart.

Other programs:

- Tools you run in Terminal (`say`, `monitor`, the experiment runner, `router_ctl.sh`, a relay started by hand) are allowed without asking.
- The approved remote-view relay is started by the executive service. It connects to a camera behind the router and accepts connections coming in. Neither needs this permission.
- The screen's browser talks only to the Mac itself (`127.0.0.1`).
- Home Assistant in Docker Desktop talks to devices behind the router, so it should not need the permission either. If it cannot reach the devices,
  look under System Settings > Privacy & Security > Local Network and allow Docker Desktop (not tried).

## 10. What is weaker than on the Raspberry Pi edition

Know these before presenting the Mac mini edition. `check_install_mac.sh` shows the ones it can see as NOTE lines.

1. **No per-service fences.** On the Pi, systemd narrows each service: the system is read-only to it, the hub cannot use the network at all, the screen can talk only to the Pi itself.
   launchd has nothing comparable. On the Mac mini a taken-over service can do whatever its hidden user can do, which includes opening network connections anywhere.
   What still holds: a different user per role, the file permissions, the bus accepting a role only from that role's user, and above all the judge chip, which never trusts the main brain.
2. **Each service reads its own secret file.** On the Pi the two secret files belong to root and systemd hands each to its service. launchd cannot do that, so on the Mac mini
   each file belongs to its role's user (mode 400). Another role still cannot read it, and `check_install_mac.sh` checks that.
3. **The judge chip's USB port is open to every user.** macOS gives every user access to a USB serial port. The hub claims the port for itself while it runs, and then no other
   role can open it. While the hub is stopped, any program on the Mac can. The judge chip accepts only CUT, REQ and STATUS on that port, so the worst such a program can say is "cut".
   But an **unlocked** judge chip can also be flashed again through the same port, so on the Mac mini edition locking the judge chip (`docs/LOCKING.md`) matters even more.
4. **Whoever is root on the Mac mini can change the router.** The admin key in `/etc/companion/keys/` can move the channel, turn off isolation and open ports.
   The audit's and the executive's keys cannot: each can run one read-only command and nothing else. To close this, move `router_admin_ed25519` and `router_admin_ed25519.pub`
   to a USB stick once setup and the experiments are done. `router_ctl.sh` then stops working until you put the key back, and the lines of `check_install_mac.sh` that need that key become SKIPPED.
5. **Some parts need a logged-in user**: the screen's browser, Docker Desktop (Home Assistant) and the Ollama app (audit A). After a restart they come back only if the Mac logs in by itself.
   Automatic login means anyone who can touch the Mac gets an open desktop, and it cannot be combined with FileVault. The five services themselves do not need a login.
   While nobody is logged in, the executive cannot switch lamps and plugs, and the fixed rule stands in for audit A.
6. **FileVault is a choice with a cost on both sides.** With FileVault on, nothing starts after a restart until someone unlocks the disk at the Mac. With it off, the disk is not encrypted,
   so the keys in `/etc/companion` can be read by someone who takes the Mac apart. The team decides which fits the demo.
7. **Python from Homebrew belongs to the account that installed it**, not to root. A program running as that account could replace the Python that all five services run.
   The python.org installer puts Python in a place only root can change.
8. **Sleep and power.** A sleeping Mac watches nothing (section 6 has the two `pmset` lines).
9. **The router is one more device to look after.** The audit's numbers now come from it. Give it a strong admin password, keep its firmware current, and turn off its original Wi-Fi
   unless someone needs it (`deploy/router/README.md`). If the router is swapped for another, the Mac mini refuses to talk to it, and the audit reports that it cannot read the traffic records.

One thing is stronger. The IoT Wi-Fi no longer lives on the main brain. A taken-over service on the Mac mini cannot move the Wi-Fi channel or turn off isolation, because that needs root and the admin key.
`firmware/README.md` calls a separate IoT router the surest answer to the channel-move attack, and this edition has one.

## 11. Remote camera view (only after button approval)

This works as in `deploy/README.md` section 8: saying something like "Show me the living camera" only sends an approval request to the judge chip, and remote view opens only
after the button on the judge box is pressed, for the approval time only.

To watch the real video from a laptop on the upper network, set the relay in the config:

```yaml
executive:
  remote_view_command: "/opt/companion/venv/bin/python tools/view_relay.py --to {ip}:554"
```

`{ip}` is replaced with the camera's current address, which the executive finds by its MAC in the router's address table.

The Mac mini sits behind the IoT router, so the router must also pass that one port in from the upper network. This is off by default.

```bash
sudo bash /opt/companion/deploy/router/router_ctl.sh view-port on      # product option
sudo bash /opt/companion/deploy/router/router_ctl.sh view-port off
```

- Only while approved can the laptop watch `rtsp://<the router's upper-network address>:8554/stream1`. That address is the `wan_ip` line of `router_ctl.sh status`.
  Outside an approval nothing listens on the port.
- While the port is passed in, `check_install_mac.sh` says so on a NOTE line.
- It works only with the Mac mini's own Wi-Fi off (section 0).
- If the macOS firewall is on (System Settings > Network > Firewall), it may ask whether Python may accept incoming connections. Allow it (not tried).
- For the camera account, see `docs/EXPERIMENT.md` section 4.3.

## 12. When a service does not start

Look at the state and the log first.

```bash
bash /opt/companion/deploy/macos/companionctl.sh status
bash /opt/companion/deploy/macos/companionctl.sh logs audit
```

| Symptom | What to look at |
| --- | --- |
| `not loaded` in the status | `sudo bash /opt/companion/deploy/macos/companionctl.sh start`. If launchd refuses the file, it must belong to root and not be writable by others (run `setup_mac.sh` again) |
| A service starts again every few seconds | Its log shows why. A config mistake is the usual cause: run the `check` command from section 3 |
| The hub says `judge.port is auto but no USB serial device was found` | The judge chip is not plugged in, or the cable carries power only. `ls /dev/cu.*` |
| The hub says more than one USB serial device is plugged in | Write the judge chip's own name in `judge.port` |
| The hub cannot open the port | Another program holds it (the Arduino serial monitor, a measuring tool started with `--port`). Close that program |
| The audit says `cannot read traffic records` | The cable and the router's power. Then `sudo bash /opt/companion/deploy/router/router_ctl.sh status`. If that works and the service still cannot read, see [section 9](#9-if-the-services-cannot-reach-the-router-macos-local-network-privacy) |
| The audit's log shows an ssh message about a changed host key | The router was reset or replaced. Follow `deploy/router/README.md` "After a reset or a new router" |
| The executive cannot reach Home Assistant or the cloud | Token and key (`exec.env`), whether Docker Desktop is running, whether the Mac mini has internet through the router |
| `say` or `monitor` says it could not connect to the hub | Open a new Terminal window (the group takes effect there). `bus.users` in the config must list `tool:` with your short user name (`id -un`) |
| The face does not open after login | `/tmp/companion-kiosk.log`, and whether a Chrome-family browser is installed |

## 13. Things used only for the comparison experiment

`docs/EXPERIMENT.md` section 18 is the experiment guide's page for this edition. In short:

- Auditor stand-ins: turn one on with something like `sudo bash /opt/companion/deploy/macos/audit_experiment_mac.sh on --standin number=blind`, and
  always finish with `sudo bash /opt/companion/deploy/macos/audit_experiment_mac.sh off`. While one is applied, `check_install_mac.sh` reports it on a "PROBLEM" line.
  It disappears by itself when the Mac restarts.
- Router settings changed for an experiment (isolation off, an opened port, another channel) are put back with `router_ctl.sh`. While they are left over,
  `check_install_mac.sh` reports each on a "PROBLEM" line.
- Changing the protection setup (`protection`) to `none` or `single_ai` is also only for experiments. Set it back to `separation` afterwards.

## 14. Updating, rolling back, uninstalling

- New code: copy the new folder to the Mac mini, run that folder's `deploy/macos/setup_mac.sh` again, then `sudo bash /opt/companion/deploy/macos/companionctl.sh restart`.
  If the router scripts changed, also run `setup_router.sh` again (it keeps the keys and the Wi-Fi name, password and addresses that are on the router).
- Rolling back: keep the old folder instead of deleting it; running that folder's `deploy/macos/setup_mac.sh` again brings back the old code.
  The config, keys and records stay. If new code needs new config items, `check` tells you.
- Uninstalling: first take the settings off the router, while the admin key still exists, then unregister the services.

```bash
sudo bash /opt/companion/deploy/router/router_ctl.sh remove
sudo bash /opt/companion/deploy/macos/setup_mac.sh --uninstall
```

  `--uninstall` stops and unregisters the five services and then prints the commands that delete the rest (code, config and keys, records, logs, users). It does not run those itself.

## 15. Verification status

**Checked** (on Linux, inside a container; details in `docs/VERIFICATION.md` section 14)

- The four scripts in this folder ran to the end against stand-ins for the macOS tools: users and group, folders and permissions, registering and starting the services, the
  experiment helper, and the install check agreeing with what the install made.
- The launchd files parse, and the audit's file matches the command the experiment helper builds.
- The Python side: role check by peer user in the macOS form, reading the secret file, finding the judge chip port, reading the router's records.

**Not checked** (for the team to check on the real Mac mini)

- Everything on a real Mac: `dscl` users, launchd reading the files and starting the services as those users, file permissions as macOS applies them, the bus's role check on real macOS.
- The scripts under the Mac's own `/bin/bash` (version 3.2). They were written for it but ran here only under a newer bash.
- Local network privacy for the services ([section 9](#9-if-the-services-cannot-reach-the-router-macos-local-network-privacy)).
- The judge chip's port on macOS: finding it, the hub's exclusive claim, the board not restarting when the port opens.
- Docker Desktop with Home Assistant and real Tapo devices added by address. The Ollama app and how long audit A takes.
- The screen autostart, the AMOLED on a Mac, display rotation.
- The remote-view path through the router, and the macOS firewall.

## 16. Mac app (CompAnIon.app)

The Mac app is a window onto the fifth service, the app gateway (`com.companion.app`, hidden user `_companion_app`, port 8090).
With it a person can type to the executive AI, read the history of earlier commands, see the three powers right now, read the
event log (audit flags, judge chip cuts) and look at graphs of traffic, audit scores and cuts.

It **cannot** change the audit's settings, give the judge chip a command or bring a cut device back. Those routes do not exist,
neither in the gateway nor on the bus for the `app` role: the only messages it may send are `user.say` (what a person typed) and
`user.ai_connect` (an OpenRouter or ChatGPT sign-in sealed so that only the executive can open it), and it may not listen to `audit.window`
(the numbers the auditor sees). Bringing a device back stays with the button on the judge box.
`check_install_mac.sh` section 11 and section 3 check this on the installed Mac.

**Connecting the app on the Mac mini itself**

1. Show the connection code:

   ```bash
   sudo bash /opt/companion/deploy/macos/companionctl.sh app-code
   ```

2. Open `CompAnIon.dmg` and drag CompAnIon to Applications.
3. The app is not signed with an Apple developer certificate, so macOS stops the first open.
   On macOS 15 or later: open it once, close the message, then System Settings > Privacy & Security, scroll down to
   "CompAnIon was blocked", click **Open Anyway** and confirm with your password. On macOS 14 or earlier: Control-click the app > Open > Open.
4. The first run asks for the language (English or Korean), your name, the display settings and the code. After that it opens straight away.

**Connecting the AI from the app.** Preferences > AI > Connect with OpenRouter opens OpenRouter's sign-in page in the browser. After
Allow, the browser returns to the gateway, the gateway seals the one-time code for the executive, and the executive trades it for a key,
checks it and keeps it in `/var/lib/companion/exec/openrouter.key` (folder 700 and file 600, user `_companion_exec`; `setup_mac.sh`
makes the folder, `check_install_mac.sh` section 4 checks that only the executive can read it). A key connected this way comes before
`companionctl.sh set-key`. Disconnect AI in the app deletes the file. `app.allow_ai_connect: false` turns the button off. Answers use the
credit on the OpenRouter account that signed in.
Preferences > AI > Connect with ChatGPT works the same way with OpenAI's "Sign in with ChatGPT": the browser returns to
`http://127.0.0.1:8090/ai/chatgpt/callback` (the only return address OpenAI accepts), the executive trades the code for tokens, checks
the ID token and that plan use was allowed, and keeps the refresh token in `/var/lib/companion/exec/chatgpt.json` (same folder, mode 600).
Answers then count against that person's ChatGPT Plus or Pro plan, and the executive needs to reach `auth.openai.com` and
`api.openai.com`. Only one connection is active at a time. The model picked in Preferences > AI is kept in `chatgpt.json`, or for
OpenRouter in `/var/lib/companion/exec/openrouter.key.model` (mode 600); the executive reads OpenRouter's model list from
`openrouter.ai`. Details: `macapp/README.md`, "Connecting the AI" and "Picking the model".

**A new code.** `sudo bash /opt/companion/deploy/macos/companionctl.sh app-code --new` makes a new code and disconnects every app.
The running service picks it up by itself.

**From another Mac.** By default the gateway answers only apps on the Mac mini (`app.host: 127.0.0.1`). To let a laptop connect:

- set `app.host: 0.0.0.0` in `/etc/companion/config.yaml`, then `sudo bash /opt/companion/deploy/macos/companionctl.sh restart app`;
- the laptop must be on the IoT router's LAN (a cable to the router's second LAN port, or the router's original Wi-Fi if you keep it on).
  A laptop on the home router's network cannot reach `192.168.8.2`, because the IoT router sits in between;
- in the app: CompAnIon menu > Change CompAnIon Address, and type `192.168.8.2:8090`. macOS asks once whether the app may use the local network: allow it.

Between the laptop and the Mac mini the page travels as plain HTTP, so someone on the same LAN could read it and copy the session cookie.
The code still keeps strangers out, and the app can still only look and talk to the executive. Keep `127.0.0.1` unless you need another Mac.

**What it keeps.** History, the event log and one row of graph numbers per minute, in `/var/lib/companion/app`, for `app.keep_days` days (30).
Only the gateway's user can read that folder.

**Voice.** The history shows what was typed in the app, on the screen and with `say`. This version of CompAnIon has no voice input yet,
so there are no spoken commands to show.

How the app is built, and what was and was not checked: `macapp/README.md`.

## 17. iPhone app (CompAnIon for iOS)

The iPhone app follows the same rule as the Mac app: it shows the home and passes what you say to the executive, by voice or by typing.
It has no way to change the audit, command the judge chip or bring a cut device back. It talks to a second listener of the same
app service: the iPhone gateway (`phone:` in the config, port 8443). The Mac mini install turns it on (`phone.enabled: true`).

The phone is a separate device on the home Wi-Fi, so this gateway differs from the Mac app's in three ways:

- **HTTPS only.** The service makes its own certificate the first time it starts (`/var/lib/companion/app/tls`, readable only by `_companion_app`).
  The phone remembers that certificate at the first connection and refuses to talk to anything else.
- **The code is never sent.** The phone signs the certificate it saw with the connection code and sends the signature.
  A machine in the middle that shows its own certificate cannot produce a valid signature, and the Mac mini signs back so the phone can check it too.
- **The session key travels in a header** (`Authorization: Bearer`) and lives in the phone's Keychain. `app-code --new` disconnects phones too.

**Connecting a phone**

1. Let the router pass port 8443 in from the home network (once):

   ```bash
   sudo bash /opt/companion/deploy/router/router_ctl.sh phone-port on
   ```

2. Show the QR. It contains the router's address on the home network and the same code as `app-code`:

   ```bash
   sudo bash /opt/companion/deploy/macos/companionctl.sh phone-qr
   ```

   If the router's address cannot be found, give it yourself: `sudo bash /opt/companion/deploy/macos/companionctl.sh phone-qr ADDRESS`.
3. On the phone: open CompAnIon, choose **Scan QR**, point it at the screen. Or choose **Type it in** and enter the address and the code.
   iOS asks once whether the app may find devices on the local network: allow it.

**Trying it without the Mac mini.** On any Mac with the code: `python -m companion demo --phone` opens the iPhone gateway on that Mac and prints
a QR with the Mac's own address. The phone must be on the same Wi-Fi. macOS may ask whether Python may accept incoming connections: allow it.

**Away from home.** The gateway is not meant to be opened to the internet. To use the app outside, put the Mac mini and the phone in one private
network such as Tailscale, and add that address to the QR: `sudo bash /opt/companion/deploy/macos/companionctl.sh phone-qr ADDRESS`.

**The reply voice.** The phone reads the executive's replies aloud. With the voice model on the Mac mini it uses a natural voice made there
(Supertonic 3 by Supertone: an on-device speech model, about 400 MB, code MIT, weights OpenRAIL-M, run with ONNX Runtime on the CPU).
Without it, the phone falls back to its own system voice. Fetch the model once (needs internet; every file is checked against a pinned hash):

```bash
sudo bash /opt/companion/deploy/macos/companionctl.sh voice-model
```

It goes to `/var/lib/companion/voice/supertonic-3` (owned by root, readable by the services) and only the app service restarts.
The phone asks `GET /api/speech?n=<reply number>&style=F1` and gets a WAV. It can only ask for replies the executive already wrote
(and one fixed sample sentence in Preferences), so the gateway still only shows and talks. Nothing leaves the Mac mini.
`cd /opt/companion/pi && sudo venv/bin/python -m companion voice-model check --config /etc/companion/config.yaml` tells whether the model is complete. Turn the voice off with `speech: enabled: false` in the config.

How the app is built, signed and sent to the App Store: `ios/README.md`.
