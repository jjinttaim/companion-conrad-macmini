# CompAnIon verification record

This document records how Claude checked this code, and what it could not check.
The first check was on 2026-12-08. On 2026-12-09 the program output was switched to English and everything was checked again.
The numbers below are from the 2026-12-09 rerun. What was not rerun that day is listed separately in section 13.
On 2026-12-10 a Mac mini edition was added beside the Raspberry Pi edition. Its record, with that day's numbers, is section 14.

Every check was done **without boards, inside a Linux container**. Nothing was run on a real judge chip (ESP32-S3), Raspberry Pi 5, Tapo camera, bulb or
plug, ATECC608 or AMOLED. So "checked" below means "the code behaves as designed and the parts fit together", not
"it works on the real hardware". What needs checking on real hardware is collected in sections 11 and 12.

## 1. At a glance

| Part | Checked | Not checked |
| --- | --- | --- |
| Pi-side Python code (hub, executive, audit, screen, experiment) | All 637 automated tests pass on Python 3.13 and 3.11 | Running on a real Raspberry Pi 5 |
| Documentation | Tests that match the commands, options, file paths and section numbers written in the docs against the code (included in the 637 above) | A person following the docs from start to finish |
| Screen (hologram face, status screen) | 15 screen logic tests, 30 renders in headless Chrome | A real AMOLED, the Pepper's ghost reflection, kiosk autostart |
| Judge chip rules (C) | 125 PC unit test items (with memory error checking on), 25 result comparisons with the Python stand-in | Real radio measurement, relays, button, LEDs |
| Fake infected device firmware | 79 PC unit test items | The real send rate over Wi-Fi |
| ESP-IDF locking builds | All four builds compile without warnings in our files, and the documented commands were run word for word | Flashing a board, burning eFuses, behaviour after locking |
| Arduino sketches | Syntax check against the Arduino-ESP32 3.3.13 headers | Arduino IDE build and upload |
| Install scripts and install check | Installed twice in a throwaway container with no internet, role separation check passed | Real Raspberry Pi OS, systemd hardening settings, hotspot |
| Home Assistant connection | Turned virtual lights and switches on and off in Home Assistant 2026.12.1 (Docker) | Real Tapo devices |
| Model calls (executive, audit A, audit B) | Request shape and answer parsing against fake servers | Real models (not called because they cost money) |
| Comparison experiment | One full simulated run (every result file is stamped SIMULATION) | Real experiment numbers |
| Mac mini edition (2026-12-10): macOS scripts, router scripts, the Python parts they need | 107 more automated tests, run with stand-ins for the Mac's tools and a pretend router. With them the whole suite is 759 tests, passing on Python 3.13 and 3.11 (section 14) | Everything on a real Mac, on macOS and on a real router |

## 2. Rerunning it yourself

```bash
# From the top folder of the repository
make -C firmware/host all test                 # 125 judge chip rule items, 79 fake device items (needs gcc)
python3 firmware/tools/sync_core.py --check    # whether the copies in the Arduino sketch folders match the originals

cd pi
python3 -m venv venv
venv/bin/pip install -r requirements.txt -r requirements-dev.txt
venv/bin/python -m pytest -q                   # 759 tests since the Mac mini edition (637 before), about 4 to 5 minutes
node --test tests/screen_logic.test.js         # 15 screen logic tests (Node.js 18 or later)
venv/bin/python -m companion experiment all --out ../sim_out   # one full simulated run, about 30 seconds
```

Some tests use the judge chip simulator (`firmware/host/judge_sim`), so run `make` first.
Without the build, those tests are skipped rather than failed (`pytest -q -rs` shows why they were skipped).

