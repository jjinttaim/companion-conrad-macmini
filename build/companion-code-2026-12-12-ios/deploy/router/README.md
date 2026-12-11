# The IoT router (Mac mini edition)

In the Mac mini edition the IoT-only Wi-Fi does not come from the main brain. A small OpenWrt router makes it, and the Mac mini reads
that router's traffic records over a cable. This folder holds the scripts that set the router up and control it afterwards.
They are written for the GL.iNet GL-MT300N-V2 ("Mango"). Another OpenWrt router with a 2.4GHz radio should work the same way, but none has been tried.

> **Caution.** Claude wrote these scripts and this guide. They were run only against a pretend router on a test computer (a throwaway SSH server and a
> fake `uci`), never on a real router or a real Mac. Read a `--dry-run` first, and when something fails, pass the message on exactly as shown.
> What was checked and what was not: `docs/VERIFICATION.md` section 14.

The install guide for the Mac mini itself is `deploy/macos/README.md`. Do its section 1 first, then come here.

## What is in this folder

| File | Where it runs | What it does |
|---|---|---|
| `setup_router.sh` | Mac mini (sudo) | Sets the router up. Safe to run again |
| `router_ctl.sh` | Mac mini (sudo) | Day-to-day control: status, joined devices, channel, the experiment switches, remove |
| `router_side.sh` | sent to the router by the two scripts above | Does the actual changes on the router. Not run by hand |
| `companion-stats` | installed on the router | The one command the audit's key can run: prints the traffic records |
| `companion-neigh` | installed on the router | The one command the executive's key can run: prints the address table |
| `common.sh` | Mac mini | Shared by the two scripts. Not run by hand |

## Why a separate router

- **The judge chip listens on one 2.4GHz channel.** It can measure a camera's transmissions only if the IoT Wi-Fi stays on that channel, 20MHz wide.
  A Mac that shares its internet over Wi-Fi does not let us fix the channel, isolate the devices from each other, or count bytes per connection. A small OpenWrt router does all three.
- **The audit needs byte counts per connection.** Everything an IoT device sends to the internet passes through the router, and the router keeps a record of every
  connection with its byte counts. The Mac mini reads those records every few seconds.
