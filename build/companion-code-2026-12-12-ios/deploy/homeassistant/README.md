# Connecting Home Assistant

CompAnIon's executive leaves registering home devices, showing their state and switching them on and off to Home Assistant.
The only thing the executive AI can do in Home Assistant is **switch on and off the lights and plugs listed in the config**.

This page is for the Raspberry Pi. On the Mac mini edition Home Assistant runs under Docker Desktop with a compose file of its own: `deploy/macos/README.md` section 5.
What the executive may do, and the allow list below, are the same.

## 1. Install

```bash
curl -fsSL https://get.docker.com | sudo sh        # only if Docker is missing
cd /opt/companion/deploy/homeassistant
sudo docker compose up -d
```

Open `http://<Pi address>:8123` in a browser and create the administrator account.

## 2. Registering devices

1. Join the Tapo bulb (L530E) and plug (P100) to the **IoT-only Wi-Fi** (the Pi's hotspot) with the Tapo app.
2. In Home Assistant, register them under Settings > Devices & services > Add integration > "TP-Link Smart Home".
3. Check the entity names (for example `light.desk_lamp`, `switch.desk_plug`). If they differ, change `ha_entity` and
   `allow_entities` in `config.yaml` to the real names.

The cameras do not need to be registered in Home Assistant. Even if they are, they cannot be put in `allow_entities`
(CompAnIon refuses to start if they are). Remote viewing opens only through button approval on the judge box.

## 3. A user and token only for the executive

1. Under Settings > People > Add person, create one user that is **not an administrator** (for example `companion`).
2. Log in as that user and create a token under Profile > Security > Long-lived access tokens.
3. Paste the token after `HA_TOKEN=` in `/etc/companion/exec.env`.

A limit to know: a Home Assistant token cannot be narrowed to something like "only these entities". It can do everything that
user can do. So CompAnIon adds its own fence. The only requests the executive's code sends to Home Assistant are switching on,
switching off and reading the state of the lights and plugs in `allow_entities`. Any other request is refused before it is sent.
If the executive process is taken over completely, that fence can be climbed too, so it is safer to keep sensitive devices such as
cameras out of sight of this token's user.

## 4. Check

```bash
cd /opt/companion/pi
export HA_TOKEN=...          # the token made in step 3
../venv/bin/python tools/ha_smoke_test.py --url http://127.0.0.1:8123 --light light.desk_lamp --switch switch.desk_plug
```

It should switch the light and the plug on and off, and report that an entity not on the allow-list is refused before any request is
sent. When it finishes, put the light and the plug back as they were.

Verification status: this check tool and the executive code were connected to a real Home Assistant (2026.12.1, Docker) and switched a
light and a switch on and off. Those were virtual devices inside Home Assistant, though; it has not been tried with real Tapo devices.
