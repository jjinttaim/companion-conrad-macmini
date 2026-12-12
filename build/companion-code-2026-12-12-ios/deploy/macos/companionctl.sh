#!/bin/bash
# CompAnIon Mac mini edition: start, stop and look at the five services (launchd).
#
#   sudo bash deploy/macos/companionctl.sh start            # all five, the hub first
#   sudo bash deploy/macos/companionctl.sh stop             # all five (they come back at the next restart of the Mac)
#   sudo bash deploy/macos/companionctl.sh restart          # all five
#   sudo bash deploy/macos/companionctl.sh restart audit    # one of hub, exec, audit, screen, app (start and stop take a role too)
#   bash deploy/macos/companionctl.sh status                # which are loaded and running, and as which user
#   bash deploy/macos/companionctl.sh logs audit            # follow that service's log (Ctrl+C to stop)
#   sudo bash deploy/macos/companionctl.sh app-code         # the code that connects the Mac app (CompAnIon.app)
#   sudo bash deploy/macos/companionctl.sh app-code --new   # a new code: every connected app has to connect again
#   sudo bash deploy/macos/companionctl.sh set-key          # paste the executive's Anthropic key (hidden), checked, saved, exec restarted
#   sudo bash deploy/macos/companionctl.sh phone-qr         # QR and code that connect the iPhone app (same code as app-code)
#   sudo bash deploy/macos/companionctl.sh voice-model      # fetch the reply voice (Supertonic 3, about 400 MB, once), app restarted
#   Put --dry-run first to only show what would be done.
#
# 라즈베리파이판의 systemctl start/stop/status companion.target 과 journalctl -u 에 해당합니다.
# 작업 파일은 /Library/LaunchDaemons/com.companion.<역할>.plist 이고 deploy/macos/setup_mac.sh 가 넣어 둡니다.
# 감사에 실험 옵션이 걸려 있으면(deploy/macos/audit_experiment_mac.sh on) 감사는 그 옵션과 함께 켜지고, 그렇다고 알려 줍니다.
# stop 은 재부팅 전까지만 유효합니다. 맥이 다시 켜지면 launchd 가 다섯 서비스를 다시 올립니다.
# app-code 는 앱 창구만 읽을 수 있는 폴더의 연결 코드를 그 숨은 사용자(_companion_app)로 읽어 보여 줍니다.
# phone-qr 은 app-code 와 같은 코드를 iPhone 앱이 찍을 QR 로 보여 줍니다. 폰이 집 와이파이에서 닿는 주소는
# IoT 공유기의 윗단 망 주소(wan_ip)라서, 공유기에 물어 그 주소를 QR 에 넣습니다. 주소를 직접 줄 수도 있습니다(phone-qr 주소).
# set-key 는 키를 화면에 보이지 않게 받아(붙여 넣기, 또는 pbpaste | sudo bash ... set-key) Anthropic 에 한 번 물어 확인하고,
# /etc/companion/exec.env 의 ANTHROPIC_API_KEY 줄만 바꾼 뒤(다른 줄과 권한은 그대로) 행정만 다시 켭니다.
# 키는 명령줄 인자로 넘기지 않습니다(ps 와 셸 기록에 남지 않게). 파이썬에는 표준 입력으로 넘깁니다.
# voice-model 은 대답 목소리 모델을 정해 둔 판으로 받아 파일마다 SHA 를 확인하고 /var/lib/companion/voice 에 둡니다.
# root 것이고 다른 사용자는 읽기만 합니다(앱 창구가 모델을 바꿀 수 없게). 받은 뒤 앱 창구만 다시 켭니다.
#
# 주의: Claude 가 작성했고 실제 맥에서는 아직 돌려 보지 못했습니다.

# 맥의 /bin/bash 는 3.2 입니다. 그래서 새 문법은 쓰지 않습니다.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DAEMONS=${DAEMONS:-/Library/LaunchDaemons}
LOGDIR=${LOGDIR:-/var/log/companion}
STATE=${STATE:-/var/lib/companion}
SOCKET=${SOCKET:-$STATE/run/bus.sock}
PREFIX=${PREFIX:-/opt/companion}
CONFIG=${CONFIG:-/etc/companion/config.yaml}
EXPERIMENT_PLIST=${EXPERIMENT_PLIST:-/var/run/companion-experiment/com.companion.audit.plist}
EXEC_ENV=${EXEC_ENV:-$(dirname "$CONFIG")/exec.env}     # 키 파일: 설정 파일과 같은 폴더
START_ORDER="hub audit exec screen app"     # 허브가 먼저: 나머지는 허브의 소켓에 붙습니다
STOP_ORDER="app screen exec audit hub"

