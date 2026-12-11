#!/bin/bash
# CompAnIon Mac mini edition: sets up the small OpenWrt router that carries the IoT-only Wi-Fi (written for the GL.iNet GL-MT300N-V2).
#
#   sudo bash deploy/router/setup_router.sh --dry-run     # only show what would be done (changes nothing)
#   sudo bash deploy/router/setup_router.sh               # set up
#   Options:  --router ADDRESS    the router's LAN address (default: network.router_host in the config, else 192.168.8.1)
#             --ssid NAME         name of the IoT Wi-Fi (default CompAnIon-IoT)
#             --channel N         2.4GHz channel 1 to 13 (default: network.wifi_channel in the config, else 6)
#             --brain-ip ADDRESS  the address the router always gives this Mac mini (default 192.168.8.2)
#             --iot-ip ADDRESS    the router's own address on the IoT Wi-Fi; the devices get the rest of that range (default 192.168.50.1)
#             --main-wifi-off     also turn off the router's original Wi-Fi
#             --new-password      ask for a new IoT Wi-Fi password even if one is already set
#
# Before you start: run deploy/macos/setup_mac.sh, connect the Mac mini to the router's LAN port with a cable,
# connect the router's WAN port to the home router, and finish the router's own first-time setup (admin password).
#
# What it does
#   1. Makes three SSH keys on this Mac: one the audit can use only to read traffic records, one the executive can use
#      only to read the address table, and one for root to manage the router
#   2. Records the router's own key, so that later connections refuse any other device at that address
#   3. Logs in to the router once with its admin password (typed by you, never stored)
#   4. On the router: IoT-only Wi-Fi (2.4GHz, fixed channel, 20MHz, devices isolated from each other), its own address range
#      (192.168.50.0/24), firewall (IoT to the internet: yes. IoT to this Mac: no. This Mac to IoT: yes), per-connection byte counting
#   5. Installs two read-only scripts on the router and ties the audit's and the executive's keys to them
#   6. Checks that each key can do exactly what it should and nothing else
#
# Safe to run more than once. A name or address you do not give again stays as it is on the router.
# The router's own LAN, WAN and original Wi-Fi settings are left alone
# (except the 2.4GHz channel and width, which the judge chip needs fixed).
#
# Caution: Claude wrote this script and it has not been run on a real router or a real Mac yet.
#          Read through a --dry-run first, and if an error appears, pass the message on exactly as shown.

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=deploy/router/common.sh
. "$HERE/common.sh"

ALL_ARGS=${*:-}
DRY=0
SSID=CompAnIon-IoT
CHANNEL=""
ROUTER=${ROUTER:-}
BRAIN_IP=192.168.8.2
IOT_IP=192.168.50.1
MAIN=keep
NEW_PASSWORD=0
GIVEN_SSID=0        # 옵션으로 직접 준 값인가 (아니면, 이미 설정된 공유기에서는 그 공유기의 값을 그대로 둡니다)
GIVEN_BRAIN=0
GIVEN_IOT=0
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --router) ROUTER=${2:-}; shift ;;
    --ssid) SSID=${2:-}; GIVEN_SSID=1; shift ;;
    --channel) CHANNEL=${2:-}; shift ;;
    --brain-ip) BRAIN_IP=${2:-}; GIVEN_BRAIN=1; shift ;;
    --iot-ip) IOT_IP=${2:-}; GIVEN_IOT=1; shift ;;
    --main-wifi-off) MAIN=off ;;
    --new-password) NEW_PASSWORD=1 ;;
    -h|--help) sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1 (--dry-run, --router, --ssid, --channel, --brain-ip, --iot-ip, --main-wifi-off, --new-password)" >&2; exit 2 ;;
  esac
  shift
done