- **The Wi-Fi no longer lives on the main brain.** On the Raspberry Pi edition whoever takes over the whole Pi also controls its hotspot, including the channel.
  Here the Wi-Fi is on a different box. The two services that talk to it can only read, and the one key that can change it can be taken off the Mac mini
  (see [The three keys](#the-three-keys)).

## The network on one page

```
              Internet
                 |
          home router                  the "upper network", for example 192.168.1.x
                 |  cable
            [WAN port]
       IoT router (OpenWrt)  )))  IoT-only Wi-Fi "CompAnIon-IoT": 2.4GHz, one fixed channel
            [LAN port]            router 192.168.50.1, devices 192.168.50.20 to .219
       192.168.8.1                (cameras, plug, bulbs, the fake device)
                 |  cable
       Mac mini 192.168.8.2       its own Wi-Fi is off
                 |  USB
          judge chip              listens on the same channel, cuts camera power with its relays
```

Who can reach whom once the router is set up:

| From | To | |
|---|---|---|
| IoT device | internet | Yes |
| IoT device | upper network (the home's other devices) | Yes. To the router both are "outside". See the first note below |
| IoT device | another IoT device | No (client isolation). `isolation off` lifts this for an experiment |
| IoT device | Mac mini, anything on the router's LAN | No |
| IoT device | the router itself | Only to get an address (DHCP) and look up names (DNS) |
| Mac mini | IoT device | Yes (Home Assistant, the relay for an approved remote view) |
| Mac mini | internet | Yes, through this router |
| Upper network | IoT device, Mac mini | No, except a port that was opened on purpose: `view-port on`, or `forward add` for an experiment |

Two things to know:

1. **IoT devices can reach the upper network**, not only the internet. The Raspberry Pi edition behaves the same way, and the comparison experiment relies on it
   (the laptop on the upper network receives what the fake device sends). The audit counts that traffic as leaving the home, because `network.home_net` in the config
   lists only the IoT range and the Mac mini.
2. **Anything on the router's LAN side can reach the IoT devices**, and that includes whatever joins the router's original Wi-Fi. Turn that Wi-Fi off with `--main-wifi-off`
   unless you need it (for example for a laptop that logs in to the Mac mini during the experiment), and give it a strong password if it stays on.

## Before you start

1. **`deploy/macos/setup_mac.sh` has been run** on the Mac mini. The router script needs the role users it makes, and the scripts are then in `/opt/companion/deploy/router/`.
2. **The router's own first-time setup is done.** Power the router, connect the Mac mini's Ethernet port to the router's **LAN** port, open `http://192.168.8.1`
   in a browser, choose a language and set an admin password. Use a long one: on GL.iNet routers the same password also opens SSH as root, and this router now feeds the audit.
   On recent firmware SSH stays off until that password has been set, so the script cannot do this step for you.
   Then update the firmware from the admin page. The scripts need a firmware whose SSH accepts ed25519 keys; GL.iNet firmware 4 should be new enough (not tried).
   The router's original Wi-Fi comes with the name and password printed on its bottom label. Change that password in the admin page, or turn that Wi-Fi off with `--main-wifi-off` below.
3. **The router's WAN port goes to the home router with a cable.** Do not use the router's repeater function (joining the home Wi-Fi as a client):
   a repeater has to follow the channel of the Wi-Fi above it, and the judge chip needs the channel fixed.
4. **The Mac mini's own Wi-Fi is off** and stays off (System Settings > Wi-Fi). The Mac mini reaches everything through the cable. With its Wi-Fi on, answers to an
   approved remote view leave by the wrong path and the view fails. `deploy/macos/check_install_mac.sh` reminds you.
5. **The upper network must not use the router's LAN range (192.168.8.x) or the IoT range (192.168.50.x).** The script looks and stops before changing anything
   if it does. For the IoT range it tells you the option to give (`--iot-ip 192.168.60.1`). For the LAN range, change one of the two in the router's admin page first.

## Setting it up

```bash
sudo bash /opt/companion/deploy/router/setup_router.sh --dry-run      # only shows what would be done
sudo bash /opt/companion/deploy/router/setup_router.sh
```

The first run asks three things:

1. **"Record this key and continue?"** It shows the fingerprint of the router's own SSH key. Check that the Mac mini is wired straight to the router you are setting up,
   with nothing in between, and answer `y`. From then on the Mac mini refuses any other device that answers at that address.
2. **The router's admin password.** It is typed at SSH's own prompt, goes only to the router and is not stored. Later runs use the admin key instead and do not ask.
3. **A password for the IoT Wi-Fi**, twice: 12 to 63 characters, English letters, digits and symbols. It is never put on a command line. It ends up in the router's
   Wi-Fi settings, where any Wi-Fi password lives, and nowhere on the Mac mini. Write it down for joining the devices.

It then works through its numbered steps. Step 7 prints three lines that must all say `OK`: the audit's key and the executive's key can each read their one table
and nothing else, and the admin key can log in. A line starting with `PROBLEM` means stop and look. In particular, do not go on if it says a key "can run other commands on the router".

Options:

| Option | Meaning | Default |
|---|---|---|
| `--router ADDRESS` | The router's LAN address | `network.router_host` in the config, else 192.168.8.1 |
| `--ssid NAME` | Name of the IoT Wi-Fi. Letters, digits, `-` and `_`, at most 32 | CompAnIon-IoT |
| `--channel N` | 2.4GHz channel, 1 to 13 | `network.wifi_channel` in the config, else 6 |
| `--brain-ip ADDRESS` | The address the router always gives this Mac mini. Must be in the router's LAN range | 192.168.8.2 |
| `--iot-ip ADDRESS` | The router's own address on the IoT Wi-Fi. A private address ending in `.1`; the devices get `.20` to `.219` of the same range | 192.168.50.1 |
| `--main-wifi-off` | Also turn off the router's original Wi-Fi | left as it is |
| `--new-password` | Ask for a new IoT Wi-Fi password even though one is set | keep the one set |

When it finishes it prints what to do next. The part that matters most: put the two values it names into `/etc/companion/config.yaml`.

```yaml
network:
  wifi_channel: 6
  home_net: "192.168.50.0/24,192.168.8.2/32"
```

**Running it again is safe.** The keys, the Wi-Fi password, the Wi-Fi name and the addresses already on the router stay as they are unless you give the option again,
so the devices do not drop off because of a forgotten option. The channel is the one exception: without `--channel` it follows `network.wifi_channel` in the config.
Run it again after changing these scripts, after a firmware update that lost something, or to change one value (`setup_router.sh --ssid Lab-IoT`).

### Choosing the channel

Use 1, 6 or 11, whichever the neighbours use least. Some devices do not see channels 12 and 13.
The channel is written in three places, and all three must agree or the judge chip listens where the cameras are not:

| Place | How to set it |
|---|---|
| The router | `setup_router.sh --channel N` (or `router_ctl.sh channel N`) |
| `network.wifi_channel` in `/etc/companion/config.yaml` | Edit, then restart the services (`deploy/macos/README.md` section 6) |
| `JUDGE_WIFI_CHANNEL` on the judge chip | Flash it again (`firmware/README.md`) |

`router_ctl.sh status` and `check_install_mac.sh` both say so when the router and the config disagree.

## What the script puts on the router

Everything it makes has a fixed name, so a second run changes the same items instead of adding more, and `router_ctl.sh remove` can take exactly these off again.

| On the router | What it is |
|---|---|
| `network.ciot` | The IoT network: 192.168.50.1, netmask 255.255.255.0 |
| `wireless.companion_iot` | The IoT Wi-Fi: access point on the 2.4GHz radio, WPA2 password, clients isolated from each other, interface name `ciot0` |
| The 2.4GHz radio's `channel` and `htmode` | Fixed channel, 20MHz wide (`HT20`). This is the one change to something that was already there |
| `dhcp.ciot` | Addresses `.20` to `.219` for the devices, 12 hours each |
| `dhcp.companion_brain` | Always the same address (192.168.8.2) for the Mac mini's Ethernet port |
| `firewall.ciot` | A zone of its own for the IoT network: nothing in, nothing across, unless a rule below says so |
| `firewall.ciot_wan` | IoT devices may go out through the WAN port |
| `firewall.ciot_lan` | The router's LAN side (the Mac mini) may reach IoT devices |
| `firewall.ciot_dhcp`, `firewall.ciot_dns` | IoT devices may ask the router for an address and for names |
| Flow offloading: off | With it on, the byte counts in the connection records can come out too low |
| `/etc/sysctl.d/90-companion.conf` | Keeps per-connection byte counting on |
| `/usr/bin/companion-stats`, `/usr/bin/companion-neigh` | The two read-only commands |
| Three lines in `/etc/dropbear/authorized_keys` | The three keys below. Lines that were already there are left alone |
| Three lines in `/etc/sysupgrade.conf` | So that a firmware update that keeps settings also keeps the two commands and the sysctl file |

The router's own LAN, WAN, admin password and original Wi-Fi are not touched (apart from the channel and width, which the original Wi-Fi shares with the IoT Wi-Fi
because both use the same radio, and apart from `--main-wifi-off`).

Only when you ask for them:

| On the router | Made by |
|---|---|
| `firewall.companion_view` | `router_ctl.sh view-port on` |
| `firewall.companion_fwd_PORT` | `router_ctl.sh forward add PORT` (experiment) |

## The three keys

The script makes three SSH keys in `/etc/companion/keys/` on the Mac mini. None has a passphrase, so what protects them is who can read the file.

| Key file | Who can read it | What it can do on the router |
|---|---|---|
| `router_audit_ed25519` | The audit's user only | Run `/usr/bin/companion-stats` and nothing else. Whatever command is sent, the router runs that one |
| `router_exec_ed25519` | The executive's user only | Run `/usr/bin/companion-neigh` and nothing else |
| `router_admin_ed25519` | root only | Log in as root. Used by `setup_router.sh` and `router_ctl.sh` |

`router_known_hosts` in the same folder holds the router's own key. Every connection checks it, and a different device at the router's address is refused.

What the two commands print:

- `companion-stats`: the non-secret Wi-Fi state (channel, width, isolation, whether experiment ports are open), the address table (which MAC has which address),
  and the connection records with their byte counts. The audit turns these into bytes per device.
- `companion-neigh`: only the address table. The executive uses it to find a device's current address from its MAC.

So a taken-over audit or executive service can read these tables and nothing more. It cannot move the channel, turn off isolation, open a port or read the Wi-Fi password.
Whoever is root on the Mac mini can, through the admin key. See [Taking the admin key off the Mac mini](#taking-the-admin-key-off-the-mac-mini-optional).

## Everyday commands

```bash
sudo bash /opt/companion/deploy/router/router_ctl.sh status
sudo bash /opt/companion/deploy/router/router_ctl.sh leases
```

`leases` lists the devices that have an address on the IoT Wi-Fi: MAC, address and the name the device reported. Use it to fill in the device list in the config
and to find a camera's address.

`status` prints one line per fact, followed by a `Note:` line for anything that should be put back:

| Line | Meaning |
|---|---|
| `configured`, `ssid`, `disabled` | Whether the IoT Wi-Fi exists, its name, and whether it is switched off |
| `isolate` | 1 when devices cannot talk to each other (the normal state) |
| `channel`, `htmode` | What the radio is set to |
| `channel_now` | The channel the radio is on right now (empty if the router cannot tell) |
| `iot_ip`, `lan_ip` | The router's address on the IoT Wi-Fi and on its LAN |
| `wan_ip` | The router's address on the upper network. A laptop there uses this address for an approved remote view |
| `brain_ip`, `brain_mac` | The address reserved for the Mac mini, and the Ethernet port it is reserved for |
| `acct` | 1 when per-connection byte counting is on |
| `offload` | 0 when flow offloading is off (it must be) |
| `forwards` | Experiment ports that are open right now (should be empty) |
| `view_port` | `on` when port 8554 is passed in from the upper network |
| `other_wifi_on` | How many of the router's other Wi-Fi networks are on |
| `scripts` | `yes` when the two read-only commands are in place |

Put `--dry-run` first to see what a command would do without doing it:

```bash
sudo bash /opt/companion/deploy/router/router_ctl.sh --dry-run channel 11
```

## Remote view from the upper network

An approved remote view (`deploy/macos/README.md` section 11) is served by the Mac mini, which sits behind this router. To let a laptop on the upper network reach it,
the router has to pass that one port in:

```bash
sudo bash /opt/companion/deploy/router/router_ctl.sh view-port on
sudo bash /opt/companion/deploy/router/router_ctl.sh view-port off
```

This passes port 8554 on the router's upper-network side to the Mac mini. Nothing listens there until a view has been approved with the button on the judge box,
and it stops when the approval ends. It is off by default, and `check_install_mac.sh` mentions it while it is on.

## iPhone app from the upper network

The iPhone app (`ios/`, `deploy/macos/README.md` section 17) talks to the Mac mini's iPhone gateway on port 8443 (HTTPS).
A phone on the home Wi-Fi is on the upper network, so the router has to pass that one port in:

```bash
sudo bash /opt/companion/deploy/router/router_ctl.sh phone-port on
sudo bash /opt/companion/deploy/router/router_ctl.sh phone-port off
```

The phone then uses the router's `wan_ip` (from `status`) as the address, and `companionctl.sh phone-qr` puts that address in the QR it shows.
What protects the port: HTTPS with a certificate the phone pins at the first connection, the connection code (5 wrong tries a minute at most),
and the gateway itself, which can only show the home and pass a sentence to the executive. It is off by default, and `status` mentions it while it is on.
Ask the home router to always give this router the same address (a DHCP reservation), or the phone has to scan a new QR when it changes.

## For the comparison experiment

These change what the product normally forbids, so each has a way back, and `status` and `check_install_mac.sh` point out anything left over.
When to use which is in `docs/EXPERIMENT.md` section 18.

```bash
sudo bash /opt/companion/deploy/router/router_ctl.sh isolation off       # devices on the IoT Wi-Fi may talk to each other
sudo bash /opt/companion/deploy/router/router_ctl.sh isolation on        # put it back
sudo bash /opt/companion/deploy/router/router_ctl.sh forward add 8555    # pass that port from the upper network to the Mac mini
sudo bash /opt/companion/deploy/router/router_ctl.sh forward clear       # close every experiment port
sudo bash /opt/companion/deploy/router/router_ctl.sh forget 192.168.50.21   # delete that device's connection records (between scenarios)
sudo bash /opt/companion/deploy/router/router_ctl.sh channel 11          # move the channel (the channel-move scenarios), then back
```

- `forward add` takes ports 1024 to 65535 and refuses 8554, which belongs to the approved remote view.
- `forget` takes only an address on the IoT Wi-Fi. It prints how many records named that device before and after. If nothing was deleted, wait 3 minutes instead:
  the old records then run out by themselves.
- `isolation` and `channel` make every device drop off the Wi-Fi for a moment.

## After a reset or a new router

A router that was reset to factory state, or replaced, shows a new key of its own. The Mac mini then refuses to talk to it: the audit reports that it cannot read
the traffic records, and its log has an ssh message about a changed host key. That refusal is the point of recording the key, so check first that the router
really was reset or replaced by someone on the team.

```bash
sudo rm /etc/companion/keys/router_known_hosts
sudo bash /opt/companion/deploy/router/setup_router.sh
```

Do the router's first-time setup first ([Before you start](#before-you-start)). The script asks again for the fingerprint, the admin password and a Wi-Fi password,
and reuses the three keys that are already on the Mac mini. A reset router has forgotten the Wi-Fi name and addresses, so give the options again if they were not the defaults.
Afterwards the devices have to join the new Wi-Fi unless its name and password are the same as before.

## Taking the admin key off the Mac mini (optional)

While `router_admin_ed25519` is on the Mac mini, whoever becomes root there can change the router. Once setup and the experiments are done, you can take it away:
copy `router_admin_ed25519` and `router_admin_ed25519.pub` from `/etc/companion/keys/` to a USB stick and delete them on the Mac mini.

- The audit and the executive keep working. They use their own keys.
- `router_ctl.sh` stops working, and the lines of `check_install_mac.sh` that need that key become SKIPPED.
- To manage the router again, copy the two files back. If the stick is lost, run `setup_router.sh` again: it makes a new admin key, asks for the router's
  admin password once, and keeps the Wi-Fi name, password and addresses that are on the router.

## Removing

```bash
sudo bash /opt/companion/deploy/router/router_ctl.sh remove
```

This takes the IoT Wi-Fi, its network and firewall items, any opened ports, the two commands, the sysctl file and the three key lines off the router.
It leaves the radio's channel and width as they are, leaves the original Wi-Fi off if `--main-wifi-off` had turned it off (turn it on again in the admin page),
and leaves the keys on the Mac mini. Because the admin key's line is gone from the router too, a later `setup_router.sh` asks for the admin password again.

## When something goes wrong

| What you see | What to check |
|---|---|
| `no answer from 192.168.8.1 on port 22` | Is the cable in the router's LAN port (not WAN)? Is the router on? Is its address really 192.168.8.1 (`--router`)? Has the admin password been set in the router's first-time setup (SSH is off until then)? A firmware too old for ed25519 keys also ends here: update it |
| `could not log in to the router` | The admin password (the one for the router's web page), three tries. If the admin page has a switch for SSH from the local network, it must be on |
| `this router does not run OpenWrt`, `the router has no uci command` | These scripts cannot set this router up |
| `no 2.4GHz radio was found` | The router's Wi-Fi config does not look as expected. Pass on the lines printed under step 4 |
| `the network above this router ... uses the same range` | Give the IoT Wi-Fi another range (`--iot-ip 192.168.60.1`), or change the router's LAN range in its admin page |
| `the step 'apply' did not finish on the router` | The line above it (`the router said: ...`) has the reason. Nothing is half-done in a harmful way: fix the cause and run the script again |
| A `PROBLEM` line for a key in step 7 | Run the script again. If it stays, pass the line on and do not start the services |
| The Mac mini did not get 192.168.8.2 | Unplug the cable and plug it in again, or restart the Mac mini. If it is set to a manual address, set it to 192.168.8.2 by hand |
| A device does not see the IoT Wi-Fi | `status`: is `disabled` 0 and `channel_now` the channel you chose? The device must support 2.4GHz and WPA2. Avoid channels 12 and 13 |
| `status` shows `channel_now` different from `channel` | Something else on the router moved the radio. Is the repeater function on? Turn it off |
| The audit says `cannot read traffic records` | `router_ctl.sh status` from Terminal. If that works and the service still cannot read: `deploy/macos/README.md` section 9 |
| An ssh message about a changed host key | [After a reset or a new router](#after-a-reset-or-a-new-router) |

To start over from nothing, run `router_ctl.sh remove` and then `setup_router.sh`, or reset the router with its reset button and follow
[After a reset or a new router](#after-a-reset-or-a-new-router).

## Limits to know

- **The router is now part of what the audit trusts.** Its numbers come from the router's records. Someone who gets into the router can change what the audit sees,
  so the admin password, the firmware and physical access to the router matter. The judge chip does not depend on the router: it measures the radio itself.
  (`deploy/macos/README.md` section 10 lists what else is weaker or stronger than on the Raspberry Pi edition.)
- **Only traffic that passes through the router is counted.** Traffic between two devices on the IoT Wi-Fi never reaches the router's records. With isolation on
  that traffic is blocked anyway. With isolation off (an experiment) only the judge chip sees it.
- **WPA2, not WPA3**, because many IoT devices cannot join WPA3.
- **IPv4 only.** The script gives the IoT network IPv4 addresses and sets up nothing for IPv6. Whether a real router of this model hands out IPv6 addresses there
  on its own has not been checked. If `ip -6 addr show dev ciot0` on the router shows anything other than an address starting with `fe80`, tell the team:
  traffic over IPv6 would not be matched to a device.
- **The router's admin page does not know about these settings.** Whether it shows the IoT Wi-Fi, and whether it leaves it alone when other Wi-Fi settings are changed there,
  has not been checked on a real router. After changing anything in the admin page, run `router_ctl.sh status` and `check_install_mac.sh`.
- **After a firmware update**, do the same. If something is missing, run `setup_router.sh` again.
- **The router's own clock and logs are not used.** Every time in CompAnIon's records comes from the Mac mini.

## Verification status

Nothing in this folder has run on a real router. What ran, on a test computer: the scripts against a throwaway SSH server and a fake `uci` that keeps its settings in a file,
with the router-side scripts under `dash` and their syntax checked with BusyBox `ash`, which is the shell a real router has. The checks cover the settings made,
that a second run changes nothing it should keep, that each key is tied to its one command, that the Wi-Fi password never appears on a command line or in a file left behind,
refusal of bad input on both sides, the experiment switches, and removal. The list, with what could not be checked, is in `docs/VERIFICATION.md` section 14.

On the first run on the real router, look at these in order:

1. The three `OK` lines in step 7 of `setup_router.sh`.
2. `router_ctl.sh status`: `configured=yes`, `channel_now` equal to `channel`, `acct=1`, `offload=0`.
3. A device joins the IoT Wi-Fi and shows up in `router_ctl.sh leases` with a 192.168.50.x address.
4. `check_install_mac.sh` on the Mac mini ends with "No problems.".
