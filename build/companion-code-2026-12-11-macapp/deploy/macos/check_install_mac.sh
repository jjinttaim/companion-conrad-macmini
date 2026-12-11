#!/bin/bash
# CompAnIon 설치 확인 (맥미니판): 역할 분리가 "설정 파일에 적혀 있는 것"이 아니라 "실제로 걸려 있는지"를 봅니다.
#
#   sudo bash deploy/macos/check_install_mac.sh        # companionctl.sh start 로 켠 뒤에 실행
#
# 보는 것
#   1. 다섯 프로세스가 각자 다른 맥 사용자로 돌고 있는가
#   2. 버스 소켓: 그룹 companion 만 들어올 수 있는가
#   3. 역할 행세가 거절되는가 (행정 사용자가 "나는 감사다", 감사 사용자가 "나는 행정이다" ...).
#      앱 창구가 감사자가 보는 숫자(audit.window)를 듣지 못하는가
#   4. 파일: 서로의 기록과 모델을 고칠 수 없는가. 서로의 키, 공유기 열쇠, 기록 파일을 읽거나 고칠 수 없는가
#   5. 공유기: 감사의 열쇠로 통신 기록이 읽히는가, 그 열쇠가 읽기 명령 하나에 묶여 있는가, 바이트 수 세기가 켜져 있는가.
#      돌고 있는 감사 서비스도 실제로 읽고 있는가 (터미널에서는 되는데 서비스만 막히는 경우를 가려냅니다)
#   6. 판사 칩의 시리얼 포트
#   7. IoT 와이파이: 채널과 폭이 설정과 같은가, 기기끼리 막혀 있는가, 이 맥의 주소가 공유기에 예약한 주소인가
#   8. 설정 파일 점검 (python -m companion check)
#   9. 비교 실험용 설정이 남아 있지 않은가 (감사자 대역, 보호 방식, 공유기에 열어 둔 포트)
#  10. 맥에서만 보는 것 (잠자기, 정전 뒤 다시 켜짐, 디스크 잠금, 맥 자신의 와이파이, 파이썬 파일의 주인): NOTE 로만 알려 줍니다
#  11. 맥 앱 창구: 답하는가, 연결 코드 없이는 아무것도 보여 주지 않는가, 어디서 들어올 수 있는가
#
# 아무것도 바꾸지 않습니다. 줄마다 OK, PROBLEM, SKIPPED, NOTE 가운데 하나로 시작하고, PROBLEM 이 하나라도 있으면 1 로 끝납니다.
# NOTE 는 라즈베리파이판보다 약한 점이나 운영할 때 알아 둘 점입니다 (deploy/macos/README.md section 10). 문제로 세지 않습니다.
# 주의: Claude 가 작성했고 실제 맥에서는 아직 돌려 보지 못했습니다.

# 맥의 /bin/bash 는 3.2 입니다. 그래서 새 문법은 쓰지 않습니다.
set -uo pipefail

PREFIX=${PREFIX:-/opt/companion}
CONFIG=${CONFIG:-/etc/companion/config.yaml}
ETC=$(dirname "$CONFIG")
STATE=${STATE:-/var/lib/companion}
LOGDIR=${LOGDIR:-/var/log/companion}
EXPERIMENT_PLIST=${EXPERIMENT_PLIST:-/var/run/companion-experiment/com.companion.audit.plist}
PY=${PY:-$PREFIX/venv/bin/python}
CTL="$PREFIX/deploy/macos/companionctl.sh"
ROUTER_CTL="$PREFIX/deploy/router/router_ctl.sh"
ROLES="hub exec audit screen app"
problems=0