ROUTER=${ROUTER:-$(config_value router_host)}
ROUTER=${ROUTER:-192.168.8.1}
CHANNEL=${CHANNEL:-$(config_value wifi_channel)}
CHANNEL=${CHANNEL:-6}
is_ipv4 "$ROUTER" || fail "--router is not an IPv4 address: $ROUTER"
is_ipv4 "$BRAIN_IP" || fail "--brain-ip is not an IPv4 address: $BRAIN_IP"
case "$SSID" in ''|*[!A-Za-z0-9_-]*) fail "--ssid may only use letters, digits, - and _ (got: $SSID)" ;; esac
[ ${#SSID} -le 32 ] || fail "--ssid is longer than 32 characters"
case "$CHANNEL" in 1|2|3|4|5|6|7|8|9|10|11|12|13) ;; *) fail "--channel must be 1 to 13 (got: $CHANNEL)" ;; esac
if [ "${BRAIN_IP%.*}" != "${ROUTER%.*}" ]; then
  fail "--brain-ip ($BRAIN_IP) must be in the router's LAN range (${ROUTER%.*}.x)"
fi
if [ "$BRAIN_IP" = "$ROUTER" ]; then fail "--brain-ip must differ from the router's own address"; fi
# IoT 와이파이의 주소 범위: 공유기 자신이 .1 을 쓰고 기기들이 그 /24 의 나머지를 받습니다. 집 안 망(사설 주소)이어야 합니다
is_ipv4 "$IOT_IP" || fail "--iot-ip is not an IPv4 address: $IOT_IP"
case "$IOT_IP" in
  192.168.*.1|10.*.*.1|172.1[6-9].*.1|172.2[0-9].*.1|172.3[01].*.1) ;;
  *) fail "--iot-ip must be a private address that ends in .1, for example 192.168.60.1 (got: $IOT_IP)" ;;
esac
if [ "${IOT_IP%.*}" = "${ROUTER%.*}" ]; then
  fail "--iot-ip ($IOT_IP) must not be in the router's LAN range (${ROUTER%.*}.x): the IoT Wi-Fi needs a range of its own"
fi
set_ssh_options

is_plain_ascii() {      # 와이파이 비밀번호에 쓸 수 있는 글자(보이는 ASCII)로만 되어 있는가
  local LC_ALL=C
  case "$1" in *[![:print:]]*) return 1 ;; esac
  return 0
}

run() {                 # 명령을 보여 주고, --dry-run 이 아니면 실행한다
  printf '   +'; printf ' %q' "$@"; printf '\n'
  if [ "$DRY" = 0 ]; then "$@"; fi
}

if [ "$DRY" = 0 ] && [ "$(id -u)" != 0 ]; then
  echo "Root is required (the keys are stored so that only their role can read them): sudo bash $0 $ALL_ARGS" >&2
  exit 1
fi
for tool in ssh ssh-keygen ssh-keyscan; do
  have "$tool" || fail "$tool not found (macOS ships it in /usr/bin)"
done
if [ ! -f "$SIDE" ] || [ ! -f "$HERE/companion-stats" ] || [ ! -f "$HERE/companion-neigh" ]; then
  fail "run this script from deploy/router inside the CompAnIon folder (found: $HERE)"
fi
if [ "$DRY" = 0 ]; then
  for user in "$AUDIT_USER" "$EXEC_USER"; do
    id "$user" >/dev/null 2>&1 || fail "the user $user does not exist yet. Run deploy/macos/setup_mac.sh first"
  done
fi
[ "$DRY" = 1 ] && echo "(--dry-run: the commands below are only shown, not run)"

CTL_DIR=""
cleanup() {
  if [ -n "$CTL_DIR" ]; then
    ssh -o "ControlPath=$CTL_DIR/ctl" -O exit "$ROUTER_USER@$ROUTER" >/dev/null 2>&1 || true
    rm -rf "$CTL_DIR"
  fi
}
trap cleanup EXIT

