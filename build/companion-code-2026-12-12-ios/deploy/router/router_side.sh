#!/bin/sh
# CompAnIon: the part that runs on the IoT router (OpenWrt). It is not installed on the router.
# deploy/router/setup_router.sh and router_ctl.sh on the Mac mini feed it to the router's shell over ssh:
#
#     ssh root@192.168.8.1 sh -s -- status < router_side.sh
#
# 명령
#   probe                       무엇이 있는지 이름=값 으로 알려 줍니다 (아무것도 바꾸지 않음)
#   apply SSID 채널 IoT주소 맥미니MAC 맥미니주소 keep|off
#                               IoT 전용 와이파이, 주소 나눠 주기, 방화벽을 만듭니다. 와이파이 비밀번호는
#                               /tmp/.companion_wifi_key 에서 읽고 바로 지웁니다 (명령줄에 싣지 않으려고)
#   install-keys                /tmp/.companion_keys 의 공개키 셋을 authorized_keys 에 넣습니다
#   status                      지금 상태를 이름=값 으로
#   isolation on|off            기기 간 격리 켜고 끄기 (실험 때만 끕니다)
#   channel 번호                2.4GHz 채널 바꾸기
#   forward add 포트 주소       윗단 망에서 오는 그 포트를 맥미니로 넘기기 (실험용 중계)
#   forward clear               위에서 연 것을 모두 닫기
#   view on 주소 | view off     승인된 원격 보기의 포트(8554)를 윗단 망에서 맥미니로 넘기기 (제품 옵션, 기본은 꺼짐)
#   phone on 주소 | phone off   iPhone 앱 창구의 포트(8443, HTTPS)를 윗단 망에서 맥미니로 넘기기 (제품 옵션, 기본은 꺼짐)
#   leases                      IoT 와이파이에 붙은 기기 (MAC, 주소, 이름)
#   forget 주소                 그 기기의 연결 기록 지우기 (실험에서 시나리오 사이에: 감사가 "처음 보는 곳"을 다시 처음 보게)
#   remove                      이 스크립트가 만든 설정을 지웁니다
#
# 우리가 만드는 것에는 모두 정해진 이름을 붙입니다 (network.ciot, wireless.companion_iot, dhcp.ciot,
# dhcp.companion_brain, firewall.ciot*, firewall.companion_fwd_*, firewall.companion_view, firewall.companion_phone).
# 그래서 여러 번 돌려도 같은 결과이고,
# 공유기에 원래 있던 설정(lan, wan, 원래 와이파이)은 건드리지 않습니다. 단 2.4GHz 라디오의 채널과 폭은
# 바꿉니다: 판사 칩이 한 채널만 듣기 때문입니다.
#
# 주의: Claude 가 작성했고 실제 공유기에서는 아직 돌려 보지 못했습니다. dash 셸과 가짜 uci 로만 돌려 보았고,
#       공유기의 셸인 busybox ash 로는 문법만 확인했습니다 (docs/VERIFICATION.md section 14).

set -u
PATH=/usr/sbin:/usr/bin:/sbin:/bin

NET=ciot
WIFI=companion_iot
IFNAME=ciot0
VIEW_PORT=8554          # 승인된 원격 보기의 중계가 듣는 포트 (pi/tools/view_relay.py 의 기본값)
PHONE_PORT=8443         # iPhone 앱 창구 (config 의 phone.port 기본값). HTTPS 와 연결 코드로 지킵니다
# ROOT 는 시험할 때만 씁니다 (가짜 공유기 폴더). 진짜 공유기에서는 비어 있습니다.
# 시험할 때는 그 폴더의 bin 만 씁니다: 시험하는 컴퓨터의 진짜 sysctl 같은 명령이 불리는 일이 없게 하려는 것입니다
ROOT=${COMPANION_TEST_ROOT:-}
[ -n "$ROOT" ] && PATH="$ROOT/bin"
KEYFILE=$ROOT/tmp/.companion_wifi_key
PUBKEYS=$ROOT/tmp/.companion_keys
DROPBEAR=$ROOT/etc/dropbear
AUTH=$DROPBEAR/authorized_keys
KEEP=$ROOT/etc/sysupgrade.conf
SYSCTL=$ROOT/etc/sysctl.d/90-companion.conf
LEASES=$ROOT/tmp/dhcp.leases
BIN=$ROOT/usr/bin
INITD=$ROOT/etc/init.d
PROC=$ROOT/proc
# authorized_keys 와 sysupgrade.conf 에 적는 경로는 공유기에서의 진짜 경로입니다
REAL_BIN=/usr/bin
REAL_SYSCTL=/etc/sysctl.d/90-companion.conf

