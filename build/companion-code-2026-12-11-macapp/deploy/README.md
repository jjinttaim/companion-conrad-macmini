# Raspberry Pi install guide

The steps to install the CompAnIon central brain on a Raspberry Pi 5 and start it. Do not run it all in one go;
check the result of each step before moving on.

> Claude wrote the scripts in this folder, and they have only been run inside a throwaway container cut off from the internet
> (`docs/VERIFICATION.md` section 6). They have not been run on a real Raspberry Pi yet. The first time, always read through a
> `--dry-run`, and if an error appears, pass on the message exactly as shown.

**This guide is for the Raspberry Pi edition.** For the Mac mini edition (added 2026-12-10), install with `deploy/macos/README.md` and set up the IoT router with
`deploy/router/README.md` instead. Nothing in this guide changed for it.

## What is in this folder

| File | What it does |
| --- | --- |
| `setup_pi.sh` | Install: a user per role, code copy, Python virtual environment, folders and permissions, config files, systemd registration, (optional) IoT-only Wi-Fi |
| `check_install.sh` | Install check: confirms that the role separation is really in place. Changes nothing |
| `audit_experiment.sh` | Comparison experiment only: restart the audit service for a while with an auditor stand-in (`docs/EXPERIMENT.md` section 10) |
| `make_pi_config.py` | Called by `setup_pi.sh`. Turns the example config into one with install paths and writes `/etc/companion/config.yaml` |
| `systemd/` | Four service files and the group unit (`companion.target`), examples of the secret files (`exec.env.example`, `audit.env.example`) |
| `homeassistant/` | Installing Home Assistant and making the executive's own token |
| `ollama/` | Installing on-device audit A (Ollama, Qwen 3.5) |
| `kiosk/` | Showing the hologram face full screen at startup |
| `companion.env.example` | Only for running on a laptop during development (not used on a Pi install) |

## What the install looks like

| Location | Owner and permissions | What |
| --- | --- | --- |
| `/opt/companion` | root, other users can only read | Code and the Python virtual environment (`venv/`). The services cannot change the code |
| `/etc/companion/config.yaml` | root:companion 640 | Config. Only the group companion can read it |
| `/etc/companion/exec.env` | root 600 | The executive's keys (cloud model, Home Assistant token) |
| `/etc/companion/audit.env` | root 600 | Audit B's key |
| `/var/lib/companion/hub` | companion-hub 750 | Case log, lines sent by the judge chip, the judge chip's public key |
| `/var/lib/companion/audit` | companion-audit 750 | Number auditor model, usual baseline, collected normal numbers |
| `/run/companion/bus.sock` | companion-hub:companion 660 | Message bus between the powers (made when the hub starts) |

There is one Linux user per role: `companion-hub`, `companion-exec`, `companion-audit`, `companion-screen`.
Only root can read the two secret files, and systemd hands each one only to its own service. So the executive cannot read the
audit's key, and the audit cannot read the executive's. The bus decides the role from the Linux user, so even if the executive
process says "I am the audit", it is not accepted.

## 0. What you need

- Raspberry Pi 5, Raspberry Pi OS 64-bit (Bookworm or Trixie).
- **Wired internet (eth0).** The built-in Wi-Fi (wlan0) becomes the IoT-only hotspot, so the Pi uses the wire for its internet.
- Copy this whole folder to the Pi's home folder (for example `~/CompAnIon`). A USB stick is fine.
- Judge chip: an ESP32-S3 flashed as `firmware/README.md` says, and a USB **data** cable.

## 1. Install

```bash
cd ~/CompAnIon
sudo bash deploy/setup_pi.sh --dry-run     # only show what it would do (changes nothing)
sudo bash deploy/setup_pi.sh               # install (leaves the hotspot alone)
```

To also create the IoT-only Wi-Fi (2.4GHz, fixed channel, devices isolated from each other), add `--hotspot`. This drops any other
Wi-Fi connection on wlan0, so do it with a monitor and keyboard attached, or over the wire. It asks for a password (12 characters or more).