# ---------------------------------------------------------------------------
say "1. Keys on this Mac ($KEYS)"
run install -d -o root -g "$GROUP" -m 750 "$KEYS"
make_key() {            # 파일, 주석(공유기의 authorized_keys 에서 이 열쇠를 알아보는 이름), 주인, 권한
  local file=$1 comment=$2 owner=$3 mode=$4
  if [ ! -e "$file" ]; then
    run ssh-keygen -q -t ed25519 -N "" -C "$comment" -f "$file"
  else
    note "$(basename "$file"): already exists, kept"
  fi
  run chown "$owner" "$file" "$file.pub"
  run chmod "$mode" "$file"
  run chmod 644 "$file.pub"
}
make_key "$AUDIT_KEY" companion-audit "$AUDIT_USER:$GROUP" 400       # 감사만 읽습니다
make_key "$EXEC_KEY" companion-exec "$EXEC_USER:$GROUP" 400          # 행정만 읽습니다
make_key "$ADMIN_KEY" companion-admin "root:$GROUP" 600              # root 만 읽습니다 (router_ctl.sh)

# ---------------------------------------------------------------------------
say "2. The router's own key ($ROUTER)"
if [ -s "$KNOWN" ]; then
  note "$KNOWN: already recorded. Connections are refused if the router answers with a different key."
  note "If you reset or replaced the router, delete that file and run this script again."
elif [ "$DRY" = 1 ]; then
  note "+ ssh-keyscan -T 8 -t ed25519 -p $ROUTER_PORT $ROUTER  (then asks you to confirm the fingerprint)"
else
  scan=$(ssh-keyscan -T 8 -t ed25519 -p "$ROUTER_PORT" "$ROUTER" 2>/dev/null || true)
  [ -n "$scan" ] || fail "no answer from $ROUTER on port $ROUTER_PORT. Is the cable in the router's LAN port, and is the router on? (A router too old for ed25519 keys also ends here: update its firmware)"
  printf '%s\n' "$scan" > "$KNOWN.new"
  note "The router at $ROUTER shows this key:"
  ssh-keygen -l -f "$KNOWN.new" | sed 's/^/      /'
  note "Check that the Mac is wired straight to the router you are setting up (nothing else in between)."
  read -r -p "   Record this key and continue? [y/N] " answer
  case "$answer" in
    y|Y|yes) ;;
    *) rm -f "$KNOWN.new"; echo "   Stopped. Nothing was changed on the router."; exit 1 ;;
  esac
  mv "$KNOWN.new" "$KNOWN"
  chown "root:$GROUP" "$KNOWN"
  chmod 640 "$KNOWN"
fi

# ---------------------------------------------------------------------------
say "3. Logging in to the router"
REMOTE="admin"
if [ "$DRY" = 1 ]; then
  note "uses the admin key if the router already knows it, otherwise asks for the router's admin password once"
elif admin_ssh true >/dev/null 2>&1; then
  note "the router already knows the admin key (no password needed)"
else
  REMOTE="password"
  CTL_DIR=$(mktemp -d /tmp/companion-router.XXXXXX)
  note "Type the router's admin password (the one for its web page). It is sent only to the router and not stored."
  ssh "${SSH_OPTS[@]}" -o ControlMaster=yes -o "ControlPath=$CTL_DIR/ctl" -o ControlPersist=600 \
      -o PubkeyAuthentication=no -o NumberOfPasswordPrompts=3 -N -f "$ROUTER_USER@$ROUTER" \
    || fail "could not log in to the router at $ROUTER as $ROUTER_USER"
fi
remote() {              # 공유기에서 명령 하나 (3번에서 고른 방법으로)
  if [ "$REMOTE" = admin ]; then
    admin_ssh "$@"
  else
    ssh "${SSH_OPTS[@]}" -o "ControlPath=$CTL_DIR/ctl" "$ROUTER_USER@$ROUTER" "$@"
  fi
}
side() {                # router_side.sh 의 명령 하나를 공유기에서 돌리고 답을 돌려줍니다
  local out
  if ! out=$(remote "${REMOTE_PREFIX}sh -s -- $*" < "$SIDE"); then
    printf '%s\n' "$out" | sed -n 's/^problem=/   the router said: /p' >&2
    fail "the step '$1' did not finish on the router"
  fi
  case "$out" in *"### end"*) ;; *) fail "the router's answer to '$1' was cut off" ;; esac
  printf '%s\n' "$out"
}