die() { echo "problem=$*"; echo "### failed"; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }
get() { uci -q get "$1" 2>/dev/null; }

find_radio() {          # 2.4GHz 라디오의 uci 이름. 못 찾으면 실패
  radios=$(uci -q show wireless 2>/dev/null | sed -n 's/^wireless\.\(.*\)=wifi-device$/\1/p')
  count=0
  only=""
  for r in $radios; do
    count=$((count + 1))
    only=$r
    band=$(get wireless."$r".band)
    hwmode=$(get wireless."$r".hwmode)
    channel=$(get wireless."$r".channel)
    case "$band" in 2g|2.4g|2.4G|2G) echo "$r"; return 0 ;; esac
    case "$hwmode" in 11b*|11g*|11ng*) echo "$r"; return 0 ;; esac
    case "$channel" in 1|2|3|4|5|6|7|8|9|10|11|12|13|14) [ -z "$band" ] && { echo "$r"; return 0; } ;; esac
  done
  if [ "$count" = 1 ]; then echo "$only"; return 0; fi
  return 1
}

actual_channel() {      # 전파가 실제로 나가는 채널 (iwinfo 가 있을 때만)
  have iwinfo || return 0
  iwinfo "$IFNAME" info 2>/dev/null | sed -n 's/.*Channel: *\([0-9][0-9]*\).*/\1/p' | head -n 1
}

wan_address() {         # 윗단 망에서 이 공유기를 부르는 주소 (실험용 중계와 원격 보기를 받는 노트북이 씁니다). 모르면 빈 글
  [ -r "$ROOT/lib/functions/network.sh" ] || return 0
  (
    # OpenWrt 가 주는 함수들입니다. 그 파일은 set -u 를 생각하고 쓴 것이 아니라서 여기서만 풉니다
    set +u
    # shellcheck disable=SC1090,SC1091
    . "$ROOT/lib/functions/network.sh"
    wan_if=""; wan_ip=""
    network_flush_cache
    network_find_wan wan_if && network_get_ipaddr wan_ip "$wan_if" && echo "$wan_ip"
  ) 2>/dev/null
}

reload_wifi() { wifi reload >/dev/null 2>&1 || wifi >/dev/null 2>&1 || true; }
reload_firewall() { "$INITD/firewall" reload >/dev/null 2>&1 || "$INITD/firewall" restart >/dev/null 2>&1 || true; }

cmd_probe() {
  echo "### companion-router probe 1"
  if [ -r "$ROOT/etc/openwrt_release" ]; then
    # shellcheck disable=SC1090,SC1091
    . "$ROOT/etc/openwrt_release"
    echo "openwrt=${DISTRIB_RELEASE:-unknown}"
  else
    echo "openwrt=none"
  fi
  [ -r "$ROOT/etc/glversion" ] && echo "gl_firmware=$(cat "$ROOT/etc/glversion")"
  echo "uci=$(have uci && echo yes || echo no)"
  radio=$(find_radio) && echo "radio=$radio" || echo "radio="
  [ -n "${radio:-}" ] && echo "radio_channel=$(get wireless."$radio".channel)" && echo "radio_htmode=$(get wireless."$radio".htmode)"
  if [ -r "$PROC/net/nf_conntrack" ]; then echo "conntrack_records=yes"
  elif have conntrack; then echo "conntrack_records=command"
  else echo "conntrack_records=no"; fi
  echo "acct=$(cat "$PROC/sys/net/netfilter/nf_conntrack_acct" 2>/dev/null || echo unknown)"
  echo "iwinfo=$(have iwinfo && echo yes || echo no)"
  echo "authorized_keys_dir=$([ -d "$DROPBEAR" ] && echo yes || echo no)"
  echo "lan_ip=$(get network.lan.ipaddr)"
  echo "lan_netmask=$(get network.lan.netmask)"
  echo "wan_proto=$(get network.wan.proto)"
  echo "wan_ip=$(wan_address)"
  echo "offload=$(get firewall.@defaults[0].flow_offloading || echo 0)"
  echo "existing=$([ "$(get wireless.$WIFI)" = wifi-iface ] && echo yes || echo no)"
  echo "existing_key=$([ -n "$(get wireless.$WIFI.key)" ] && echo yes || echo no)"
  # 다시 설정할 때 맥 쪽이 "옵션으로 주지 않은 값은 지금 값 그대로" 두는 데 씁니다
  echo "existing_ssid=$(get wireless.$WIFI.ssid)"
  echo "existing_iot_ip=$(get network.$NET.ipaddr)"
  echo "existing_brain_ip=$(get dhcp.companion_brain.ip)"
  echo "### end"
}

