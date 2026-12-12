# CompAnIon code (2026-12-11, Mac mini edition with the Mac app)

CompAnIon is a main brain that manages every IoT device in the home from one place. Its central claim is a **separation-of-powers security structure**.
Even if the executive AI that runs the home is hacked or tricked, separate audit and judiciary (judge chip) powers keep camera video from leaking out.
"Even if the brain is breached, the home is not."

This folder is all of the code Claude wrote. It holds **two editions of the same program**:

| Edition | Main brain | IoT-only Wi-Fi | Start here |
| --- | --- | --- | --- |
| Raspberry Pi (2026-12-09) | Raspberry Pi 5 | The Pi's own hotspot | [`deploy/README.md`](deploy/README.md) |
| Mac mini (added 2026-12-10) | A Mac mini | A small OpenWrt router that the Mac mini reads over a cable | [`deploy/macos/README.md`](deploy/macos/README.md), then [`deploy/router/README.md`](deploy/router/README.md) |

The Python program, the judge chip firmware and the experiment are the same in both. The Mac mini edition adds its own install scripts, the router scripts and the parts of the
program that differ on macOS, next to the Raspberry Pi's. Which one runs is decided by the install script you use and by the config it writes (`network.source`).
The Raspberry Pi edition's files work as before. Wherever this file and the other guides say "Pi", the Mac mini takes that place in the Mac mini edition, and
[`deploy/macos/README.md`](deploy/macos/README.md) lists what differs.

