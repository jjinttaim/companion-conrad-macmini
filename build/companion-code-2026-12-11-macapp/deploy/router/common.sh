# CompAnIon 맥미니판: 공유기 스크립트들(setup_router.sh, router_ctl.sh)이 같이 쓰는 것. 직접 실행하지 않습니다.
# macOS 의 /bin/bash (3.2) 에서 돌아야 해서 새 문법은 쓰지 않습니다.

ETC=${ETC:-/etc/companion}
KEYS=${KEYS:-$ETC/keys}
CONFIG=${CONFIG:-$ETC/config.yaml}
KNOWN=$KEYS/router_known_hosts
ADMIN_KEY=$KEYS/router_admin_ed25519
AUDIT_KEY=$KEYS/router_audit_ed25519
EXEC_KEY=$KEYS/router_exec_ed25519
GROUP=${GROUP:-companion}
AUDIT_USER=${AUDIT_USER:-_companion_audit}
EXEC_USER=${EXEC_USER:-_companion_exec}
ROUTER_USER=root
ROUTER_PORT=${ROUTER_PORT:-22}
# 시험할 때만 씁니다 (가짜 공유기 폴더). 진짜 공유기에서는 비어 있습니다
ROUTER_ROOT=${COMPANION_TEST_ROOT:-}
REMOTE_PREFIX=""
if [ -n "$ROUTER_ROOT" ]; then REMOTE_PREFIX="COMPANION_TEST_ROOT=$ROUTER_ROOT "; fi
SIDE="$HERE/router_side.sh"

say()  { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
fail() { printf 'Problem: %s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

config_value() {        # 설정 파일의 network: 아래 한 줄 값 (없거나 주석이면 빈 글)
  [ -r "$CONFIG" ] || return 0
  sed -n "s/^  $1: *\"\{0,1\}\([^\"# ]*\).*/\1/p" "$CONFIG" | head -n 1
}

is_ipv4() {
  local IFS=. part count=0
  case "$1" in ''|*[!0-9.]*) return 1 ;; esac
  for part in $1; do
    count=$((count + 1))
    [ -n "$part" ] && [ "$part" -le 255 ] || return 1
  done
  [ "$count" = 4 ]
}

set_ssh_options() {     # ROUTER 가 정해진 뒤에 부릅니다
  SSH_OPTS=(-F /dev/null -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$KNOWN" -o GlobalKnownHostsFile=/dev/null
            -o ConnectTimeout=8 -o LogLevel=ERROR -p "$ROUTER_PORT")
}

# 관리용 열쇠로 공유기에서 명령 하나를 돌립니다 (암호를 묻지 않습니다)
admin_ssh() {
  ssh "${SSH_OPTS[@]}" -o BatchMode=yes -o IdentitiesOnly=yes -o PasswordAuthentication=no -i "$ADMIN_KEY" \
      "$ROUTER_USER@$ROUTER" "$@"
}

# 역할 열쇠로 붙어 봅니다: 사용자 이름, 열쇠 파일, 보낼 명령
key_ssh() {
  local user=$1 key=$2
  shift 2
  as_user "$user" ssh "${SSH_OPTS[@]}" -o BatchMode=yes -o IdentitiesOnly=yes -o PasswordAuthentication=no -i "$key" \
      "$ROUTER_USER@$ROUTER" "$@"
}

as_user() {             # 그 사용자로 명령 실행 (이미 그 사용자이면 그대로)
  local user=$1
  shift
  if [ "$user" = "$(id -un)" ]; then "$@"; else sudo -u "$user" "$@"; fi
}

# 이름=값 줄들에서 값 하나를 꺼냅니다
field() { printf '%s\n' "$1" | sed -n "s/^ *$2=//p" | head -n 1; }
