# Locking the judge chip (Secure Boot and Flash Encryption)

"Locking" the judge chip means two things: only firmware signed with the team's signing key can run on it, and nobody can read what is stored inside the chip from outside.
CompAnIon's central claim, "even if the Pi is taken over, the judge's rules cannot be changed", depends on this.

**Locking cannot be undone.** It burns the chip's eFuses (storage cells that can be written once and never erased).

- Always do the whole procedure on a **spare board** first.
- Read this document to the end before you start.
- Claude wrote this document from the official Espressif documentation. The build commands were run word for word with ESP-IDF v5.5.6,
  but **flashing a board and burning eFuses has not been tried.** If the text on your screen differs from what is written here, stop and report that text exactly.

Official documentation: [Secure Boot v2](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/security/secure-boot-v2.html),
[Flash Encryption](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/security/flash-encryption.html)

## 1. What gets locked

| Feature | What it does | What it stops |
| --- | --- | --- |
| Secure Boot v2 | Checks the firmware signature at every boot. Firmware not signed with the team key does not run | Putting other firmware on the judge chip to change the rules |
| Flash Encryption | Encrypts the chip's storage with a key only the chip knows | Reading the storage to learn its contents, or rewriting it |
| NVS encryption | Also encrypts stored values such as "which device has been cut" | Forging stored values to release a cut state |

The settings that turn on all three are in `firmware/judge_idf/sdkconfig.defaults.locked`.

## 2. Three builds

| Build | Extra settings | Lock | Can firmware be flashed again afterwards |
| --- | --- | --- | --- |
| Unlocked (dev) | None | None. eFuses are not touched | Anyone, any time |
| Locked (development) | `sdkconfig.defaults.locked` | Secure Boot + Flash Encryption in development mode | Only team-signed firmware, over USB |
| Final lock (release) | The above plus `sdkconfig.defaults.release` | The above, plus no reading over USB | **Nobody, ever** |

Release is "forever" because three things combine. The encryption key is generated inside the chip, so even the team does not know it. In release mode the chip will not
encrypt anything flashed over USB (and unencrypted firmware does not boot). And this firmware has no over-the-air update.
The MAC, channel and thresholds written in `judge_config.h` are also frozen into that board. If you change the camera, that board can no longer be used.

### Recommended order

1. Practice **Locked (development)** from start to finish on a spare board.
2. Leave the demo board at **Locked (development)** as well. If you need to change thresholds or devices before the competition, you can still flash it with the team key.
3. Release is optional. If you do it, do it only after every value is final, on a **new board that has never been locked** (Step 6).

For how to explain the difference between development and release in the presentation, see "Remaining weaknesses" at the bottom.

## 3. Preparation

- Install ESP-IDF v5.5 ([install guide](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/get-started/index.html)). After installing, `idf.py --version` should print a version in the terminal.
- Fill `firmware/judge_config/judge_config.h` with real values: channel, device MACs, relay slots, measured thresholds.
- On a board you will lock, `JUDGE_FAIL_CLOSED_ON_BLANK 1` is recommended. If someone erases the storage, the chip then falls toward "start with everything cut and wait for the button".
- Before locking, confirm with the Arduino sketch or the unlocked build that measuring, cutting, the button and restoring all work. Fixing a bug found after locking is much more work.

Run every command below from the `firmware/judge_idf` folder. `<port>` is the port the board appears on (Linux `/dev/ttyUSB0` or `/dev/ttyACM0`, macOS `/dev/cu.usb...`, Windows `COM3`).
Each build uses its own folder (`build/dev`, `build/locked`, `build/release`). This keeps the settings from mixing and stops you from flashing a locked build by mistake.

## 4. Steps

### Step 1. Check behaviour with the unlocked build

```bash
idf.py -B build/dev -D SDKCONFIG=build/dev/sdkconfig build
idf.py -B build/dev -D SDKCONFIG=build/dev/sdkconfig -p <port> flash monitor
```

Check that `HELLO`, `STAT` and `RADIO` lines appear and that the cut test in `firmware/README.md` passes. Leave the monitor with `Ctrl+]`.
This step does not touch the eFuses. You can repeat it as often as you like.

### Step 2. Make the signing key (once)

```bash
espsecure.py generate_signing_key --version 2 --scheme rsa3072 keys/secure_boot_signing_key.pem
```

- This file is the team's signing key. **Copy it to two USB sticks and keep them in different places.**
- If you lose the key, you can never flash a locked board again.
- If the key leaks, anyone can build firmware for the judge chip. Do not upload it to GitHub, a messenger or a shared drive.
- **Do not keep it on the Raspberry Pi.** If the Pi is taken over and the key goes with it, the lock means nothing.
- The spare board and the demo board may use the same key.

