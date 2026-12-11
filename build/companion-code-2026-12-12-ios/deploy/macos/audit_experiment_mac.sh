#!/bin/bash
# CompAnIon experiment helper (Mac mini edition): restarts the installed audit service for a while with experiment options.
#
#   sudo bash deploy/macos/audit_experiment_mac.sh on --standin number=blind
#   sudo bash deploy/macos/audit_experiment_mac.sh on --standin number=review --standin llm_a=normal
#   sudo bash deploy/macos/audit_experiment_mac.sh on --reported-name 'device=text'  # only in the Single AI condition
#   sudo bash deploy/macos/audit_experiment_mac.sh off        # back to the product state
#   bash deploy/macos/audit_experiment_mac.sh status          # show whether experiment options are applied right now
#   Put --dry-run first to only show what would be done.
#
# 언제 쓰나: 비교 실험의 D 묶음처럼 "감사자 하나가 이미 속았다"고 가정하는 시나리오 (docs/EXPERIMENT.md).
# 라즈베리파이판의 deploy/audit_experiment.sh 와 같은 일을 맥의 launchd 로 합니다. 받는 옵션도 같습니다.
#
# 어떻게 하나: 제품의 감사 작업(/Library/LaunchDaemons/com.companion.audit.plist)을 내리고, 명령 끝에 옵션만
#   덧붙인 작업 파일을 /var/run/companion-experiment 에 두고 그것을 올립니다. 이름표가 제품 작업과 같아서
#   둘이 동시에 돌 수 없고, 사용자, 열쇠, 기록 파일은 제품과 똑같습니다. 작업 글은 파이썬이 만듭니다
#   (pi/companion/experiment/launchd.py). 틀린 옵션이면 아무것도 바꾸기 전에 멈춥니다.
#
# 안전장치: 실험 작업 파일은 root 만 만들 수 있고, /var/run 은 재부팅하면 비워지므로 끄는 것을 잊어도 다시 켜면
#   제품 상태로 돌아옵니다. 걸려 있는 동안에는 deploy/macos/check_install_mac.sh 가 "PROBLEM"으로 알려 줍니다.
#   실험이 끝나면 꼭 off 를 실행하세요.
#
# 주의: Claude 가 작성했고 실제 맥에서는 아직 돌려 보지 못했습니다.

# 맥의 /bin/bash 는 3.2 입니다. 그래서 새 문법은 쓰지 않습니다.
set -euo pipefail

PREFIX=${PREFIX:-/opt/companion}
CONFIG=${CONFIG:-/etc/companion/config.yaml}
PY=${PY:-$PREFIX/venv/bin/python}
DAEMONS=${DAEMONS:-/Library/LaunchDaemons}
EXPERIMENT_DIR=${EXPERIMENT_DIR:-/var/run/companion-experiment}
LOGDIR=${LOGDIR:-/var/log/companion}
LABEL=com.companion.audit
PRODUCT="$DAEMONS/$LABEL.plist"
EXPERIMENT="$EXPERIMENT_DIR/$LABEL.plist"

