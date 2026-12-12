#!/bin/bash
# CompAnIon Mac mini edition: setup script (macOS 15 or later, written for the M4 Mac mini).
#
#   sudo bash deploy/macos/setup_mac.sh --dry-run            # only show what would be done (changes nothing)
#   sudo bash deploy/macos/setup_mac.sh                      # install
#   sudo bash deploy/macos/setup_mac.sh --skip-packages      # no internet: skip pip
#   sudo bash deploy/macos/setup_mac.sh --allow-router-lan   # only if the services cannot reach the router (deploy/macos/README.md section 9)
#   sudo bash deploy/macos/setup_mac.sh --uninstall          # stop and unregister the services, and show how to remove the rest
#
# What it does
#   1. Finds Python 3.11 or later (the python3 that macOS ships is 3.9, which is too old)
#   2. Creates a hidden macOS user for each role (_companion_hub, _exec, _audit, _screen, _app) and the group companion
#   3. Copies the code to /opt/companion and creates a Python virtual environment
#   4. Creates the folders: /etc/companion (config, keys), /var/lib/companion (records per role, bus socket),
#      /var/log/companion (one log file per role)
#   5. Creates the installed config (/etc/companion/config.yaml) and the two secret files (left alone if they already exist)
#   6. Registers the five launchd services (it does not start them: start them yourself after editing the config)
#
# Safe to run more than once. Existing config files, secret files, users and keys are not overwritten.
# What it does not do: set up the IoT router (deploy/router/setup_router.sh, run it after this script),
#                      install Home Assistant or Ollama (deploy/macos/README.md), flash the judge chip firmware
#                      (firmware/README.md), or start the services.
#
# Caution: Claude wrote this script and it has not been run on a real Mac yet.
#          Read through a --dry-run first, and if an error appears, pass the message on exactly as shown.

# 맥의 /bin/bash 는 3.2 입니다. 그래서 새 문법(연관 배열, ${v,,}, mapfile 등)은 쓰지 않습니다.
set -euo pipefail

# 아래 다섯 폴더는 시험할 때만 바꿉니다. launchd 작업 파일(deploy/macos/launchd)에는 이 경로가 그대로 적혀 있습니다.
PREFIX=${PREFIX:-/opt/companion}
ETC=${ETC:-/etc/companion}
STATE=${STATE:-/var/lib/companion}
LOGDIR=${LOGDIR:-/var/log/companion}
DAEMONS=${DAEMONS:-/Library/LaunchDaemons}
EXPERIMENT_PLIST=${EXPERIMENT_PLIST:-/var/run/companion-experiment/com.companion.audit.plist}
GROUP=companion
ROLES="hub exec audit screen app"
FIRST_ID=${FIRST_ID:-7600}                  # 사용자와 그룹 번호를 찾기 시작하는 곳 (애플이 쓰는 500 아래를 피합니다)
ROUTER_LAN=${ROUTER_LAN:-192.168.8.0/24}    # --allow-router-lan 이 풀어 주는 범위 (공유기의 LAN)
LOCALNET_DOMAIN=com.apple.network.local-network
LOCALNET_KEY=AllowedEthernetLocalNetworkAddresses

ALL_ARGS=${*:-}
DRY=0
PACKAGES=1
ALLOW_LAN=0
UNINSTALL=0
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --skip-packages) PACKAGES=0 ;;          # 인터넷이 없을 때: pip 를 건너뜁니다
    --allow-router-lan) ALLOW_LAN=1 ;;
    --uninstall) UNINSTALL=1 ;;
    -h|--help) sed -n '2,25p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1 (--dry-run, --skip-packages, --allow-router-lan, --uninstall)" >&2; exit 2 ;;
  esac
  shift
done

SRC=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
OPERATOR=${SUDO_USER:-}
if [ "$OPERATOR" = root ]; then OPERATOR=""; fi
if [ -z "$OPERATOR" ] && [ "$(id -u)" != 0 ]; then OPERATOR=$(id -un); fi     # sudo 없이 --dry-run 만 볼 때