This folder is a copy of the 2026-12-09 folder (`companion-code-2026-12-09-en` in the team's shared folder, which was left unchanged) with the Mac mini edition added.
The old judge chip firmware v0.2 was left unchanged too, and the `firmware/` folder here is v0.4 (v0.3 plus adding devices with the box button), which succeeds it.

**Added on 2026-12-11: the Mac app.** A Mac app installed from a disk image (`macapp/`, [`macapp/README.md`](macapp/README.md)) opens CompAnIon in its own window:
talk to the executive AI by text, the history of earlier commands, the three powers right now, the event log (audit flags, judge chip cuts) and graphs.
It talks to a fifth service on the Mac mini, the app gateway (`pi/companion/appgate/`), which joins the bus with its own role, `app`.
The app can only look and talk to the executive. This folder was copied from the 2026-12-10 folder (`companion-code-2026-12-10-macmini`, left unchanged).

**Language.** All program output is in English: the screen, the character's speech, the command line and its help, the install scripts, the experiment tools and the result reports.
The documentation (this file and the `.md` files in `docs/`, `deploy/` and `firmware/`) is in English too. Code comments and comments in the settings files are in Korean.
Only the screen and the character's speech can be switched to Korean, with the settings (`screen.language`, `executive.language`) or `demo --lang ko`. No other output has a Korean version.
The edition with Korean output and Korean documentation is the 2026-12-08 folder in the team's shared folder.

> **Know this first.** Every check was done inside a container, without boards. Nothing has been run on a real judge chip, Raspberry Pi
> or camera yet, and nothing of the Mac mini edition or the Mac app has been run on a Mac or on a real router. What was checked, how, and what remains is in
> [`docs/VERIFICATION.md`](docs/VERIFICATION.md) (section 14 for the Mac mini edition, section 15 for the Mac app).

## The structure on one page

```
  Person ── speech ──▶  Executive AI  (Pi, cloud model)
                    - Turns on and off only the lights and plugs on the allow list, through Home Assistant
                    - For remote camera viewing it can only ask the judge chip to "ask a person" (REQ)
  IoT device traffic numbers ──▶  Audit  (Pi)
                    - Three in turn: number auditor, LLM audit A (small model on the Pi), LLM audit B (cloud model from another company)
                    - Receives no text. If there is danger, asks the judge chip to "cut" (CUT)
                         │
                         ▼
                 Judge chip  (locked ESP32-S3, judge box)
                    - Listens to the radio directly and measures each device's send rate
                    - Cuts the power of low-voltage devices (camera, fake device) with relays
                    - Approval and restore only with the button on the judge box
```

The Pi can send the judge chip only three commands: CUT (please cut), REQ (please ask a person) and STATUS. Commands to approve or to switch
back on do not exist in the firmware at all. So the worst a fully taken-over Pi can do is "cut".

| Power | Code | Can | Cannot |
| --- | --- | --- | --- |
| Executive | `pi/companion/executive/` | Turn lights and plugs on and off, ask to view a camera (REQ), check the install | Open a camera directly, approve or restore, see the numbers the audit sees |
| Audit | `pi/companion/audit/` | Judge from traffic numbers, CUT when dangerous, ask a person (REQ) when unclear | Read what people say or what the character says |
| Judiciary | `firmware/`, `pi/companion/judiciary/` | Measure directly from the radio, cut relays, approve and restore by button | Approve because the Pi said so |
| Hub | `pi/companion/hub.py`, `bus.py` | Enforces which messages each role may send and receive. Holds the judge chip serial port alone | Use the internet |
| Screen | `pi/companion/screen/` | Show the hologram face and the three-powers status, receive text typed on the screen | Give commands to the judge chip |
| Mac app | `macapp/`, `pi/companion/appgate/` | Show the history, the event log, the powers' state and graphs; pass on text a person types to the executive | Change the audit's settings, give the judge chip a command, restore a device, see the numbers the audit sees |

On the Raspberry Pi these five run as four processes (hub, executive, audit, screen), each as a different Linux user.
The executive cannot change the audit's model or the hub's case log, and none of them can read another's keys.
On the Mac mini they are four launchd services, each under its own hidden macOS user, with the same split, plus a fifth for the Mac app's gateway. What macOS cannot fence in as tightly as the
Raspberry Pi's systemd is listed in [`deploy/macos/README.md`](deploy/macos/README.md) section 10.

## Folders

| Folder | What |
| --- | --- |
| `pi/` | The Raspberry Pi main brain (Python). `companion/` the program, `tests/` automated tests, `tools/` measuring and experiment tools, `config.example.yaml` |
| `firmware/` | Judge chip firmware v0.4 (adds devices with the box button; Arduino sketch, ESP-IDF locking build), fake infected device v2, PC tests and simulator. [`firmware/README.md`](firmware/README.md) |
| `deploy/` | Raspberry Pi install scripts, systemd, Home Assistant, Ollama, kiosk. [`deploy/README.md`](deploy/README.md) |
| `deploy/macos/` | Mac mini edition: install script, launchd job files, service control, install check. [`deploy/macos/README.md`](deploy/macos/README.md) |
| `deploy/router/` | Mac mini edition: setup and control of the IoT router. [`deploy/router/README.md`](deploy/router/README.md) |
| `macapp/` | The Mac app (native window, connect page, icon, build script for the `.app` and `.dmg`). [`macapp/README.md`](macapp/README.md) |
| `docs/` | [`LOCKING.md`](docs/LOCKING.md) locking the judge chip, [`EXPERIMENT.md`](docs/EXPERIMENT.md) comparison experiment guide, [`VERIFICATION.md`](docs/VERIFICATION.md) verification record |

## Trying it without boards (laptop)

You need Python 3.11 or later.

```bash
cd pi
python3 -m venv venv
venv/bin/pip install -r requirements.txt

# 1. Watch four scenes: normal, remote viewing opened by the button, cut by the judge chip, cut by the audit (in a browser at http://127.0.0.1:8080)
#    The screen and the character speak English by default. Add --lang ko at the end to see Korean.
venv/bin/python -m companion demo

# 2. Run the product setup as is, with a stand-in in the judge chip's place
cp config.example.yaml config.yaml
#    In config.yaml:  judge.mode: fake,  home_assistant.enabled: false,  executive.provider: scripted
venv/bin/python -m companion run --config config.yaml
#    In another terminal
venv/bin/python -m companion say --config config.yaml --wait 10 turn on the desk lamp

# 3. One full simulated run of the comparison experiment (result files are stamped SIMULATION)
venv/bin/python -m companion experiment all --out ../sim_out
```

With the example settings unchanged you will see a "Problem:" line saying "the MAC is still the example value", but that does not matter for trying it on a laptop.
`run` is for development: it runs as one process without operating-system-level role separation, and `say` and `monitor` from outside connect only with the tool role.

To run with the simulator that uses the judge chip firmware's C code as is, build it with `make -C ../firmware/host` and then use `judge.mode: sim`.
There is also `python -m companion virtual-judge`, which sets up a fake serial port in place of a real judge chip.

How to run the automated tests is in [`docs/VERIFICATION.md`](docs/VERIFICATION.md) section 2.

## Moving to real hardware

1. Install the main brain. Raspberry Pi: [`deploy/README.md`](deploy/README.md). Mac mini: [`deploy/macos/README.md`](deploy/macos/README.md), then the router with [`deploy/router/README.md`](deploy/router/README.md)
2. Judge chip: flash it in learning mode (cutting off) as in [`firmware/README.md`](firmware/README.md) and start by measuring. Locking comes after the comparison experiment, with [`docs/LOCKING.md`](docs/LOCKING.md)
3. Comparison experiment: [`docs/EXPERIMENT.md`](docs/EXPERIMENT.md) (its section 18 has the Mac mini's commands)
4. Recommended order of checks for week 1: [`docs/VERIFICATION.md`](docs/VERIFICATION.md) section 12. For the Mac mini edition, the first checks are in section 14 of the same document

## Safety rules

- Measuring, imitating attacks and scanning addresses happen **only on devices the team owns and on the team's practice network**.
- The relays cut **low-voltage DC only**. 220V devices (bulbs, plugs) are only measured and reported, and 220V wiring is never touched.
- Locking, which burns eFuses, is done **on a spare board first**. It cannot be undone. The release lock is permanent.
- The signing key (`firmware/judge_idf/keys/`) is never uploaded to a repository, messenger or shared drive. If it is lost, that board can no longer be updated.
- Simulated numbers (SIMULATION) are not experiment results. Competition material uses only real experiment numbers.
- Numbers from the 100 comparison experiment scenarios are not used to train the number auditor (`train` blocks it).
- Runs that call real models cost money. The experiment runner shows roughly how many calls it will make and starts only after you type `yes`.
- API keys and the Home Assistant token live only in `/etc/companion/*.env`. They never go in the settings file or the repository.
- Mac mini edition: the router's admin password and the IoT Wi-Fi password are typed only at the prompts of `deploy/router/setup_router.sh`. They are not written to any file
  on the Mac mini, and they never go in the settings file, a chat or the repository. The same holds for the SSH keys in `/etc/companion/keys/`.

## For the team to decide

The code has a default for each item below. Where to change it is in brackets.

**Security structure**

| To decide | Default | Things to consider |
| --- | --- | --- |
| Scope of one button press (`JUDGE_APPROVE_SCOPE`) | Only the device being asked about | If a person presses without looking at the screen, they approve another camera that hidden text requested first (scenarios C19, C20). We recommend showing the device name large on the screen and putting a per-device LED on the box |
| When the channel changes (`JUDGE_MOVE_POLICY`) | Follow it and keep measuring, cut if it changes often | Cutting at once (`JC_MOVE_CUT`) is safer, but it also cuts when the router restarts |
| A device that goes quiet (`JUDGE_SILENCE_POLICY`) | Report only | Can be changed to cut when it cannot be found (`JC_SILENCE_CUT`) |
| When there is no stored state (`JUDGE_FAIL_CLOSED_ON_BLANK`) | Off | Recommended on for the locked demo board (start with everything cut and wait for the button) |
| Rule for combining the three audit stages | If even one LLM says "normal", do not raise it to danger | Fewer wrong cuts, but weaker against attacks that trick a single auditor (group D) |
| Lock level and connection | Development lock, USB connection | Release is permanent. The three-wire (UART) connection is stronger (`docs/LOCKING.md` section 5) |
| 220V devices | Report only, never cut | Because of the safety rules. Explain it that way in the presentation |

**Models and cost**

| To decide | Default |
| --- | --- |
| Executive AI company and model (`executive.model`) | `claude-haiku-5-5` |
| Audit B company and model (`audit.llm.cloud_base_url`, `cloud_model`) | Empty (must be a different company from the executive) |
| Audit A model (`deploy/ollama/`) | `qwen3.5:0.8b`. Measure whether it answers within 5 seconds on a Pi 5 |
| Number auditor | A small neural network built with numpy (light on the Pi, without PyTorch) |
| Home Assistant connection | A REST allow list instead of MCP. A Home Assistant token cannot be narrowed in scope, so the code blocks once more |

**Experiment**

| To decide | Current state |
| --- | --- |
| Judge chip thresholds and scenario send rates | Assumptions made before measuring. Measure in week 1 and change them |
| The camera's place in video sending scenarios | The fake infected device stands in. Say so in the presentation material and results (`docs/EXPERIMENT.md` section 5) |
| Single-AI condition | About 360 model calls per hour for 6 devices. Where the key lives must also be decided |
| When time is short | There is an example 30-scenario subset instead of all 100 (`docs/EXPERIMENT.md` section 15) |
| Destinations the audit has learned | For now, places first seen after the learning period are remembered in memory only. Keep remembering them, or forget them after a while |
| Screen | Direct-view AMOLED or Pepper's ghost, and the default view (`screen.view`) |

**Mac mini edition**

| To decide | Default | Things to consider |
| --- | --- | --- |
| Automatic login or FileVault | Neither is set by the scripts | The screen, Home Assistant (Docker Desktop) and audit A (Ollama app) come back after a restart only with automatic login, which cannot be combined with FileVault (`deploy/macos/README.md` section 10) |
| The router's admin key on the Mac mini | Kept (`/etc/companion/keys/`) | With it, whoever becomes root on the Mac mini can change the router. Taking it off after setup closes that (`deploy/router/README.md` "Taking the admin key off the Mac mini") |
| The router's original Wi-Fi | Left on | Anything that joins it can reach the IoT devices. `--main-wifi-off` turns it off |
| Remote view from the upper network | Off | `router_ctl.sh view-port on` passes one port in, and only an approved view answers on it |
| Channel-move scenarios | Run as on the Pi | On this edition they imitate an attacker who holds the admin key. Say in the results whether the key was on the Mac mini (`docs/EXPERIMENT.md` section 18) |

## Next steps

When the hardware arrives, check things in the order of [`docs/VERIFICATION.md`](docs/VERIFICATION.md) section 12, and if an error appears, report the message on the screen exactly.