cmd_apply() {
  [ $# -eq 6 ] || die "apply needs 6 values, got $#"
  ssid=$1; channel=$2; iot_ip=$3; brain_mac=$4; brain_ip=$5; main=$6
  key=""
  if [ -f "$KEYFILE" ]; then
    IFS= read -r key < "$KEYFILE" || true
    rm -f "$KEYFILE"
  fi
  have uci || die "uci not found: this is not an OpenWrt router"
  radio=$(find_radio) || die "no 2.4GHz radio found in the wireless config"
  case "$ssid" in ''|*[!A-Za-z0-9_-]*) die "the Wi-Fi name may only use letters, digits, - and _" ;; esac
  [ ${#ssid} -le 32 ] || die "the Wi-Fi name is longer than 32 characters"
  case "$channel" in 1|2|3|4|5|6|7|8|9|10|11|12|13) ;; *) die "channel must be 1 to 13" ;; esac
  case "$iot_ip" in ''|*[!0-9.]*) die "the IoT address is not an IPv4 address" ;; esac
  case "$brain_ip" in ''|*[!0-9.]*) die "the Mac mini's address is not an IPv4 address" ;; esac
  case "$brain_mac" in -) ;; ''|*[!0-9A-Fa-f:]*) die "the Mac mini's MAC is not a MAC address" ;; esac
  case "$main" in keep|off) ;; *) die "the last value must be keep or off" ;; esac
  if [ -z "$key" ] && [ -z "$(get wireless.$WIFI.key)" ]; then
    die "no Wi-Fi password was given and none is set yet"
  fi

  uci -q batch <<EOT || die "could not write the network settings"
set network.$NET=interface
set network.$NET.proto='static'
set network.$NET.ipaddr='$iot_ip'
set network.$NET.netmask='255.255.255.0'
set dhcp.$NET=dhcp
set dhcp.$NET.interface='$NET'
set dhcp.$NET.start='20'
set dhcp.$NET.limit='200'
set dhcp.$NET.leasetime='12h'
set wireless.$WIFI=wifi-iface
set wireless.$WIFI.device='$radio'
set wireless.$WIFI.mode='ap'
set wireless.$WIFI.network='$NET'
set wireless.$WIFI.ifname='$IFNAME'
set wireless.$WIFI.ssid='$ssid'
set wireless.$WIFI.encryption='psk2'
set wireless.$WIFI.isolate='1'
set wireless.$WIFI.disabled='0'
set wireless.$radio.channel='$channel'
set wireless.$radio.htmode='HT20'
set wireless.$radio.disabled='0'
set firewall.$NET=zone
set firewall.$NET.name='$NET'
set firewall.$NET.network='$NET'
set firewall.$NET.input='REJECT'
set firewall.$NET.output='ACCEPT'
set firewall.$NET.forward='REJECT'
set firewall.${NET}_wan=forwarding
set firewall.${NET}_wan.src='$NET'
set firewall.${NET}_wan.dest='wan'
set firewall.${NET}_lan=forwarding
set firewall.${NET}_lan.src='lan'
set firewall.${NET}_lan.dest='$NET'
set firewall.${NET}_dhcp=rule
set firewall.${NET}_dhcp.name='Allow-DHCP-$NET'
set firewall.${NET}_dhcp.src='$NET'
set firewall.${NET}_dhcp.proto='udp'
set firewall.${NET}_dhcp.dest_port='67-68'
set firewall.${NET}_dhcp.family='ipv4'
set firewall.${NET}_dhcp.target='ACCEPT'
set firewall.${NET}_dns=rule
set firewall.${NET}_dns.name='Allow-DNS-$NET'
set firewall.${NET}_dns.src='$NET'
set firewall.${NET}_dns.proto='tcp udp'
set firewall.${NET}_dns.dest_port='53'
set firewall.${NET}_dns.target='ACCEPT'
EOT
  # 비밀번호는 글자 그대로 넣습니다 (셸이 따옴표나 $ 를 풀지 않게 변수로 넘깁니다)
  if [ -n "$key" ]; then
    uci set wireless.$WIFI.key="$key" || die "could not store the Wi-Fi password"
  fi
  # 맥미니가 늘 같은 주소를 받게 (감사가 "집 안"으로 세는 주소, 실험용 중계가 가리키는 주소)
  if [ "$brain_mac" != - ]; then
    uci -q batch <<EOT || die "could not write the address reservation"