say()  { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
fail() { printf 'Problem: %s\n' "$*" >&2; exit 1; }
run()  {                        # 명령을 보여 주고, --dry-run 이 아니면 실행한다
  printf '   +'; printf ' %q' "$@"; printf '\n'
  if [ "$DRY" = 0 ]; then "$@"; fi
}
have() { command -v "$1" >/dev/null 2>&1; }

if [ "$DRY" = 0 ] && [ "$(id -u)" != 0 ]; then
  echo "Root is required: sudo bash $0 $ALL_ARGS" >&2
  exit 1
fi
if [ ! -f "$SRC/pi/config.example.yaml" ] || [ ! -d "$SRC/deploy/macos/launchd" ]; then
  echo "Run this script from deploy/macos inside the CompAnIon folder (found: $SRC)" >&2
  exit 1
fi
case "$PREFIX" in /?*) ;; *) fail "PREFIX must be a full path (got: $PREFIX)" ;; esac
OS=$(uname -s)
if [ "$OS" != Darwin ]; then
  if [ "$DRY" = 0 ]; then
    fail "this script is for macOS (this is $OS). On a Raspberry Pi use deploy/setup_pi.sh"
  fi
  echo "(this is $OS, not macOS: the commands below are what would run on the Mac mini)"
fi
if [ "$DRY" = 1 ]; then echo "(--dry-run: the commands below are only shown, not run)"; fi

# ---------------------------------------------------------------------------
if [ "$UNINSTALL" = 1 ]; then
  say "Stopping and unregistering the services"
  for role in app screen exec audit hub; do
    label="com.companion.$role"
    if have launchctl && launchctl print "system/$label" >/dev/null 2>&1; then
      run launchctl bootout "system/$label" || note "could not stop $label (it may already be stopped)"
    fi
    run rm -f "$DAEMONS/$label.plist"
  done
  run rm -f "$EXPERIMENT_PLIST"
  say "Left in place on purpose. Delete by hand what you no longer need"
  cat <<EOF
   Router settings:  sudo bash $SRC/deploy/router/router_ctl.sh remove      (do this before deleting the keys)
   Code:             sudo rm -rf $PREFIX
   Config and keys:  sudo rm -rf $ETC          (API keys and router keys are gone for good)
   Records:          sudo rm -rf $STATE        (case log, the audit's model and baseline, the app's history)
   Logs:             sudo rm -rf $LOGDIR
   Users:            sudo dscl . -delete /Users/_companion_hub     (and _companion_exec, _companion_audit, _companion_screen, _companion_app)
   Group:            sudo dscl . -delete /Groups/$GROUP
   Screen autostart: launchctl bootout gui/\$(id -u)/com.companion.kiosk ; rm ~/Library/LaunchAgents/com.companion.kiosk.plist
   Local network exception (only if you used --allow-router-lan):
                     sudo defaults delete $LOCALNET_DOMAIN $LOCALNET_KEY     (then restart the Mac)
EOF
  exit 0
fi

# ---------------------------------------------------------------------------
say "1. Python (3.11 or later)"
python_ok() {           # 그 파이썬이 3.11 이상인가
  [ -x "$1" ] && "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1
}
find_python() {
  local candidate version found
  if [ -n "${COMPANION_PYTHON:-}" ]; then
    if python_ok "$COMPANION_PYTHON"; then echo "$COMPANION_PYTHON"; fi
    return 0
  fi
  # python.org 설치본(파일 주인이 root)을 먼저, 그다음 Homebrew 를 봅니다. 시험해 본 버전(3.13, 3.12, 3.11)이 먼저입니다.
  for version in 3.13 3.12 3.11 3.14 3.15; do
    for candidate in "/Library/Frameworks/Python.framework/Versions/$version/bin/python3" \
                     "/opt/homebrew/bin/python$version" "/usr/local/bin/python$version"; do
      if python_ok "$candidate"; then echo "$candidate"; return 0; fi
    done
  done
  for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if python_ok "$candidate"; then echo "$candidate"; return 0; fi
  done
  # /usr/bin/python3 는 보지 않습니다: 3.9 이고, 개발 도구가 없으면 설치 창을 띄웁니다
  found=$(command -v python3 2>/dev/null || true)
  if [ -n "$found" ] && [ "$found" != /usr/bin/python3 ] && python_ok "$found"; then echo "$found"; fi
  return 0
}
PYTHON=$(find_python)
if [ -z "$PYTHON" ]; then
  if [ -n "${COMPANION_PYTHON:-}" ]; then
    fail "COMPANION_PYTHON ($COMPANION_PYTHON) is not Python 3.11 or later"
  fi
  if [ "$DRY" = 0 ]; then
    cat >&2 <<EOF
Problem: Python 3.11 or later was not found.
   Install one of these and run this script again:
     python.org installer (recommended: its files belong to root)   https://www.python.org/downloads/macos/
     Homebrew                                                       brew install python@3.13
   If it is installed somewhere else:  sudo COMPANION_PYTHON=/full/path/to/python3 bash $0 $ALL_ARGS
