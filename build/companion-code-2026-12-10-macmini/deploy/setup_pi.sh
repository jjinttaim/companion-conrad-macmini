#!/usr/bin/env bash
# CompAnIon Raspberry Pi setup script (Raspberry Pi OS Bookworm or Trixie, 64-bit, written for the Pi 5).
#
#   sudo deploy/setup_pi.sh --dry-run     # only show what would be done (changes nothing)
#   sudo deploy/setup_pi.sh               # install (leaves the hotspot alone)
#   sudo deploy/setup_pi.sh --hotspot     # install + create the IoT-only Wi-Fi (hotspot)
#
# What it does
#   1. Installs the packages it needs (python3-venv, conntrack)
#   2. Creates a separate Linux user for each role (companion-hub, -exec, -audit, -screen) and the group companion
#   3. Copies the code to /opt/companion and creates a Python virtual environment
#   4. Creates the folders: /etc/companion (config), /var/lib/companion/hub and /audit (records per role)
#   5. Creates the installed config (/etc/companion/config.yaml, left alone if it already exists)
#   6. Turns on per-connection byte counting (the audit needs it to read traffic)
#   7. Registers the systemd services (it does not start them: start them yourself after editing the config)
#   8. (only with --hotspot) IoT-only Wi-Fi: 2.4GHz, fixed channel, devices isolated from each other
#
# Safe to run more than once. Existing config files and secret files are not overwritten.
# What it does not do: install Home Assistant or Ollama (follow the guides in deploy/homeassistant and deploy/ollama),
#                      flash the judge chip firmware (firmware/README.md), or start the services.
#
# Caution: Claude wrote this script and it has not been run on a real Raspberry Pi yet.
#          Read through a --dry-run first, and if an error appears, pass the message on exactly as shown.

set -euo pipefail

PREFIX=/opt/companion
ETC=/etc/companion
STATE=/var/lib/companion
GROUP=companion
ROLES=(hub exec audit screen)
HOTSPOT_NAME=companion-iot
IOT_IF=${IOT_IF:-wlan0}
IOT_SSID=${IOT_SSID:-CompAnIon-IoT}
IOT_ADDR=${IOT_ADDR:-192.168.50.1/24}

DRY=0
HOTSPOT=0
PACKAGES=1
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=1 ;;
    --hotspot) HOTSPOT=1 ;;
    --skip-packages) PACKAGES=0 ;;      # 인터넷이 없을 때: apt 와 pip 를 건너뜁니다
    -h|--help) sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (--dry-run, --hotspot, --skip-packages)" >&2; exit 2 ;;
  esac
done

SRC=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
OPERATOR=${SUDO_USER:-}
if [ "$OPERATOR" = root ]; then OPERATOR=""; fi