DRY=0
if [ "${1:-}" = "--dry-run" ]; then DRY=1; shift; fi
action=${1:-}
[ $# -gt 0 ] && shift

usage() { sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; }
run() {                         # 명령을 보여 주고, --dry-run 이 아니면 실행한다
  printf '   +'; printf ' %q' "$@"; printf '\n'
  if [ "$DRY" = 0 ]; then "$@"; fi
}
need_root() {
  if [ "$DRY" = 0 ] && [ "$(id -u)" != 0 ]; then
    echo "Root is required: sudo bash $0 $action ..." >&2
    exit 1
  fi
}
loaded()  { launchctl print "system/$LABEL" >/dev/null 2>&1; }
running() { launchctl print "system/$LABEL" 2>/dev/null | grep -q 'state = running'; }
wait_gone() {           # bootout 은 바로 돌아오지만 작업은 조금 뒤에 사라집니다. 사라질 때까지 기다립니다 (최대 20초)
  local n=0
  while loaded; do
    n=$((n + 1))
    if [ "$n" -gt 40 ]; then return 1; fi
    sleep 0.5
  done
  return 0
}
swap_to() {             # 지금 올라와 있는 감사 작업을 내리고, 그 파일의 작업을 올린 뒤 켜졌는지 봅니다
  local plist=$1
  if [ "$DRY" = 1 ] || loaded; then
    # bootout 은 "진행 중"이라는 오류를 내고도 내려가는 일이 있어서, 결과는 아래에서 직접 확인합니다
    run launchctl bootout "system/$LABEL" || true
  fi
  if [ "$DRY" = 0 ] && ! wait_gone; then
    echo "   Problem: the audit service did not stop within 20 seconds. Nothing else was changed." >&2
    return 1
  fi
  run launchctl enable "system/$LABEL"
  if ! run launchctl bootstrap system "$plist"; then
    echo "   Problem: launchd refused $plist." >&2
    if [ "$plist" != "$PRODUCT" ]; then
      # 감사가 꺼진 채로 두지 않습니다: 실험 파일을 치우고 제품 작업을 다시 올립니다
      rm -f "$EXPERIMENT"
      rmdir "$EXPERIMENT_DIR" 2>/dev/null || true
      if launchctl bootstrap system "$PRODUCT"; then
        echo "   The product audit was started again (no experiment options are applied)." >&2
      else
        echo "   The product audit could not be started either. Run: sudo bash $PREFIX/deploy/macos/companionctl.sh start audit" >&2
      fi
    fi
    return 1
  fi
  if [ "$DRY" = 1 ]; then return 0; fi
  sleep 3
  if running; then
    echo "   The audit service is running again."
  else
    echo "   Problem: the audit service did not start. Check with: tail -n 30 $LOGDIR/audit.log" >&2
    return 1
  fi
}

case "$action" in
  on)
    need_root
    if [ ! -x "$PY" ] || [ ! -d "$PREFIX/pi/companion" ]; then
      echo "CompAnIon is not installed in $PREFIX (run deploy/macos/setup_mac.sh first)." >&2
      exit 2
    fi
    # 옵션 검사와 글 만들기는 파이썬이 합니다. 틀린 옵션이면 여기서 멈추고 아무것도 바꾸지 않습니다
    if ! text=$(cd "$PREFIX/pi" && "$PY" -m companion experiment audit-launchd --config "$CONFIG" --base "$PRODUCT" ${1+"$@"}); then
      printf '%s\n' "$text" >&2
      exit 2
    fi
    echo "== Restarting the audit service with experiment options (this is not the product state)"
    printf '   options:'; printf ' %q' ${1+"$@"}; printf '\n'
    if [ "$DRY" = 0 ]; then
      # root 가 만드는 파일이라 주인은 root 입니다. launchd 는 root 것이 아니거나 남이 쓸 수 있는 작업 파일을 받지 않습니다
      mkdir -p "$EXPERIMENT_DIR"
      chmod 755 "$EXPERIMENT_DIR"
      ( umask 022; printf '%s\n' "$text" > "$EXPERIMENT.new" )
      chmod 644 "$EXPERIMENT.new"
      mv -f "$EXPERIMENT.new" "$EXPERIMENT"
    fi
    echo "   Writing $EXPERIMENT"
    swap_to "$EXPERIMENT"
    echo "   Undo this when you finish: sudo bash $0 off"
    ;;
  off)
    need_root
    echo "== Returning the audit service to the product state"
    if [ -e "$EXPERIMENT" ]; then
      run rm -f "$EXPERIMENT"
      if [ "$DRY" = 0 ]; then rmdir "$EXPERIMENT_DIR" 2>/dev/null || true; fi
    else
      echo "   No experiment options are applied (the audit is restarted anyway)."
    fi
    if [ "$DRY" = 0 ] && [ ! -f "$PRODUCT" ]; then
      echo "   Problem: $PRODUCT not found (run deploy/macos/setup_mac.sh again)." >&2
      exit 1
    fi
    swap_to "$PRODUCT"
    ;;
  status)
    if [ -e "$EXPERIMENT" ]; then
      echo "Experiment options are applied (this is not the product state): $EXPERIMENT"
      what=""
      if [ -x "$PY" ]; then
        # 못 읽으면 (폴더가 없거나 파일이 깨졌으면) 빈 글로 두고 아래에서 unknown 이라고 보여 줍니다
        if ! what=$(cd "$PREFIX/pi" 2>/dev/null && "$PY" -m companion experiment audit-launchd --show "$EXPERIMENT" 2>/dev/null); then
          what=""
        fi
      fi
      echo "   | ${what:-unknown}"
      echo "To undo: sudo bash $0 off"
    else
      echo "No experiment options (product state)."
    fi
    if command -v launchctl >/dev/null 2>&1; then
      if running; then state=running; elif loaded; then state="loaded, not running"; else state="not loaded"; fi
      echo "Audit service: $state"
    fi
    ;;
  -h|--help|"")
    usage
    [ -n "$action" ] || exit 2
    ;;
  *)
    echo "Unknown command: $action (on, off, status)" >&2
    usage >&2
    exit 2
    ;;
esac