EOF
    exit 1
  fi
  PYTHON=python3
  note "Python 3.11 or later was not found here. The real run stops at this step until one is installed."
else
  note "using $PYTHON ($("$PYTHON" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))'))"
  # 서비스들은 이 파이썬으로 돕니다. 파일 주인이 root 가 아니면(Homebrew), 그 계정으로 도는 프로그램이 파이썬을 바꿔치울 수 있습니다
  owner=$("$PYTHON" -c 'import os, pwd, sys
print(pwd.getpwuid(os.stat(os.path.realpath(sys.executable)).st_uid).pw_name)' 2>/dev/null || true)
  if [ -n "$owner" ] && [ "$owner" != root ]; then
    note "Note: this Python belongs to the account '$owner', not to root (Homebrew installs it that way)."
    note "      A program running as '$owner' could replace it. For the product, prefer the python.org installer"
    note "      (deploy/macos/README.md section 10)."
  fi
fi

# ---------------------------------------------------------------------------
say "2. Users and group (a hidden macOS user for each role)"
attr() {                # 디렉터리 서비스의 값 하나 (없으면 빈 글): 경로, 이름
  { dscl . -read "$1" "$2" 2>/dev/null || true; } | sed -e "1s/^$2://" | tr '\n' ' ' | sed -e 's/^ *//' -e 's/ *$//'
}
number_of() {           # 값이 숫자일 때만 돌려줍니다 (만들다 만 계정은 번호가 없습니다)
  local value
  value=$(attr "$1" "$2")
  case "$value" in ''|*[!0-9]*) echo "" ;; *) echo "$value" ;; esac
}
TAKEN=""                # 이번 실행에서 이미 나눠 준 번호 (--dry-run 에서는 실제로 만들지 않으므로 따로 적어 둡니다)
next_free_id() {        # 사용자 번호로도 그룹 번호로도 쓰이지 않는 첫 번호
  local id=$FIRST_ID used
  used=$({ dscl . -list /Users UniqueID 2>/dev/null || true; dscl . -list /Groups PrimaryGroupID 2>/dev/null || true; } | awk '{ print $NF }')
  while printf '%s\n%s\n' "$used" "$TAKEN" | grep -qx "$id"; do id=$((id + 1)); done
  echo "$id"
}
set_attr() {            # 값이 다를 때만 고칩니다: 경로, 이름, 값
  if [ "$(attr "$1" "$2")" != "$3" ]; then run dscl . -create "$1" "$2" "$3"; fi
}

gid=$(number_of "/Groups/$GROUP" PrimaryGroupID)
if [ -n "$gid" ]; then
  note "group $GROUP: already exists (id $gid)"
else
  gid=$(next_free_id)
  TAKEN="$TAKEN
$gid"
  run dscl . -create "/Groups/$GROUP"
  run dscl . -create "/Groups/$GROUP" PrimaryGroupID "$gid"
fi
set_attr "/Groups/$GROUP" RealName "CompAnIon services"
set_attr "/Groups/$GROUP" Password "*"

for role in $ROLES; do
  user="_companion_$role"
  uid=$(number_of "/Users/$user" UniqueID)
  if [ -n "$uid" ]; then
    note "user $user: already exists (id $uid)"
  else
    uid=$(next_free_id)
    TAKEN="$TAKEN
$uid"
    run dscl . -create "/Users/$user"
    run dscl . -create "/Users/$user" UniqueID "$uid"
  fi
  # 로그인할 수 없는 계정: 셸 없음, 홈 폴더 없음, 암호 없음(*), 로그인 화면과 설정 앱에 보이지 않음
  set_attr "/Users/$user" PrimaryGroupID "$gid"
  set_attr "/Users/$user" UserShell /usr/bin/false
  set_attr "/Users/$user" NFSHomeDirectory /var/empty
  set_attr "/Users/$user" RealName "CompAnIon $role"
  set_attr "/Users/$user" Password "*"
  set_attr "/Users/$user" IsHidden 1
done
if have dscacheutil; then run dscacheutil -flushcache || true; fi
if [ -n "$OPERATOR" ]; then
  if have dseditgroup && dseditgroup -o checkmember -m "$OPERATOR" "$GROUP" >/dev/null 2>&1; then
    note "$OPERATOR: already in the group $GROUP"
  else
    run dseditgroup -o edit -a "$OPERATOR" -t user "$GROUP"      # say, monitor, 실험 실행기를 쓰는 사람
    note "$OPERATOR: open a new Terminal window (or log out and in) if a tool says permission denied."
  fi