If you do Step 3 without the key, the build stops with "Secure Boot Signing Key ... does not exist". That is expected.

### Step 3. Make the locked build

```bash
idf.py -B build/locked -D SDKCONFIG=build/locked/sdkconfig -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.defaults.locked" build
```

At the end of the build you will see text like this. It means the bootloader is not flashed automatically and you must flash it yourself.

```
Bootloader built. Secure boot enabled, so bootloader not flashed automatically.
	... esptool.py --chip esp32s3 --port=(PORT) --baud=(BAUD) --before=default_reset --after=no_reset --no-stub write_flash --flash_mode dio --flash_freq 80m --flash_size keep 0x0 .../build/locked/bootloader/bootloader.bin
```

To also use case log signing (the key-inside-the-chip method), add `;sdkconfig.defaults.sign` to the end of the list.

### Step 4. Flash (from here on it cannot be undone)

**Check again that this is the spare board.** Connect the board through the USB port labelled "UART".

```bash
# (1) Bootloader: use the command printed in Step 3 as is, filling in only the port and speed
esptool.py --chip esp32s3 --port <port> --baud 460800 --before default_reset --after no_reset --no-stub write_flash --flash_mode dio --flash_freq 80m --flash_size keep 0x0 build/locked/bootloader/bootloader.bin

# (2) The rest (partition table and firmware)
idf.py -B build/locked -D SDKCONFIG=build/locked/sdkconfig -p <port> flash

# (3) Watch the first boot
idf.py -B build/locked -D SDKCONFIG=build/locked/sdkconfig -p <port> monitor
```

On the first boot the chip generates its own key, burns the eFuses and encrypts all of its storage. **This can take about a minute. Never unplug power or USB during it.**
According to the official documentation, lines like these go by.

```
Checking flash encryption...
flash_encrypt: Generating new flash encryption key...
flash_encrypt: bootloader encrypted successfully
flash_encrypt: Flash encryption completed
Resetting with flash encryption enabled...
```

When the board restarts and the judge chip's `HELLO` line appears, you are done.

### Step 5. Checks after locking

1. Repeat the cut test in `firmware/README.md` (measure, cut, button restore, state kept after reboot).
2. Change the firmware and flash it again. On a locked board the command is different.

```bash
idf.py -B build/locked -D SDKCONFIG=build/locked/sdkconfig -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.defaults.locked" build
idf.py -B build/locked -D SDKCONFIG=build/locked/sdkconfig -p <port> encrypted-app-flash monitor
```

It is `encrypted-app-flash`, not `flash`. If you use `flash` on a locked board, the firmware goes in unencrypted and will not boot
(in that case, flash again with `encrypted-app-flash`). Do not flash the bootloader again.

3. (Optional, spare board only) An experiment that shows the lock really blocks: copy the project to another folder, make a **different key**, build the same way,
   and flash with `encrypted-app-flash`. It is not the team key, so it must not boot. After checking, flash again from the original folder to bring the board back.
   This is the evidence for "firmware made by someone else does not run" in the presentation. Claude has not tried this experiment either.

### Step 6. Final lock, release (optional)

Read the table in section 2 again. This board will never be able to change its firmware again.

- Do it on a **new board that has never been locked**. Flashing a release build onto a board already locked in development mode does not turn it into release
  (the eFuses are burned only at the first boot. There is a separate way to change it, but it is not included in this project and has not been checked).
- Check that every value in `judge_config.h` is final. `JUDGE_GUARD_ENABLED 1`, `JUDGE_FAIL_CLOSED_ON_BLANK 1`.
- Do it only after every test has passed on a spare board locked in development mode with the same values.

```bash
idf.py -B build/release -D SDKCONFIG=build/release/sdkconfig -D "SDKCONFIG_DEFAULTS=sdkconfig.defaults;sdkconfig.defaults.locked;sdkconfig.defaults.release" build
```

Flashing works as in Step 4, except the folder name is `build/release`.

## 5. How to connect the Pi and the judge chip (as important as the lock)

With a USB cable, the Pi can put the judge chip into "download mode" (the state for flashing firmware), because USB carries those signal lines too.
Even on a locked board, some things can still be done in download mode.

| What a taken-over Pi can do | development lock | release lock | Three wires only |
| --- | --- | --- | --- |
| Run other firmware | No (signature check) | No | No |
| Erase the storage so the judge chip stops working | Yes | Yes | No |
| Write back stored values copied earlier to undo a "cut" state | **Yes** | No (cannot be read, so cannot be copied) | No |