set dhcp.companion_brain=host
set dhcp.companion_brain.name='companion-brain'
set dhcp.companion_brain.mac='$brain_mac'
set dhcp.companion_brain.ip='$brain_ip'
EOT
  fi
  # 맥미니의 주소가 바뀌었을 수 있으니, 그 주소를 가리키는 통로(원격 보기, 실험용)가 열려 있으면 같이 맞춥니다
  for s in $(uci -q show firewall | sed -n -e 's/^firewall\.\(companion_view\)=redirect$/\1/p' -e 's/^firewall\.\(companion_phone\)=redirect$/\1/p' -e 's/^firewall\.\(companion_fwd_[0-9]*\)=redirect$/\1/p'); do
    uci -q set firewall."$s".dest_ip="$brain_ip"
  done
  # 빠른 길(flow offloading)을 끕니다. 켜 두면 그 길로 가는 통신의 바이트 수가 연결 기록에 다 안 쌓일 수 있습니다
  if [ -n "$(get firewall.@defaults[0])" ]; then
    uci -q set firewall.@defaults[0].flow_offloading='0'
    uci -q set firewall.@defaults[0].flow_offloading_hw='0'
  fi
  if [ "$main" = off ]; then
    for s in $(uci -q show wireless | sed -n 's/^wireless\.\(.*\)=wifi-iface$/\1/p'); do
      [ "$s" = "$WIFI" ] && continue
      [ "$(get wireless."$s".mode)" = ap ] && uci -q set wireless."$s".disabled='1'
    done
  fi
  for part in network dhcp wireless firewall; do
    uci commit "$part" || die "could not save the $part settings"
  done
  # 연결별 바이트 수 세기 (OpenWrt 는 기본으로 켜져 있지만, 꺼져 있어도 켜지게)
  mkdir -p "$(dirname "$SYSCTL")" && echo "net.netfilter.nf_conntrack_acct=1" > "$SYSCTL"
  sysctl -q -w net.netfilter.nf_conntrack_acct=1 >/dev/null 2>&1 || true

  "$INITD/network" reload >/dev/null 2>&1 || true
  reload_wifi
  "$INITD/dnsmasq" restart >/dev/null 2>&1 || true
  reload_firewall
  echo "applied=yes"
  echo "radio=$radio"
  echo "### end"
}

cmd_install_keys() {
  [ -f "$PUBKEYS" ] || die "$PUBKEYS not found"
  mkdir -p "$DROPBEAR" || die "could not make the key folder"
  chmod 700 "$DROPBEAR"
  touch "$AUTH"
  # 예전에 넣은 우리 열쇠 줄은 지우고 다시 넣습니다 (다른 사람이 넣어 둔 열쇠는 그대로 둡니다)
  grep -v -e ' companion-audit$' -e ' companion-exec$' -e ' companion-admin$' "$AUTH" > "$AUTH.new" || true
  limits='no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty'
  added=0
  odd=0
  while IFS= read -r line; do
    case "$line" in
      "ssh-ed25519 "*" companion-audit") echo "command=\"$REAL_BIN/companion-stats\",$limits $line" >> "$AUTH.new"; added=$((added + 1)) ;;
      "ssh-ed25519 "*" companion-exec")  echo "command=\"$REAL_BIN/companion-neigh\",$limits $line" >> "$AUTH.new"; added=$((added + 1)) ;;
      "ssh-ed25519 "*" companion-admin") echo "$line" >> "$AUTH.new"; added=$((added + 1)) ;;
      "") ;;
      *) odd=$((odd + 1)) ;;
    esac
  done < "$PUBKEYS"
  rm -f "$PUBKEYS"
  if [ "$odd" != 0 ] || [ "$added" != 3 ]; then
    rm -f "$AUTH.new"
    die "expected exactly 3 keys (audit, exec, admin), got $added and $odd other lines"
  fi
  chmod 600 "$AUTH.new" || die "could not set the permissions of the key list"
  mv "$AUTH.new" "$AUTH" || die "could not replace $AUTH"
  for f in companion-stats companion-neigh; do
    [ -x "$BIN/$f" ] || die "$REAL_BIN/$f is missing or not executable"
    grep -qx "$REAL_BIN/$f" "$KEEP" 2>/dev/null || echo "$REAL_BIN/$f" >> "$KEEP"       # 펌웨어를 올려도 남게
  done
  grep -qx "$REAL_SYSCTL" "$KEEP" 2>/dev/null || echo "$REAL_SYSCTL" >> "$KEEP"
  echo "keys=3"
  echo "### end"
}