else
  note "Could not tell who ran sudo, so no tool user was set. Add one to bus.users in the config yourself."
fi

# ---------------------------------------------------------------------------
say "3. Code and Python virtual environment ($PREFIX)"
run install -d -o root -g wheel -m 755 "$PREFIX"
if [ "$SRC" = "$(cd "$PREFIX" 2>/dev/null && pwd -P || echo "$PREFIX")" ]; then
  note "this script is running from the installed copy, so the code is not copied again"
else
  for part in pi firmware deploy docs; do
    if [ -d "$SRC/$part" ]; then
      run rm -rf "$PREFIX/$part"
      run cp -R "$SRC/$part" "$PREFIX/$part"
    fi
  done
  if [ -f "$SRC/README.md" ]; then run install -m 644 "$SRC/README.md" "$PREFIX/README.md"; fi
fi
# 시험 찌꺼기와 Finder 가 남긴 파일은 가져가지 않는다. 코드는 root 것이라 서비스들이 고칠 수 없다
run find "$PREFIX" -depth \( -name __pycache__ -o -name .pytest_cache -o -name .DS_Store \) -exec rm -rf {} +
if [ ! -x "$PREFIX/venv/bin/python" ]; then
  run "$PYTHON" -m venv "$PREFIX/venv"
fi
# 서비스 사용자들은 이 폴더에 쓸 수 없으므로, 파이썬이 빨리 뜨도록 여기서 미리 번역해 둔다 (실패해도 동작에는 지장 없음)
run "$PREFIX/venv/bin/python" -m compileall -q "$PREFIX/pi/companion" || note "Could not precompile (this does not affect operation)."
if [ "$PACKAGES" = 1 ]; then
  run "$PREFIX/venv/bin/python" -m pip install --upgrade pip
  run "$PREFIX/venv/bin/python" -m pip install -r "$PREFIX/pi/requirements.txt"
else
  note "pip install skipped (--skip-packages). Later: sudo $PREFIX/venv/bin/python -m pip install -r $PREFIX/pi/requirements.txt"
fi
run chown -R root:wheel "$PREFIX"
run chmod -R go-w "$PREFIX"
# 인터넷에서 내려받은 폴더에 붙는 표시를 뗍니다 (붙어 있지 않으면 아무 일도 없습니다)
if have xattr; then run xattr -dr com.apple.quarantine "$PREFIX" || true; fi

# ---------------------------------------------------------------------------
say "4. Folders (config, records per role, logs)"
run install -d -o root -g "$GROUP" -m 750 "$ETC"
run install -d -o root -g "$GROUP" -m 750 "$ETC/keys"                    # 공유기 열쇠 (deploy/router/setup_router.sh 가 채움)
run install -d -o root -g "$GROUP" -m 750 "$STATE"
run install -d -o _companion_hub -g "$GROUP" -m 750 "$STATE/hub"         # 사건 기록, 판사 칩 공개키: 허브만 씀
run install -d -o _companion_audit -g "$GROUP" -m 750 "$STATE/audit"     # 모델, 평소 기준: 감사만 씀
run install -d -o _companion_hub -g "$GROUP" -m 750 "$STATE/run"         # 버스 소켓: 허브가 만들고 그룹 companion 만 들어옴
run install -d -o _companion_app -g "$GROUP" -m 700 "$STATE/app"         # 맥 앱 창구의 대화 기록, 연결 코드: 앱 창구만 읽고 씀
run install -d -o _companion_exec -g "$GROUP" -m 700 "$STATE/exec"       # 앱의 "AI 연결"로 받은 OpenRouter 키: 행정만 읽고 씀
run install -d -o root -g admin -m 755 "$LOGDIR"
for role in $ROLES; do
  # launchd 는 기록 파일을 그 역할의 사용자로 엽니다. 그래서 역할마다 자기 파일을 미리 만들어 줍니다
  # (폴더는 root 것이라 다른 역할의 기록을 지우거나 새 파일을 만들 수 없습니다)
  run touch "$LOGDIR/$role.log"
  run chown "_companion_$role:admin" "$LOGDIR/$role.log"
  run chmod 640 "$LOGDIR/$role.log"
done

# ---------------------------------------------------------------------------
say "5. Config and secret files ($ETC)"
if [ ! -e "$ETC/config.yaml" ]; then
  run "$PYTHON" "$SRC/deploy/macos/make_mac_config.py" "$SRC/pi/config.example.yaml" "$ETC/config.yaml" --operator "$OPERATOR"
  run chown "root:$GROUP" "$ETC/config.yaml"
  run chmod 640 "$ETC/config.yaml"