DRY=0
if [ "${1:-}" = "--dry-run" ]; then DRY=1; shift; fi
action=${1:-}
role=${2:-}

usage() { sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; }
note() { printf '   %s\n' "$*"; }
fail() { printf 'Problem: %s\n' "$*" >&2; exit 1; }
run()  {                        # 명령을 보여 주고, --dry-run 이 아니면 실행한다
  printf '   +'; printf ' %q' "$@"; printf '\n'
  if [ "$DRY" = 0 ]; then "$@"; fi
}
need_root() {
  if [ "$DRY" = 0 ] && [ "$(id -u)" != 0 ]; then
    echo "Root is required: sudo bash $0 $action $role" >&2
    exit 1
  fi
}
check_role() {
  case "$1" in hub|exec|audit|screen|app) ;; *) echo "Unknown service: $1 (hub, exec, audit, screen, app)" >&2; exit 2 ;; esac
}
label()  { echo "com.companion.$1"; }
loaded() { launchctl print "system/$(label "$1")" >/dev/null 2>&1; }
plist_for() {           # 그 역할을 올릴 때 쓰는 작업 파일. 감사에 실험 옵션이 걸려 있으면 그 파일
  if [ "$1" = audit ] && [ -e "$EXPERIMENT_PLIST" ]; then
    echo "$EXPERIMENT_PLIST"
  else
    echo "$DAEMONS/$(label "$1").plist"
  fi
}
wait_gone() {           # bootout 은 바로 돌아오지만 작업은 조금 뒤에 사라집니다. 사라질 때까지 기다립니다 (최대 20초)
  local n=0
  while loaded "$1"; do
    n=$((n + 1))
    if [ "$n" -gt 40 ]; then return 1; fi
    sleep 0.5
  done
  return 0
}
wait_socket() {         # 허브가 소켓을 열 때까지 (최대 10초)
  local n=0
  while [ ! -S "$SOCKET" ]; do
    n=$((n + 1))
    if [ "$n" -gt 20 ]; then return 1; fi
    sleep 0.5
  done
  return 0
}

start_one() {
  local name=$1 plist
  plist=$(plist_for "$name")
  if [ "$DRY" = 0 ] && [ ! -f "$plist" ]; then
    fail "$plist not found (run deploy/macos/setup_mac.sh first)"
  fi
  if [ "$plist" = "$EXPERIMENT_PLIST" ]; then
    note "audit: experiment options are applied, so it starts with them (this is not the product state)."
    note "       Back to the product state: sudo bash $HERE/audit_experiment_mac.sh off"
  fi
  if [ "$DRY" = 0 ] && loaded "$name"; then
    note "$name: already loaded (launchd keeps it running)"
    return 0
  fi
  run launchctl enable "system/$(label "$name")"
  if ! run launchctl bootstrap system "$plist"; then
    fail "launchd refused $plist. The file must belong to root and must not be writable by others. Check: plutil -lint $plist"
  fi
}

stop_one() {
  local name=$1
  if [ "$DRY" = 0 ] && ! loaded "$name"; then
    note "$name: not loaded"
    return 0
  fi
  # bootout 은 "진행 중"이라는 오류를 내고도 내려가는 일이 있어서, 결과는 아래에서 직접 확인합니다
  run launchctl bootout "system/$(label "$name")" || true
  if [ "$DRY" = 0 ] && ! wait_gone "$name"; then
    fail "$name did not stop within 20 seconds"
  fi
}

status_one() {
  local name=$1 info state pid who
  info=$(launchctl print "system/$(label "$name")" 2>/dev/null || true)
  if [ -z "$info" ]; then
    printf '   %-7s not loaded\n' "$name"
    return 0
  fi
  state=$(printf '%s\n' "$info" | sed -n 's/^[[:space:]]*state = //p' | head -n 1)
  pid=$(printf '%s\n' "$info" | sed -n 's/^[[:space:]]*pid = //p' | head -n 1)
  who=""
  if [ -n "$pid" ]; then who=$(ps -o user= -p "$pid" 2>/dev/null | tr -d ' ' || true); fi
  printf '   %-7s %s%s%s\n' "$name" "${state:-loaded}" "${pid:+, pid $pid}" "${who:+, user $who}"
}