cmd_status() {
  echo "### companion-router status 1"
  radio=$(get wireless.$WIFI.device)
  echo "configured=$([ "$(get wireless.$WIFI)" = wifi-iface ] && echo yes || echo no)"
  echo "ssid=$(get wireless.$WIFI.ssid)"
  echo "disabled=$(get wireless.$WIFI.disabled || echo 0)"
  echo "isolate=$(get wireless.$WIFI.isolate || echo 0)"
  echo "radio=$radio"
  echo "channel=$([ -n "$radio" ] && get wireless."$radio".channel)"
  echo "htmode=$([ -n "$radio" ] && get wireless."$radio".htmode)"
  echo "channel_now=$(actual_channel)"
  echo "iot_ip=$(get network.$NET.ipaddr)"
  echo "lan_ip=$(get network.lan.ipaddr)"
  echo "wan_ip=$(wan_address)"
  echo "brain_ip=$(get dhcp.companion_brain.ip)"
  echo "brain_mac=$(get dhcp.companion_brain.mac)"
  echo "acct=$(cat "$PROC/sys/net/netfilter/nf_conntrack_acct" 2>/dev/null || echo unknown)"
  echo "offload=$(get firewall.@defaults[0].flow_offloading || echo 0)"
  fwd=$(uci -q show firewall | sed -n 's/^firewall\.companion_fwd_\([0-9]*\)=redirect$/\1/p' | tr '\n' ' ')
  echo "forwards=${fwd% }"
  echo "view_port=$([ "$(get firewall.companion_view)" = redirect ] && echo on || echo off)"
  echo "phone_port=$([ "$(get firewall.companion_phone)" = redirect ] && echo on || echo off)"
  others=0
  for s in $(uci -q show wireless | sed -n 's/^wireless\.\(.*\)=wifi-iface$/\1/p'); do
    [ "$s" = "$WIFI" ] && continue
    [ "$(get wireless."$s".mode)" = ap ] && [ "$(get wireless."$s".disabled || echo 0)" != 1 ] && others=$((others + 1))
  done
  echo "other_wifi_on=$others"
  echo "scripts=$([ -x "$BIN/companion-stats" ] && [ -x "$BIN/companion-neigh" ] && echo yes || echo no)"
  echo "### end"
}

cmd_isolation() {
  case "${1:-}" in on) v=1 ;; off) v=0 ;; *) die "isolation takes on or off" ;; esac
  [ "$(get wireless.$WIFI)" = wifi-iface ] || die "the IoT Wi-Fi is not set up yet"
  uci set wireless.$WIFI.isolate="$v" || die "could not save"
  uci commit wireless || die "could not save"
  reload_wifi
  echo "isolate=$v"
  echo "### end"
}

cmd_channel() {
  case "${1:-}" in 1|2|3|4|5|6|7|8|9|10|11|12|13) ;; *) die "channel must be 1 to 13" ;; esac
  radio=$(get wireless.$WIFI.device)
  [ -n "$radio" ] || die "the IoT Wi-Fi is not set up yet"
  uci set wireless."$radio".channel="$1" || die "could not save"
  uci set wireless."$radio".htmode='HT20' || die "could not save"
  uci commit wireless || die "could not save"
  reload_wifi
  echo "channel=$1"
  echo "### end"
}