else
  note "$ETC/config.yaml: already exists, left as it is"
fi
for name in exec audit; do
  # launchd 에는 "파일에서 환경 변수 읽기"가 없어서, 그 역할의 프로그램이 직접 읽습니다 (COMPANION_ENV_FILE).
  # 그래서 주인이 그 역할이고 그 역할만 읽습니다 (라즈베리파이판에서는 root 것이고 systemd 가 건네줍니다)
  if [ ! -e "$ETC/$name.env" ]; then
    run install -o "_companion_$name" -g wheel -m 400 "$SRC/deploy/macos/$name.env.example" "$ETC/$name.env"
  else
    note "$ETC/$name.env: already exists, left as it is"
  fi
done

# ---------------------------------------------------------------------------
say "6. Registering the launchd services (not started)"
for role in $ROLES; do
  label="com.companion.$role"
  plist="$SRC/deploy/macos/launchd/$label.plist"
  if have plutil; then run plutil -lint -s "$plist"; fi
  run install -o root -g wheel -m 644 "$plist" "$DAEMONS/$label.plist"
done
note "They start by themselves from the next restart of the Mac. To start them now, see step 7 below."
note "If they were already running, they keep running the old code until: sudo bash $PREFIX/deploy/macos/companionctl.sh restart"

# ---------------------------------------------------------------------------
if [ "$ALLOW_LAN" = 1 ]; then
  say "7. Local network exception for the router's LAN ($ROUTER_LAN)"
  note "macOS then treats $ROUTER_LAN on wired Ethernet as not being a local network: every program on this Mac"
  note "may reach it without asking (Apple TN3179, macOS 15.5 or later). Use this only if the services are blocked."
  current=""
  if have defaults; then current=$(defaults read "$LOCALNET_DOMAIN" "$LOCALNET_KEY" 2>/dev/null || true); fi
  case "$current" in
    *"$ROUTER_LAN"*)
      note "$ROUTER_LAN: already in the list" ;;
    "")
      run defaults write "$LOCALNET_DOMAIN" "$LOCALNET_KEY" -array "$ROUTER_LAN" ;;
    *)
      run defaults write "$LOCALNET_DOMAIN" "$LOCALNET_KEY" -array-add "$ROUTER_LAN" ;;
  esac
  note "Restart the Mac for this to take effect."
fi

# ---------------------------------------------------------------------------
say "Done. What to do next"
cat <<EOF
   1. IoT router:       sudo bash $PREFIX/deploy/router/setup_router.sh --dry-run     (then again without --dry-run)
                        guide: $PREFIX/deploy/router/README.md
   2. Edit the config:  sudo nano $ETC/config.yaml      (device MACs, relay numbers, thresholds)
      Check it:         cd $PREFIX/pi && sudo -u _companion_hub ../venv/bin/python -m companion check --config $ETC/config.yaml
   3. Keys and tokens:  sudo nano $ETC/exec.env  /  sudo nano $ETC/audit.env
   4. Home Assistant and Ollama on the Mac mini:  $PREFIX/deploy/macos/README.md
   5. Judge chip:       flash it as $PREFIX/firmware/README.md says, then plug it into the Mac mini over USB
      Judge chip table: cd $PREFIX/pi && ../venv/bin/python -m companion judge-table --config $ETC/config.yaml
   6. Number auditor:   train it after the normal-traffic collection period ends
                        cd $PREFIX/pi && sudo -u _companion_audit ../venv/bin/python -m companion train --config $ETC/config.yaml
   7. Start:            sudo bash $PREFIX/deploy/macos/companionctl.sh start
      Watch:            bash $PREFIX/deploy/macos/companionctl.sh status   /   bash $PREFIX/deploy/macos/companionctl.sh logs hub
      Check:            sudo bash $PREFIX/deploy/macos/check_install_mac.sh
   8. Screen autostart: $PREFIX/deploy/macos/README.md
   9. Mac app:          open CompAnIon.dmg, drag CompAnIon to Applications, and connect with the code from
                        sudo bash $PREFIX/deploy/macos/companionctl.sh app-code      (guide: $SRC/macapp/README.md)
  10. Reply voice:      sudo bash $PREFIX/deploy/macos/companionctl.sh voice-model   (about 400 MB, once; replies are read on this Mac)
EOF