```bash
sudo bash deploy/setup_pi.sh --hotspot
```

- Safe to run more than once. Existing config files and secret files are not overwritten.
- The person who ran it with `sudo` joins the group companion and can use `say`, `monitor` and the experiment runner. It takes effect after **logging in again**.
- Without internet, `--skip-packages` skips `apt` and `pip`. Run the `pip install` command it shows yourself later.
- If you changed the code in `~/CompAnIon`, run `setup_pi.sh` again to bring it into `/opt/companion` (the config and keys are left as they are).

## 2. Editing the config

```bash
sudo nano /etc/companion/config.yaml
```

Must change:

| Item | What to put |
| --- | --- |
| `mac` under `devices:` | Each device's real MAC (device info in the Tapo app, or `ip neigh` after the device joins the hotspot) |
| `relay_channel`, `thresh_bps` under `devices:` | The relay number in the judge box (low-voltage devices only), and the value measured as in (`firmware/README.md` "Setting thresholds") |
| `ha_entity` under `devices:` | The Home Assistant entity names of the lights and plugs |
| `network.wifi_channel` | The hotspot channel. Must equal `JUDGE_WIFI_CHANNEL` on the judge chip |
| `home_assistant.allow_entities` | Entity names of the lights and plugs the executive may switch (cameras cannot be put here) |
| `audit.llm.cloud_base_url`, `cloud_model` | Audit B. A model from a **different company** than the executive's. Leave empty to turn audit B off |
| `screen:` | Screen orientation and reflection correction (`deploy/kiosk/README.md`) |

After editing, check it. There should be no line that starts with "Problem:".

```bash
cd /opt/companion/pi
sudo -u companion-hub ../venv/bin/python -m companion check --config /etc/companion/config.yaml
```

The device table to paste into the judge chip config (`judge_config.h`) comes from the same config. Paste the table into
`firmware/judge_config/judge_config.h` on the laptop that flashes the judge chip, and flash it again.

```bash
../venv/bin/python -m companion judge-table --config /etc/companion/config.yaml
```

## 3. Keys and tokens

```bash
sudo nano /etc/companion/exec.env      # ANTHROPIC_API_KEY, HA_TOKEN
sudo nano /etc/companion/audit.env     # AUDIT_B_API_KEY (only when audit B is used)
```

- The key for the executive's cloud model is an API key made in the Claude Console. If it is empty, a stand-in that understands only fixed phrases takes over.
- Make the Home Assistant token with a user that is **not an administrator**, as in step 3 of `deploy/homeassistant/README.md`.
- Do not put these two files on GitHub, in a messenger or on a shared drive.

## 4. Home Assistant, audit A, judge chip

1. Home Assistant: `deploy/homeassistant/README.md` (install, register the Tapo devices, token, check with `ha_smoke_test.py`).
2. Audit A: `deploy/ollama/README.md` (make the `companion-audit` model). Without it, the fixed rule gives the verdict instead.
3. Judge chip: flash it as `firmware/README.md` says and plug it in over USB. Lock it (`docs/LOCKING.md`) only after the comparison experiment.

## 5. Starting and watching

```bash
sudo systemctl start companion.target           # start the four services at once
systemctl status 'companion-*'                  # state
journalctl -u companion-hub -f                  # the hub's log (exec, audit, screen look the same)
sudo bash /opt/companion/deploy/check_install.sh   # check that the role separation is really in place
```

Every line of `check_install.sh` should start with "OK". If the judge chip is not plugged in or the hotspot is not made yet, those
lines start with "PROBLEM" or "SKIPPED".

After editing the config, restart with `sudo systemctl restart companion.target`. To stop: `sudo systemctl stop companion.target`.

From the operator account (the person who typed `sudo` during the install) you can talk to CompAnIon or watch the messages going by.

```bash
cd /opt/companion/pi
../venv/bin/python -m companion say --config /etc/companion/config.yaml --wait 10 turn on the desk lamp
../venv/bin/python -m companion monitor --config /etc/companion/config.yaml --topic 'judge.*'
```