ok()   { printf 'OK       %s\n' "$*"; }
bad()  { printf 'PROBLEM  %s\n' "$*"; problems=$((problems + 1)); }
skip() { printf 'SKIPPED  %s\n' "$*"; }
note() { printf 'NOTE     %s\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }
as()   { local user=$1; shift; sudo -n -u "$user" "$@"; }                 # 그 사용자로 명령 실행
field() { printf '%s\n' "$1" | sed -n "s/^ *$2=//p" | head -n 1; }        # 이름=값 줄들에서 값 하나
perms() {               # "권한 주인 그룹" (맥과 리눅스의 stat 은 옵션이 달라서 파이썬으로 읽습니다)
  "$PY" -c 'import grp, os, pwd, sys
s = os.stat(sys.argv[1])
print(oct(s.st_mode & 0o7777)[2:], pwd.getpwuid(s.st_uid).pw_name, grp.getgrgid(s.st_gid).gr_name)' "$1" 2>/dev/null
}

if [ "$(id -u)" != 0 ]; then
  echo "Root is required, because the checks switch between users: sudo bash $0" >&2
  exit 2
fi
for f in "$PY" "$CONFIG" "$PREFIX/pi/tools/role_probe.py" "$PREFIX/pi/tools/router_probe.py"; do
  [ -e "$f" ] || { echo "Not found: $f (run deploy/macos/setup_mac.sh first)" >&2; exit 2; }
done
cd "$PREFIX/pi" || exit 2

settings=$("$PY" -c 'import sys
from companion.config import load_config
c = load_config(sys.argv[1])
n = c.network
print("socket=" + c.bus.socket)
print("judge_mode=" + c.judge.mode)
print("judge_port=" + c.judge.port)
print("source=" + n.source)
print("channel=%d" % n.wifi_channel)
print("home_net=" + n.home_net)
print("audit_key=" + c.resolve(n.router_key))
print("exec_key=" + c.resolve(n.router_exec_key))
print("protection=" + c.protection)
print("app_host=" + str(c.app.host))
print("app_port=%d" % c.app.port)' "$CONFIG" 2>/dev/null)
socket_path=$(field "$settings" socket)
[ -n "$socket_path" ] || { echo "Could not read the config file: $CONFIG" >&2; exit 2; }

echo "== 1. Processes and users"
for role in $ROLES; do
  user="_companion_$role"
  # 맥의 파이썬은 Python.app 안의 Python 으로 다시 뜨기 때문에 대문자 이름도 봅니다
  if pgrep -u "$user" -f "[Pp]ython[0-9.]* -m companion $role( |\$)" >/dev/null 2>&1; then
    ok "$role: running as user $user"
  else
    bad "$role: no process running as user $user (sudo bash $CTL start, then: bash $CTL logs $role)"
  fi
done
# 명령줄이 파이썬으로 시작하는 것만 본다 (sudo -u 로 다른 사용자의 것을 띄운 껍데기는 root 것이어도 괜찮다)
if pgrep -u root -f "^[^ ]*[Pp]ython[0-9.]* -m companion (hub|exec|audit|screen|app)( |\$)" >/dev/null 2>&1; then
  bad "a CompAnIon process is running as root (role separation is not in effect)"
else
  ok "no CompAnIon process running as root"
fi

echo "== 2. Bus socket ($socket_path)"
if [ -S "$socket_path" ]; then
  got=$(perms "$socket_path")
  if [ "$got" = "660 _companion_hub companion" ]; then ok "socket permissions $got"; else bad "socket permissions are $got (should be 660 _companion_hub companion)"; fi
  if as nobody test -w "$socket_path" 2>/dev/null; then bad "a user outside the group (nobody) can write to the socket"; else ok "a user outside the group cannot reach the socket"; fi
else
  bad "socket not found (the hub is off)"
fi

echo "== 3. Role impersonation"
probe() { as "$1" "$PY" tools/role_probe.py --socket "$socket_path" --role "$2" 2>/dev/null; }
expect() {      # 사용자, 역할, 기대하는 답
  local got
  got=$(probe "$1" "$2")
  if [ "$got" = "$3" ]; then ok "$1 claiming to be '$2': $got"; else bad "$1 claiming to be '$2': $got (expected: $3)"; fi
}
if [ -S "$socket_path" ]; then
  expect _companion_exec exec accepted
  expect _companion_audit audit accepted
  expect _companion_screen screen accepted
  expect _companion_exec audit denied
  expect _companion_exec screen denied
  expect _companion_audit exec denied
  expect _companion_screen exec denied
  expect _companion_screen audit denied
  expect _companion_exec hub denied
  expect _companion_app app accepted
  expect _companion_app exec denied
  expect _companion_app audit denied
  expect _companion_app screen denied
  expect _companion_exec app denied
  expect _companion_screen app denied
  # 앱 창구는 보기만 합니다: 감사자가 보는 숫자 12개(audit.window)는 화면처럼 듣지 못해야 합니다.
  # 내기(judge.cmd 등)는 여기서 시험하지 않습니다. 잘못 통과하면 실제 명령이 나가기 때문입니다 (pytest 가 봅니다)
  sub_probe() { as "$1" "$PY" tools/role_probe.py --socket "$socket_path" --role "$2" --try-sub "$3" 2>/dev/null; }
  got=$(sub_probe _companion_app app audit.window)
  if [ "$got" = denied ]; then ok "the app gateway may not listen to audit.window: denied"; else bad "the app gateway may listen to audit.window: $got (expected: denied)"; fi
  got=$(sub_probe _companion_app app judge.stat)
  if [ "$got" = accepted ]; then ok "the app gateway may listen to judge.stat (for its graphs): accepted"; else bad "the app gateway may not listen to judge.stat: $got (expected: accepted)"; fi
  got=$(probe nobody tool)
  if [ "$got" = accepted ]; then bad "nobody was given the tool role"; else ok "nobody is given no role ($got)"; fi
else
  skip "no socket, so this could not be checked"
fi

echo "== 4. File permissions"
cannot_write() {  # 사용자, 경로, 설명
  if [ ! -e "$2" ]; then bad "$2 not found"; return; fi
  if as "$1" test -w "$2" 2>/dev/null; then bad "$1 can change $3 ($2)"; else ok "$1 cannot change $3"; fi
}
cannot_read() {
  if [ ! -e "$2" ]; then skip "$2 not found"; return; fi
  if as "$1" test -r "$2" 2>/dev/null; then bad "$1 can read $3 ($2)"; else ok "$1 cannot read $3"; fi
}
can_write() {
  if as "$1" test -w "$2" 2>/dev/null; then ok "$1 can write to $3"; else bad "$1 cannot write to $3 ($2)"; fi
}
can_read() {
  if [ ! -e "$2" ]; then bad "$2 not found"; return; fi
  if as "$1" test -r "$2" 2>/dev/null; then ok "$1 can read $3"; else bad "$1 cannot read $3 ($2)"; fi
}
can_write _companion_hub "$STATE/hub" "its own records folder"
can_write _companion_audit "$STATE/audit" "its own folder"
cannot_write _companion_exec "$STATE/audit" "the audit's model and baseline"
cannot_write _companion_exec "$STATE/hub" "the hub's case log"
cannot_write _companion_screen "$STATE/audit" "the audit's model and baseline"
cannot_write _companion_audit "$STATE/hub" "the hub's case log"
cannot_write _companion_hub "$STATE/audit" "the audit's model and baseline"
can_write _companion_app "$STATE/app" "its own folder (history, connection code)"
cannot_write _companion_app "$STATE/audit" "the audit's model and baseline"
cannot_write _companion_app "$STATE/hub" "the hub's case log"
for user in _companion_exec _companion_audit _companion_screen _companion_hub; do
  cannot_read "$user" "$STATE/app" "the app gateway's folder (connection code)"
done
can_write _companion_exec "$STATE/exec" "its own folder (the AI key from the app's AI connection)"
for user in _companion_audit _companion_screen _companion_hub _companion_app; do
  cannot_read "$user" "$STATE/exec" "the executive's folder (the AI key from the app)"
done
for f in "$STATE/audit"/*; do
  [ -e "$f" ] && cannot_write _companion_exec "$f" "the audit's file $(basename "$f")"
done
for user in _companion_exec _companion_audit _companion_screen _companion_app; do
  cannot_write "$user" "$STATE/run" "the folder that holds the bus socket"
done
for role in $ROLES; do
  user="_companion_$role"
  cannot_write "$user" "$PREFIX/pi/companion" "the program code"
  cannot_write "$user" "$PREFIX/venv" "the Python environment"
  cannot_write "$user" "$CONFIG" "the config file"
  # 기록 파일: 역할마다 자기 것만 쓸 수 있습니다
  for other in $ROLES; do
    [ "$other" = "$role" ] || cannot_write "$user" "$LOGDIR/$other.log" "the $other log"
  done
done
# 키 파일: 맥에서는 그 역할의 프로그램이 직접 읽습니다 (launchd 가 건네주지 않아서). 다른 역할은 읽지 못해야 합니다
can_read _companion_exec "$ETC/exec.env" "its own key file"
can_read _companion_audit "$ETC/audit.env" "its own key file"
cannot_read _companion_audit "$ETC/exec.env" "the executive's keys"
cannot_read _companion_screen "$ETC/exec.env" "the executive's keys"
cannot_read _companion_hub "$ETC/exec.env" "the executive's keys"
cannot_read _companion_exec "$ETC/audit.env" "the audit's keys"
cannot_read _companion_screen "$ETC/audit.env" "the audit's keys"
cannot_read _companion_hub "$ETC/audit.env" "the audit's keys"
cannot_read _companion_app "$ETC/exec.env" "the executive's keys"
cannot_read _companion_app "$ETC/audit.env" "the audit's keys"
# 공유기 열쇠: 감사의 것은 감사만, 행정의 것은 행정만, 관리용은 root 만
audit_key=$(field "$settings" audit_key)
exec_key=$(field "$settings" exec_key)
admin_key="$ETC/keys/router_admin_ed25519"
if [ -e "$audit_key" ]; then
  can_read _companion_audit "$audit_key" "its router key (traffic records)"
  for user in _companion_exec _companion_screen _companion_hub _companion_app; do cannot_read "$user" "$audit_key" "the audit's router key"; done
else
  bad "$audit_key not found (run deploy/router/setup_router.sh)"
fi
if [ -e "$exec_key" ]; then
  can_read _companion_exec "$exec_key" "its router key (address table)"
  for user in _companion_audit _companion_screen _companion_hub _companion_app; do cannot_read "$user" "$exec_key" "the executive's router key"; done
else
  bad "$exec_key not found (run deploy/router/setup_router.sh)"
fi
for role in $ROLES; do cannot_read "_companion_$role" "$admin_key" "the router admin key"; done

echo "== 5. Traffic records from the router"
source_kind=$(field "$settings" source)
audit_out=""
if [ "$source_kind" != router ]; then
  bad "network.source is $source_kind (the Mac mini edition reads the traffic records from the IoT router: source: router)"
else
  audit_out=$(as _companion_audit "$PY" tools/router_probe.py --config "$CONFIG" --as audit 2>/dev/null)
  if [ "$(field "$audit_out" read)" = ok ]; then
    ok "the audit's key reads the traffic records ($(field "$audit_out" connections) connections, $(field "$audit_out" neighbours) devices listed)"
    case "$(field "$audit_out" forced)" in
      yes) ok "the audit's key runs nothing but its one read command" ;;
      no)  bad "the audit's key can run other commands on the router (run deploy/router/setup_router.sh again)" ;;
      *)   bad "could not tell whether the audit's key is tied to its read command" ;;
    esac
    acct=$(field "$audit_out" acct)
    if [ "$acct" = 1 ]; then ok "per-connection byte counting is on (the router's nf_conntrack_acct = 1)"; else bad "per-connection byte counting is ${acct:-unknown} on the router (the audit sees no byte counts. Run deploy/router/setup_router.sh again)"; fi
    offload=$(field "$audit_out" offload)
    if [ "$offload" = 0 ]; then ok "flow offloading is off (every packet is counted)"; else bad "flow offloading is on (${offload:-unknown}): most packets would skip the counters. Run deploy/router/setup_router.sh again"; fi
  else
    bad "the audit cannot read the router: $(field "$audit_out" why)"
  fi
  exec_out=$(as _companion_exec "$PY" tools/router_probe.py --config "$CONFIG" --as exec 2>/dev/null)
  if [ "$(field "$exec_out" read)" = ok ]; then
    ok "the executive's key reads the address table"
    case "$(field "$exec_out" forced)" in
      yes) ok "the executive's key runs nothing but its one read command" ;;
      no)  bad "the executive's key can run other commands on the router (run deploy/router/setup_router.sh again)" ;;
      *)   bad "could not tell whether the executive's key is tied to its read command" ;;
    esac
  else
    bad "the executive cannot read the router's address table: $(field "$exec_out" why)"
  fi
  # 위의 읽기는 이 터미널에서 한 것입니다. 맥은 터미널에서 돌린 명령의 로컬 네트워크 접근은 늘 허용하므로,
  # 서비스가 막혀 있는지는 서비스가 남긴 기록에서 봅니다 (마지막으로 켜진 뒤의 줄만)
  if [ -r "$LOGDIR/audit.log" ]; then
    failing=$(awk '/ audit up: /{ f = "" } /cannot read traffic records/{ f = $0 } /traffic records readable again/{ f = "" } END { print f }' "$LOGDIR/audit.log")
    if [ -z "$failing" ]; then
      ok "the audit service's log shows no read problem since it last started"
    elif [ "$(field "$audit_out" read)" = ok ]; then
      bad "the running audit service cannot read the router although the same read works from this Terminal. macOS may be blocking the service's local network access (deploy/macos/README.md section 9). Its message: ${failing:0:240}"
    else
      bad "the running audit service cannot read the router either. Its message: ${failing:0:240}"
    fi
  else
    skip "no audit log to look at ($LOGDIR/audit.log)"
  fi
fi

echo "== 6. Judge chip serial port"
mode=$(field "$settings" judge_mode)
port=$(field "$settings" judge_port)
if [ "$mode" != serial ]; then
  bad "judge.mode is $mode (running on a stand-in, not the real judge chip)"
else
  real=$("$PY" -c 'import sys
from companion.judiciary.judge_link import resolve_port
try:
    print(resolve_port(sys.argv[1]))
except OSError as e:
    print("!" + str(e))' "$port" 2>/dev/null)
  case "$real" in
    "!"*) bad "${real#!}" ;;
    "")   bad "could not work out the judge chip port from judge.port ($port)" ;;
    *)
      if [ ! -e "$real" ]; then
        bad "$real not found (the judge chip is not plugged in or the port name is different. Check with: ls /dev/cu.*)"
      else
        ok "judge chip port: $real"
        hub_pid=$(pgrep -u _companion_hub -f "[Pp]ython[0-9.]* -m companion hub( |\$)" 2>/dev/null | head -n 1)
        # 포트를 직접 열어 보지는 않습니다. 열면 보드가 다시 켜질 수 있어서, 허브가 잡고 있는지만 봅니다
        if [ -n "$hub_pid" ] && have lsof; then
          if lsof -a -p "$hub_pid" "$real" >/dev/null 2>&1; then
            ok "the hub holds the port open (it claims the port for itself while it runs)"
          else
            bad "the hub is running but does not hold $real open (bash $CTL logs hub)"
          fi
        else
          skip "could not see whether the hub holds the port (the hub is not running, or lsof is missing)"
        fi
        note "macOS lets every user open a USB serial port, so only the hub's claim keeps the other roles out, and only while the hub runs. The judge chip still accepts nothing but CUT, REQ and STATUS on this port."
      fi
      ;;
  esac
fi

echo "== 7. IoT Wi-Fi on the router"
want_ch=$(field "$settings" channel)
if [ "$(field "$audit_out" read)" = ok ]; then
  if [ "$(field "$audit_out" ssid_set)" = 1 ] && [ "$(field "$audit_out" disabled)" != 1 ]; then
    ok "the IoT Wi-Fi is set up and on"
  else
    bad "the IoT Wi-Fi is not set up or is turned off on the router (deploy/router/setup_router.sh)"
  fi
  ch=$(field "$audit_out" channel)
  if [ "$ch" = "$want_ch" ]; then ok "the router is set to channel $ch (same as the config)"; else bad "the router is set to channel ${ch:-unknown} but the config says $want_ch (the judge chip would listen on a different channel)"; fi
  width=$(field "$audit_out" htmode)
  if [ "$width" = HT20 ]; then ok "channel width 20MHz"; else bad "channel width is ${width:-unknown}, not HT20 (the judge chip may miss some frames)"; fi
  if [ "$(field "$audit_out" isolate)" = 1 ]; then
    ok "devices on the IoT Wi-Fi cannot talk to each other (client isolation)"
  else
    bad "client isolation is off on the IoT Wi-Fi (an experiment setting. Put it back: sudo bash $ROUTER_CTL isolation on)"
  fi
else
  skip "the router could not be read, so its Wi-Fi settings were not checked"
fi
status_out=""
if [ -r "$admin_key" ] && [ -f "$ROUTER_CTL" ]; then status_out=$(bash "$ROUTER_CTL" status 2>/dev/null); fi
now_ch=$(field "$status_out" channel_now)
if [ -n "$now_ch" ]; then
  if [ "$now_ch" = "$want_ch" ]; then ok "the radio is on channel $now_ch right now"; else bad "the radio is on channel $now_ch right now although the config says $want_ch"; fi
else
  skip "could not read the channel the radio is on right now (sudo bash $ROUTER_CTL status)"
fi
brain_ip=$(field "$status_out" brain_ip)
home_net=$(field "$settings" home_net)
if [ -n "$brain_ip" ]; then
  if ifconfig 2>/dev/null | awk '$1 == "inet" { print $2 }' | grep -qx "$brain_ip"; then
    ok "this Mac has the address reserved for it on the router ($brain_ip)"
  else
    bad "this Mac does not have the address reserved for it on the router ($brain_ip), so its own traffic to the devices would be counted as leaving the home. Renew it: System Settings > Network > Ethernet > Details > TCP/IP > Renew DHCP Lease"
  fi
  case ",$(printf '%s' "$home_net" | tr -d ' ')," in
    *",$brain_ip/32,"*) ok "network.home_net lists this Mac ($brain_ip/32)" ;;
    *) bad "network.home_net in the config ($home_net) does not list $brain_ip/32, so this Mac's own traffic to the devices would be counted as leaving the home" ;;
  esac
else
  skip "could not read the address reserved for this Mac on the router"
fi
# IoT 와이파이의 주소 범위가 home_net 에 없으면, 기기가 공유기에게 묻는 것(DNS)까지 "집 밖으로 나간 통신"으로 세어집니다
iot_ip=$(field "$status_out" iot_ip)
if [ -n "$iot_ip" ]; then
  if "$PY" -c 'import ipaddress, sys
nets = [ipaddress.ip_network(x.strip(), strict=False) for x in sys.argv[1].split(",") if x.strip()]
sys.exit(0 if any(ipaddress.ip_address(sys.argv[2]) in n for n in nets) else 1)' "$home_net" "$iot_ip" 2>/dev/null; then
    ok "network.home_net covers the IoT Wi-Fi's addresses (${iot_ip%.*}.x)"
  else
    bad "network.home_net in the config ($home_net) does not cover the IoT Wi-Fi's addresses (${iot_ip%.*}.x). Put ${iot_ip%.*}.0/24 there, or traffic that stays inside the home is counted as leaving it"
  fi
else
  skip "could not read the IoT Wi-Fi's address range from the router"
fi
others=$(field "$status_out" other_wifi_on)
case "$others" in
  ""|0) ;;
  *) note "the router's original Wi-Fi is on. Whatever joins it sits on the same LAN as this Mac and can reach the IoT devices directly. If nobody needs it, turn it off: sudo bash $PREFIX/deploy/router/setup_router.sh --main-wifi-off" ;;
esac

echo "== 8. Config check"
if as _companion_hub "$PY" -m companion check --config "$CONFIG"; then ok "config check passed"; else bad "the config check found problems (see the text above)"; fi

echo "== 9. Comparison-experiment settings"
if [ -e "$EXPERIMENT_PLIST" ]; then
  bad "the audit service has experiment options applied ($EXPERIMENT_PLIST). To undo: sudo bash $PREFIX/deploy/macos/audit_experiment_mac.sh off"
elif pgrep -u _companion_audit -f -- "-m companion audit .*--(standin|reported-name)" >/dev/null 2>&1; then
  bad "the running audit was started with experiment options although the experiment file is gone. To undo: sudo bash $PREFIX/deploy/macos/audit_experiment_mac.sh off"
else
  ok "no experiment options on the audit service"
fi
protection=$(field "$settings" protection)
if [ "$protection" = separation ]; then
  ok "protection separation (product)"
else
  bad "protection is ${protection:-unknown} (a comparison-experiment condition. The product uses protection: separation)"
fi
if [ "$(field "$audit_out" read)" = ok ]; then
  forwards=$(field "$audit_out" forwards)
  if [ "$forwards" = 0 ]; then
    ok "no experiment port is open on the router"
  else
    bad "experiment ports are still open on the router (${forwards:-unknown}). Close them: sudo bash $ROUTER_CTL forward clear"
  fi
  # 승인된 원격 보기용 포트는 제품 옵션이라 문제로 세지 않고 알려만 줍니다
  if [ "$(field "$audit_out" view_port)" = 1 ]; then
    note "the remote-view port (8554) is passed in from the upper network to this Mac (a product option: router_ctl.sh view-port on). If nobody watches from outside the IoT router, close it: sudo bash $ROUTER_CTL view-port off"
  fi
else
  skip "the router could not be read, so open experiment ports were not checked"
fi

echo "== 10. This Mac (notes only)"
if have pmset; then
  power=$(pmset -g 2>/dev/null)
  sleep_min=$(printf '%s\n' "$power" | awk '$1 == "sleep" { print $2; exit }')
  restart=$(printf '%s\n' "$power" | awk '$1 == "autorestart" { print $2; exit }')
  if [ "$sleep_min" = 0 ]; then
    ok "the Mac does not go to sleep by itself"
  else
    note "the Mac may go to sleep by itself (pmset sleep = ${sleep_min:-unknown}). While it sleeps only the judge chip keeps watching. To keep it awake: sudo pmset -a sleep 0"
  fi
  if [ "$restart" = 1 ]; then
    ok "the Mac turns itself back on after a power cut"
  else
    note "after a power cut the Mac stays off until someone presses its button. To change that: sudo pmset -a autorestart 1"
  fi
else
  skip "pmset not found, so the sleep settings were not read"
fi
if have fdesetup && fdesetup status 2>/dev/null | grep -q "FileVault is On"; then
  note "FileVault is on: after a restart the services stay off until someone logs in at the Mac and unlocks the disk"
fi
# 맥미니 자신의 와이파이. 켜져서 윗단 망에 붙어 있으면 밖으로 가는 길이 둘이 됩니다: 공유기가 넘겨 준 원격 보기의 답이
# 와이파이 쪽으로 나가 버려 연결이 맺어지지 않습니다. 맥미니는 공유기로 가는 선 하나로만 다녀야 합니다
wifi_dev=""
if have networksetup; then
  wifi_dev=$(networksetup -listallhardwareports 2>/dev/null | awk '/^Hardware Port: Wi-Fi/ { getline; print $2; exit }')
fi
if [ -n "$wifi_dev" ]; then
  case "$(networksetup -getairportpower "$wifi_dev" 2>/dev/null)" in
    *": Off") ok "this Mac's own Wi-Fi is off (it reaches everything through the cable to the IoT router)" ;;
    *": On")  note "this Mac's own Wi-Fi ($wifi_dev) is on. Turn it off and keep it off (System Settings > Wi-Fi): the Mac mini should reach everything through the cable to the IoT router. With a second path, the answers to an approved remote view can leave the wrong way and the view fails" ;;
    *) skip "could not read whether this Mac's own Wi-Fi is on" ;;
  esac
else
  skip "no Wi-Fi port was found on this Mac, so its Wi-Fi was not checked"
fi
owner=$("$PY" -c 'import os, pwd, sys
print(pwd.getpwuid(os.stat(os.path.realpath(sys.executable)).st_uid).pw_name)' 2>/dev/null)
if [ "$owner" = root ]; then
  ok "the Python the services run belongs to root"
else
  note "the Python the services run belongs to the account '${owner:-unknown}', not to root (Homebrew installs it that way). A program running as that account could replace it. The python.org installer avoids this"
fi

echo "== 11. Mac app gateway"
app_host=$(field "$settings" app_host)
app_port=${APP_PORT:-$(field "$settings" app_port)}       # APP_PORT 는 시험할 때만 줍니다
# 0.0.0.0 으로 열어 두었어도 이 맥 안에서는 127.0.0.1 로 닿습니다. 맥에 프록시가 설정돼 있어도 거치지 않고 바로 묻습니다
gate_out=$("$PY" -c 'import json, sys, urllib.error, urllib.request
base = "http://127.0.0.1:%s" % sys.argv[1]
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with opener.open(base + "/api/hello", timeout=4) as r:
        hello = json.load(r)
    print("hello=" + ("ok" if hello.get("product") == "CompAnIon" else "other"))
    print("paired=" + str(hello.get("paired")))
    print("simulation=" + str(hello.get("simulation")))
except Exception as e:
    print("hello=fail")
    print("why=" + str(e)[:200])
    sys.exit(0)
try:
    opener.open(base + "/api/state", timeout=4)
    print("state=open")
except urllib.error.HTTPError as e:
    print("state=%d" % e.code)
except Exception as e:
    print("state=fail")' "${app_port:-8090}" 2>/dev/null)
case "$(field "$gate_out" hello)" in
  ok)
    ok "the app gateway answers on port ${app_port:-8090}"
    if [ "$(field "$gate_out" state)" = 401 ]; then
      ok "without the connection code it shows nothing (401)"
    else
      bad "the app gateway answered /api/state without a connection code ($(field "$gate_out" state))"
    fi
    if [ "$(field "$gate_out" simulation)" = True ]; then
      bad "the app gateway is showing simulated data (only the demo does that)"
    fi
    ;;
  other) bad "something other than CompAnIon answers on port ${app_port:-8090}" ;;
  *) bad "the app gateway does not answer on port ${app_port:-8090}: $(field "$gate_out" why) (bash $CTL logs app)" ;;
esac
case "$app_host" in
  127.0.0.1|::1|localhost) ok "only apps on this Mac can reach the gateway (app.host $app_host)" ;;
  *) note "app.host is $app_host, so apps on other computers of the router's LAN can reach the gateway too (they still need the connection code: sudo bash $CTL app-code)" ;;
esac

echo
if [ "$problems" = 0 ]; then echo "No problems."; exit 0; fi
echo "Problems: $problems. Check the lines above that start with PROBLEM."
exit 1