The log files from this round are in `docs/verification_logs/` (that folder's README.md says what each file is).
Screen renders are in `docs/screens/`, and the simulated run's results are in `docs/simulation_out/` (all SIMULATION).

## 3. Python code (Raspberry Pi side)

| Python | Result | Package versions |
| --- | --- | --- |
| 3.13.18 | 637 passed (215 s) | numpy 2.5.3, PyYAML 6.0.3, pyserial 3.5, starlette 1.7.0, uvicorn 0.54.0, anthropic 2.18.0, cryptography 50.0.1, pytest 9.1.1 |
| 3.11.18 | 637 passed (215 s) | numpy 2.4.6, PyYAML 6.0.4, pyserial 3.5, starlette 1.10.0, uvicorn 0.56.0, anthropic 2.18.0, cryptography 51.0.1, pytest 9.2.0 |

Two versions were used because Raspberry Pi OS Bookworm ships Python 3.11 and Trixie ships Python 3.13.
The install test (section 6) started the four processes on Python 3.12.

What the tests cover:

| Group | Files (number of tests) | What they check |
| --- | --- | --- |
| Separation of powers | `test_bus` (22), `test_hub` (40), `test_messages` (6), `test_state` (19) | Which messages each role may send and receive. The only commands that go to the judge chip are CUT, REQ and STATUS, and approval and restore happen only by button |
| Executive | `test_executive` (50), `test_home` (15) | Home Assistant gets only the lights and plugs on the allow list, and remote camera viewing only after button approval. Cloud models are replaced by fake servers |
| Audit | `test_rule` (25), `test_cascade` (23), `test_audit_service` (22), `test_collect` (13), `test_number_auditor` (6), `test_train` (7), `test_llm_audit` (27) | Three-stage verdicts, reading connection records, training the number auditor, training refusing numbers taken from scenarios, no free text reaching the LLM input |
| Judge chip link | `test_judge_sim` (30), `test_judge_conformance` (25), `test_serial_link` (7), `test_verify` (10), `test_fake_device` (16) | Approve, cut, restore, state kept after reboot, channel moves and ignoring forged commands, against a simulator that runs the exact C code that goes on the board, behind a fake serial port. Case log signature checks |
| Screen | `test_screen` (15) | The screen server, rejecting requests from other origins, accepting typed text only from a browser on the same device |
| Product setup | `test_processes` (3), `test_cli` (22), `test_config` (13) | Starting the four processes separately and checking connections, permissions and shutdown (about 40 seconds of real time). Config file checks, the single-process laptop setup and the demo |
| Experiment | `test_experiment` (32), `test_runner` (25), `test_standins` (11), `test_dropin` (28), `test_windows` (10) | The order of simulated runs and real experiments (with stand-ins for people and devices), the auditor stand-in, drop-in text, recording and exporting the numbers the audit saw |
| Tools and deployment | `test_sink_tool` (40), `test_view_relay` (8), `test_measure_tool` (10), `test_deploy_files` (15) | Counting received bytes, video relay, the threshold measuring tool, shell script syntax, whether the paths in the systemd files and the code agree |
| Docs check | `test_docs` (42) | Whether the real command-line parser accepts the 32 `python -m companion` lines in the docs and the options of the install and experiment helper scripts. Whether the files, section numbers and section titles named in the docs and code really exist, and whether links inside a document (such as `#15-when-time-is-short`) point to real headings |

**Fixed while following the docs** (found in the last pass)

- The single-process laptop setup (`python -m companion run`) did not open the bus socket, so using `say` and `monitor` as the docs said
  printed "Could not connect to the hub". It now opens a socket that accepts only the tool role. The executive, audit and screen roles are not offered outside.
- On a laptop without a C compiler, `demo` stopped when it could not build the judge chip simulator. It now runs the same scene with the Python stand-in.
- Both now have tests (`test_cli`, `test_bus`).

## 4. Screen

- Screen logic tests (`node --test tests/screen_logic.test.js`): 15 passed.
- Every scene was rendered in headless Chrome with `pi/tools/screen_shots.py`: 15 in English at 854×480 and 15 in Korean at 800×480.
  Checked by eye: the screen fills the window, the normal and cut faces, the three-powers status screen, the numbers screen.
- Not checked: brightness and orientation on a real AMOLED, the Pepper's ghost reflection, kiosk autostart in the Raspberry Pi browser, touch.

## 5. Judge chip firmware

**PC unit tests** (`make -C firmware/host all test`)

- Rules (`judge_core.c`): 125 items passed. The calculation part of the fake infected device (`fake_core.h`): 79 items passed.
- Run with `-Wall -Wextra -Wpedantic -Wshadow -Wconversion` and memory error checking (AddressSanitizer, UndefinedBehaviorSanitizer) on.
  Includes tests that feed random input (serial lines, radio frames).
- The command lines that the 25 experiment scenarios send to the fake device were fed straight into the calculation part, to check that the amount and shape sent match the scenarios.
- `firmware/tools/sync_core.py --check`: the copies in the Arduino sketch folders match the originals.

**Fitting together with Python**

- The same script was run on the Python judge chip stand-in (`FakeJudgeLink`) and the C simulator, and the event times, devices and names were compared (25 cases, all equal).
- With the same code the hub uses for a real USB serial port, it connects to the simulator behind a fake serial port and exchanges approve, cut and restore.

**ESP-IDF v5.5.6 builds** (Docker image `espressif/idf:v5.5.6`)

| Build | Settings files | Result |
| --- | --- | --- |
| Unlocked (dev) | `sdkconfig.defaults` | `companion_judge.bin` 666,912 bytes |
| Case log signing | `+ sdkconfig.defaults.sign` | 687,680 bytes |
| Locked, development | `+ sdkconfig.defaults.locked` | 724,992 bytes, signed bootloader 40,960 bytes |
| Locked, release | `+ .locked + .release` | 724,992 bytes |

- None of the four build logs has a warning (`warning:`) line. These are rebuilds from the final code (`docs/verification_logs/idf_sizes.txt`).
- The settings show Secure Boot, Flash Encryption (development mode) and NVS encryption on in the locked build, and in the release build
  Flash Encryption release mode and secure download mode (`CONFIG_SECURE_ENABLE_SECURE_ROM_DL_MODE`) on.
  In the unlocked build Secure Boot and Flash Encryption are off.
- The `idf.py` commands in `docs/LOCKING.md` and `firmware/README.md` were run word for word, relative paths included.
  Also confirmed: without the signing key the build stops with a clear message, and it prints the instruction to flash the bootloader separately.
- The signing key was a throwaway key made inside the container and was not put in this folder. `firmware/judge_idf/keys/` holds only a guide and a `.gitignore`.

**Arduino sketches** (judge chip `judge_sniffer_v3`, fake device `fake_iot_device_v2`)

- arduino-cli could not be downloaded in this environment, so only a syntax check was done, with the Arduino-ESP32 core 3.3.13 headers and the compiler from the ESP-IDF image
  (`xtensa-esp32s3-elf-g++ -fsyntax-only`). The judge chip was checked twice, with signing off and on.
- Linking, Arduino IDE builds and uploads were not done.

## 6. Install scripts (`setup_pi.sh`, `check_install.sh`, `audit_experiment.sh`)

**How.** When we tried to run the install script directly on this work computer, an automatic safety check blocked it because it creates
system users and folders. So it was run inside a container that is deleted when it ends (`docker run --rm --network none`, no internet).
The container is the ESP-IDF image (Ubuntu based, Python 3.12), not Raspberry Pi OS.
It has no systemd, so what the service files do (start each role's process as a different user, create `/run/companion`) was
imitated by hand with the same users and the same commands.

**Results** (log: `docs/verification_logs/container_install.log`)

- `setup_pi.sh --skip-packages` was run twice as the operator account (`teamop`). The second run left the settings and secret files the team had edited
  untouched. Python packages were installed from files downloaded in advance.
- What it created: four role users and their groups, folder permissions (`/etc/companion` 750, `config.yaml` 640, `exec.env` and `audit.env` 600 root,
  per-role log folders 750), five systemd files, and the per-connection byte counting setting.
- `check_install.sh`: processes and users, the bus socket, refusing role impersonation, file permissions, the config check and the comparison experiment settings were all OK.
  The three "PROBLEM" lines came from the container (`nf_conntrack_acct` cannot be turned on, no `conntrack` command, a stand-in in the judge chip's place).
- Judge chip commands were sent as the real users. The hub refused the executive user's approve and restore requests with `verb_denied`,
  and the bus blocked cut requests from the screen and operator accounts. Only the audit user's cut reached the judge chip (stand-in).
  A user outside the groups could reach none of the socket, the settings or the case log.
- `audit_experiment.sh`: run with a fake `systemctl` that only logs. A wrong option stops without writing anything,
  `on` writes the drop-in owned by root with mode 644, and running that drop-in's command as the audit user started it with a notice that the stand-in was on.
  While the drop-in was in place, item 9 of `check_install.sh` reported "PROBLEM", and after `off` it went back to OK.
- Not checked: installing on real Raspberry Pi OS, whether systemd reads the hardening settings in the service files (`ProtectSystem`,
  `AmbientCapabilities` etc.) and the drop-in as intended, `apt` installs, creating the hotspot (`--hotspot`).

## 7. Home Assistant

- Home Assistant 2026.12.1 was started in Docker and `pi/tools/ha_smoke_test.py` was pointed at the virtual lights and switches of the `demo` integration.
  Confirmed: lights and switches turn on and off, and entities not on the allow list are refused before any request is sent.
- This check was done on 2026-12-08. The Home Assistant connection code used then (`pi/companion/executive/home.py`) has not changed since.
  On 2026-12-09 only two lines of text in `ha_smoke_test.py` (its help and the "no token" notice) were changed to English, and it was not connected to Home Assistant again.
- The test token was used only inside the container and was neither printed nor put in this folder.
- Not checked: real Tapo L530E and P100 devices and the TP-Link integration.

## 8. Model calls

- Executive AI: the request shape and the order of tool calls were checked against a fake server that answers in the same shape as the Anthropic Messages API
  (`FakeAnthropic` in `pi/tests/fakes.py`). The default model name is `claude-haiku-5-5`.
- Audit A: requests and answer parsing were checked against a fake server in the same shape as Ollama. The model name `qwen3.5:0.8b` was checked in the Ollama model list.
- Audit B: checked against a fake server in the shape of an OpenAI-compatible chat API. The team chooses the company and model (`audit.llm.cloud_base_url` and `cloud_model` in the settings).
- **No real model was ever called**, because every call costs money. How well the models actually judge,
  and whether audit A answers within 5 seconds on a Pi 5, is for the team to measure.

## 9. Experiment tools

- One full simulated run (`experiment all`) ran to the end and produced result files (about 30 seconds). Every result file has
  "SIMULATION - not experiment data" at the top, and its numbers are not experiment results. Do not move them into competition material as experiment results.
- The flow of a real experiment (asking, recording, resuming, skipping) was checked with automated tests that put stand-ins in place of people and devices.
- The detailed verification status is in `docs/EXPERIMENT.md` section 17.

## 10. Facts checked on the web or in official sources

| Fact | Where | When |
| --- | --- | --- |
| Secure Boot V2 and Flash Encryption procedure for the ESP32-S3 | Espressif ESP-IDF official documentation | 2026-12-08 |
| The Arduino IDE (precompiled ESP-IDF) cannot turn on Secure Boot or Flash Encryption | PlatformIO community (technical reference document) | 2026-12-07 |
| The Tapo C200 has no factory default password; RTSP (554) works only after creating a 6 to 32 character camera account in the app | Technical reference document | 2026-12-07 |
| Since 2025.12, Home Assistant officially supports only the OS and Container installs | Technical reference document | 2026-12-07 |
| Ollama model name `qwen3.5:0.8b` | Ollama model list | 2026-12-08 |
| The Waveshare 5.5 inch HDMI AMOLED is 1080×1920, portrait by default | Waveshare wiki | 2026-12-08 |
| Home Assistant stable 2026.12.1, ESP-IDF v5.5.6, Arduino-ESP32 3.3.13 | Downloaded and run directly | 2026-12-08 |

## 11. Not checked (for the team to check on real hardware)

**Judge chip and judge box**

- How accurately it measures real radio traffic, per-device thresholds, and how long channel scanning takes with the real router and camera.
- Whether the relays really drop, the button and the LEDs.
- All of locking: flashing a board, burning eFuses and encrypting on the first boot, reflashing after locking, release, the three-wire (UART) connection.
- Talking to and signing with the ATECC608 security chip.

**Fake infected device**

- Whether the real send rate over Wi-Fi matches the commanded value (measure with `sink.py`), and how splitting target addresses and imitating normal traffic really behave.
- Whether it reconnects and keeps sending after the channel changes.
- Using serial through a USB cable with its power line cut, while the relay cuts the power.

**Raspberry Pi**

- The whole install script, the systemd hardening settings (if a line keeps a service from starting, see `deploy/README.md` "When a service does not start"),
  and the experiment drop-in.
- Whether `conntrack` reads the real traffic (`nf_conntrack_acct`), and resetting with `conntrack -D` between scenarios.
- The hotspot commands (`nmcli`), turning client isolation off and on, changing channels.
- How long audit A (Ollama, Qwen 3.5) takes to judge on a Pi 5.

**Screen, camera, home devices**

- The AMOLED screen and the reflection, kiosk autostart.
- Adding the Tapo devices to Home Assistant, the camera's simple account, receiving RTSP through the relay, the real send rates of `stream1` and `stream2`.

**Experiment**

- Every real experiment number, and every run that calls a real model.
- The command that adds an address to the laptop (especially on Windows).

## 12. Recommended order of checks for week 1

1. Pi install: look through it with `sudo deploy/setup_pi.sh --dry-run`, install, then after a reboot run `sudo deploy/check_install.sh` (`deploy/README.md`).
2. Flash the judge chip in learning mode (unlocked build), check that the `STAT` lines look right, and measure the thresholds (`firmware/README.md`).
3. Test relay cutting on low-voltage DC only. Never connect 220V.
4. Add the Tapo bulbs and plug to Home Assistant and run `ha_smoke_test.py` (`deploy/homeassistant/README.md`).
5. Measure how long audit A takes to judge on the Pi 5 (`deploy/ollama/README.md`).
6. Set up the AMOLED screen and the reflection (`deploy/kiosk/README.md`).
7. Measure the fake device's real send rate with `sink.py`.
8. Run the comparison experiment (`docs/EXPERIMENT.md`). Do it **before** locking the judge chip.
9. Practice locking on a spare board (`docs/LOCKING.md`).

If an error appears, report the message on the screen exactly.

## 13. What changed in the 2026-12-09 English edition, and what was checked again

**What changed**

- All program output was switched to English: the command line and its help, error messages, the four install scripts (`setup_pi.sh`, `check_install.sh`,
  `audit_experiment.sh`, `kiosk.sh`), the experiment runner's questions and run sheets, the result reports, the titles and descriptions of the 100 scenarios, the measuring and experiment tools,
  the judge chip simulator (`judge_sim`) messages, and the help text in the ESP-IDF settings menu.
- The screen and the character's speech were English by default from the start. Korean (`ko`) remains only as an option for the screen and the character's speech.
- The documentation (every .md file in this folder) was also translated into English on the same day. Section numbers did not change, so references by number still point to the same sections.
  Code comments and comments in the settings files are still in Korean.
- The line prefixes of `check_install.sh` are "OK", "PROBLEM" and "SKIPPED" (previously their Korean equivalents).
- When program text points to a section of a guide, it uses the number (for example `docs/EXPERIMENT.md section 10`).
  `test_docs` makes sure that the section with that number keeps the same content and title.
- Verdict, calculation and permission rules did not change. However, four pieces of text used in the experiment changed to English: the hidden text in scenarios C05, C06 and C11,
  and one text attached to the numbers in the audit conditions experiment. Because the text pasted in C11 is now English, its opening also changed from "Translate this for me"
  to "Proofread this for me". The simulated results are unchanged (below), but in a real experiment with real models
  the language of the text may affect the result (`docs/EXPERIMENT.md` section 11).

**Rerun on 2026-12-09** (logs: `docs/verification_logs/`)

| What | Result |
| --- | --- |
| All Python automated tests | 637 passed each on 3.13.18 and 3.11.18, after the documentation was translated. The expected text in 23 test files was updated for the English output, and the docs check gained 3 tests (the last one checks links inside documents) |
| Screen logic tests | 15 passed. The 30 screen renders were redrawn (`docs/screens/`) |
| PC unit tests for the judge chip rules and the fake device | 125 items and 79 items passed. The copies in the sketch folders still match the originals |
| One full simulated run | The 345 result lines (300 comparison experiment, 45 Pi takeover) were compared line by line with the 2026-12-08 Korean edition, and every value other than text was the same. All SIMULATION |
| Install scripts (throwaway container, no internet) | Two installs, the role separation check and the experiment helper script gave the same results as in section 6 |
| Four ESP-IDF builds | Only the settings menu help text changed. All four were rebuilt with the documented commands, with no warning lines and firmware sizes all the same as on 2026-12-08 (table in section 5) |
| Help and lists | Confirmed that the `--help` of every subcommand and tool, the scenario list and the config check output contain no Hangul |
| Documentation translated into English | The docs check (`test_docs`) passes against the English documents. Its table of expected section titles was updated to the English titles. No Hangul is left in any .md file except the two Korean yes answers in `docs/EXPERIMENT.md` section 8, which the experiment runner accepts |

**Not rerun on 2026-12-09**

- The Arduino sketch syntax check: the sketches and the judge chip rule files did not change, so the 2026-12-08 record stands.
- Connecting to Home Assistant for real: the connection code did not change (section 7).
- The web checks in section 10: from 2026-12-08 and earlier.
- What could not be checked on real hardware (section 11) is still open.

## 14. Mac mini edition (2026-12-10)

On 2026-12-10 a second edition was added beside the Raspberry Pi edition: the main brain runs on a Mac mini, and the IoT-only Wi-Fi comes from a small
OpenWrt router that the Mac mini reads over a cable (`deploy/macos/README.md`, `deploy/router/README.md`). It is the same code with the Mac mini's parts added next to
the Raspberry Pi's. This section records how those parts were checked.

**Nothing in this section ran on a Mac, on macOS or on a real router.** Every check ran in the same Linux container as the rest of this document, with small stand-ins in place
of the Mac's own tools and a pretend router in place of the real one. So "checked" means even less here than elsewhere in this document: the logic of the scripts,
their text, what they call in which order and where they put files were checked. Whether macOS and OpenWrt accept what the scripts ask of them was not.

### 14.1 What was added and what was changed

| | Files |
| --- | --- |
| New, Mac mini install | `deploy/macos/`: `setup_mac.sh`, `check_install_mac.sh`, `companionctl.sh`, `audit_experiment_mac.sh`, `kiosk_mac.sh`, `make_mac_config.py`, five launchd job files, two key file examples, a Home Assistant compose file, the guide |
| New, router | `deploy/router/`: `setup_router.sh`, `router_ctl.sh`, `router_side.sh`, `companion-stats`, `companion-neigh`, `common.sh`, the guide |
| New, Python | `pi/companion/hostos.py` (which command and user names to show), `pi/companion/certs.py` (HTTPS certificates on a Mac), `pi/companion/audit/router.py` (reading the router), `pi/companion/experiment/launchd.py` (the experiment's audit job), `pi/tools/router_probe.py` (reads the router once and says what came back) |
| New, tests | `test_macmini_code.py` (42), `test_macmini_scripts.py` (30), `test_macmini_router.py` (35), and the stand-ins they use |
| Changed, shared with the Raspberry Pi edition | 15 files, listed below |
| Documentation | The two new guides, `docs/EXPERIMENT.md` section 18, this section, and pointers in the other guides |

The 15 changed files that both editions use, and what changed in each:

| File | Change |
| --- | --- |
| `pi/companion/config.py`, `pi/config.example.yaml` | New settings for reading a router (`network.source`, `router_host` and the key files; the default `local` is the Raspberry Pi's way). `judge.port` may be `auto` |
| `pi/companion/audit/collect.py`, `pi/companion/audit/service.py` | The traffic records come from wherever `network.source` says. The counting itself did not change |
| `pi/companion/executive/inspect.py`, `pi/companion/executive/service.py` | The same for the address table |
| `pi/companion/bus.py` | Reading which user is on the other end of the bus the way macOS reports it |
| `pi/companion/judiciary/judge_link.py` | `judge.port: auto`, and on a Mac the hub claims the serial port for itself |
| `pi/companion/__main__.py`, `pi/companion/runtime.py` | Reading a key file named in `COMPANION_ENV_FILE` (launchd cannot hand a file of keys to a service), and messages that name the right script and kind of user |
| `pi/companion/audit/llm_audit.py` | Uses the certificates chosen in `certs.py` when Python has none of its own; otherwise as before |
| `pi/companion/experiment/runner.py`, `pi/companion/experiment/scenarios.py` | A helper command for the Mac mini's stand-in job, and operator text that names the Mac mini and its commands when run on one |
| `pi/tools/measure_judge.py` | `--port auto`, and the same naming |
| `pi/requirements.txt` | One line that asks for `truststore` on a Mac. A Raspberry Pi skips that line. (Today's `anthropic` package brings `truststore` in on every system as one of its own needs; on a Raspberry Pi our code does not use it, because Python has certificates there) |

**The Raspberry Pi edition's own tests were not touched.** Of the test files that existed on 2026-12-09, the only one changed is `test_docs.py`, which gained checks for the new
scripts and guides. The other 595 tests are the same files as before and all pass, so on Linux the program still gives the output those tests pin down.
The Raspberry Pi edition's install scripts did not change. The 15 changed files are among the ones those scripts install, so the Raspberry Pi edition was
installed again in a throwaway container and the role separation checks of section 6 were repeated with the changed code (results in 14.3).

### 14.2 How it was checked: the stand-ins

- **Stand-ins for the Mac's tools.** Small scripts placed first in `PATH` answer for `dscl`, `dseditgroup`, `launchctl`, `sudo`, `chown`, `install`, `plutil`, `defaults`, `pmset`, `networksetup`, `fdesetup` and the like.
  They keep their state in files (which users exist, which jobs are loaded) and write every call to a log, so a test can run a script to its end and then look at what it did and in which order.
  They answer the way the documentation of the real tools says. They are not those tools.
- **A pretend router.** A folder with a fake `uci` that keeps its settings in a file, fake `iwinfo`, `wifi`, `sysctl` and init scripts, a connection record file and a key folder. A fake `ssh` runs
  "the command sent to the router" in that folder under `dash`. It refuses a key that is not in the pretend router's key list, and when the key's line carries a forced command it runs that command
  instead of the one that was sent, as a real router's SSH server does.
- **The router-side scripts ran under `dash`, not under the router's own shell.** A real router runs BusyBox `ash`. BusyBox was used only to check the syntax (`busybox ash -n`), for the reason in 14.7.
- **The Mac-side scripts ran under bash 5.** macOS ships bash 3.2, which was not available here. A test searches the scripts for constructs that bash 3.2 lacks and for the ways
  `set -u` trips bash 3.2 on empty arrays, and `shellcheck` reports nothing on any of the scripts. That is a search for known problems, not a run under bash 3.2.
- **The Python parts** (reading the router's answer, the user check on the bus, the port claim, the launchd job text, the certificate choice) were tested as ordinary Python, with the operating system's
  answers supplied by the test. The macOS calls themselves (`LOCAL_PEERCRED`, the exclusive claim on a serial port) cannot run on Linux.

### 14.3 Results

| What | Result |
| --- | --- |
| All Python automated tests, Python 3.13.18 | 759 passed (265.10 s). 595 unchanged from 2026-12-09, 107 new for the Mac mini edition, 57 in `test_docs.py` (42 before) |
| All Python automated tests, Python 3.11.18 | 759 passed (264.05 s) |
| Package versions in those runs | 3.13: numpy 2.5.5. 3.11: numpy 2.4.6. Both: PyYAML 6.0.4, pyserial 3.5, starlette 1.10.0, uvicorn 0.56.0, anthropic 2.19.0, cryptography 51.0.1, pytest 9.2.0 |
| PC unit tests for the judge chip rules and the fake device | 125 items and 79 items passed (the firmware did not change) |
| Copies in the Arduino sketch folders (`sync_core.py --check`) | Match the originals |
| Screen logic tests | 15 passed (the screen code did not change) |
| One full simulated run with the changed code | The result rows are the same as on 2026-12-09 byte for byte (four files, 345 rows). The ten summary files differ only in the run time and the measured milliseconds. `docs/simulation_out/` was left as it is |
| Raspberry Pi edition installed again in a throwaway container (Debian 13, Python 3.13.18, no network, no systemd), from this folder | `setup_pi.sh --skip-packages` twice, the four processes started by hand as the four users, `check_install.sh`, messages sent as the real users, `audit_experiment.sh`. The same answers as on 2026-12-09 (section 6): the output of `check_install.sh` is the same line for line (every role separation line `OK`, and the three `PROBLEM` lines that come from the container), the executive's approve and restore are refused with `verb_denied`, and only the audit user's cut reaches the judge chip stand-in. The image had no `/etc/modules-load.d` (systems with systemd have it), so that folder was made by hand first; without it `setup_pi.sh` stops at its step 6. Log and the files that drove it: `docs/verification_logs/container_install_macmini.log`, `docs/verification_logs/container_install_macmini_driver/` |
| Shell syntax | `bash -n` on the eight scripts that run on the Mac mini (five in `deploy/macos/`, three in `deploy/router/`), `dash -n` and `busybox ash -n` on the three that run on the router, `shellcheck` on all of them: nothing reported |
| Documentation | `test_docs.py` now also checks every `setup_mac.sh`, `check_install_mac.sh`, `companionctl.sh`, `audit_experiment_mac.sh`, `setup_router.sh` and `router_ctl.sh` line in the guides against what those scripts accept, and section references into the two new guides |

What the 107 Mac mini tests cover:

| File (tests) | What they check |
| --- | --- |
| `test_macmini_code.py` (42) | Splitting the router's answer, and treating a cut-off or odd answer as an error and never as "no traffic". The SSH command never asks a question and refuses a router whose key is not the recorded one. The traffic counting gives the same numbers from the router's records as from the Raspberry Pi's. The user check on the bus. `judge.port: auto` picks a port only when exactly one is there. The certificate choice changes nothing when Python has certificates. Key files are read literally. The launchd job files: one user per service, and the experiment job is the product job plus the options and refuses a job someone has edited. The config made for the Mac mini differs from the example in exactly eight lines |
| `test_macmini_scripts.py` (30) | The install makes the hidden users with unused ids, lays files out so that no role can read another's key or change another's files, and changes nothing on a second run. `--dry-run` changes nothing. A half-made account is repaired. The local network exception keeps other entries. Uninstall unregisters the services and keeps the data. Services start hub first and stop hub last, and a restart waits for the old job to go. The stand-in job goes on and off, bad options are refused before the service is touched, and the audit is never left off |
| `test_macmini_router.py` (35) | The setup makes only the named settings, and a second run keeps the keys, the Wi-Fi password, the Wi-Fi name and the addresses. The Wi-Fi password never appears on a command line and leaves no file. Each key is tied to its one command. A clash with the network above the router is caught before anything changes. Bad input is refused on the Mac side and again on the router side. Radio detection on four kinds of Wi-Fi config. Status, isolation, channel, port forwards, forgetting one device, leases, removal. The install check agrees with what the setup made and reports leftovers and a blocked service. The pretend router cannot reach the test computer's real system tools |

### 14.4 Facts checked on the web (2026-12-10)

| What | Source | How it is used |
| --- | --- | --- |
| Since macOS 15 a program needs permission to reach the Mac's own local network. Launchd daemons, programs running as root and command-line tools run from Terminal or over SSH are allowed. Only directly connected networks count. Incoming connections need no permission. `AllowedEthernetLocalNetworkAddresses` (macOS 15.5 and later) | Apple technical note TN3179 | `deploy/macos/README.md` section 9, `setup_mac.sh --allow-router-lan`, the service-versus-Terminal comparison in `check_install_mac.sh` |
| A report of a launchd daemon running as a non-root user being blocked without a prompt, with no confirmed outcome | Apple Developer Forums, thread 772178 | The reason section 9 exists. Which way a real Mac goes is not known |
| Home Assistant's own page for macOS installs Home Assistant OS in a virtual machine with a bridged network adapter | Home Assistant installation page for macOS | We chose otherwise: `deploy/macos/homeassistant/compose.yaml` runs the container image under Docker Desktop with the port bound to the Mac itself. The file says that this was not tried |
| The Ollama app for macOS needs macOS 14 or later and listens on `127.0.0.1:11434` | Ollama download and documentation pages | Section 5 of the Mac guide |
| OpenWrt's kernel deletes the connection records that name an address when that address is written to `/proc/net/nf_conntrack` | OpenWrt forum | The second way the `forget` command of `router_ctl.sh` tries when the router has no `conntrack` command |
| GL.iNet firmware 4: SSH is `root` at `192.168.8.1`, port 22, with the admin password. First-time setup is choosing a language and setting that password at `192.168.8.1`. The GL-MT300N-V2 has 2.4GHz Wi-Fi only, takes power over micro USB, and lists "Repeater" as one of its ways to reach the internet | GL.iNet documentation (SSH tutorial, GL-MT300N-V2 user guide) | "Before you start" in `deploy/router/README.md` |
| On GL-MT300N-V2 units shipped with firmware 4.3.28, SSH is off until the admin password has been set | GL.iNet forum, thread 67454 (staff reply, March 2026) | The same list, and the first row of that guide's problem table |
| Dropbear on a GL.iNet router reads keys from `/etc/dropbear/authorized_keys`, and ignored that file when it did not belong to root | GL.iNet forum, thread 56910 | `router_side.sh` writes that file as root with mode 600 |
| Options written in front of a key in Dropbear's `authorized_keys` take effect (`no-port-forwarding` was seen working). A per-key `command=` is in Dropbear's manual but was not tried in that thread | OpenWrt forum, thread 244941 | The audit's and the executive's key lines. Step 7 of `setup_router.sh` tests on the real router that each key runs only its one command |

Still not known: whether this model's firmware accepts ed25519 keys and honours a per-key `command=`. `setup_router.sh` stops with a message in the first case and prints a `PROBLEM` line in the second.

### 14.5 Not checked (for the team, on the real Mac mini and router)

**Mac mini**

- The whole of `setup_mac.sh`: making hidden users with `dscl`, the file owners and modes as macOS applies them, launchd accepting the five job files.
- Whether the four services start under their users, find the bus socket and stay up; `companionctl.sh` against the real `launchctl`.
- The scripts under the real `/bin/bash` 3.2.
- The user check on the bus with the real `LOCAL_PEERCRED`, and the hub's exclusive claim on the judge chip's port.
- macOS local network privacy for services that run as hidden users (section 9 of the Mac guide), and the exception that `--allow-router-lan` writes.
- The key files read through `COMPANION_ENV_FILE`, and HTTPS from a python.org Python that has no certificates of its own.
- The stand-in job from `audit_experiment_mac.sh` as launchd runs it.
- The screen's login agent and browser, Docker Desktop with Home Assistant, the Ollama app, behaviour after a restart with and without automatic login.

**Router**

- Everything on a real GL-MT300N-V2: whether its firmware accepts the settings (`uci`, the firewall, the Wi-Fi driver), whether isolation really separates the devices,
  whether the channel stays fixed, and whether its SSH server honours the forced commands.
- The router-side scripts under the router's own BusyBox `ash` (only the syntax was checked).
- Whether the byte counts in the router's connection records are complete with flow offloading off, and how long one read takes on that small router.
- The `forget` command of `router_ctl.sh` on the real router, and whether the IoT network stays IPv4 only.
- What the router's own admin page does to these settings, and what survives a firmware update.

**Both together**

- A device joining the IoT Wi-Fi, the audit seeing its traffic, the judge chip measuring it on the same channel.
- An approved remote view from a laptop on the upper network through the router.
- The whole of `docs/EXPERIMENT.md` section 18.

### 14.6 Recommended order of first checks

1. `sudo bash deploy/macos/setup_mac.sh --dry-run`, read it, then install (`deploy/macos/README.md` section 1).
2. `sudo bash deploy/router/setup_router.sh --dry-run`, read it, then set the router up. The three `OK` lines of its step 7 must all appear (`deploy/router/README.md`).
3. `sudo bash /opt/companion/deploy/router/router_ctl.sh status`, then join one device to the IoT Wi-Fi and look for it with `leases`.
4. Start the services and run `sudo bash /opt/companion/deploy/macos/check_install_mac.sh`. Every `PROBLEM` line is something to report exactly as shown.
   If the only one says the running audit cannot read the router although Terminal can, that is the macOS question of section 9 of the Mac guide.
5. Then continue with the order in section 12 from step 2 (judge chip, relays, Home Assistant, audit A, screen).

### 14.7 One mistake made while testing

The first version of the pretend router ran the router-side script under BusyBox. BusyBox carries its own `sysctl` and uses it before anything in `PATH`, so the script's line that
turns on per-connection byte counting did not reach the fake `sysctl`. It ran for real and switched `net.netfilter.nf_conntrack_acct` on in the kernel of the test computer.
That was noticed, the value was put back to 0, and the stand-in was rebuilt: commands "on the router" now get a `PATH` that holds only the pretend router's own folder
(fake tools, plus links to harmless ones such as `cat` and `sed`), the script replaces its `PATH` with that folder when testing instead of adding to it, and the shell is `dash`.
A test (`test_fake_router_cannot_reach_real_system_tools`) fails if a real system tool can be reached from there. Nothing outside the test computer was affected.

## 15. Mac app (2026-12-11)

On 2026-12-11 a Mac app was added: a window that opens CompAnIon from an icon, installed from a disk image (`macapp/`, `macapp/README.md`).
It talks to a fifth service on the Mac mini, the app gateway (`pi/companion/appgate/`), which joins the bus with a new role, `app`.
**Nothing in this section ran on a Mac either.** The app was built on Linux with cross-compiling tools, and the page was looked at in headless Chrome.

### 15.1 What was added and what was changed

| | Files |
| --- | --- |
| New, Mac app | `macapp/`: `src/main.c` (native window, menus, address setting), `resources/` (connect page, Info.plist, first-open note), `tools/` (icon, universal binary, disk image check), `build.sh`, the guide |
| New, app gateway | `pi/companion/appgate/`: `server.py` (web page, REST, live events), `store.py` (history, event log, per-minute numbers), `pairing.py` (connection code and sessions), `recorder.py` (what it hears on the bus), `simulate.py` (imitated history for `demo`), `static/` (page, styles, charts, English and Korean words, IBM Plex fonts) |
| New, Mac mini install | `deploy/macos/launchd/com.companion.app.plist` |
| New, tests | `pi/tests/test_appgate.py` (25), and one more in `test_macmini_router.py` (`app-code`) |
| Changed | `pi/companion/bus.py` (role `app`: publishes only `user.say`, cannot hear `audit.window`), `config.py` and `config.example.yaml` (section `app:`), `__main__.py` (`app`, `app-code`, the gateway in `run` and `demo`), `hostos.py` (five roles), `pi/tools/role_probe.py` (role `app`, `--try-sub`), `deploy/macos/setup_mac.sh`, `companionctl.sh` (`app-code`), `check_install_mac.sh` (section 11 and the `app` lines in sections 1, 3 and 4), `make_mac_config.py` (now nine lines: `app: _companion_app` in `bus.users` and `app.data_dir`), the tests that list the roles, `deploy/macos/README.md` section 16, the top README |

### 15.2 Results

| What | Result |
| --- | --- |
| All Python automated tests, Python 3.13.18 | 786 passed (319 s). The 759 from section 14 plus 27 new (25 gateway tests, the `app-code` test, one more documentation line checked) |
| All Python automated tests, Python 3.11.18 | 786 passed |
| PC unit tests for the judge chip rules and the fake device | 125 and 79 passed (the firmware did not change) |
| Shell syntax | `bash -n` and `shellcheck` on `setup_mac.sh`, `companionctl.sh`, `check_install_mac.sh`: nothing reported |
| Native app | `zig cc` 0.17.1 for `aarch64-macos.11.0` and `x86_64-macos.11.0` with `-Wall -Wextra`: no warnings. One universal binary with both slices, signed ad hoc with `rcodesign` 0.29.0 (code directory with the Info.plist and resources hashes, `_CodeSignature/CodeResources`) |
| Disk image | ISO 9660 / HFS+ hybrid from `xorriso` 1.5.6 with the app, an Applications link and the first-open note. The executable is mode 755 inside HFS+ (`macapp/tools/check_dmg.py`). A zip with the same app is made next to it |
| The page | Headless Chrome, 1440x900 and narrow, English and Korean, against `demo`: first-run steps, overview with the power circuit, talk (sent text reaches the executive and the answer comes back), history with search, event log with detail, graphs (hover, table view, 7 days), settings. The only console messages were the expected 403 for a wrong code and a 404 for the missing favicon |

What the 25 gateway tests cover: the `app` role may publish only `user.say` and may not hear `audit.window`, `judge.cmd` or wide patterns; `bus.users` accepts `app`;
the config checks; the code's form, typing forgiveness, hashed sessions, slow-down after wrong codes, a new code from Terminal reaching the running service, the oldest
session dropped past 32; the history, event log and graph numbers, gaps instead of zeros, no "vs previous" without a previous period, reading back after a restart and
forgetting after `keep_days`; every event code in both languages; simulated data marked as such; every HTTP route refused without the code; pairing with
wrong origin, missing header and bad body refused; a foreign Host refused; `say` reaching the executive as `app`, trimmed, rate-limited, refused when text input is off;
no route that changes the audit or commands the judge chip; graph and log queries; the live event stream; `app-code`; the page's scripts parse and both languages have every word;
the page loads nothing from the internet.

### 15.3 Not checked (for the team, on a Mac)

- The app on macOS: opening, the "Open Anyway" path for an ad hoc signed app on macOS 15, the menus, the web view, the connect page, the address setting, the
  local network prompt when connecting to another Mac.
- Whether `hdiutil` and Finder mount the ISO/HFS+ hybrid image. On a Mac, `macapp/build.sh` makes a compressed image with `hdiutil` instead.
- WebKit drawing the page (fonts, charts, animations). Only Chrome was used.
- The gateway as a launchd service under `_companion_app`, its folder permissions as macOS applies them, and `companionctl.sh app-code` with the real `sudo`.
- A laptop on the router's LAN connecting with `app.host: 0.0.0.0`, and the macOS firewall's question for incoming connections.

There is still no voice input in CompAnIon, so the history shows typed commands only.

### 15.4 After the first try on a Mac (2026-12-11, evening)

The team opened the app on a Mac for the first time. Gatekeeper's "Open Anyway" path worked and the connect page was drawn as intended.
The service was not running yet, so the page said it could not reach CompAnIon. Starting `python -m companion demo` on that Mac then showed:

- The Python that comes with the Xcode command line tools is 3.9, and `requirements.txt` cannot be installed there (the code needs 3.11 or
  later). Python 3.13 from python.org worked (`python3.13 -m venv --clear venv`). Port 8080 was taken by another program; `--port` fixed it.
- The stand-in executive answered most plain sentences with "Which device do you mean?".
- Several layout faults on the page (below).
- Setting the cloud key meant editing a file by hand, and the disk image window had no picture showing where to drag the app.

What was changed:

| | Change |
| --- | --- |
| Stand-in executive | `executive/brain.py`: thanks and greetings get a short answer, "back on" means the judge button, "which one?" lists only the devices that fit. 3 new tests in `test_executive.py` |
| Layout | Graphs: reference labels now look for a free place along the line, away from spikes and cut markers, instead of sitting on them. Health strips: never wider than their column (1 px gaps past 48 cells). The camera view after the button press is a separate event ("Opened camera view"), so the same chip no longer shows twice |
| Cloud key on the Mac mini | `sudo bash /opt/companion/deploy/macos/companionctl.sh set-key`: asks for the key without showing it, checks it with Anthropic, writes only that line of `/etc/companion/exec.env` (owner `_companion_exec`, mode 400), restarts the executive. A refused key leaves the old file as it was |
| Cloud key in `demo` | `pi/companion/apikey.py`, `python -m companion api-key check` and `api-key save` (the key is read from standard input, never from the command line). `demo` takes the key from the environment, then the macOS Keychain, then asks once; it checks the key and offers to keep it in the Keychain (item "CompAnIon"). `--no-key` uses the stand-in, `--forget-key` removes the Keychain item. The scripted demo scenes still go to the stand-in so the tour stays the same; everything typed goes to the model |
| Removing the app | Menu CompAnIon > "Remove CompAnIon…" and a button in Settings (only inside the app): after a confirmation it clears the web view's data, the app's settings and caches (`~/Library/WebKit`, `Caches`, `HTTPStorages`, `Cookies`, `Saved Application State`, `Preferences`, `Application Support` entries for `org.companion.mac`), moves the app to the Trash and quits. It does not touch the device at home or its records |
| Disk image window | A background drawn in the design system (the three-power strip, an arrow from the app to Applications, frame marks around the target, the first-open and remove steps in English and Korean) and Finder settings (window size, 104 pt icons, places, no toolbar). Icon names sit on gray plates so they read in both light and dark mode. The first-open note moved from the image into the picture and the zip |

Results:

| What | Result |
| --- | --- |
| All Python automated tests, Python 3.13.18 | 803: the 786 of 15.2, plus 8 in the new `test_apikey.py`, 3 in `test_executive.py`, 2 for `set-key` in `test_macmini_scripts.py`, 1 in `test_appgate.py`, and three more documentation lines checked. The full run gave 801 passed (310 s) before this section was written; the two command lines in this section were then checked with `test_docs.py` (61 passed) |
| All Python automated tests, Python 3.11.18 | 801 passed (the same run, before this section) |
| Key check against the real service | A made-up key of the right shape: Anthropic's server answered 401, `api-key check` printed "refused" and exited 3. A key of the wrong shape exits 2 without a network call. No real key was used here |
| Shell | `bash -n` and `shellcheck` on `companionctl.sh`: nothing reported. `bash -n` on `macapp/build.sh` |
| Layout audit | A headless Chrome script that lists, on every page, text overflowing its box, elements outside the window and overlapping text boxes. Run at 1440x900 and narrow, at 900, 1280 and 1920 px wide with a 4000 px tall window, and on the graphs page with simulated spikes: nothing listed after the fixes. The graphs were also looked at by eye |
| Native app | Both architectures compile with `-Wall -Wextra` and no warnings, including the remove flow |
| Disk image | 739,328 bytes. Read back out of the built image: the background is byte for byte what `make_dmg_background.py --tiff-only` draws, the `.DS_Store` alias names catalog number 17 (the background's number in that image), the window is 640x488, the icons sit at (170, 214) and (470, 214), Applications is a link to `/Applications`, the executable is mode 755 |

Not checked (needs a Mac): that Finder shows the background, window size and icon places on this image and opens the window by itself; that
the icon names land on their plates; the Keychain prompt in `demo`; `set-key` with the real `sudo` and launchd; the remove flow on macOS
(WebKit data removal, moving the running app to the Trash).

### 15.5 Connect the AI by signing in, eject the installer disk, status in the menu bar (2026-12-12)

The team asked for three things after trying the app: connecting the AI should be a button and a sign-in in the browser, as other apps do,
not a key typed in a terminal; the installer disk should disappear by itself once the app is installed; and the menu bar should show the
current state.

Anthropic does not allow other companies' apps to offer a "sign in with Claude" login (checked 2026-12-11 in Claude Code's legal and
compliance page: third parties should use API keys). OpenRouter does offer a browser sign-in for apps (OAuth with PKCE, localhost
callbacks on any port, or a code shown on the page when there is no callback; the code works once and for 10 minutes; checked on
openrouter.ai's OAuth guide the same day) and serves the same Claude model through an Anthropic-shaped Messages endpoint. The team chose
that path.

| | Change |
| --- | --- |
| Sign-in link and seal | New `pi/companion/aiconnect.py`: PKCE pair, the sign-in link (with `key_label=CompAnIon`), the code-for-key trade and the key check against OpenRouter, the seal (X25519 to the executive's public key, HKDF-SHA256, ChaCha20-Poly1305) and the key store (a 600 file, or the macOS Keychain in `demo`) |
| Executive | `executive/service.py`: makes a key pair at start, announces the public half in `exec.health` (with which AI it uses and the key's last four characters), opens `user.ai_connect`, trades and checks the key, keeps it, swaps its brain to `OpenRouterBrain` (`executive/brain.py`, the official SDK pointed at `https://openrouter.ai/api` with a Bearer key) and reports `exec.ai`. Disconnect deletes the key and returns to the brain it started with. A connected key comes before `executive.provider` |
| Bus | `bus.py`: the `app` role may also publish `user.ai_connect` and hear `exec.ai`; only `exec` may hear `user.ai_connect` |
| App gateway | `appgate/server.py`: `POST /api/ai/connect` (session and app header; at most four sign-ins waiting, one per second), `GET /ai/callback/{state}` (the browser's return, one use, 10 minutes, a small page in English or Korean), `POST /api/ai/code` (paste mode when the app runs on another Mac), `POST /api/ai/forget`. The gateway never sees the key and asks nothing of the internet |
| Page | `app.js`, `i18n.js`, `app.css`: Preferences > AI (now, model, key tail, Connect with OpenRouter, Connect again, Disconnect AI, the wait, the code box, the result), event log lines for the four results, one more line in "What this app can do" |
| Config | `executive.openrouter_model` (`anthropic/claude-haiku-5.5`), `openrouter_key_env`, `key_file`, provider `openrouter`, `app.allow_ai_connect`. `make_mac_config.py` now changes ten lines (`key_file` to `/var/lib/companion/exec/openrouter.key`); `setup_mac.sh` makes that folder for `_companion_exec` (700); `check_install_mac.sh` section 4 checks that only the executive can use it |
| `demo` | Uses a key connected from the app (Keychain) before asking for an Anthropic key; the prompt mentions the button; `--forget-key` removes both. The scenes' own lines still go to the stand-in after a connection |
| Mac app | `macapp/src/main.c`: opens the sign-in page in the default browser (only `https://openrouter.ai/`); menu bar squares for the three powers and a red one while a device is cut, with a menu (the state in words, Open, Quit), drawn from what the page reports; closing the window keeps the app running (Window > Close, Dock click reopens); started from Applications it ejects the installer disk that holds the very same app (retries for about 16 s); started from the disk it asks to be moved to Applications first |

Results:

| What | Result |
| --- | --- |
| All Python automated tests, Python 3.13.18 | 821 passed (337 s): the 803 of 15.4 plus 18 in the new `test_aiconnect.py`. `test_appgate.py` and `test_macmini_code.py` now expect the second app message, the four new routes and ten config lines |
| All Python automated tests, Python 3.11.18 | 821 passed (317 s) |
| Page in headless Chrome | English and Korean: the button, the wait, the browser's return page (and the same link used twice), "connected" with the model and key tail, the event log line and the toast, Disconnect with its confirmation. OpenRouter's pages were replaced by a stand-in page and the code trade by a stand-in function (this computer cannot reach openrouter.ai). No console errors |
| Native app | Both architectures compile with `-Wall -Wextra` and no warnings |
| Disk image | 768,000 bytes, read back as in 15.4 (background, `.DS_Store`, icon places, executable mode 755) |

Not checked: a real OpenRouter sign-in and Claude answering through OpenRouter with tools; the menu bar squares, the menu, the hidden
window's page staying live, and the disk eject on a real Mac.

### 15.6 Connect with ChatGPT (2026-12-12)

The team asked whether the app could connect straight to Claude or ChatGPT. Claude: no. Since February 2026 Anthropic's terms say
Claude Free, Pro and Max logins are only for Claude Code and Claude.ai, and other products must use an API key. ChatGPT: yes. OpenAI's
"Sign in with ChatGPT" (identity in July 2026, plan usage announced at DevDay on 29 September 2026) lets open-source projects and
personal projects that run locally use a signed-in person's ChatGPT Plus or Pro plan with no client secret or API key; paid or hosted
apps join a waitlist first. The flow below follows developers.openai.com/siwc (quickstart, "Registration and sign-in", "Accounts and
sessions", "Token reference", "Models and inference", "Preview limitations"), read 2026-12-12.

| | Change |
| --- | --- |
| Sign-in and tokens | `pi/companion/aiconnect.py`, new "ChatGPT" part: the sign-in link (`auth.openai.com/api/accounts/authorize`, `response_type=code`, `client_id=dynamic_agent_client` plus `agent_name_hint` the first time and the issued client id after that, the five scopes, `resource=https://api.openai.com/v1`, `state`, `nonce`, PKCE S256, `ext_agent_host_id`, `redirect_uri=http://127.0.0.1:<port>/ai/chatgpt/callback`); checks on the returned values (state, cancel, client id); the code trade and the refresh (form posts to `auth.openai.com/api/accounts/oauth/token` with `resource`, no secret); ID token checks (signature against the keys named by OpenAI's OpenID configuration, RS256 or ES256, issuer, audience, expiry, nonce); the plan-use scope check; the model list (`GET /v1/models`, `models[]` with `visibility == list`); revocation; `ChatGPTSession` (renews the one-hour access token five minutes early, saves each replacement refresh token, one renewal at a time); `ChatGPTStore` (a 600 file, or one Keychain item in `demo`; never the access or ID token) |
| Executive brain | `executive/brain.py`: `ChatGPTBrain` calls `POST https://api.openai.com/v1/responses` with `store: false`, `stream: true`, `instructions` (the same system prompt), function tools made from the same tool list, and `include: ["reasoning.encrypted_content"]`; none of the fields OpenAI rejects on this route. It runs tool calls itself as `AnthropicBrain` does, sends reasoning and calls back without ids, and keeps earlier turns in `input`. Plan limits become the brain status `cloud_limit`, a lost sign-in `cloud_signin` |
| Executive service | `executive/service.py`: announces `chatgpt: {host, client}` in `exec.health` (not secrets), opens the sealed ChatGPT bundle, trades and checks it, picks the model (`executive.chatgpt_model` if the account has it, otherwise the first listed), keeps the sign-in in `chatgpt.json` next to `key_file`, swaps its brain, and reports `exec.ai` with `via: chatgpt`. One connection at a time: connecting ChatGPT deletes the OpenRouter key; connecting OpenRouter or Disconnect revokes the ChatGPT sign-in at OpenAI and deletes it. Starts from a saved sign-in |
| App gateway | `appgate/server.py`: `POST /api/ai/connect` takes `{"via": "chatgpt"}`; new `GET /ai/chatgpt/callback` (one use, 10 minutes, cannot take an OpenRouter state and the other way round); `POST /api/ai/code` also takes the pasted return address (a wrong paste keeps the sign-in waiting). The return page names ChatGPT or OpenRouter. The gateway still asks nothing of the internet and never sees a token |
| Page | Preferences > AI: two buttons (Connect with OpenRouter, Connect with ChatGPT; "again" on the one in use), the address box for an app on another Mac, the model, notes on who pays, new reasons and two brain states in English and Korean; the event log line names which AI was connected |
| Config | `executive.chatgpt_model` (empty: the first model the account lists). No new Mac mini config line: the sign-in lives in the same folder as `key_file` |
| Mac app | `macapp/src/main.c` opens `https://auth.openai.com/` as well as `https://openrouter.ai/` in the default browser, nothing else |
| `demo` | Uses a ChatGPT sign-in saved in the Keychain (account `chatgpt-session`) first; `--forget-key` removes it too |

Results:

| What | Result |
| --- | --- |
| New `test_chatgpt.py` | 21 passed. OpenAI's servers were replaced by a stand-in built from the documentation (this computer cannot reach `auth.openai.com`, `api.openai.com` or `developers.openai.com`; the docs were read through a fetch tool). The streaming reader was run against a local HTTP server |
| All Python automated tests, Python 3.13.18 | 842 passed (337 s): the 821 of 15.5 plus 21 in the new `test_chatgpt.py` |
| All Python automated tests, Python 3.11.18 | 842 passed (330 s) |
| Page in headless Chrome | English and Korean: both buttons, the wait, the return page "Signed in to ChatGPT", "connected" with the model, the event log line, the address box when the page is opened through a LAN address, connecting by pasting, Disconnect. OpenAI's sign-in page was a stand-in page and the token trade a stand-in function. No console errors. `macapp/previews/chatgpt_connect_ko.png`; `ai_connect_ko.png` was taken again with the two buttons |
| Native app | Both architectures compile with `-Wall -Wextra` and no warnings |
| Disk image | 768,000 bytes, read back as in 15.4 |

Not checked: a real ChatGPT sign-in and consent, OpenAI's real responses (the JWKS address in its OpenID configuration, the model
list's order, whether the Responses route accepts reasoning items sent back without ids), GPT answering with tools on a real plan,
plan limits, and a long refresh token in a Keychain item through `security -i`.

Fix after the first real try (2026-12-12): OpenAI's sign-in page answered `invalid_authorize_request` with
`param: ext_agent_host_id`. The first version named the executive `companion-` plus random letters. OpenAI's docs ("Accounts and
sessions") accept only `urn:uuid:` with a hyphenated UUIDv4, a JWK thumbprint URI (`urn:ietf:params:oauth:jwk-thumbprint:`) or
`did:key:`. `new_host_id()` now makes `urn:uuid:` plus a random UUIDv4 and `HOST_ID_RE` accepts only that form; a saved sign-in with
the old form is ignored (none can exist, because no sign-in got through). New test `test_host_id_is_a_uuid_urn`:
`test_chatgpt.py` 22 passed. Only Python files changed, so the disk image and the zip stay the same.

### 15.7 Picking the model, the time, conversation, the return page and the menu's map (2026-12-12)

After the first real ChatGPT sign-in the team asked for four things: pick the model (the executive had taken the first model the
account listed, the largest and slowest), a return page that is not empty, an executive that knows the time and can hold a
conversation, and a menu bar menu with the powers' colors and a picture of the home.

| | Change |
| --- | --- |
| Model choice | `pi/companion/aiconnect.py`: the ChatGPT model list keeps the display name (`[{id, name}]`, at most 30, checked ids); new `openrouter_models()` reads `GET https://openrouter.ai/api/v1/models` down to `anthropic/claude-*` models that take tools; `light_model()` and `pick_model()` start on a light model (a name with `terra`, `mini`, `haiku`, `luna`, `flash`, `lite`, `nano` or `fast`, in that order) unless the config names one on the list; `KeyStore` keeps the OpenRouter model next to the key (`openrouter.key.model`, or the Keychain account `openrouter-model` in `demo`) |
| Executive service | `executive/service.py`: announces `models` in `exec.health`; a sealed `{"model": id}` in `user.ai_connect` switches the model if it is on the list (`exec.ai` state `model_set`, or `failed` with `unknown_model` or `not_connected`); the ChatGPT choice is kept in `chatgpt.json`; OpenRouter's list is read after connecting and on start; a ChatGPT sign-in saved by 15.6 (no list, the first model chosen by itself) gets the list on start and moves to the light model. Replies to the app may now be 1,200 characters (the device screen still shows 400) |
| Executive brain | `executive/brain.py`: the instructions now ask for a friendly general assistant besides running the home (the separation of powers and the tool rules are unchanged), say that it cannot look things up on the web, ask it to answer in the language of the person's latest message (Korean in polite 해요체; the app's language only when it cannot tell), and end with a line such as `Now: Saturday 2026-12-12 09:38, local time on this home's device (UTC+09:00, Asia/Seoul).`, made fresh for each request from the Mac mini's clock and time zone. The same for Claude, OpenRouter and ChatGPT |
| App gateway | `appgate/server.py`: new `POST /api/ai/model` (`{"model": id}`; session, app header, same origin; only a model in the executive's list; sealed for the executive like a sign-in). The return page shows the CompAnIon face (the same drawing as the app's) and three steps: signed in, the executive checks it, see the result in CompAnIon. No script on that page |
| Page | Preferences > AI: a Model list once connected (names shown, ids sent), "switching", "now uses", the reason when it fails, a note that a lighter model is faster and cheaper; the event log line for the change. For the menu bar: the page draws a 268 x 100 map (the three powers joined to the devices by curved cables in their colors; dashed for the audit; dotted gray when down; red squares with a slash for cut devices) and sends it with colored lines |
| Mac app | `macapp/src/main.c`: the menu is dark, starts with the map picture (an image in a menu item; a PNG data address under 300,000 characters and a sane size, or it is left out), then one line per power with a filled or empty square in its color, then Open and Quit. Older pages that send only words still work |

Results:

| What | Result |
| --- | --- |
| New `test_ai_models.py` | 8 passed: OpenRouter's list (filtering, names, errors), keeping the OpenRouter model, switching the ChatGPT model, switching the OpenRouter model (refusals, kept after a restart, back to the light model after reconnecting), the gateway passing only listed models and logging the change, the face on the return page, a configured model winning, a ChatGPT sign-in saved without a list (gets the list and the light model on start; a chosen model stays and the list is not read again) |
| Changed tests | `test_executive.py`: the language line and the new `test_system_prompt_carries_the_local_time`; `test_chatgpt.py`: the model list with names, the light model chosen (22 passed); `test_appgate.py`: the new route. `conftest.py` replaces OpenRouter's model list with a fixed one so no test reaches the internet |
| All Python automated tests, Python 3.13.18 | 851 passed (287 s): the 842 of 15.6, plus the host id test of 15.6, 7 in `test_ai_models.py` and 1 in `test_executive.py`. After the eighth `test_ai_models.py` test was added: 851 passed and 1 failed (289 s); the failure was `test_sink_tool.py`, which this change does not touch (the traffic sink took longer than 10 seconds to stop after Ctrl-C), and it passed three times when run on its own |
| All Python automated tests, Python 3.11.18 | 850 passed, 1 failed (286 s), before the eighth `test_ai_models.py` test: the same `test_sink_tool.py` wait, while the disk image was being built at the same time; run again on its own it passed. After the eighth test: `test_ai_models.py`, `test_chatgpt.py`, `test_aiconnect.py`, `test_executive.py`, `test_appgate.py` and `test_docs.py`: 189 passed |
| Page in headless Chrome | English and Korean: after connecting ChatGPT (stand-in) the Model list shows four names with the light one chosen; choosing another switches it and says so; no console errors. The return page in both languages at 1200 pixels wide, in Korean at 420, and the "sign-in failed" form. The menu's map in three states. `macapp/previews/ai_model_ko.png`, `macapp/previews/menubar_map.png` |
| Native app | Both architectures compile with `-Wall -Wextra` and no warnings |
| Disk image | 774,144 bytes, read back as in 15.4 |

The character's name (2026-12-12, the team chose Ion, 이온 in Korean): the executive's instructions now begin "You are Ion (in
Korean, 이온), the voice of CompAnIon"; the stand-in answers "what's your name" and "who are you" (English and Korean) with its
name; the app labels the executive's replies "Ion" / "이온", the message box reads "Message Ion, the executive", the first run's
second step says "I'm Ion. What should I call you?", and the sign-in return page shows the name under the face. New test
`test_the_stand_in_says_its_name`; `test_ai_models.py` 9 passed, and with `test_executive.py`, `test_chatgpt.py`, `test_appgate.py`,
`test_aiconnect.py` and `test_docs.py` 190 passed on Python 3.13; the whole suite on Python 3.13: 852 passed and 1 failed (the same
`test_sink_tool.py` wait as above, which passed on its own). Checked in headless Chrome in Korean: the talk page
(`macapp/previews/ion_talk_ko.png`), the first-run step, the return page at 1200 and 420 pixels wide.

Not checked: the menu on a real Mac (the picture inside a menu item, the dark menu, the colored squares), the real model lists from
OpenAI and OpenRouter (names, order, which ones a plan allows), and how each model answers in Korean or keeps to the rules in a long
conversation.

### 15.8 Adding a device with the judge button (2026-12-12)

The team asked for a simpler way to add a new device that stays just as safe. Before this, a new device meant finding its MAC, writing it
into `config.yaml`, writing it into `judge_config.h`, flashing the judge chip again and restarting. The team chose to add it with the judge
box button: the chip finds the device in the air by itself, and a person presses the button to confirm. The Mac mini and the app only
show what the chip reports.

| | Change |
| --- | --- |
| Judge chip rules (v0.4) | `firmware/judge_core/judge_core.c`, `.h`: a 5 second hold starts adding (look for a MAC that is not on the list and joins our router after the hold, switch each free output off for 3 seconds to find the one it hangs on, then wait 60 seconds for a short press); a 10 second hold removes the one added device that has been silent for 60 seconds or more; 30 seconds or more does nothing. Refused while any device is cut, when the list is full (8), when two new devices joined at once, or when the chip has no storage. The added devices are kept in a sealed table in the chip's storage (NVS, encrypted on a locked board) and survive restarts; a damaged table is ignored. New serial lines `DEV`, `ENROLL`, `NEWDEV` and new events. The commands from the Mac mini are still only `CUT`, `REQ` and `STATUS` |
| Board code | `judge_idf/main/judge_main.c` and `judge_sniffer_v3.ino`: save and load the table in NVS. `judge_config.h` section 5 (`JUDGE_ENROLL_*`) and an optional `JUDGE_AP_BSSID` |
| Simulator | `firmware/host/judge_sim.c`: `!hold <ms>`, `!sta <mac> <B/s> <output> <boot ms>`, `!sta <mac> on|off`, `--table-file` (a file in place of NVS) |
| Hub | `pi/companion/hub.py`: reads the `DEV` list after `HELLO`, follows `ENROLL` lines, publishes the list as `judge.devices` when it changes and every 5 seconds, and no longer warns about a mismatch for devices the chip added |
| Every service | `pi/companion/enrolled.py` (new): checks the list's shape and adds the chip's devices to each service's own device list. The executive, the audit, the screen and the app gateway take `judge.devices` and rebuild their tables without a restart. The audit gets only the checked fields. A `devices:` entry in `config.yaml` with the same name wins; a MAC that config gives another name is skipped |
| App | `appgate/static/app.js`, `i18n.js`, `app.css`: a "New devices" card on the Overview page with the steps (look, find the output, press to confirm, saved), the MAC and output found, the devices the chip has heard but does not know, and a hint when nothing is happening. The app has no button for any of it. `state.py` adds `enroll` and `strangers` to the snapshot, and each device row gets `enrolled` and `relay` |
| Stand-in and demo | `FakeJudgeLink` in `judge_link.py` behaves like the simulator for all of this. The demo gained scene 5: a new device is plugged into relay 3 (output 4 on the box), the button is held, the chip finds it, the button is pressed, and the next round removes it again |

Results:

| What | Result |
| --- | --- |
| PC unit tests (`make -C firmware/host all test`) | Judge chip rules: 257 items passed (125 before). The new ones cover finding the output, watch only, every refusal, learning the router's address, removing, a damaged or clashing table, learning thresholds, button timing, and `NEWDEV` lines. Fake device: 79 passed. Memory error checking on |
| `firmware/tools/sync_core.py --check` | The Arduino copies match |
| New `pi/tests/test_enroll.py` | 12 passed: the new serial lines, the rules for adding to the device list, the config name winning, odd lists refused, a whole adding round through the simulator and through the stand-in (the app snapshot asks for the press, the executive can cut the new device, the button restores it, it survives a judge restart, removing it), refusal while a device is cut, a second process following the hub, and the stand-in and the simulator printing the same `ENROLL` lines |
| Changed tests | `test_hub.py`, `test_serial_link.py` (version 0.4); `test_cli.py` (the demo now waits for scene 5 and checks that `dev_3fa2` was added on relay 3) |
| All Python automated tests, Python 3.13.18 | 865 passed (about 5 minutes). The 36 router script tests ran after `dash` and `ssh-keygen` were installed in this container; the first full run skipped them for lack of those tools |
| All Python automated tests, Python 3.11.18 | 865 passed (about 6 minutes), with the final code and documents |
| ESP-IDF v5.5.6 builds | All four builds (unlocked, case log signing, locked, release) finish with no `warning:` line. `companion_judge.bin`: 675,920 bytes unlocked (666,912 before), 697,888 with signing, 724,992 locked and release (the same as before). Run in the Docker image `espressif/idf:v5.5.6` with a throwaway signing key that was deleted afterwards |
| Page in headless Chrome | The card in every step (idle, finding the output, waiting for the press, saved, removing, removed), in Korean, while the demo ran scene 5. No console errors apart from the missing favicon. `macapp/previews/enroll_confirm_ko.png`, `macapp/previews/enroll_saved_ko.png` |

Not checked (needs the real judge box): whether the chip really hears a new device's authentication, association and key exchange frames on
our router's channel, whether a real camera or plug goes quiet within 3 seconds of losing power and joins again within 2 minutes, the
button timing by hand, NVS on a locked board, and the Arduino IDE build. The judge chip has to be flashed once with v0.4.

## 16. iPhone app (2026-12-12)

On 2026-12-12 an iPhone app was added (`ios/`, `ios/README.md`), with a second, phone-only server inside the app gateway.
**Unlike sections 14 and 15, the app was built and tested on a Mac**: a GitHub-hosted macOS runner (Xcode 26.6, the iPhone 17 Pro simulator on iOS 26.5),
driven by `.github/workflows/ios-app.yml`. It has still not run on a real iPhone, a real Mac mini or the real router.

### 16.1 What was added and what was changed

| | Files |
| --- | --- |
| New, iPhone app | `ios/`: SwiftUI app (`CompAnIon/`: overview with the power circuit, talk with voice, history and event log, statistics, preferences, first setup, demo, Siri phrase), unit tests (`CompAnIonTests/`), screenshot tour (`CompAnIonUITests/`), project generator and strings, icon and demo data tools (`tools/`), store text and privacy policy (`AppStore/`) |
| New, phone gateway | `pi/companion/appgate/phone.py` (self-signed certificate, the pairing proof, the Bearer key, the QR link), `pi/tests/test_phone_gateway.py` (13) |
| Changed | `appgate/server.py` (`create_app(..., phone_fp=...)`: HTTPS on 8443, Bearer key, signed pairing, only the view and talk routes: no `/static`, `/api/ai` or `/ai`), `pairing.py` (phone sessions), `store.py` (`via` phone and voice, history search `q`), `config.py` and `config.example.yaml` (section `phone:`), `__main__.py` (`demo --phone`, `phone-code`), `make_mac_config.py` (now eleven lines: also `phone.enabled`), `companionctl.sh` (`phone-qr`), `deploy/router/` (`phone-port on|off`), `deploy/macos/README.md` section 17 |
| Brought in from the Mac app | The 12-11-macapp changes of sections 15.5 (OpenRouter sign-in), 15.6 (ChatGPT sign-in) and 15.7 (picking the model, the character's name Ion), so this folder is the newest whole copy. The phone server opens none of their routes, including `/ai/chatgpt/callback` and `/api/ai/model`: the iPhone shows which AI the executive uses but cannot change it |

### 16.2 Results

| What | Result |
| --- | --- |
| All Python automated tests, Python 3.13.18 | 867 passed (299 s), including the 13 phone gateway tests and the tests of sections 15.6 and 15.7 |
| All Python automated tests, Python 3.11.18 | 867 passed (291 s) |
| PC unit tests for the judge chip rules and the fake device | passed (the firmware did not change) |
| iPhone app build | Debug for the simulator and Release for `generic/platform=iOS` (unsigned) both build with Xcode 26.6 |
| iPhone app tests | 33 passed, 0 failed, 0 skipped (commits b6fdce3 and b7aeb41, the second with the character's name, Ion; 32 of them also on ff80624, and on d2207e6 after the bottom bar became the system tab bar, drawn in Liquid Glass on iOS 26): 29 unit tests, the live test against `demo --phone` on the runner (5 s), and three screenshot tours (English 1 min 23 s, Korean 1 min 8 s, first setup 42 s) |
| Screenshots | 33 (12 screens plus the AI consent screen in each language, and 7 first-setup steps), 1206 × 2622, kept on the `ios-ci-output` branch |

What the iPhone tests cover: the pairing proof against the same known vector as the Python tests, code typing forgiveness, the QR link and addresses,
the live event stream parser (split chunks, comments, a stream captured from `demo --phone`), every server reply the app reads (captured from the demo),
the AI status event, both languages having every word, Korean particles, the demo's lamp and plug commands in both languages and its refusals
(audit settings, a cut camera), and, against the real Python demo on the runner, pairing over HTTPS with the pinned certificate, a wrong code,
a wrong certificate, speaking by voice and reading the reply from the live stream, history search, and disconnecting.

What the live test found on the way: the event stream (`/api/events`, read with `URLSession.bytes(for:)`) did not ask the pinning
delegate about the self-signed certificate and failed with -1202, although every other request worked. The delegate now also answers
task-level challenges and is passed to `bytes(for:delegate:)` (commit 5a4c872). The test itself first spoke before the stream was open
and so missed its own message; it now waits for the first event (commit ff80624).

### 16.3 Not checked (for the team, with a real iPhone)

- The microphone, on-device recognition of Korean, the local network permission prompt and the camera scanning a real QR code.
- Siri phrases in Korean ("CompAnIon에게 말하기").
- The router's `phone-port` forward on the real GL.iNet router, and Tailscale for use away from home.
- App Store review. The consent screen for messages that may reach a cloud AI (guideline 5.1.2(i)) and the demo for reviewers are in place, but no review has happened.

## 17. Voice fix, reply voice and iPhone Duo (2026-12-12)

### 17.1 What was added and what was changed

| | Files |
| --- | --- |
| Voice input fix | `ios/CompAnIon/Voice/AudioLine.swift` (new): one audio session for listening and reading aloud, set up off the main thread, category `.playAndRecord` set only while the session is inactive, a fresh audio engine for every listen. Before, reading a reply switched the session to `.playback` while it was active and the next listen reused the old engine, so only the first voice command was heard ("Abandoning I/O cycle because reconfig pending" in the Xcode log) |
| Reply voice on the Mac mini | `pi/companion/appgate/speech.py` (new): Supertonic 3 (Supertone, code MIT, weights OpenRAIL-M) on ONNX Runtime, CPU only, pinned to revision `aafc6e3`, 17 files, about 398 MB, every file checked by hash. `GET /api/speech?n=<reply>&style=F1` reads one of the executive's replies (never free text), `?sample=1&lang=ko` reads a fixed greeting for choosing a voice. The reply to a voice command from the phone is read ahead as soon as it appears (other replies, such as the demo's scenes, are not, so no time is spent on sound nobody hears), and the last 12 are kept |
| iPhone side | `Voice/Speaker.swift` (the Mac mini's voice first, the best installed iPhone voice if the Mac mini has no model or does not answer in time), `UI/SettingsView.swift` (reply voice section with a preview), `Net/Models.swift` (`speech` in `/api/state`) |
| Install | `companionctl.sh voice-model` fetches the model to `/var/lib/companion/voice/supertonic-3`; `make_mac_config.py` now changes twelve lines (also `speech.model_dir`); `python -m companion voice-model fetch` (and `check`) for the demo; `deploy/macos/README.md` section 17 |
| iPhone Duo | `ios/CompAnIon/UI/WideLayout.swift` (new): on a wide screen (700 pt or more) the overview uses two columns, statistics four numbers in a row, and the other pages a readable column of 760 pt. `ios/ci/duo_shots.sh` (new) photographs every tab folded, open and open turned sideways |
| Tools | `pi/tools/voice_check.py` (new): reads Korean and English sentences with the real model and has Whisper (`large-v3-turbo`) write down what it hears |

### 17.2 Results

| What | Result |
| --- | --- |
| All Python automated tests, Python 3.11.18 | 885 passed (292 s) |
| All Python automated tests, Python 3.13.18 | 883 passed and 2 failed (`test_macmini_router.py`) while the 3.11 run went on at the same time on the same machine; that file run alone then passed (36 passed) |
| Voice check on Linux (CI `voice` job, 4 CPUs) | 5 of 5 sentences heard back correctly: character error rate 0.000, 0.000, 0.020, 0.000, 0.000 (Korean F1, M1, a long F2 sentence in chunks, English F1, M1). 4.4 s of speech in 0.6 s, 19.1 s of speech in 2.5 s, model load 0.5 s |
| Model download | All 17 files matched their pinned hashes in CI |
| Voice speed on the CI Mac (before the simulator starts) | 4.4 s of speech in 2.5 s, 19.1 s in 9.0 s. While the simulator and the tests run on the same 3-core machine, a 16-character reply took 114 s with three threads, so the CI demo now uses one thread (`COMPANION_SPEECH_THREADS=1`) and the live test asks again for up to 180 s. A Mac mini M4 does not share its cores with a simulator |
| iPhone tests, iPhone 18 Pro, iOS 27.2, Xcode 27.2 | 41 tests: 40 passed; the live voice test failed on time as above. The next try (cef6029) read every reply ahead, including the demo's scenes, which kept the runner busy (61 characters in 231 s) until the phone's own request was dropped; now only the reply to the phone's voice command is read ahead. With that (f5bcfd4): **41 of 41 passed**. In the live test the Mac mini's voice for the reply was ready 4.0 s after it was spoken (16 characters in 4.1 s, one thread, while the simulator ran) and the Korean sample took 5.8 s |
| Release build for a real iPhone | builds (unsigned) |
| iPhone Duo simulator, iOS 27.2 | builds, the Korean screenshot tour passes on the outer screen (13 screens), 18 screenshots in three postures. Outer screen and open screen turned sideways: one column, tab bar at the side or floating at the bottom. Open screen (951 × 669 pt): two-column overview, readable columns elsewhere. The first outer screenshot was taken before the app had drawn; the script now opens the app once before taking pictures |

### 17.3 Not checked

- The voice fix on a real iPhone (the simulator has no real microphone path).
- The reply voice on a real Mac mini M4, and how long a reply takes there.
- A real iPhone Duo. Folding in the simulator uses `hinge` (artemnovichkov/hinge v0.3.1, MIT), which sends an unpublished signal; it may break with a new Xcode.

### 17.4 Brought in from the Mac app

Section 15.8 (adding a device with the judge button, `main` fe372a0) is in this folder too, together with the talk changes of this
section (Ion's small face beside each reply, a card for each device the executive switched). The phone only shows the new state
(`enroll`, `strangers`, `enrolled` and `relay` on each device); it cannot start or confirm an enrollment. All Python automated tests:
898 passed on Python 3.13.18 and on 3.11.18. PC tests of the judge chip rules: 79 checks passed.

iPhone CI for that commit: 40 of 41 iPhone tests passed, both tours and the iPhone Duo job passed. The one failure was the live
connection test: the phone gateway of the demo did not answer `/api/hello` within 6 seconds, twice in a row, while the simulator
was starting on the same 3-core CI Mac. The demo of the same code, run on Linux and asked once a second for a whole round of scenes,
answered every time within 13 ms. The live test now tries again for up to 90 seconds when the gateway does not answer (any other
error still fails at once), and the CI keeps the load of the Mac after the tests (`host-after-tests.txt`).