cmd_forward() {
  case "${1:-}" in
    add)
      port=${2:-}; ip=${3:-}
      case "$port" in ''|*[!0-9]*) die "forward add needs a port number" ;; esac
      if [ "$port" -lt 1024 ] || [ "$port" -gt 65535 ]; then die "the port must be 1024 to 65535"; fi
      if [ "$port" = "$VIEW_PORT" ]; then die "port $VIEW_PORT is the product's remote-view port. Use another port for an experiment relay (8555), or: view-port on"; fi
      if [ "$port" = "$PHONE_PORT" ]; then die "port $PHONE_PORT is the iPhone app's port. Use another port for an experiment relay (8555), or: phone-port on"; fi
      case "$ip" in ''|*[!0-9.]*) die "forward add needs the Mac mini's address" ;; esac
      uci -q batch <<EOT || die "could not write the forward"
set firewall.companion_fwd_$port=redirect
set firewall.companion_fwd_$port.name='companion-exp-$port'
set firewall.companion_fwd_$port.target='DNAT'
set firewall.companion_fwd_$port.src='wan'
set firewall.companion_fwd_$port.proto='tcp'
set firewall.companion_fwd_$port.src_dport='$port'
set firewall.companion_fwd_$port.dest='lan'
set firewall.companion_fwd_$port.dest_ip='$ip'
set firewall.companion_fwd_$port.dest_port='$port'
EOT
      uci commit firewall || die "could not save"
      reload_firewall
      echo "forward=$port"
      ;;
    clear)
      n=0
      for s in $(uci -q show firewall | sed -n 's/^firewall\.\(companion_fwd_[0-9]*\)=redirect$/\1/p'); do
        uci -q delete firewall."$s" && n=$((n + 1))
      done
      uci commit firewall || die "could not save"
      reload_firewall
      echo "cleared=$n"
      ;;
    *) die "forward takes add PORT ADDRESS or clear" ;;
  esac
  echo "### end"
}

cmd_view() {            # 제품 옵션: 버튼으로 승인된 동안에만 중계가 듣는 포트를 윗단 망에서도 닿게 합니다
  case "${1:-}" in
    on)
      ip=${2:-}
      case "$ip" in ''|*[!0-9.]*) die "view on needs the Mac mini's address" ;; esac
      uci -q batch <<EOT || die "could not write the forward"
set firewall.companion_view=redirect
set firewall.companion_view.name='companion-remote-view'
set firewall.companion_view.target='DNAT'
set firewall.companion_view.src='wan'
set firewall.companion_view.proto='tcp'
set firewall.companion_view.src_dport='$VIEW_PORT'
set firewall.companion_view.dest='lan'
set firewall.companion_view.dest_ip='$ip'
set firewall.companion_view.dest_port='$VIEW_PORT'
EOT
      ;;
    off) uci -q delete firewall.companion_view ;;
    *) die "view takes on ADDRESS or off" ;;
  esac
  uci commit firewall || die "could not save"
  reload_firewall
  echo "view_port=$([ "$(get firewall.companion_view)" = redirect ] && echo on || echo off)"
  echo "### end"
}

cmd_phone() {           # 제품 옵션: 집 와이파이(윗단 망)의 iPhone 이 맥미니의 앱 창구(HTTPS)에 닿게 합니다
  case "${1:-}" in
    on)
      ip=${2:-}
      case "$ip" in ''|*[!0-9.]*) die "phone on needs the Mac mini's address" ;; esac
      uci -q batch <<EOT || die "could not write the forward"
set firewall.companion_phone=redirect
set firewall.companion_phone.name='companion-phone-app'
set firewall.companion_phone.target='DNAT'
set firewall.companion_phone.src='wan'
set firewall.companion_phone.proto='tcp'
set firewall.companion_phone.src_dport='$PHONE_PORT'
set firewall.companion_phone.dest='lan'
set firewall.companion_phone.dest_ip='$ip'
set firewall.companion_phone.dest_port='$PHONE_PORT'
EOT
      ;;
    off) uci -q delete firewall.companion_phone ;;
    *) die "phone takes on ADDRESS or off" ;;
  esac
  uci commit firewall || die "could not save"
  reload_firewall
  echo "phone_port=$([ "$(get firewall.companion_phone)" = redirect ] && echo on || echo off)"
  echo "### end"
}