- If the storage is erased, the judge chip turns off or returns to its initial state. Because the relays are wired NO, the device power goes off too when the judge chip dies.
  With `JUDGE_FAIL_CLOSED_ON_BLANK 1`, even if only the stored values are erased, it starts with everything cut. In other words it fails toward "stopping", not toward "breaking open".
- The third row of the table is the real weakness of the development lock. Copying the whole encrypted store and writing it back unchanged does not require knowing the key.

**The strongest option is to connect with three wires only (TX, RX, GND) instead of USB.** Then the Pi can only exchange text, and has no way to put the judge chip into download mode.

- Judge chip UART0: TX = GPIO 43, RX = GPIO 44 (for the ESP32-S3-DevKitC-1. Check the pin names on your board).
- Connect Pi GPIO 14 (TX) to the judge chip's RX, GPIO 15 (RX) to the judge chip's TX, and GND to GND. Both are 3.3V, so they can be wired directly.
- Turn on serial on the Pi (`sudo raspi-config`, Interface Options > Serial Port: login shell "No", hardware "Yes"),
  and change `judge.port` in `config.yaml` to that port (on a Pi 5 usually `/dev/ttyAMA0`. Check with `ls /dev/ttyAMA*`).
- This connection is for the ESP-IDF build (which outputs on both UART and USB). The Arduino sketch outputs only on USB.
- Power the judge chip from its own adapter, not from the Pi.

This connection has not been tried for real either. We recommend confirming everything over USB first, then switching.

**Mac mini edition.** With a USB cable the table above reads the same with a taken-over Mac mini in place of the Pi. One thing is worse there: macOS lets every user open
a USB serial port, so while the hub is stopped any program on the Mac mini can reach an unlocked judge chip's download mode (`deploy/macos/README.md` section 10).
Locking therefore matters more on that edition. A Mac mini has no GPIO pins, so the three-wire connection needs a 3.3V USB-to-serial adapter on the Mac mini's side,
with only its TX, RX and GND wired to the judge chip. The adapter shows up as a serial port of its own: write its name in `judge.port` instead of `auto`. This has not been tried.

## 6. Key management

- Keep the signing key (`keys/secure_boot_signing_key.pem`) by the rules in Step 2. The `.gitignore` in that folder keeps the key file out of git, but if you zip the whole folder to send it, take the key out yourself.
- The Flash Encryption key is generated inside the chip and never leaves it. There is nothing to keep.
- The public key for case log signing (the `PUBKEY` line) is not secret. Plug the judge chip straight into a laptop and write it down (`firmware/README.md` "Signing the case log").

## 7. When something goes wrong

| Symptom | Meaning and what to do |
| --- | --- |
| Power was lost during the first boot | Official documentation: flash unencrypted firmware again from the start (from (1) in Step 4) |
| `invalid header: 0x...` repeats | Unencrypted firmware was flashed onto a locked board. Flash again with `encrypted-app-flash` |
| `Factory app partition is not bootable` | Same as above |
| It does not boot with a signature error (`secure boot verification failed` etc.) | The firmware was signed with a different key. Flash again from the folder built with the team key (`build/locked`) |
| A line saying `Flash encryption mode is DEVELOPMENT (not secure)` | Normal for the development lock |
| After locking, flashing through the "USB" port fails | Use the port labelled "UART". Locking turns off some USB functions |
| The key is lost | The board keeps working with its current firmware but cannot be flashed again. Start over with a new board and a new key |

## 8. Remaining weaknesses (do not hide them in the presentation)

- With the development lock over USB, the "write back stored values" attack in section 5 is possible. Stopping it needs the three-wire connection or release.
- With any lock, a USB connection cannot stop the Pi from making the judge chip unusable (denial of service). In that case the devices turn off.
- The lock only guarantees that "the rules inside the chip cannot be changed". Attacks outside the chip, such as moving the channel to deafen it, are covered in `firmware/README.md` "Handling channel changes".
- Whoever holds the signing key can change the rules (in development mode). Keeping the key safe is the security.
- Someone who opens the judge box can join the relay wires directly. The seal window is there to leave a trace of that.

## 9. Verification status of this document

- Checked: the build commands in Steps 1, 3 and 6 and the key command in Step 2 were run word for word on ESP-IDF v5.5.6.
  The settings files confirm that Secure Boot, Flash Encryption and NVS encryption are on in the locked build and off in the unlocked build.
  Also confirmed: the build stops when the key is missing, and it prints the instruction to flash the bootloader separately.
- Not checked: flashing a board, burning eFuses and encrypting on the first boot, reflashing after locking, the different-key experiment in Step 5, release, the three-wire connection.
  These parts restate the official documentation.