# ---------------------------------------------------------------------------
say "4. Looking at the router (changes nothing)"
existing_key=no
if [ "$DRY" = 1 ]; then
  note "+ on the router: probe"
  note "(on a router that is already set up, a Wi-Fi name or address not given as an option stays as it is there;"
  note " the lines below show the defaults)"
else
  facts=$(side probe)
  printf '%s\n' "$facts" | grep -v '^### ' | sed 's/^/   /'
  [ "$(field "$facts" openwrt)" != none ] || fail "this router does not run OpenWrt (no /etc/openwrt_release)"
  [ "$(field "$facts" uci)" = yes ] || fail "the router has no uci command"
  [ -n "$(field "$facts" radio)" ] || fail "no 2.4GHz radio was found in the router's wireless config"
  [ "$(field "$facts" conntrack_records)" != no ] || fail "the router has no connection records to read (/proc/net/nf_conntrack)"
  lan=$(field "$facts" lan_ip)
  if [ -n "$lan" ] && [ "$lan" != "$ROUTER" ]; then
    note "Note: the router says its LAN address is $lan, but this script reached it at $ROUTER."
  fi
  # 이미 설정된 공유기에서 다시 돌릴 때: 옵션으로 주지 않은 이름과 주소는 공유기에 있는 값을 그대로 씁니다
  # (그러지 않으면 다시 돌리기만 해도 와이파이 이름과 주소가 기본값으로 되돌아가 기기들이 떨어집니다)
  if [ "$(field "$facts" existing)" = yes ]; then
    old=$(field "$facts" existing_ssid)
    if [ "$GIVEN_SSID" = 0 ] && [ -n "$old" ] && [ "$old" != "$SSID" ]; then
      case "$old" in
        *[!A-Za-z0-9_-]*) note "Note: the Wi-Fi name on the router ($old) has characters this script does not use. It becomes $SSID." ;;
        *) SSID=$old; note "keeping the Wi-Fi name already set on the router: $SSID (--ssid to change it)" ;;
      esac
    fi
    old=$(field "$facts" existing_iot_ip)
    if [ "$GIVEN_IOT" = 0 ] && [ "$old" != "$IOT_IP" ] && is_ipv4 "$old"; then
      IOT_IP=$old
      note "keeping the IoT address range already set on the router: ${IOT_IP%.*}.0/24 (--iot-ip to change it)"
    fi
    old=$(field "$facts" existing_brain_ip)
    if [ "$GIVEN_BRAIN" = 0 ] && [ "$old" != "$BRAIN_IP" ] && is_ipv4 "$old" && [ "${old%.*}" = "${ROUTER%.*}" ]; then
      BRAIN_IP=$old
      note "keeping the address already reserved for this Mac: $BRAIN_IP (--brain-ip to change it)"
    fi
  fi
  # 윗단 망이 IoT 와이파이와 같은 범위를 쓰면 공유기가 두 망을 구별하지 못합니다 (192.168.50.x 를 쓰는 가정용 공유기가 있습니다)
  wan=$(field "$facts" wan_ip)
  if [ -n "$wan" ] && [ "${wan%.*}" = "${IOT_IP%.*}" ]; then
    other=192.168.60.1
    case "${IOT_IP%.*}" in 192.168.60) other=192.168.70.1 ;; esac
    fail "the network above this router (${wan%.*}.x) uses the same range the IoT Wi-Fi would get. Give the IoT Wi-Fi another range, for example: --iot-ip $other"
  fi
  if [ -n "$wan" ] && [ "${wan%.*}" = "${ROUTER%.*}" ]; then
    fail "the network above this router (${wan%.*}.x) uses the same range as this router's own LAN. Change one of the two in the router's admin page first"
  fi
  existing_key=$(field "$facts" existing_key)
  if [ "$(field "$facts" existing)" = yes ]; then
    note "The IoT Wi-Fi already exists on this router. Its settings are aligned again."
  fi