## 6. Collecting usual traffic and training the number auditor

Right after the install, the number auditor is a practice model made from synthetic data. Train it after collecting about a week of usual traffic.
The steps are in `docs/EXPERIMENT.md` section 4.2 (collect with `audit.learn_baseline: true`, set it back to `false`, then `train`).
Numbers from the 100 comparison-experiment scenarios are never used for training. `train` stops if it finds such rows.

## 7. Screen autostart

`deploy/kiosk/README.md`. The screen server accepts only the browser on the same Pi (`http://127.0.0.1:8080`).

## 8. Remote camera view (only after button approval)

If you say something like "Show me the living camera" to the executive AI, the executive only sends an approval request (REQ) to
the judge chip. When the button on the judge box is pressed, remote view opens for the approval time only (300 seconds by default), and
closes when the time ends or the camera is blocked.

If `executive.remote_view_command` in the config is empty, only the screen state changes. To watch the real video from a laptop on the
upstream network, use the relay.

```yaml
executive:
  remote_view_command: "/opt/companion/venv/bin/python tools/view_relay.py --to {ip}:554"
```

Only while approved can the laptop watch `rtsp://<Pi wired address>:8554/stream1`. `{ip}` is replaced with the camera's current
address, found by its MAC in the Pi's neighbour table. For the camera account, see `docs/EXPERIMENT.md` section 4.3.

## 9. When a service does not start

The service files hold hardening settings that narrow what each role can do. If some line does not suit Raspberry Pi OS and a
service does not start, look at the log first.

```bash
systemctl status companion-audit
journalctl -u companion-audit -n 50 --no-pager
```

| Symptom | What to look at |
| --- | --- |
| A start failure such as `status=226/NAMESPACE` | The `ProtectSystem=strict`, `ReadWritePaths`, `PrivateTmp` lines |
| The audit cannot read `conntrack` (`Operation not permitted`) | The audit's `AmbientCapabilities=CAP_NET_ADMIN`. Also whether `sysctl net.netfilter.nf_conntrack_acct` is 1 |
| The hub cannot open the judge chip's port | The port name (`judge.port`, usually `/dev/ttyACM0`), the hub's `SupplementaryGroups=dialout` |
| The screen cannot be seen from another device | Blocked on purpose. See the `host: 0.0.0.0` note in `deploy/kiosk/README.md` |
| The executive cannot reach Home Assistant or the cloud | Token and key (`exec.env`), `home_assistant.base_url`, wired internet |

If a line has to be relaxed for a while, do not edit the original file; use an override file.

```bash
sudo systemctl edit companion-audit       # in the editor that opens, for example:  [Service]  then on the next line  ProtectSystem=full
sudo systemctl restart companion-audit
```

Write down which line you relaxed and why (the error message). The separation that line kept is weakened by that much. To undo it:
`sudo systemctl revert companion-audit`.

## 10. Things used only for the comparison experiment

- Auditor stand-ins: turn one on with something like `sudo bash /opt/companion/deploy/audit_experiment.sh on --standin number=blind`, and
  always finish with `sudo bash /opt/companion/deploy/audit_experiment.sh off`. While one is applied, `check_install.sh` reports it on a "PROBLEM" line.
  It disappears by itself on reboot. Details in `docs/EXPERIMENT.md` section 10.
- Changing the protection setup (`protection`) to `none` or `single_ai` is also only for experiments. Set it back to `separation` afterwards
  (the list of things to put back in `docs/EXPERIMENT.md` section 16).

## 11. Updating and rolling back

- New code: copy the new folder to the Pi, run that folder's `deploy/setup_pi.sh` again, then `sudo systemctl restart companion.target`.
- Rolling back: keep the old folder instead of deleting it; running that folder's `deploy/setup_pi.sh` again brings back the old code.
  The config, keys and records stay. If new code needs new config items, `check` tells you.