cmd_leases() {
  echo "### companion-router leases 1"
  prefix=$(get network.$NET.ipaddr | sed 's/\.[0-9]*$/./')
  [ -n "$prefix" ] && [ -r "$LEASES" ] && awk -v p="$prefix" 'index($3, p) == 1 { print $2, $3, $4 }' "$LEASES"
  echo "### end"
}

cmd_forget() {          # 실험: 그 기기가 연 연결과 그 기기로 들어온 연결의 기록을 지웁니다
  ip=${1:-}
  case "$ip" in ''|*[!0-9.]*) die "forget needs a device address" ;; esac
  prefix=$(get network.$NET.ipaddr | sed 's/\.[0-9]*$/./')
  [ -n "$prefix" ] || die "the IoT Wi-Fi is not set up yet"
  # IoT 와이파이의 기기 주소만 받습니다 (맥미니나 공유기 자신의 연결을 지우는 실수를 막으려고)
  case "$ip" in "$prefix"?*) ;; *) die "forget only takes an address on the IoT Wi-Fi (${prefix}x)" ;; esac
  [ "$ip" != "$(get network.$NET.ipaddr)" ] || die "that is the router's own address on the IoT Wi-Fi"
  ct=$PROC/net/nf_conntrack
  named() {             # 그 주소가 나오는 기록의 수
    n=$(grep -c -F -e "src=$ip " -e "dst=$ip " "$ct" 2>/dev/null)
    echo "${n:-0}"
  }
  before=$(named)
  if have conntrack; then
    # 지운 것이 없으면 conntrack 이 실패로 끝나므로 결과 값은 보지 않고, 아래에서 남은 수를 직접 셉니다
    conntrack -D -s "$ip" >/dev/null 2>&1
    conntrack -D -d "$ip" >/dev/null 2>&1
    how=conntrack
  elif [ -w "$ct" ] && { echo "$ip" > "$ct"; } 2>/dev/null; then
    # OpenWrt 의 커널에만 있는 기능: 이 파일에 주소를 쓰면 그 주소가 나오는 기록을 지웁니다
    how=proc
  else
    die "this router can delete connection records neither with the conntrack command nor through /proc/net/nf_conntrack"
  fi
  echo "forgot=$ip"
  echo "how=$how"
  echo "before=$before"
  echo "after=$(named)"
  echo "### end"
}

cmd_remove() {
  for s in network.$NET dhcp.$NET dhcp.companion_brain wireless.$WIFI firewall.$NET firewall.${NET}_wan \
           firewall.${NET}_lan firewall.${NET}_dhcp firewall.${NET}_dns firewall.companion_view firewall.companion_phone; do
    uci -q delete "$s"
  done
  for s in $(uci -q show firewall | sed -n 's/^firewall\.\(companion_fwd_[0-9]*\)=redirect$/\1/p'); do
    uci -q delete firewall."$s"
  done
  for part in network dhcp wireless firewall; do uci commit "$part"; done
  if [ -f "$AUTH" ]; then
    grep -v -e ' companion-audit$' -e ' companion-exec$' -e ' companion-admin$' "$AUTH" > "$AUTH.new" || true
    chmod 600 "$AUTH.new" && mv "$AUTH.new" "$AUTH"
  fi
  rm -f "$BIN/companion-stats" "$BIN/companion-neigh" "$SYSCTL"
  "$INITD/network" reload >/dev/null 2>&1 || true
  reload_wifi
  "$INITD/dnsmasq" restart >/dev/null 2>&1 || true
  reload_firewall
  echo "removed=yes"
  echo "### end"
}

action=${1:-}
[ $# -gt 0 ] && shift
case "$action" in
  probe) cmd_probe ;;
  apply) cmd_apply "$@" ;;
  install-keys) cmd_install_keys ;;
  status) cmd_status ;;
  isolation) cmd_isolation "$@" ;;
  channel) cmd_channel "$@" ;;
  forward) cmd_forward "$@" ;;
  view) cmd_view "$@" ;;
  phone) cmd_phone "$@" ;;
  leases) cmd_leases ;;
  forget) cmd_forget "$@" ;;
  remove) cmd_remove ;;
  *) die "unknown command: $action" ;;
esac