status_all() {
  local name
  for name in $START_ORDER; do status_one "$name"; done
  if [ -e "$EXPERIMENT_PLIST" ]; then
    echo "Note: experiment options are applied to the audit (this is not the product state)."
    echo "      To undo: sudo bash $HERE/audit_experiment_mac.sh off"
  fi
}

if [ -n "$role" ] && [ "$action" != logs ] && [ "$action" != app-code ] && [ "$action" != set-key ] \
    && [ "$action" != phone-qr ] && [ "$action" != voice-model ]; then check_role "$role"; fi
case "$action" in
  start)
    need_root
    if [ -n "$role" ]; then
      start_one "$role"
    else
      for name in $START_ORDER; do
        start_one "$name"
        if [ "$name" = hub ] && [ "$DRY" = 0 ] && ! wait_socket; then
          note "the hub's socket ($SOCKET) did not appear within 10 seconds. Look at: bash $0 logs hub"
        fi
      done
    fi
    if [ "$DRY" = 0 ]; then sleep 2; status_all; fi
    ;;
  stop)
    need_root
    if [ -n "$role" ]; then
      stop_one "$role"
    else
      for name in $STOP_ORDER; do stop_one "$name"; done
    fi
    if [ "$DRY" = 0 ]; then note "stopped. They start again at the next restart of the Mac, or with: sudo bash $0 start"; fi
    ;;
  restart)
    need_root
    # 내렸다가 다시 올립니다. 그래야 고친 작업 파일과 실험 옵션의 유무가 그대로 반영됩니다
    if [ -n "$role" ]; then
      stop_one "$role"
      start_one "$role"
    else
      for name in $STOP_ORDER; do stop_one "$name"; done
      for name in $START_ORDER; do
        start_one "$name"
        if [ "$name" = hub ] && [ "$DRY" = 0 ] && ! wait_socket; then
          note "the hub's socket ($SOCKET) did not appear within 10 seconds. Look at: bash $0 logs hub"
        fi
      done
    fi
    if [ "$DRY" = 0 ]; then sleep 2; status_all; fi
    ;;
  status)
    if ! command -v launchctl >/dev/null 2>&1; then fail "launchctl not found (this script is for macOS)"; fi
    status_all
    ;;
  logs)
    if [ -z "$role" ]; then echo "logs takes a service: hub, exec, audit, screen or app" >&2; exit 2; fi
    check_role "$role"
    file="$LOGDIR/$role.log"
    if [ ! -r "$file" ]; then fail "cannot read $file (try with sudo, or run deploy/macos/setup_mac.sh first)"; fi
    exec tail -n 40 -f "$file"
    ;;
  app-code)
    need_root
    case "$role" in
      ""|--new) ;;
      *) echo "app-code takes only --new (got: $role)" >&2; exit 2 ;;
    esac
    if [ "$DRY" = 0 ] && [ ! -x "$PREFIX/venv/bin/python" ]; then
      fail "$PREFIX/venv/bin/python not found (run deploy/macos/setup_mac.sh first)"
    fi
    # 연결 코드는 /var/lib/companion/app 에 있고 그 폴더는 앱 창구만 엽니다. 그래서 그 사용자로 읽습니다.
    # 앱 서비스는 코드 파일이 바뀌면 다시 읽으므로, --new 뒤에 서비스를 다시 켤 필요는 없습니다
    cd "$PREFIX/pi" 2>/dev/null || [ "$DRY" = 1 ] || fail "$PREFIX/pi not found (run deploy/macos/setup_mac.sh first)"
    if [ -n "$role" ]; then
      run sudo -u _companion_app "$PREFIX/venv/bin/python" -m companion app-code --config "$CONFIG" --new
    else
      run sudo -u _companion_app "$PREFIX/venv/bin/python" -m companion app-code --config "$CONFIG"
    fi
    ;;
  phone-qr)
    need_root
    case "$role" in
      ""|*[!0-9.]*) [ -z "$role" ] || { echo "phone-qr takes one IPv4 address or nothing (got: $role)" >&2; exit 2; } ;;
    esac
    if [ "$DRY" = 0 ] && [ ! -x "$PREFIX/venv/bin/python" ]; then
      fail "$PREFIX/venv/bin/python not found (run deploy/macos/setup_mac.sh first)"
    fi
    addr=$role
    if [ -z "$addr" ] && [ "$DRY" = 0 ]; then
      # 폰은 집 와이파이(공유기의 윗단 망)에 있으므로, 공유기가 윗단 망에서 받은 주소로 와야 합니다
      addr=$(bash "$(dirname "$HERE")/router/router_ctl.sh" status 2>/dev/null | sed -n 's/^ *wan_ip=\([0-9.]*\)$/\1/p' | head -n 1) || addr=""
      if [ -z "$addr" ]; then
        note "could not ask the router for its address on the home network. Give it yourself: sudo bash $0 phone-qr ADDRESS"
      fi
    fi
    cd "$PREFIX/pi" 2>/dev/null || [ "$DRY" = 1 ] || fail "$PREFIX/pi not found (run deploy/macos/setup_mac.sh first)"
    if [ -n "$addr" ]; then
      run sudo -u _companion_app "$PREFIX/venv/bin/python" -m companion phone-code --config "$CONFIG" --address "$addr"
    else
      run sudo -u _companion_app "$PREFIX/venv/bin/python" -m companion phone-code --config "$CONFIG"
    fi
    echo "The phone reaches the Mac mini only if the router passes the iPhone port in: sudo bash $(dirname "$HERE")/router/router_ctl.sh phone-port on"
    ;;
  set-key)
    need_root
    if [ -n "$role" ]; then echo "set-key takes no options; it asks for the key (got: $role)" >&2; exit 2; fi
    py="$PREFIX/venv/bin/python"
    if [ "$DRY" = 1 ]; then
      note "would ask for the key (hidden), check it with Anthropic, write ANTHROPIC_API_KEY in $EXEC_ENV and restart exec"
      exit 0
    fi
    [ -x "$py" ] || fail "$py not found (run deploy/macos/setup_mac.sh first)"
    cd "$PREFIX/pi" 2>/dev/null || fail "$PREFIX/pi not found (run deploy/macos/setup_mac.sh first)"
    key=""
    if [ -t 0 ]; then
      echo "Get a key at console.anthropic.com > API keys, copy it, and paste it here."
      printf 'Anthropic API key (nothing shows while you paste), then Enter: '
      IFS= read -r -s key || true
      printf '\n'
    else
      IFS= read -r key || true          # 예: pbpaste | sudo bash companionctl.sh set-key
    fi
    [ -n "$key" ] || fail "no key was given"
    echo "Checking the key with Anthropic..."
    set +e
    printf '%s\n' "$key" | "$py" -m companion api-key check
    rc=$?
    set -e
    case "$rc" in
      0) ;;
      4)
        if [ -t 0 ]; then
          printf 'Save it anyway? [y/N] '
          IFS= read -r ans || true
          case "$ans" in y|Y|yes) ;; *) key=""; fail "not saved" ;; esac
        else
          key=""; fail "not saved (could not check the key)"
        fi
        ;;
      *) key=""; fail "not saved" ;;
    esac
    printf '%s\n' "$key" | "$py" -m companion api-key save --env-file "$EXEC_ENV" --config "$CONFIG"
    key=""
    run chown _companion_exec:wheel "$EXEC_ENV"
    run chmod 400 "$EXEC_ENV"
    note "restarting the executive so it reads the new key"
    stop_one exec
    start_one exec
    sleep 3
    if [ -r "$LOGDIR/exec.log" ]; then grep "executive up" "$LOGDIR/exec.log" | tail -n 1 | sed 's/^/   /' || true; fi
    echo "Done. Say something to CompAnIon; if the executive cannot use the key, the app and the screen show it."
    ;;
  voice-model)
    need_root
    if [ -n "$role" ]; then echo "voice-model takes no options (got: $role)" >&2; exit 2; fi
    py="$PREFIX/venv/bin/python"
    voice="$STATE/voice/supertonic-3"
    if [ "$DRY" = 0 ]; then
      [ -x "$py" ] || fail "$py not found (run deploy/macos/setup_mac.sh first)"
      cd "$PREFIX/pi" 2>/dev/null || fail "$PREFIX/pi not found (run deploy/macos/setup_mac.sh first)"
    fi
    run install -d -o root -g wheel -m 755 "$STATE/voice"
    run "$py" -m companion voice-model fetch --dir "$voice"
    run chmod -R a+rX,go-w "$voice"
    note "restarting the app gateway so it reads the voice model"
    stop_one app
    start_one app
    echo "Done. Speak to CompAnIon from the iPhone; the reply is read with the new voice (Preferences > Voice shows it)."
    ;;
  -h|--help|"")
    usage
    [ -n "$action" ] || exit 2
    ;;
  *)
    echo "Unknown command: $action (start, stop, restart, status, logs, app-code, set-key, phone-qr, voice-model)" >&2
    usage >&2
    exit 2
    ;;
esac
