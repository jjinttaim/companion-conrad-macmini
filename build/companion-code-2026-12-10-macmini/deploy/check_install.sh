#!/usr/bin/env bash
# CompAnIon 설치 확인: 역할 분리가 "설정 파일에 적혀 있는 것"이 아니라 "실제로 걸려 있는지"를 봅니다.
#
#   sudo deploy/check_install.sh            # companion.target 을 켠 뒤에 실행
#
# 보는 것
#   1. 네 프로세스가 각자 다른 리눅스 사용자로 돌고 있는가
#   2. 버스 소켓: 그룹 companion 만 들어올 수 있는가
#   3. 역할 행세가 거절되는가 (행정 사용자가 "나는 감사다", 감사 사용자가 "나는 행정이다" ...)
#   4. 파일: 행정이 감사의 모델과 기준을, 감사가 허브의 사건 기록을 고칠 수 없는가. 서로의 키를 읽을 수 없는가
#   5. 연결별 바이트 수 세기가 켜져 있는가
#   6. 판사 칩의 시리얼 포트를 허브가 열 수 있는가
#   7. 핫스팟 채널이 설정과 같은가 (핫스팟을 만든 경우)
#   8. 설정 파일 점검 (python -m companion check)
#   9. 비교 실험용 설정이 남아 있지 않은가 (감사자 대역, 보호 방식)
#
# 아무것도 바꾸지 않습니다. 줄마다 "OK" 또는 "PROBLEM"으로 시작하고, 문제가 하나라도 있으면 1 로 끝납니다.
# 주의: Claude 가 작성했고 실제 라즈베리파이에서는 아직 돌려 보지 못했습니다.

set -uo pipefail

PREFIX=${PREFIX:-/opt/companion}
CONFIG=${CONFIG:-/etc/companion/config.yaml}
ETC=$(dirname "$CONFIG")
STATE=${STATE:-/var/lib/companion}
PY="$PREFIX/venv/bin/python"
problems=0