fi

# ---------------------------------------------------------------------------
say "5. IoT-only Wi-Fi ($SSID, channel $CHANNEL, ${IOT_IP%.*}.0/24)"
note "channel $CHANNEL must match network.wifi_channel in the config and JUDGE_WIFI_CHANNEL on the judge chip"
psk=""
if [ "$DRY" = 1 ]; then
  note "asks for the IoT Wi-Fi password (12 characters or more, not shown on screen) unless one is already set"
elif [ "$existing_key" != yes ] || [ "$NEW_PASSWORD" = 1 ]; then
  while :; do
    read -r -s -p "   IoT Wi-Fi password (12 to 63 characters, not shown on screen): " psk; echo
    if [ ${#psk} -lt 12 ] || [ ${#psk} -gt 63 ]; then echo "   It must be 12 to 63 characters."; continue; fi
    if ! is_plain_ascii "$psk"; then echo "   Use only English letters, digits and symbols."; continue; fi
    read -r -s -p "   Type it once more: " again; echo
    [ "$psk" = "$again" ] && break
    echo "   The two did not match."
  done
  # 비밀번호는 명령줄에 싣지 않습니다. 공유기의 root 만 읽는 임시 파일로 보내고, 공유기 쪽에서 읽자마자 지웁니다
  printf '%s\n' "$psk" | remote "umask 077; cat > $ROUTER_ROOT/tmp/.companion_wifi_key"
  printf '   + sent the password to the router (hidden)\n'
else
  note "the Wi-Fi password already set on the router is kept (--new-password to change it)"
fi

brain_mac=${BRAIN_MAC:--}
iface=""
if have route && have ifconfig && [ "$(uname -s)" = Darwin ]; then
  iface=$(route -n get "$ROUTER" 2>/dev/null | awk '/interface:/ { print $2 }')
  [ -n "$iface" ] && brain_mac=$(ifconfig "$iface" 2>/dev/null | awk '/ether/ { print $2; exit }')
  brain_mac=${brain_mac:--}
fi
if [ "$brain_mac" = - ]; then
  note "Could not tell this Mac's Ethernet address, so the router will not reserve $BRAIN_IP for it."
  note "Set this Mac's address to $BRAIN_IP by hand (System Settings > Network > Ethernet > Details > TCP/IP)."
elif [ -n "$iface" ]; then
  note "this Mac reaches the router through $iface ($brain_mac). The router will always give it $BRAIN_IP."
else
  note "this Mac's Ethernet address was given as $brain_mac. The router will always give it $BRAIN_IP."
fi
if [ "$DRY" = 1 ]; then
  note "+ on the router: apply $SSID $CHANNEL $IOT_IP <this Mac's Ethernet address> $BRAIN_IP $MAIN"
else
  side apply "$SSID" "$CHANNEL" "$IOT_IP" "$brain_mac" "$BRAIN_IP" "$MAIN" | grep -v '^### ' | sed 's/^/   /'
fi

# ---------------------------------------------------------------------------
say "6. Read-only scripts and keys on the router"
if [ "$DRY" = 1 ]; then
  note "+ copies companion-stats and companion-neigh to the router's /usr/bin"
  note "+ on the router: install-keys (audit key: companion-stats only. executive key: companion-neigh only)"
else
  for f in companion-stats companion-neigh; do
    remote "cat > $ROUTER_ROOT/usr/bin/$f && chmod 755 $ROUTER_ROOT/usr/bin/$f" < "$HERE/$f"
    note "+ copied $f"
  done
  {
    awk '{ print $1, $2, "companion-audit" }' "$AUDIT_KEY.pub"
    awk '{ print $1, $2, "companion-exec" }' "$EXEC_KEY.pub"
    awk '{ print $1, $2, "companion-admin" }' "$ADMIN_KEY.pub"
  } | remote "umask 077; cat > $ROUTER_ROOT/tmp/.companion_keys"
  side install-keys | grep -v '^### ' | sed 's/^/   /'
fi
cleanup
CTL_DIR=""

# ---------------------------------------------------------------------------
say "7. Checking each key"
problems=0
check_key() {           # 사용자, 열쇠, 기대하는 첫 줄, 설명
  local user=$1 key=$2 want=$3 what=$4 got
  # 일부러 다른 명령을 보내 봅니다. 열쇠가 한 명령에 묶여 있으면 공유기는 이것을 무시하고 묶인 명령만 돌립니다
  got=$(key_ssh "$user" "$key" "echo companion-shell-test" 2>/dev/null || true)
  if [ "$(printf '%s\n' "$got" | head -n 1)" != "$want" ]; then
    echo "PROBLEM  $what: the router did not answer with '$want'"; problems=$((problems + 1)); return
  fi
  case "$got" in
    *companion-shell-test*) echo "PROBLEM  $what: this key can run other commands on the router"; problems=$((problems + 1)); return ;;
  esac
  case "$got" in
    *"### end"*) echo "OK       $what: reads its one table and nothing else" ;;
    *"### error"*) echo "PROBLEM  $what: $(printf '%s\n' "$got" | sed -n 's/^### error //p' | head -n 1)"; problems=$((problems + 1)) ;;
    *) echo "PROBLEM  $what: the answer was cut off"; problems=$((problems + 1)) ;;
  esac
}
if [ "$DRY" = 1 ]; then
  note "connects with each key and checks that the audit's and the executive's keys cannot run anything but their one script"
