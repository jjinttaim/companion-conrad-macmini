#!/bin/bash
# CompAnIon Mac mini edition: day-to-day control of the IoT router (run on the Mac mini).
#
#   sudo bash deploy/router/router_ctl.sh status              # channel, isolation, addresses, leftover experiment settings
#   sudo bash deploy/router/router_ctl.sh leases              # devices on the IoT Wi-Fi: MAC, address, name
#   sudo bash deploy/router/router_ctl.sh isolation off       # experiment only: let devices on the IoT Wi-Fi talk to each other
#   sudo bash deploy/router/router_ctl.sh isolation on        #   always put it back
#   sudo bash deploy/router/router_ctl.sh channel 11          # move the 2.4GHz channel (the judge chip listens on one channel)
#   sudo bash deploy/router/router_ctl.sh forward add 8555    # experiment only: pass that port from the upper network to the Mac mini
#   sudo bash deploy/router/router_ctl.sh forward clear       #   always close it again
#   sudo bash deploy/router/router_ctl.sh forget 192.168.50.21  # experiment only: delete that device's connection records (between scenarios)
#   sudo bash deploy/router/router_ctl.sh view-port on        # product option: let the upper network reach an approved remote view (port 8554)
#   sudo bash deploy/router/router_ctl.sh view-port off
#   sudo bash deploy/router/router_ctl.sh phone-port on       # product option: let iPhones on the upper network reach the iPhone app gateway (port 8443, HTTPS)
#   sudo bash deploy/router/router_ctl.sh phone-port off
#   sudo bash deploy/router/router_ctl.sh remove              # take the CompAnIon settings off the router
#   Put --dry-run first to only show what would be done.
#
# 관리용 열쇠(/etc/companion/keys/router_admin_ed25519, root 만 읽음)로 공유기에 붙습니다. 그래서 sudo 가 필요합니다.
# 감사와 행정의 열쇠로는 이 일들을 할 수 없습니다 (그 열쇠들은 읽기 명령 하나에 묶여 있습니다).
# 실험 때 바꾼 것(격리 끄기, 포트 열기, 채널)은 꼭 되돌리세요. 남아 있으면 deploy/macos/check_install_mac.sh 가 알려 줍니다.
#
# 주의: Claude 가 작성했고 실제 공유기에서는 아직 돌려 보지 못했습니다.

set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=deploy/router/common.sh
. "$HERE/common.sh"

DRY=0
if [ "${1:-}" = "--dry-run" ]; then DRY=1; shift; fi
action=${1:-}
[ $# -gt 0 ] && shift

usage() { sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; }

ROUTER=${ROUTER:-$(config_value router_host)}
ROUTER=${ROUTER:-192.168.8.1}
is_ipv4 "$ROUTER" || fail "the router address is not an IPv4 address: $ROUTER"
set_ssh_options

router_do() {           # router_side.sh 를 공유기의 셸에 흘려 넣어 그 명령을 실행하고, 답을 돌려줍니다
  local out said
  if [ "$DRY" = 1 ]; then
    printf '   + would run on the router (%s): %s\n' "$ROUTER" "$*"
    return 0
  fi
  if [ "$(id -u)" != 0 ]; then fail "root is required to read the admin key: sudo bash $0 $action ..."; fi
  [ -r "$ADMIN_KEY" ] || fail "$ADMIN_KEY not found (run deploy/router/setup_router.sh first)"
  if ! out=$(admin_ssh "${REMOTE_PREFIX}sh -s -- $*" < "$SIDE"); then
    said=$(printf '%s\n' "$out" | sed -n 's/^problem=//p' | head -n 1)
    if [ -n "$said" ]; then fail "the router did not do it: $said"; fi
    fail "the command did not finish on the router ($ROUTER). Check the cable, and that the router is on"
  fi
  case "$out" in *"### end"*) ;; *) fail "the router's answer was cut off" ;; esac
  printf '%s\n' "$out" | sed '/^### /d'
}