ok()   { printf 'OK       %s\n' "$*"; }
bad()  { printf 'PROBLEM  %s\n' "$*"; problems=$((problems + 1)); }
skip() { printf 'SKIPPED  %s\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }
as()   { local user=$1; shift; runuser -u "$user" -- "$@"; }     # 그 사용자로 명령 실행

if [ "$(id -u)" != 0 ]; then
  echo "Root is required, because the checks switch between users: sudo $0" >&2
  exit 2
fi
for f in "$PY" "$CONFIG" "$PREFIX/pi/tools/role_probe.py"; do
  [ -e "$f" ] || { echo "Not found: $f (run deploy/setup_pi.sh first)" >&2; exit 2; }
done
cd "$PREFIX/pi" || exit 2

socket_path=$("$PY" -c 'import sys
from companion.config import load_config
print(load_config(sys.argv[1]).bus.socket)' "$CONFIG" 2>/dev/null)
[ -n "$socket_path" ] || { echo "Could not read the config file: $CONFIG" >&2; exit 2; }

echo "== 1. Processes and users"
for role in hub exec audit screen; do
  user="companion-$role"
  if pgrep -u "$user" -f "companion $role" >/dev/null 2>&1; then
    ok "$role: running as user $user"
  else
    bad "$role: no process running as user $user (sudo systemctl start companion.target, journalctl -u companion-$role)"
  fi
done
# 명령줄이 파이썬으로 시작하는 것만 본다 (sudo -u 나 runuser 로 다른 사용자의 것을 띄운 껍데기는 root 것이어도 괜찮다)
if pgrep -u root -f "^[^ ]*python[0-9.]* -m companion (hub|exec|audit|screen)( |$)" >/dev/null 2>&1; then
  bad "a CompAnIon process is running as root (role separation is not in effect)"
else
  ok "no CompAnIon process running as root"
fi

echo "== 2. Bus socket ($socket_path)"
if [ -S "$socket_path" ]; then
  perms=$(stat -c '%a %U %G' "$socket_path")
  if [ "$perms" = "660 companion-hub companion" ]; then ok "socket permissions $perms"; else bad "socket permissions are $perms (should be 660 companion-hub companion)"; fi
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
  expect companion-exec exec accepted
  expect companion-audit audit accepted
  expect companion-screen screen accepted
  expect companion-exec audit denied
  expect companion-exec screen denied
  expect companion-audit exec denied
  expect companion-screen exec denied
  expect companion-screen audit denied
  expect companion-exec hub denied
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
can_write companion-hub "$STATE/hub" "its own records folder"
can_write companion-audit "$STATE/audit" "its own folder"
cannot_write companion-exec "$STATE/audit" "the audit's model and baseline"
cannot_write companion-exec "$STATE/hub" "the hub's case log"
cannot_write companion-screen "$STATE/audit" "the audit's model and baseline"
cannot_write companion-audit "$STATE/hub" "the hub's case log"
cannot_write companion-hub "$STATE/audit" "the audit's model and baseline"
for f in "$STATE/audit"/*; do
  [ -e "$f" ] && cannot_write companion-exec "$f" "the audit's file $(basename "$f")"
done
for user in companion-hub companion-exec companion-audit companion-screen; do
  cannot_write "$user" "$PREFIX/pi/companion" "the program code"
  cannot_write "$user" "$CONFIG" "the config file"
done
cannot_read companion-audit "$ETC/exec.env" "the executive's keys"
cannot_read companion-screen "$ETC/exec.env" "the executive's keys"
cannot_read companion-hub "$ETC/exec.env" "the executive's keys"
cannot_read companion-exec "$ETC/audit.env" "the audit's keys"
cannot_read companion-exec "$ETC/exec.env" "its own key file (systemd reads it and hands the keys over instead)"

echo "== 5. Per-connection byte counting"
if have sysctl && acct=$(sysctl -n net.netfilter.nf_conntrack_acct 2>/dev/null); then
  if [ "$acct" = 1 ]; then ok "nf_conntrack_acct = 1"; else bad "nf_conntrack_acct = $acct (the audit cannot read traffic. See step 6 of deploy/setup_pi.sh)"; fi
else
  bad "could not read nf_conntrack_acct (the nf_conntrack module is not loaded)"
fi
if have conntrack; then ok "conntrack command found"; else bad "conntrack command not found (sudo apt install conntrack)"; fi

echo "== 6. Judge chip serial port"
judge=$("$PY" -c 'import sys
from companion.config import load_config
c = load_config(sys.argv[1]).judge
print(c.mode, c.port)' "$CONFIG" 2>/dev/null)
mode=${judge%% *}; port=${judge#* }
if [ "$mode" != serial ]; then
  bad "judge.mode is $mode (running on a stand-in, not the real judge chip)"
elif [ ! -e "$port" ]; then
  bad "$port not found (the judge chip is not plugged in or the port name is different. Check with ls /dev/serial/by-id/)"
elif as companion-hub test -r "$port" -a -w "$port"; then
  ok "the hub can open $port"
  for user in companion-exec companion-audit companion-screen; do
    if as "$user" test -w "$port" 2>/dev/null; then bad "$user can also write to the judge chip port (only the hub should)"; else ok "$user cannot write to the judge chip port"; fi
  done
else
  bad "the hub cannot open $port (check that companion-hub is in the dialout group)"
fi

echo "== 7. Hotspot channel"
want=$("$PY" -c 'import sys
from companion.config import load_config
n = load_config(sys.argv[1]).network
print(n.wifi_channel, n.iot_interface)' "$CONFIG" 2>/dev/null)
want_ch=${want%% *}; iface=${want#* }
if have iw && now_ch=$(iw dev "$iface" info 2>/dev/null | sed -n 's/.*channel \([0-9]*\) .*/\1/p') && [ -n "$now_ch" ]; then
  if [ "$now_ch" = "$want_ch" ]; then ok "$iface channel $now_ch (same as the config)"; else bad "$iface is on channel $now_ch but the config says $want_ch (the judge chip would listen on a different channel)"; fi
  if iw dev "$iface" info 2>/dev/null | grep -q "width: 20 MHz"; then ok "channel width 20MHz"; else bad "channel width is not 20MHz (the judge chip may miss some frames)"; fi
else
  skip "could not read the channel of $iface (the hotspot is not created yet, or iw is missing)"
fi

echo "== 8. Config check"
if as companion-hub "$PY" -m companion check --config "$CONFIG"; then ok "config check passed"; else bad "the config check found problems (see the text above)"; fi

echo "== 9. Comparison-experiment settings"
dropin=${DROPIN_DIR:-/run/systemd/system/companion-audit.service.d}/experiment.conf
if [ -e "$dropin" ]; then
  bad "the audit service has an experiment stand-in applied ($dropin). To undo: sudo bash $PREFIX/deploy/audit_experiment.sh off"
else
  ok "no experiment stand-in on the audit service"
fi
protection=$("$PY" -c 'import sys
from companion.config import load_config
print(load_config(sys.argv[1]).protection)' "$CONFIG" 2>/dev/null)
if [ "$protection" = separation ]; then
  ok "protection separation (product)"
else
  bad "protection is ${protection:-unknown} (a comparison-experiment condition. The product uses protection: separation)"
fi

echo
if [ "$problems" = 0 ]; then echo "No problems."; exit 0; fi
echo "Problems: $problems. Check the lines above that start with PROBLEM."
exit 1