say()  { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
run()  {                        # 명령을 보여 주고, --dry-run 이 아니면 실행한다
  printf '   +'; printf ' %q' "$@"; printf '\n'
  if [ "$DRY" = 0 ]; then "$@"; fi
}
have() { command -v "$1" >/dev/null 2>&1; }

if [ "$DRY" = 0 ] && [ "$(id -u)" != 0 ]; then
  echo "Root is required: sudo $0 $*" >&2
  exit 1
fi
if [ ! -f "$SRC/pi/config.example.yaml" ] || [ ! -d "$SRC/deploy/systemd" ]; then
  echo "Run this script from deploy/ inside the CompAnIon folder (found: $SRC)" >&2
  exit 1
fi
[ "$DRY" = 1 ] && echo "(--dry-run: the commands below are only shown, not run)"

# ---------------------------------------------------------------------------
say "1. Packages"
if [ "$PACKAGES" = 1 ]; then
  run apt-get update
  run apt-get install -y python3-venv python3-pip conntrack iproute2
else
  note "skipped (--skip-packages)"
fi

# ---------------------------------------------------------------------------
say "2. Users and group (a separate Linux user for each role)"
if ! getent group "$GROUP" >/dev/null; then
  run groupadd --system "$GROUP"
else
  note "group $GROUP: already exists"
fi
for role in "${ROLES[@]}"; do
  user="companion-$role"
  if ! getent passwd "$user" >/dev/null; then
    run useradd --system --gid "$GROUP" --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$user"
  else
    note "user $user: already exists"
  fi
done
if getent group dialout >/dev/null; then
  run usermod -aG dialout companion-hub        # 판사 칩의 USB 시리얼을 여는 것은 허브뿐
else
  note "There is no dialout group. Check the permissions of the judge chip port yourself."
fi
if [ -n "$OPERATOR" ]; then
  run usermod -aG "$GROUP" "$OPERATOR"         # say, monitor, 실험 실행기를 쓰는 사람
  note "$OPERATOR must log in again for the group to take effect."
else
  note "Could not tell who ran sudo, so no tool user was set. Add one to bus.users in the config yourself."
fi

# ---------------------------------------------------------------------------
say "3. Code and Python virtual environment ($PREFIX)"
run install -d -o root -g root -m 755 "$PREFIX"
for part in pi firmware deploy docs; do
  if [ -d "$SRC/$part" ]; then
    run rm -rf "$PREFIX/$part"
    run cp -a "$SRC/$part" "$PREFIX/$part"
  fi
done
[ -f "$SRC/README.md" ] && run install -m 644 "$SRC/README.md" "$PREFIX/README.md"
# 시험 찌꺼기는 가져가지 않는다. 코드는 root 것이라 서비스들이 고칠 수 없다
run find "$PREFIX" -depth \( -name __pycache__ -o -name .pytest_cache \) -exec rm -rf {} +
if [ ! -x "$PREFIX/venv/bin/python" ]; then
  run python3 -m venv "$PREFIX/venv"
fi
# 서비스 사용자들은 이 폴더에 쓸 수 없으므로, 파이썬이 빨리 뜨도록 여기서 미리 번역해 둔다 (실패해도 동작에는 지장 없음)
run "$PREFIX/venv/bin/python" -m compileall -q "$PREFIX/pi/companion" || note "Could not precompile (this does not affect operation)."
run chown -R root:root "$PREFIX"
run chmod -R go-w "$PREFIX"
if [ "$PACKAGES" = 1 ]; then
  run "$PREFIX/venv/bin/pip" install --upgrade pip
  run "$PREFIX/venv/bin/pip" install -r "$PREFIX/pi/requirements.txt"
else
  note "pip install skipped (--skip-packages). Later: $PREFIX/venv/bin/pip install -r $PREFIX/pi/requirements.txt"
fi

# ---------------------------------------------------------------------------
say "4. Folders (config and records per role)"
run install -d -o root -g "$GROUP" -m 750 "$ETC"
run install -d -o root -g "$GROUP" -m 750 "$STATE"
run install -d -o companion-hub -g "$GROUP" -m 750 "$STATE/hub"       # 사건 기록, 판사 칩 공개키: 허브만 씀
run install -d -o companion-audit -g "$GROUP" -m 750 "$STATE/audit"   # 모델, 평소 기준: 감사만 씀

# ---------------------------------------------------------------------------
say "5. Config files ($ETC)"
if [ ! -e "$ETC/config.yaml" ]; then
  run python3 "$SRC/deploy/make_pi_config.py" "$SRC/pi/config.example.yaml" "$ETC/config.yaml" --operator "$OPERATOR"
  run chown root:"$GROUP" "$ETC/config.yaml"
  run chmod 640 "$ETC/config.yaml"
else
  note "$ETC/config.yaml: already exists, left as it is"
fi
for name in exec audit; do
  if [ ! -e "$ETC/$name.env" ]; then
    run install -o root -g root -m 600 "$SRC/deploy/systemd/$name.env.example" "$ETC/$name.env"
  else
    note "$ETC/$name.env: already exists, left as it is"
  fi
done

# ---------------------------------------------------------------------------
say "6. Per-connection byte counting (nf_conntrack_acct)"
if [ "$DRY" = 0 ]; then
  echo nf_conntrack > /etc/modules-load.d/companion.conf
  echo "net.netfilter.nf_conntrack_acct = 1" > /etc/sysctl.d/90-companion.conf
fi
note "Writing /etc/modules-load.d/companion.conf and /etc/sysctl.d/90-companion.conf (kept across reboots)"
if have modprobe && have sysctl; then
  run modprobe nf_conntrack || note "Could not load the nf_conntrack module (normal inside a container)."
  run sysctl -q -w net.netfilter.nf_conntrack_acct=1 || note "Could not turn it on now. After a reboot, check that sysctl net.netfilter.nf_conntrack_acct shows 1."
fi

# ---------------------------------------------------------------------------
say "7. Registering the systemd services"
if have systemctl && [ -d /etc/systemd/system ]; then
  for unit in companion.target companion-hub.service companion-audit.service companion-exec.service companion-screen.service; do
    run install -o root -g root -m 644 "$SRC/deploy/systemd/$unit" "/etc/systemd/system/$unit"
  done
  run systemctl daemon-reload || note "systemd is not running (normal inside a container)."
  run systemctl enable companion.target || note "Could not enable it. Run this script again after a reboot."
else
  note "systemctl not found, skipped."
fi

# ---------------------------------------------------------------------------
if [ "$HOTSPOT" = 1 ]; then
  say "8. IoT-only Wi-Fi ($IOT_SSID, $IOT_IF)"
  if [ "$DRY" = 0 ] && ! have nmcli; then
    echo "nmcli (NetworkManager) not found. Run this on Raspberry Pi OS Bookworm or later." >&2
    exit 1
  fi
  channel=6
  if [ -r "$ETC/config.yaml" ]; then
    channel=$(sed -n 's/^  wifi_channel: *\([0-9][0-9]*\).*/\1/p' "$ETC/config.yaml" | head -1)
    channel=${channel:-6}
  fi
  note "channel $channel (network.wifi_channel in the config; it must match JUDGE_WIFI_CHANNEL on the judge chip)"
  note "Caution: if $IOT_IF is connected to another Wi-Fi right now, that connection will drop."
  note "         Give the Pi its internet over the wire (eth0), and do this with a monitor attached or over a wired connection."
  if [ "$DRY" = 0 ]; then
    read -r -p "   Continue? [y/N] " answer
    case "$answer" in y|Y|yes) ;; *) echo "   The hotspot was not created."; HOTSPOT=0 ;; esac
  fi
