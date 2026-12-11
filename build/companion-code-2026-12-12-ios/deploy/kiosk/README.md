# Screen autostart (hologram face)

When the Raspberry Pi starts, it logs in to the desktop automatically and a browser opens the CompAnIon screen full screen.
(On the Mac mini edition, see `deploy/macos/README.md` "Screen autostart" instead.)

```bash
sudo raspi-config        # System Options > Boot / Auto Login > Desktop Autologin
mkdir -p ~/.config/autostart
cp /opt/companion/deploy/kiosk/companion-kiosk.desktop ~/.config/autostart/
sudo reboot
```

To turn it off, delete `~/.config/autostart/companion-kiosk.desktop`. To leave full screen, press Alt+F4.

## Fitting the screen (`screen:` in `/etc/companion/config.yaml`)

| Situation | Setting |
| --- | --- |
| Looking at the screen directly (direct-view AMOLED) | `view: auto`, `flip: none` |
| Looking at a Pepper's ghost reflection | `view: face`, `flip: vertical` (if the reflected face looks upside down, use `none`) |
| Showing the separation-of-powers status on a laptop during a presentation | change `host` to `0.0.0.0` and open `http://<Pi address>:8080/?view=powers` on the laptop |

When you change `host` to `0.0.0.0`, also delete the two lines `IPAddressAllow` and `IPAddressDeny` in `companion-screen.service`.
Even then, typing to CompAnIon on the screen is accepted only from the Pi's own browser.

The screen fills the window by itself (there is no resolution to put in the config).

If you use the Waveshare 5.5-inch HDMI AMOLED: this panel is 1080×1920 and portrait by default
([Waveshare wiki](https://www.waveshare.com/wiki/5.5inch_HDMI_AMOLED)). To use it in landscape, rotate it in the desktop's
Screen Configuration. The `config.txt` lines on the wiki (`hdmi_timings` and so on) are written for older operating systems, so
whether the Pi 5's current operating system still needs them has to be checked when the panel arrives. Touch is connected
separately over USB (the CompAnIon screen works without touch).

Verification status: the screen itself was drawn and checked in Chrome at 854×480 and 800×480. This autostart setup, the real
AMOLED and the hologram reflection have not been checked yet.