case "$action" in
  status)
    out=$(router_do status)
    if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
    printf '%s\n' "$out" | sed 's/^/   /'
    want=$(config_value wifi_channel)
    now=$(field "$out" channel_now)
    conf=$(field "$out" channel)
    [ "$(field "$out" configured)" = yes ] || echo "Note: the IoT Wi-Fi is not set up on this router (deploy/router/setup_router.sh)."
    if [ -n "$want" ] && [ -n "$conf" ] && [ "$want" != "$conf" ]; then
      echo "Note: the router is set to channel $conf but network.wifi_channel in the config says $want."
    fi
    if [ -n "$now" ] && [ -n "$conf" ] && [ "$now" != "$conf" ]; then
      echo "Note: the radio is on channel $now although channel $conf is set."
    fi
    [ "$(field "$out" isolate)" = 1 ] || echo "Note: client isolation is off. Put it back: sudo bash $0 isolation on"
    [ -z "$(field "$out" forwards)" ] || echo "Note: experiment ports are still open ($(field "$out" forwards)). Close them: sudo bash $0 forward clear"
    if [ "$(field "$out" view_port)" = on ]; then
      echo "Note: the remote-view port (8554) is passed in from the upper network (product option, view-port on)."
    fi
    if [ "$(field "$out" phone_port)" = on ]; then
      echo "Note: the iPhone app port (8443) is passed in from the upper network (product option, phone-port on)."
    fi
    ;;
  leases)
    out=$(router_do leases)
    if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
    if [ -z "$out" ]; then
      echo "   No device has an address on the IoT Wi-Fi right now."
    else
      echo "   MAC               address         name"
      printf '%s\n' "$out" | awk '{ printf "   %-17s %-15s %s\n", $1, $2, $3 }'
    fi
    ;;
  isolation)
    case "${1:-}" in on|off) ;; *) echo "isolation takes on or off" >&2; exit 2 ;; esac
    out=$(router_do isolation "$1")
    if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
    printf '%s\n' "$out" | sed 's/^/   /'
    if [ "$1" = off ]; then
      echo "   Devices drop for a moment and reconnect. This is an experiment state: put it back with: sudo bash $0 isolation on"
    fi
    ;;
  channel)
    case "${1:-}" in 1|2|3|4|5|6|7|8|9|10|11|12|13) ;; *) echo "channel takes a number from 1 to 13" >&2; exit 2 ;; esac
    out=$(router_do channel "$1")
    if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
    printf '%s\n' "$out" | sed 's/^/   /'
    echo "   Devices drop for a moment and reconnect. The product channel is network.wifi_channel in the config ($(config_value wifi_channel))."
    ;;
  forward)
    case "${1:-}" in
      add)
        port=${2:-}
        case "$port" in ''|*[!0-9]*) echo "forward add takes a port number" >&2; exit 2 ;; esac
        brain=${BRAIN_IP:-}
        if [ -z "$brain" ] && [ "$DRY" = 0 ]; then
          brain=$(field "$(router_do status)" brain_ip)
        fi
        brain=${brain:-192.168.8.2}
        is_ipv4 "$brain" || fail "the Mac mini's address is not an IPv4 address: $brain"
        out=$(router_do forward add "$port" "$brain")
        if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
        printf '%s\n' "$out" | sed 's/^/   /'
        echo "   Port $port on the router's upper-network side now reaches $brain:$port. Close it when done: sudo bash $0 forward clear"
        ;;
      clear)
        out=$(router_do forward clear)
        if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
        printf '%s\n' "$out" | sed 's/^/   /'
        ;;
      *) echo "forward takes add PORT or clear" >&2; exit 2 ;;
    esac
    ;;
  forget)
    ip=${1:-}
    if ! is_ipv4 "$ip"; then
      echo "forget takes the address of a device on the IoT Wi-Fi (see them with: sudo bash $0 leases)" >&2
      exit 2
    fi
    out=$(router_do forget "$ip")
    if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
    before=$(field "$out" before)
    after=$(field "$out" after)
    echo "   Connection records that name $ip: ${before:-unknown} before, ${after:-unknown} right after (a device that keeps talking makes new ones at once)."
    case "$before$after" in
      *[!0-9]*|"") ;;
      *)
        if [ "$before" -gt 0 ] && [ "$after" -ge "$before" ]; then
          echo "   Note: nothing seems to have been deleted. Instead, wait 3 minutes after the last transfer ended: the old records then run out by themselves."
        fi
        ;;
    esac
    echo "   Next: sudo bash $(dirname "$HERE")/macos/companionctl.sh restart audit   (then wait 15 seconds before the scenario)"
    ;;
  view-port)
    case "${1:-}" in
      on)
        brain=${BRAIN_IP:-}
        if [ -z "$brain" ] && [ "$DRY" = 0 ]; then
          brain=$(field "$(router_do status)" brain_ip)
        fi
        brain=${brain:-192.168.8.2}
        is_ipv4 "$brain" || fail "the Mac mini's address is not an IPv4 address: $brain"
        out=$(router_do view on "$brain")
        if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
        printf '%s\n' "$out" | sed 's/^/   /'
        echo "   Port 8554 on the router's upper-network side now reaches $brain:8554."
        echo "   Nothing listens there until a remote view is approved with the button on the judge box, and it closes when the approval ends."
        ;;
      off)
        out=$(router_do view off)
        if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
        printf '%s\n' "$out" | sed 's/^/   /'
        ;;
      *) echo "view-port takes on or off" >&2; exit 2 ;;
    esac
    ;;
  phone-port)
    case "${1:-}" in
      on)
        brain=${BRAIN_IP:-}
        if [ -z "$brain" ] && [ "$DRY" = 0 ]; then
          brain=$(field "$(router_do status)" brain_ip)
        fi
        brain=${brain:-192.168.8.2}
        is_ipv4 "$brain" || fail "the Mac mini's address is not an IPv4 address: $brain"
        out=$(router_do phone on "$brain")
        if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
        printf '%s\n' "$out" | sed 's/^/   /'
        echo "   Port 8443 on the router's upper-network side now reaches $brain:8443 (the iPhone app gateway, HTTPS)."
        echo "   A phone still needs the connection code once: sudo bash $(dirname "$HERE")/macos/companionctl.sh phone-qr"
        ;;
      off)
        out=$(router_do phone off)
        if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
        printf '%s\n' "$out" | sed 's/^/   /'
        ;;
      *) echo "phone-port takes on or off" >&2; exit 2 ;;
    esac
    ;;
  remove)
    out=$(router_do remove)
    if [ "$DRY" = 1 ]; then printf '%s\n' "$out"; exit 0; fi
    printf '%s\n' "$out" | sed 's/^/   /'
    echo "   The router no longer has the CompAnIon Wi-Fi, firewall rules, scripts or keys. The keys on this Mac were left in $KEYS."
    ;;
  -h|--help|"")
    usage
    [ -n "$action" ] || exit 2
    ;;
  *)
    echo "Unknown command: $action (status, leases, isolation, channel, forward, forget, view-port, phone-port, remove)" >&2
    usage >&2
    exit 2
    ;;
esac