else
  check_key "$AUDIT_USER" "$AUDIT_KEY" "### companion-stats 1" "audit key ($AUDIT_USER)"
  check_key "$EXEC_USER" "$EXEC_KEY" "### companion-neigh 1" "executive key ($EXEC_USER)"
  if admin_ssh true >/dev/null 2>&1; then echo "OK       admin key (root): can manage the router"; else echo "PROBLEM  admin key (root): could not log in"; problems=$((problems + 1)); fi
fi

# ---------------------------------------------------------------------------
if [ "$DRY" = 0 ] && [ "$brain_mac" != - ] && [ -n "$iface" ] && have ipconfig; then
  say "8. Taking the reserved address ($BRAIN_IP)"
  now=$(ipconfig getifaddr "$iface" 2>/dev/null || true)
  if [ "$now" = "$BRAIN_IP" ]; then
    note "this Mac already has $BRAIN_IP"
  else
    note "this Mac has ${now:-no address} now. Asking the router again (the wired connection drops for a moment)."
    run ipconfig set "$iface" DHCP || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do
      sleep 2
      now=$(ipconfig getifaddr "$iface" 2>/dev/null || true)
      [ "$now" = "$BRAIN_IP" ] && break
    done
    if [ "$now" = "$BRAIN_IP" ]; then note "this Mac now has $BRAIN_IP"; else
      note "Note: this Mac has ${now:-no address}, not $BRAIN_IP. Unplug the cable and plug it in again, or restart the Mac,"
      note "      and check with: ipconfig getifaddr $iface"
    fi
  fi
fi

say "Done. What to do next"
cat <<EOT
   1. In $CONFIG: network.wifi_channel must be $CHANNEL, and network.home_net must be "${IOT_IP%.*}.0/24,$BRAIN_IP/32".
      Flash the judge chip with JUDGE_WIFI_CHANNEL $CHANNEL (firmware/README.md).
   2. Join the cameras, the plug, the bulbs and the fake device to the Wi-Fi "$SSID" (2.4GHz).
      See what joined:  sudo bash $HERE/router_ctl.sh leases
   3. State of the router at any time:  sudo bash $HERE/router_ctl.sh status
   4. Start CompAnIon and run the install check:  deploy/macos/README.md
EOT
if [ "$problems" != 0 ]; then
  echo
  echo "Problems: $problems. Check the lines above that start with PROBLEM."
  exit 1
fi
