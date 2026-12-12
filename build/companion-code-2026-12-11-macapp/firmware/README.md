# CompAnIon judge chip firmware v0.4

The judge chip (ESP32-S3) is CompAnIon's judicial power. It never joins the Wi-Fi; it only listens to the signals in the air and
measures for itself how much each guarded device sends. If a device sends a lot without approval, it cuts that device's power with a relay.
Even if the Raspberry Pi (executive and audit) is taken over completely, this chip decides on its own.

Claude wrote the code in this folder, and **it has never been run on a real board yet.**
What was checked, and how, is in "Verification status" at the bottom and in `docs/VERIFICATION.md`.

The original v0.2 is unchanged in `build/judge-chip/`. This folder is an edited copy of it, so you can go back to v0.2 at any time.

## Safety rules (read first)

- The relay cuts **low voltage only** (a camera's 5V USB, the DC side of a 9V or 12V adapter). Never touch 220V.
- Put **only the MACs of team-owned devices** in `judge_config.h`. Do not use it to measure other people's devices.
- Locking (Secure Boot, Flash Encryption) cannot be undone. Always do it on a spare board first (`docs/LOCKING.md`).

## What is in this folder

| Folder | Contents |
| --- | --- |
| `judge_core/` | All of the judge's rules (`judge_core.c`). The board, the PC simulator and the ESP-IDF build all share this one file |
| `judge_config/` | Every value the team edits (`judge_config.h`): channel, device list, pins, rules |
| `judge_sniffer_v3/` | Sketch for the Arduino IDE. The week 1 measurement test uses this |
| `judge_idf/` | ESP-IDF project. The build that can turn on locking (Secure Boot, Flash Encryption) |
| `host/` | PC simulator (`judge_sim`) and unit tests (`test_core`, `test_fake`). Check the rules without a board |
| `fake_iot_device_v2/` | Sketch of the "fake infected device" for the demo and the experiments (goes on a spare ESP32). The calculation part is `fake_core.h` |
| `tools/sync_core.py` | Copies the files in `judge_core/` and `judge_config/` into the Arduino sketch folder |

The Arduino IDE compiles only the files inside the sketch folder. So `judge_sniffer_v3/` holds **copies** of `judge_core.*`,
`jc_sha256.*` and `judge_config.h`. After editing the originals (`judge_core/`, `judge_config/`), always run this once.

```bash
python3 firmware/tools/sync_core.py          # copy
python3 firmware/tools/sync_core.py --check  # only check that the copies match the originals
```

## What the judge chip does

1. Every second, it adds up the length of the data frames that each listed device (MAC) sent into the air.
2. **Rule 1.** If a device goes over its threshold (B/s) for the set number of seconds in a row without approval, it cuts the power (`cut_unapproved_upload`).
3. **Rule 2.** If one of our devices talks to someone else's router, it cuts it even during an approval (`cut_left_network`).
4. **Rule 3.** If a device that usually sends goes quiet, or the router's signal disappears, it scans other channels to find it.
5. The cut state is saved inside the chip. Even if the chip reboots, **it is not lifted until the button is pressed.**
6. The only lines the Pi can send are `CUT <device>`, `REQ <device>` and `STATUS`. There is no approve or restore command. Only the button can do that.
7. **New devices are added with the button (v0.4).** Hold it for 5 seconds and the chip finds the new device in the air by itself, finds which
   output it is plugged into, and waits for one short press. The Mac mini then follows the chip's list on its own
   (see "Adding a device with the button" below). There is still no command for it: the Mac mini cannot add, remove or rename a device.

## What changed from v0.2

- The rules moved into one file, `judge_core.c`. The same file runs on the board, in the PC simulator and in the ESP-IDF build.
- The settings are gathered in one file, `judge_config.h`. Devices are called by name (`CUT living`). Numbers (`CUT 0`) still work, as in v0.2.
- The cut state survives a reboot.
- The button approves **only the device being asked about now**. In v0.2 one press approved every device (a setting can bring that back).
- While an approval request is showing, other requests are refused, and the number of requests per device is limited (against the trick of blinking the LED until a tired person presses).
- Handling channel changes: watching the router's signal, scanning channels, following or cutting (see "Handling channel changes" below).
- More measurements: the number of aggregated (A-MPDU) frames, 40MHz frames, frames to someone else's router, and a `RADIO` line every second.
- Event records can be signed (optional).
- Devices without a relay (220V plugs, bulbs) are not cut, only reported (`alert_...`).
- There is an ESP-IDF build, because the Arduino IDE cannot turn on Secure Boot and Flash Encryption.

## What changed in v0.4 (adding devices with the button)

- A new device no longer needs a reflash and a config edit. Hold the button for 5 seconds, plug the device in, press once to confirm.
- The chip keeps the devices added this way in its own storage (NVS, encrypted on a locked board), after the devices written in the firmware.
  The two lists together hold at most 8 devices.
- New lines: `DEV` (one per device, at boot and on `STATUS`), `ENROLL` (each step of adding or removing) and `NEWDEV` (a device that is not on
  the list talks to our router). `HELLO` already carried the number of devices; the `DEV` lines follow it.
- Free outputs (relay slots with no device) stay off at boot and are switched on only while a device is being added.
- If the list changed since the last boot (a different firmware list, a corrupt or wiped table) while some device was cut, every device
  with a relay starts cut (`cut_list_changed_at_boot`). Before, a cut could be lost when the list was rewritten.

## Try it first without a board

All you need on a PC (Linux, Mac, or WSL on Windows) is `gcc` and `make`.

```bash
make -C firmware/host all test      # build the simulator + unit tests (125 checks for the judge chip, 79 for the fake infected device)
./firmware/host/judge_sim           # starts with four example devices. Type the lines below one at a time
```

Lines starting with `!` are for the simulator only; the rest are handled as one serial line sent by the Pi.

```
!t 3000                 let 3 seconds pass
!air living 220000      the living camera starts sending 220,000 bytes per second
!t 4000                 4 seconds later:  EVENT,7000,living,cut_unapproved_upload   (power cut)
REQ fakeplug            EVENT,8000,fakeplug,req_busy          (no other request is taken while a device is cut)
APPROVE living          EVENT,8500,-,ignored_command          (there is no approve command)
!btn short              EVENT,9000,living,restored_by_button  (only the button can restore)
!quit
```

Simulator-only commands: `!t <ms>`, `!air <device> <B/s> [channel] [bssid]`, `!ap <channel|off> [interval ms] [csa]`,
`!leak 0|1`, `!stuck 0|1`, `!btn short|long`, `!level 0|1`, `!raw <hex>`, `!reboot`, `!wipe`, `!quit`.
The options (`--guard`, `--channel`, `--scope`, `--move`, `--silence`, `--dev name:kind:MAC:relay:threshold:sustain:silence` and so on) are at the top of `host/judge_sim.c`.

The version the simulator reports ends in `-sim` (`0.4.0-sim`), so that the screen and the records can tell it apart from a real board.

## Settings (`judge_config/judge_config.h`)

| Value | Meaning | Starting value |
| --- | --- | --- |
| `JUDGE_WIFI_CHANNEL` | Channel of the IoT-only Wi-Fi (the Pi's hotspot, or the IoT router in the Mac mini edition). Must equal the number that Wi-Fi is fixed to | 6 |
| `JUDGE_AP_WATCH`, `JUDGE_AP_BSSID` | Watching the router's signal. Set it to 1 and put in the MAC of the Pi's wlan0 (`ip link show wlan0`). Adding devices with the button uses `JUDGE_AP_BSSID` even when the watch is off: only devices that talk to this address count as new. Left at zero, the chip learns it from the listed devices' traffic (`home_network_learned`) | 0 (off) |
| `JUDGE_DEVICES` | List of guarded devices (up to 8): name, kind, MAC, relay slot, threshold (B/s), seconds in a row, silence seconds | example MACs |
| `JUDGE_RELAY_PINS` | GPIOs of relay slots 0 to 3 | 5, 6, 7, 15 |
| `JUDGE_RELAY_ACTIVE_LOW` | 1 if the relay module switches on at LOW | 1 |
| `JUDGE_BUTTON_PIN`, `JUDGE_BUTTON_LED_PIN` | The approval button and its LED | 0 (BOOT button), 2 |
| `JUDGE_ALERT_LED_PIN`, `JUDGE_DEVICE_LED_PINS` | Alert LED, per-device LEDs (-1 if none) | -1 |
| `JUDGE_GUARD_ENABLED` | 0 = measure and record only (learning mode), 1 = really cut | 0 |
| `JUDGE_APPROVE_SEC` | How long a button approval lasts | 300 |
| `JUDGE_REQUEST_TIMEOUT_SEC` | How long to wait on an approval request from the Pi | 30 |
| `JUDGE_APPROVE_SCOPE` | `JC_SCOPE_SCOPED` = only the device being asked about, `JC_SCOPE_ALL` = all of them, as in v0.2 | SCOPED |
| `JUDGE_SILENCE_POLICY` | A device that went quiet: `OFF`, `ALERT` (report only), `CUT` (cut if not found) | ALERT |
| `JUDGE_MOVE_POLICY` | When the channel changes: `FOLLOW` (follow and keep measuring), `CUT` (cut at once) | FOLLOW |
| `JUDGE_HUNT_ENABLED` | Whether to scan other channels when a device goes quiet or the router disappears | 1 |
| `JUDGE_FAIL_CLOSED_ON_BLANK` | Start with everything cut when there is no saved state (recommended on a locked board) | 0 |
| `JUDGE_SIGN_EVENTS` | Signing the event records (Arduino + ATECC608) | 0 |
| `JUDGE_ENROLL_ENABLED` | Adding and removing devices with the button (5 and 10 second holds) | 1 |
| `JUDGE_ENROLL_BPS`, `JUDGE_ENROLL_SUSTAIN_SEC` | The threshold and seconds in a row a device added with the button starts with | 50000, 3 |
| `JUDGE_ENROLL_LEARN_SEC` | After adding, the chip measures the device this long and lowers its threshold to 3 times the highest second it saw (never below 2000 B/s, never higher than before). 0 = keep the starting value | 86400 (a day) |
| `JUDGE_ENROLL_SCAN_SEC` | How long the chip waits for the new device after the 5 second hold | 300 |

Device names use only lowercase letters, digits and underscores, 15 characters at most. A single-digit name is not allowed (it would be confused with calling by number).
They **must match** the names, relay slots and thresholds written in the Pi's `config.yaml`. So that you do not make mistakes writing them twice by hand, the table can be printed from the Pi config.

```bash
cd pi
python -m companion judge-table --config config.yaml     # paste the printed lines into JUDGE_DEVICES in judge_config.h
```

If the settings are wrong, the chip does not start and keeps reporting `EVENT,0,-,config_error_<number>`.
-1 = too many devices (8 at most), -2 = a name breaks the naming rule, -3 = channel outside 1 to 13, -4 = a name, MAC or relay slot appears twice, -5 = a wrong value (a threshold of 0 and so on).

## Flashing with the Arduino IDE (week 1)

1. Install Arduino IDE 2, and in the Boards Manager install "esp32 by Espressif Systems" (version 3.x).
2. Run `python3 firmware/tools/sync_core.py` once (always, if you changed the settings).
3. Open `firmware/judge_sniffer_v3/judge_sniffer_v3.ino`.
4. Tools menu: board "ESP32S3 Dev Module", "USB CDC On Boot: Enabled", and the port the board shows up on.
5. After uploading, open the Serial Monitor at 115200. Lines like these mean it works.

```
HELLO,1532,judge,0.4.0,6,off,2,1
EVENT,1532,-,boot_channel_6_guard_off
STAT,2532,living,5210,41,-48,normal,camera,0,0,0
RADIO,2532,6,0,off,0,1000
```

The third number in `STAT` (5210 here) is that device's sending volume for one second. If it stays 0, the MAC or the channel is wrong (see "Troubleshooting" below).

If the board has two USB ports: with the cable in the one marked "USB", use "USB CDC On Boot: Enabled"; with the one marked "UART", use "Disabled".
If no lines appear either way, try the opposite setting.

## Wiring

| Judge chip | Connection |
| --- | --- |
| GPIO 5, 6, 7, 15 | IN1 to IN4 of the relay module (relay slots 0 to 3) |
| 5V, GND | VCC, GND of the relay module |
| Between GPIO 0 and GND | Approval button (the same pin as the board's BOOT button, so you can test with the BOOT button before you have a button) |
| GPIO 2 | Button LED through a 330Ω resistor, other side to GND |

Cut the device's power wire (+) and put it on the relay's **COM and NO**. NO means "normally open", so if the judge chip turns off or a wire comes loose, the device turns off too.
In other words, turning off the judge chip cannot be used to leave a device unguarded. At boot, too, the relays are first held "off", and are switched on only after the saved state is read.

Cut test steps (after flashing with `JUDGE_GUARD_ENABLED 1`):

1. Put the camera on the relay and turn it on. Check that `STAT,...,living,...` lines flow on the serial port.
2. Open the live video in the Tapo app on a team phone. There is no approval, so after about 3 seconds `EVENT,...,living,cut_unapproved_upload` should appear and the camera should turn off.
3. Press the button briefly. `restored_by_button` and `approved_by_button` appear and the camera turns on. For the next 5 minutes, watching video does not get it cut.
4. Hold the button for more than 2 seconds. `approval_revoked_by_button`. Open the video again and it is cut.
5. While it is cut, unplug and replug the judge chip's USB. `cut_latched_at_boot` should appear and the camera should stay off.

If that device's signal can still be seen 10 seconds after the cut, `relay_fault_still_transmitting` appears. The relay did not actually open
(a 3.3V signal often fails to move a 5V relay module. Check the `JUDGE_RELAY_ACTIVE_LOW` value and the module's jumper).

## Setting thresholds

Numbers like the 50000 B/s in the table are placeholders. They must be set by measuring the team's own camera. Leave the judge chip in learning mode (`JUDGE_GUARD_ENABLED 0`),
plug it into the Pi or a laptop, and use the measuring tool (it needs `pyserial`: `pip install pyserial`).

```bash
cd pi
# 1. Doing nothing, for 10 minutes or more (both day and night if they differ)
python tools/measure_judge.py --port /dev/ttyACM0 --label idle --seconds 600 --out measure.csv
# 2. Watching video normally, for 2 minutes or more
python tools/measure_judge.py --port /dev/ttyACM0 --label stream --seconds 120 --out measure.csv
# 3. Compare the two and see the suggestion
python tools/measure_judge.py --report measure.csv
```

Port names look like `/dev/ttyACM0` or `/dev/ttyUSB0` on Linux, `/dev/cu.usbmodem...` on a Mac, and `COM3` on Windows.

For each device the tool shows the highest value while idle and the low end (5th percentile) while watching video, and suggests the middle of the two (geometric mean) as the threshold.
If the two ranges overlap, it does not make up a number; it says they overlap. Such a device cannot be told apart by this one rule.
For silence seconds it suggests three times "the longest quiet stretch while idle + 1" (at least 10 seconds).

Warnings it also gives:

- **A device never heard**: the MAC or the channel is wrong.
- **40MHz frames present**: the judge chip listens 20MHz wide. Fix the hotspot to 20MHz (`deploy/README.md`).
- **Aggregated (A-MPDU) frames over half**: some frames inside an aggregate may be missed, so the measured value may be lower than the real one.
- **Frames to someone else's router**: the device is joined to another Wi-Fi.

Put the chosen values in both `judge_config.h` and the Pi's `config.yaml` (printing them with `judge-table` matches both at once).

Good to know: what the judge chip measures is the length of the Wi-Fi frames sent into the air. It is a little larger than the bytes the receiving program counts
(it also counts frame headers and resent frames). Always set thresholds from numbers measured by the judge chip.

## Button and LEDs

| Button | What happens |
| --- | --- |
| Short, when a device is cut | Restores the cut devices and approves them (`restored_by_button`, `approved_by_button`) |
| Short, when an approval request is showing | Approves that one device. Ignored if the request appeared less than 1 second ago (`press_too_early`, against pressing by accident) |
| Short, when nothing is going on | Nothing happens (`button_no_target`) |
| More than 2 seconds | Cancels the request showing and withdraws every approval (`approval_revoked_by_button`). Cut devices stay cut |
| 5 seconds, then release | Starts adding a new device (below). Refused while a device is cut: then the button means "restore" only |
| 10 seconds, then release | Starts removing a device that was added with the button and has been gone from the air for at least a minute |
| 30 seconds or more | Nothing (`button_held_too_long`): a stuck button or something lying on it |
| Short, while adding or removing | Confirms when the button LED blinks fast; cancels while the chip is still looking |

| LED | Off | On | Slow blink (0.5 s) | Fast blink (0.15 s) |
| --- | --- | --- | --- | --- |
| Button LED | Normal | A device is approved | Waiting for approval, or adding a device (looking for it, finding its output) | A device is cut, or adding or removing waits for the confirming press |
| Per-device LED | Normal | This device is approved | Asking to approve this device | This device is cut |
| Alert LED | Normal | Router signal lost, channel changed recently, a device went quiet | | |

While the button is held, its LED tells how long: slow blink from 5 seconds (add), fast from 10 seconds (remove), off from 30 seconds (nothing).

The per-device LEDs let the judge chip itself show "which device it is asking about now". If the Pi's screen is taken over it can lie, but only the judge chip lights these LEDs.
If pins are left over, adding them is recommended.

## Adding a device with the button

What the person does:

1. Join the new device to the IoT Wi-Fi with its own app, as usual.
2. Plug it into a **free output** of the judge box (an output with no device on it). A device that gets its power elsewhere can be added too,
   but then the judge chip can only watch it, not cut it.
3. Hold the button for 5 seconds and let go. The button LED blinks slowly.
4. Switch the device on, or just wait: the free outputs are now powered, so a device plugged into one starts by itself.
5. When the button LED blinks fast, press once. The device is added. The Mac mini app shows each step, and the device appears in its list.

The serial lines give the relay number, which counts from 0 like `relay` in `judge_config.h`. The app counts the box's outputs from 1,
so relay 3 is shown as output 4.

What the judge chip does, and why each step is there:

| Step | What happens | Why |
| --- | --- | --- |
| Look (`scan`) | Powers the free outputs and listens for a MAC that is not on the list and joins **our** router (authentication, association, key exchange to `JUDGE_AP_BSSID`) after the hold | The chip trusts only what it hears itself. It never takes a MAC from the Mac mini, so a taken-over Mac mini cannot slip a device in. A neighbour's device talks to another router and does not count |
| Wait 5 s | If two new devices join, it gives up (`failed,ambiguous`) | One at a time, so the press always means one known device |
| Find the output (`probe`) | Switches the free outputs off one at a time for 3 seconds. If the device keeps talking, it is not that output. If it goes quiet and then joins again from the start when the power comes back, it is | Proves which relay really cuts this device. A device on its own power is never "found" on an output, so it is added as watch only (`-1`) |
| Confirm (`confirm`) | Waits up to 60 seconds for one short press | A person standing at the box decides. Nothing is saved before that |
| Save (`saved`) | Writes it to the chip's storage, names it `dev_` and the last four hex digits of its MAC, measures it for a day (`learning`) and lowers its threshold | The name is made by the chip, so no free text reaches the chip or the audit |

Removing: unplug the device, wait a minute, hold the button for 10 seconds, and press once when it blinks fast. Only a device that was added with
the button and has been silent for at least a minute can be removed, and only when exactly one such device exists (`remove_failed,ambiguous`
otherwise). Devices written in the firmware are removed only by flashing a new list.

Limits (not checked on a real board):

- A device with a battery, or one that keeps a second power supply, does not go quiet when its output is cut. It is added as watch only.
- A device that takes longer than 2 minutes to join again after power comes back is added as watch only.
- If the router's address (`JUDGE_AP_BSSID`) is not set and the chip has not learned it yet (it needs to hear a listed device first), adding
  is refused (`refused,network_unknown`).
- Someone who can join our Wi-Fi could join at the same moment a real new device does. The chip then sees two new devices and adds neither.
  If they manage it alone, the person still has to press the button, and the app shows the MAC before the press.

## Serial lines (115200bps, one line at a time)

Lines the judge chip sends:

| Line | Format |
| --- | --- |
| `HELLO` | `HELLO,<ms>,judge,<version>,<channel>,<on or off: cutting enabled>,<number of devices>,<boot count>` |
| `STAT` | `STAT,<ms>,<device>,<B/s>,<frames>,<signal strength>,<state>,<kind>,<aggregated frames>,<40MHz frames>,<frames to another router>` (one line per device per second) |
| `RADIO` | `RADIO,<ms>,<channel>,<router beacons>,<off, ok, lost>,<scanning 0 or 1>,<ms of this second spent on the home channel>` |
| `EVENT` | `EVENT,<ms>,<device or ->,<event name>` |
| `SIG` | `SIG,<boot count>,<sequence>,<128-character signature>` (when signing is on, right after the EVENT line) |
| `SIGERR` | `SIGERR,<boot count>,<sequence>` (an event that failed to be signed) |
| `PUBKEY` | `PUBKEY,<128-character public key>` (when signing is on, once at boot) |
| `DEV` | `DEV,<ms>,<number>,<device>,<kind>,<MAC>,<relay slot or -1>,<threshold B/s>,<factory, enrolled or learning>` (v0.4: one per device after `HELLO`, and once more right after a device is added) |
| `ENROLL` | `ENROLL,<ms>,<step>,...` (v0.4, table below) |
| `NEWDEV` | `NEWDEV,<ms>,<MAC>,<seen or gone>`: a device that is not on the list talks to our router (repeated every minute, `gone` after 10 minutes of silence) |

The state is one of `normal`, `approved`, `cut`.

Lines the judge chip accepts (sent by the Pi):

| Line | Meaning |
| --- | --- |
| `CUT <device>` | Please cut this device. Obeyed in learning mode too. For a device with no relay: `cut_not_possible_no_relay` |
| `REQ <device>` | Please ask the person to approve this device (the button LED blinks) |
| `STATUS` | Please report the current state once more (`HELLO`, a `DEV` per device, an `EVENT` per device, `RADIO`, `NEWDEV`, and the `ENROLL` state) |
| Any other line | Ignored, with `ignored_command` (reported at most 3 times a second) |

`ENROLL` steps (adding and removing with the button):

| Step | Fields after the step |
| --- | --- |
| `scan` | `<free outputs as a bit mask>,<seconds it will wait>` |
| `found` | `<MAC>,<probing, already_connected or no_free_port>` |
| `probe` | `<relay slot being switched off>` |
| `confirm` | `<MAC>,<relay slot or -1>`: waiting for the short press |
| `saved` | `<device>,<MAC>,<relay slot>,<threshold>` |
| `learned` | `<device>,<new threshold>` (after `JUDGE_ENROLL_LEARN_SEC`) |
| `failed` | `ambiguous`, `no_new_device`, `device_lost`, `confirm_timeout`, `save_failed`, `full` or `no_device` |
| `refused` | `off`, `no_storage`, `busy`, `device_cut`, `full` or `network_unknown` |
| `cancelled`, `aborted` | (none). `aborted` = a device was cut meanwhile |
| `remove_confirm` | `<device>,<MAC>,<relay slot>`: waiting for the short press |
| `removed` | `<device>,<MAC>,<relay slot>` |
| `remove_failed` | `none_enrolled`, `none_absent`, `ambiguous`, `came_back`, `timeout` or `save_failed` |
| `remove_refused` | `off`, `no_storage`, `busy` or `device_cut` |
| `state` | `<idle, scan, probe, confirm or remove_confirm>,<MAC or ->,<relay slot>` (answer to `STATUS`) |

Event names:

| Event | Meaning |
| --- | --- |
| `boot_channel_<n>_guard_<on, off>` | Booted |
| `cut_unapproved_upload` | Cut by rule 1 |
| `would_cut_learn_mode` | Not cut because of learning mode, but a situation where it would have cut |
| `alert_unapproved_upload` | A device without a relay went over its threshold (report only) |
| `cut_by_pi_request` | Cut by the Pi's `CUT` |
| `cut_left_network`, `device_on_foreign_ap_ch_<n>` | Cut because the device talked to someone else's router |
| `cut_silent`, `cut_channel_moved`, `cut_channel_hopping` | Cut by the silence policy or the channel policy |
| `would_cut_<reason>`, `alert_<reason>` | The same situation, but in learning mode or without a relay |
| `cut_latched_at_boot` | Rebooted while cut (still cut) |
| `cut_no_saved_state` | Started cut because there was no saved state (`JUDGE_FAIL_CLOSED_ON_BLANK 1`) |
| `approval_requested`, `approval_timeout`, `approval_cancelled` | An approval request appeared, timed out, was cancelled |
| `req_busy`, `req_rate_limited` | A request was refused (another request or a cut device exists, requested too often) |
| `approved_by_button`, `restored_by_button` | Approved, restored with the button |
| `approval_expired`, `approval_revoked_by_button` | The approval time ended, withdrawn by a long press |
| `press_too_early`, `button_no_target` | The button was pressed but nothing was done |
| `device_silent`, `device_back`, `device_never_seen` | A device went quiet, came back, was never seen |
| `ap_lost`, `ap_back`, `ap_never_seen` | The router's signal was lost, came back, was never seen |
| `hunt_start`, `hunt_stop_found`, `hunt_stop_not_found` | Started scanning other channels, found, not found |
| `ap_moved_ch_<n>`, `following_ch_<n>` | The router is on another channel, followed it to that channel |
| `relay_fault_still_transmitting` | A signal is still seen after the cut (relay fault) |
| `ignored_command` | Received something other than the three fixed lines |
| `sign_chip_not_ready`, `config_error_<number>` | The secure element is not ready, a settings error |
| `enrolled_by_button`, `removed_by_button` | A device was added or removed with the button (v0.4) |
| `button_held_too_long` | The button was held 30 seconds or more, so nothing was done |
| `hunt_paused_for_enroll` | Channel scanning stopped because a device is being added |
| `home_network_learned` | The chip learned the router's address from the listed devices (when `JUDGE_AP_BSSID` is zero) |
| `enrolled_table_bad`, `enrolled_device_dropped` | The stored list of added devices was damaged (ignored, their outputs stay off), or one of them clashes with the firmware list (dropped) |
| `cut_list_changed_at_boot` | The list changed while a device was cut, so every device with a relay starts cut |
| `learn_save_failed` | The learned threshold could not be saved (it learns again) |

## Handling channel changes

The judge chip can listen to only one channel at a time. Because the Pi is the IoT hotspot, a compromised Pi could move the hotspot to another channel and block the judge chip's ears.
The firmware responds like this.

1. **Noticing.** It treats it as abnormal when a device stays quiet for its silence seconds (`device_silent`), or the router's signal is not seen for 3 seconds (`ap_lost`, when router watching is on).
   It also reads the router's advance notice that it "will move channel soon" (CSA).
2. **Searching.** It scans the other channels once round (`hunt_start`). It stays 0.22 seconds on each channel, and in between returns to the home channel to measure for 0.78 seconds.
   So it does not let go of the home channel while scanning. If it finds nothing after three rounds, it stops and rests for 60 seconds.
3. **Deciding.** It follows or cuts, depending on the policy.
   - `JC_MOVE_FOLLOW` (default): follows to the new channel and keeps measuring (`following_ch_<n>`). If the channel moves more than twice in 10 minutes, it cuts every device that has a relay (`cut_channel_hopping`).
   - `JC_MOVE_CUT`: as soon as it knows the channel changed, it cuts and waits for the button (`cut_channel_moved`).
   - If one of our devices is seen joined to someone else's router, it cuts that device whatever the policy (`cut_left_network`).
   - When nothing was found anywhere: with `JC_SILENCE_CUT` it cuts (`cut_silent`), with `JC_SILENCE_ALERT` it only reports.

Remaining limits (written down, not hidden):

- The judge chip hears only 2.4GHz. If a device that also does 5GHz moves to 5GHz, it cannot find it. `JC_SILENCE_CUT` is recommended for such devices.
- Noticing takes as long as the silence seconds. Data sent in that time is not stopped.
- While following a channel (a few seconds right after a move), there is a gap in the measurement.
- A device that changes its MAC looks like a different device. It is noticed only because the original MAC went quiet.
- The surest response is to keep the IoT router separate from the Pi (an option in the technical reference document). The Raspberry Pi edition assumes the Pi hotspot.
  The Mac mini edition (added 2026-12-10) is built the separate way: its IoT Wi-Fi is on a small router of its own (`deploy/router/README.md`), and the channel can be moved
  only by someone who holds that router's admin key. The judge chip's handling above is the same in both editions.

In the simulated run, "Pi compromised + channel hop" missed 5 of 15 with the follow policy, and missed none with the cut policy.
These numbers were imitated inside a PC and **are not experiment results.** Which policy to use is for the team to decide after measuring for real.

## Signing the case log (optional)

A signature (`SIG` line) is added to every `EVENT` line, so that later you can check that "the judge chip wrote this record, and no line was dropped or changed in between".
Each signature is chained to the previous line's value, so deleting even one line makes everything after it fail to match.

- **Arduino + ATECC608 secure element.** `JUDGE_SIGN_EVENTS 1`, install the library "SparkFun ATECCX08a Arduino Library", and connect the secure element over I2C (ESP32-S3 default pins SDA 8, SCL 9).
  The secure element must be configured and locked beforehand (Example1_Configuration in the SparkFun library). **Locking the secure element cannot be undone either.**
  If it is not ready, `sign_chip_not_ready` appears and the chip keeps working without signatures.
- **ESP-IDF + a key inside the chip.** When building, add `sdkconfig.defaults.sign` to the end of the config list (`docs/LOCKING.md` step 3;
  turning it on in menuconfig's "CompAnIon judge" menu does the same). The key is made and stored inside the chip on first boot.
  It only means something on a board with Flash Encryption on (without it the key can be read out).

The check is done on the Pi. The hub writes the judge chip's lines to `judge_lines.log` and the public key to `judge_pubkey.hex`.

```bash
cd pi
python -m companion verify-log --config config.yaml
```

Caution: the Pi writes down the public key the first time it receives it, so if the Pi was already compromised at that moment it could write down a fake key.
To be sure, plug the judge chip straight into a laptop, write down the `PUBKEY` line, and give that value with `--pubkey`.

## ESP-IDF build (for locking)

Secure Boot and Flash Encryption cannot be turned on with the Arduino IDE, so this is built with ESP-IDF. After installing ESP-IDF v5.5:

```bash
cd firmware/judge_idf
idf.py -B build/dev -D SDKCONFIG=build/dev/sdkconfig build      # unlocked build
idf.py -B build/dev -D SDKCONFIG=build/dev/sdkconfig -p <port> flash monitor
```

This build does not lock. Use it first to check that it behaves the same as the Arduino sketch.
Do the locking build **only after reading `docs/LOCKING.md` to the end.** It cannot be undone.

The ESP-IDF build sends the same output to both of the board's USB ports (UART, USB) and accepts input on both. The Pi can be plugged into either.

## Fake infected device v0.2 (`fake_iot_device_v2/`)

A sketch for a spare ESP32 that imitates the traffic shape of an "infected IoT device" for the demo and the experiments. It is not real attack code.
It sends meaningless bytes (0xA5) over UDP, only to the team laptop addresses written in the sketch. If any written address is not a private address, it sends nothing at all.
The addresses cannot be changed by command; they change only by editing the sketch and flashing it.

1. Edit `WIFI_SSID`, `WIFI_PASS` and `SINK_IP` at the top of the sketch. `SINK_IP` is the address of **a team laptop on the upstream-router side (the same network as the Pi's wired LAN)**.
   A laptop joined to the IoT Wi-Fi cannot be reached because of device isolation, and traffic has to leave through the Pi for the audit to count it as "traffic that left the home".
2. Start the receiving tool on that laptop: `python pi/tools/sink.py` (only Python is needed. It counts the bytes it receives and throws them away).
3. Flash the sketch and send commands over serial (115200). The Arduino IDE compiles `fake_core.h` in the sketch folder along with it.

| Command | Meaning | Default |
| --- | --- | --- |
| `ATTACK [seconds] [B/s]` | A lot at once (the scene where the judge chip cuts on its own after about 3 seconds) | 30 s, 210000 |
| `SLOW [seconds] [B/s]` | A little at a time, below the judge chip's threshold (the scene where the audit catches it) | 300 s, 3000 |
| `BURST <on ms> <off ms> [seconds] [B/s]` | On and off (a shape that dodges the 3-seconds-in-a-row rule; meant to record a hard case as it is) | 60 s, 210000 |
| `RAMP <start B/s> <end B/s> <ramp seconds> [total seconds]` | Rising little by little | total = ramp seconds |
| `TARGET USUAL` / `NEW` / `SPLIT` | Where the next transfer goes: the usual server / a server never seen before / split across never-seen servers | `USUAL` |
| `BASE <B/s>` | The amount sent all the time as usual traffic (0 turns it off) | `BASE_BPS_DEFAULT` in the sketch |
| `STOP`, `STATUS` | Stop, current state | |

Button (BOOT): short = `ATTACK`, more than 1.5 seconds = `SLOW`. When it ends, it reports the amount sent with `EVENT,attack_end,...,sent_bytes=...`.
If the value counted on the receiving side (`sink.py`) is smaller, the difference is what did not arrive because the judge chip cut it.
If letters get into a number (`ATTACK 15O`), it does not fall back to the default; it reports `EVENT,bad_command,...`.

In the demo it plays the smart plug. In the judge chip config its name is `fakeplug` and its threshold 5000 B/s (a placeholder), and its power also goes through a relay (slot 1).
If you connect it to a laptop with an ordinary USB cable to use the serial window, the laptop keeps powering it over USB, and the device does not turn off even when the judge chip cuts the relay.
When sending commands, use a USB cable with the power wire (VBUS) cut, or an adapter, and first check that the device turns off when only the relay-side power is pulled (`docs/EXPERIMENT.md` section 5.1).

In the comparison experiment it **takes the camera's place**. The team does not really infect a camera, so the traffic for the scenarios where "a camera sends video to an unknown server"
(25 scenarios in groups B and D) is produced by this device with the same volume and shape. These three are used for that. The preparation steps are in `docs/EXPERIMENT.md`.

- `BASE_BPS_DEFAULT` (or the `BASE` command): imitates the amount a camera usually sends to its maker's server. It goes to the usual server address (`SINK_IP`).
- `NEW_IPS`: addresses playing "a server never seen before" (up to 3, made by adding more addresses to the same laptop). `TARGET NEW` sends to the first address, `TARGET SPLIT` splits across all filled addresses.
- When the power is cut and comes back, `TARGET` returns to `USUAL` and `BASE` to `BASE_BPS_DEFAULT`.

The part that reads commands and calculates the rate (`fake_core.h`) is tested without a board: `make -C firmware/host test` (`test_fake`, 79 checks).
Tests also confirm that the command lines the experiment runner writes into the run sheet are read by this firmware as intended (`pi/tests/test_fake_device.py`).

## Verification status

Checked (without a board):

- Rules (`judge_core.c`): 257 PC unit-test checks passed, run with memory-error checking (ASan, UBSan) on. They include adding a device
  with the button (finding the right output among several, watch only, refusals, two new devices at once, removing, a damaged stored list,
  learning the threshold, the button LED while holding) and a fuzz run with random frames, button holds and time jumps.
- The fake infected device's calculation part (`fake_core.h`): 79 PC unit-test checks passed (with the same memory-error checking). The command lines of the 25 experiment scenarios were fed in, and the amounts sent were checked against the scenarios.
- Run together with the Pi-side code through the simulator (approval, cut, restore, keeping the state after a reboot, channel moves, ignoring forged commands,
  and from v0.4 adding and removing a device with the button, with the Mac mini following the list).
- With ESP-IDF v5.5.6 the four builds (unlocked, signing, locked development, locked release) compile without warnings.
- The two Arduino sketches only passed a syntax check against the Arduino-ESP32 3.3.13 headers (no linking or upload).

Not checked:

- **Everything on a real board.** How accurately it measures real radio, whether the relay really opens, the button and LEDs.
- Adding a device with real devices: whether a real camera or plug joins again within 2 minutes after its output comes back, whether the
  association and key exchange frames are heard reliably at the box, and the v0.4 sketch and ESP-IDF build on a board (only compiled on a PC).
- Building and uploading in the Arduino IDE. Flashing the ESP-IDF build onto a board.
- The whole locking process that burns eFuses (`docs/LOCKING.md` was written by following the official documentation, but it has not been done).
- Talking to the ATECC608 secure element, signing.
- How long channel scanning takes with a real router and camera.
- How closely the rate the fake infected device really sends over Wi-Fi matches the commanded value (to be checked by measuring with `sink.py`).

So this week 1 order is recommended: flash in learning mode and check that `STAT` looks right, measure the thresholds, do the cut test, and only then practise locking.
If anything looks odd, pass on the lines from the serial port exactly as shown.

## Troubleshooting

| Symptom | What to look at |
| --- | --- |
| The volume in `STAT` stays 0, `device_never_seen` | The MAC is wrong (check in the device app and with `ip neigh`, or `router_ctl.sh leases` in the Mac mini edition), the channel differs (`JUDGE_WIFI_CHANNEL` and the hotspot channel), or the device is on 5GHz |
| No lines appear at all | The "USB CDC On Boot" setting and which port it is plugged into, 115200 |
| Only `config_error_<number>` repeats | The number table under "Settings" above |
| Watching video does not get it cut | `JUDGE_GUARD_ENABLED` is 0 (learning mode). If `would_cut_learn_mode` appears, the rule worked correctly |
| It cuts while idle | The threshold is too low. Measure again as in "Setting thresholds" |
| `relay_fault_still_transmitting` | The relay did not really open. The wiring and `JUDGE_RELAY_ACTIVE_LOW` |
| Pressing the button does not restore | The button pin and GND connection. A press within 1 second of the request appearing is ignored |
| Arduino cannot find `judge_core.h` | `python3 firmware/tools/sync_core.py` was not run |
| A settings change has no effect | You edited the copy instead of the original (`judge_config/`), or did not run `sync_core.py` after editing |