fi
if [ "$HOTSPOT" = 1 ]; then
  psk=""
  if [ "$DRY" = 0 ] && ! nmcli -t -f NAME connection show | grep -qx "$HOTSPOT_NAME"; then
    while [ ${#psk} -lt 12 ]; do
      read -r -s -p "   IoT Wi-Fi password (12 characters or more, not shown on screen): " psk; echo
    done
  fi
  if [ "$DRY" = 1 ] || ! nmcli -t -f NAME connection show | grep -qx "$HOTSPOT_NAME"; then
    run nmcli connection add type wifi ifname "$IOT_IF" con-name "$HOTSPOT_NAME" ssid "$IOT_SSID" connection.autoconnect yes
  else
    note "connection $HOTSPOT_NAME: already exists, only its settings are aligned (the password is kept)"
  fi
  # 2.4GHz, 채널 고정(판사 칩이 한 채널만 듣기 때문), 기기끼리 직접 통신 막기(ap-isolation),
  # shared = Pi 가 주소를 나눠 주고 인터넷을 이어 줌. 그래야 기기의 통신이 Pi 의 연결 기록에 남는다.
  run nmcli connection modify "$HOTSPOT_NAME" \
      802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel "$channel" \
      802-11-wireless.ap-isolation 1 \
      ipv4.method shared ipv4.addresses "$IOT_ADDR" ipv6.method disabled
  if [ -n "$psk" ]; then
    # 비밀번호는 화면에 찍지 않는다
    printf '   + nmcli connection modify %s wifi-sec.key-mgmt wpa-psk wifi-sec.psk (hidden)\n' "$HOTSPOT_NAME"
    nmcli connection modify "$HOTSPOT_NAME" wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$psk"
  elif [ "$DRY" = 1 ]; then
    note "+ nmcli connection modify $HOTSPOT_NAME wifi-sec.key-mgmt wpa-psk wifi-sec.psk (the password you typed)"
  fi
  # 20MHz 폭 고정은 NetworkManager 1.50 이상에서만 됩니다 (Trixie). 안 되면 넘어갑니다.
  run nmcli connection modify "$HOTSPOT_NAME" 802-11-wireless.channel-width 20mhz \
    || note "This version cannot fix the channel width (a 2.4GHz hotspot defaults to 20MHz, so this is usually fine)."
  run nmcli connection up "$HOTSPOT_NAME"
  note "Check: nmcli -f GENERAL.STATE,IP4.ADDRESS device show $IOT_IF  /  iw dev $IOT_IF info (channel $channel)"
fi

# ---------------------------------------------------------------------------
say "Done. What to do next"
cat <<EOF
   1. Edit the config:  sudo nano $ETC/config.yaml      (device MACs, relay numbers, thresholds)
      Check it:         cd $PREFIX/pi && sudo -u companion-hub ../venv/bin/python -m companion check --config $ETC/config.yaml
   2. Keys and tokens:  sudo nano $ETC/exec.env  /  sudo nano $ETC/audit.env
   3. Home Assistant:   $PREFIX/deploy/homeassistant/README.md
      Audit A (Ollama): $PREFIX/deploy/ollama/README.md
   4. Judge chip:       flash it as $PREFIX/firmware/README.md says, then plug it in over USB
      Judge chip table: cd $PREFIX/pi && ../venv/bin/python -m companion judge-table --config $ETC/config.yaml
   5. Number auditor:   train it after the normal-traffic collection period ends
                        cd $PREFIX/pi && sudo -u companion-audit ../venv/bin/python -m companion train --config $ETC/config.yaml
   6. Start:            sudo systemctl start companion.target
      Watch:            systemctl status 'companion-*'   /   journalctl -u companion-hub -f
   7. Screen autostart: $PREFIX/deploy/kiosk/README.md
EOF
