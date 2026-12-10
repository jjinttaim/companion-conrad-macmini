"""맥 스크립트 시험용 가짜 도구 모음: PATH 앞에 두는 작은 스크립트들. 진짜 맥의 도구가 아닙니다.

deploy/macos 의 스크립트들을 리눅스에서 "끝까지 돌려 보기" 위한 것입니다. 스크립트의 흐름, 따옴표 처리,
무엇을 어떤 차례로 부르는지는 이것으로 확인할 수 있습니다. 진짜 맥의 dscl, launchctl, sudo, 파일 권한이
어떻게 동작하는지는 확인할 수 없습니다 (docs/VERIFICATION.md section 14).

    env = macstubs.make(tmp_path)          # tmp_path/bin 에 가짜 도구를 만들고, 그 PATH 가 든 환경을 돌려줍니다
    subprocess.run(["bash", script, ...], env=env)

가짜 도구가 받은 명령은 tmp_path/calls.log 에 한 줄씩 적힙니다.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

TOOLS = '"$STUB_PYTHON" -S -E "$STUB_HERE/fake_mactools.py"'

SHELL_STUBS = {
    # uname -s 만 Darwin 이라고 답합니다 (STUB_UNAME 으로 바꿀 수 있음)
    "uname": 'if [ "${1:-}" = "-s" ]; then echo "${STUB_UNAME:-Darwin}"; else exec /usr/bin/uname "$@"; fi\n',
    # 시험은 root 가 아니어도 돌아야 하므로 "나는 root" 라고 답합니다 (STUB_UID 를 주면 그 번호의 보통 사용자)
    "id": (
        'case "${1:-}" in\n'
        '  -u) echo "${STUB_UID:-0}" ;;\n'
        '  -un) if [ "${STUB_UID:-0}" = 0 ]; then echo root; else echo "${SUDO_USER:-teamuser}"; fi ;;\n'
        '  ""|-*) exec /usr/bin/id "$@" ;;\n'
        '  *) exec ' + TOOLS + ' id "$1" ;;\n'
        'esac\n'),
    "dscl": 'exec "$STUB_PYTHON" "$STUB_HERE/fake_dscl.py" "$@"\n',
    "launchctl": 'exec "$STUB_PYTHON" "$STUB_HERE/fake_launchctl.py" "$@"\n',
    # 그룹에 사람 넣기와 들어 있는지 보기
    "dseditgroup": (
        'echo "dseditgroup $*" >> "$STUB_LOG"\n'
        'case "$*" in\n'
        '  *checkmember*) grep -qx "$4 $5" "$STUB_DIR/members" 2>/dev/null ;;\n'
        '  *"-o edit -a "*) echo "$4 $7" >> "$STUB_DIR/members" ;;\n'
        'esac\n'),
    "dscacheutil": 'echo "dscacheutil $*" >> "$STUB_LOG"\n',
    "xattr": 'echo "xattr $*" >> "$STUB_LOG"\n',
    # 주인을 실제로 바꾸지는 않고 적어만 둡니다 (리눅스에는 그 사용자들이 없어서). 아래 sudo 가 그 기록을 봅니다
    "chown": 'echo "chown $*" >> "$STUB_LOG"\nexec ' + TOOLS + ' chown "$@"\n',
    "sleep": 'exit 0\n',
    "plutil": ('echo "plutil $*" >> "$STUB_LOG"\n'
               'for last in "$@"; do :; done\n'
               'exec "$STUB_PYTHON" -c "import plistlib, sys; plistlib.load(open(sys.argv[1], \'rb\'))" "$last"\n'),
    "defaults": 'echo "defaults $*" >> "$STUB_LOG"\nexec "$STUB_PYTHON" "$STUB_DIR/defaults.py" "$@"\n',
    # 주인과 그룹 옵션은 적어만 두고, 그 옵션을 뗀 채 진짜 install 을 부릅니다
    "install": (
        'echo "install $*" >> "$STUB_LOG"\n'
        + TOOLS + ' install-note "$@"\n'
        'n=$#\n'
        'while [ "$n" -gt 0 ]; do\n'
        '  case "$1" in\n'
        '    -o|-g) shift; n=$((n - 1)) ;;\n'
        '    *) set -- "$@" "$1" ;;\n'
        '  esac\n'
        '  shift; n=$((n - 1))\n'
        'done\n'
        'exec /usr/bin/install "$@"\n'),
    # sudo [-n] -u 사용자 명령. "test -r|-w|-x 경로" 는 적어 둔 주인과 권한으로 따져서 답하고 (fake_mactools.py access),
    # 다른 명령은 그대로 돌립니다 (그 사용자로 바꾸지는 못합니다)
    "sudo": (
        'user=root\n'
        'while [ $# -gt 0 ]; do\n'
        '  case "$1" in\n'
        '    -n) shift ;;\n'
        '    -u) user=$2; shift 2 ;;\n'
        '    *) break ;;\n'
        '  esac\n'
        'done\n'
        'echo "sudo as $user: $*" >> "$STUB_LOG"\n'
        'if [ "$1" = test ] && [ $# = 3 ]; then\n'
        '  case "$2" in -r|-w|-x) exec ' + TOOLS + ' access "$user" "$2" "$3" ;; esac\n'
        'fi\n'
        'STUB_AS_USER=$user exec "$@"\n'),
    # pgrep -u 사용자 -f 무늬: tmp/running 의 줄("사용자 명령줄")에서 찾습니다
    "pgrep": 'exec ' + TOOLS + ' pgrep "$@"\n',
    "lsof": 'if [ -e "$STUB_DIR/lsof_nothing" ]; then exit 1; fi\nexit 0\n',
    "route": 'echo "   route to: $3"\necho "  interface: en0"\n',
    "ifconfig": ('printf "en0: flags=8863<UP>\\n\\tether %s\\n\\tinet %s netmask 0xffffff00 broadcast 192.168.8.255\\n" '
                 '"${BRAIN_MAC:-aa:bb:cc:dd:ee:01}" "${STUB_MY_IP:-192.168.8.2}"\n'),
    # ipconfig getifaddr en0 / ipconfig set en0 DHCP (진짜 맥에서 시험을 돌려도 네트워크를 건드리지 않게 가짜로 둡니다)
    "ipconfig": ('echo "ipconfig $*" >> "$STUB_LOG"\n'
                 'if [ "${1:-}" = getifaddr ]; then echo "${STUB_MY_IP:-192.168.8.2}"; fi\n'),
    "pmset": ('printf "System-wide power settings:\\n sleep                %s\\n autorestart          %s\\n" '
              '"${STUB_PMSET_SLEEP:-1}" "${STUB_PMSET_AUTORESTART:-0}"\n'),
    "fdesetup": 'echo "FileVault is ${STUB_FILEVAULT:-On}."\n',
    # networksetup -listallhardwareports / -getairportpower en1 (맥미니 자신의 와이파이가 켜져 있는지)
    "networksetup": (
        'case "${1:-}" in\n'
        '  -listallhardwareports)\n'
        '    if [ "${STUB_WIFI_POWER:-On}" != none ]; then\n'
        '      printf "\\nHardware Port: Ethernet\\nDevice: en0\\nEthernet Address: aa:bb:cc:dd:ee:01\\n"\n'
        '      printf "\\nHardware Port: Wi-Fi\\nDevice: en1\\nEthernet Address: aa:bb:cc:dd:ee:02\\n"\n'
        '    fi ;;\n'
        '  -getairportpower) echo "Wi-Fi Power ($2): ${STUB_WIFI_POWER:-On}" ;;\n'
        '  *) echo "networksetup $*" >> "$STUB_LOG" ;;\n'
        'esac\n'),
}

DEFAULTS_PY = '''import json, os, sys
path = os.path.join(os.environ["STUB_DIR"], "defaults.json")
try:
    state = json.load(open(path))
except FileNotFoundError:
    state = {}
verb, domain, key = sys.argv[1], sys.argv[2], sys.argv[3]
name = domain + " " + key
if verb == "read":
    if name not in state:
        sys.exit(1)
    print("(\\n" + ",\\n".join('    "%s"' % v for v in state[name]) + "\\n)")
elif verb == "write":
    values = sys.argv[5:]
    if sys.argv[4] == "-array":
        state[name] = values
    elif sys.argv[4] == "-array-add":
        state[name] = state.get(name, []) + values
    json.dump(state, open(path, "w"))
elif verb == "delete":
    state.pop(name, None)
    json.dump(state, open(path, "w"))
'''

# 맥에 처음부터 있는 계정 몇 개와, 우리가 쓰려는 번호를 이미 쓰고 있는 것 둘 (피해 가는지 보려고)
DSCL_START = {
    "/Users/root": {"UniqueID": "0", "PrimaryGroupID": "0"},
    "/Users/nobody": {"UniqueID": "-2", "PrimaryGroupID": "-2"},
    "/Users/teamuser": {"UniqueID": "501", "PrimaryGroupID": "20"},
    "/Users/_otherapp": {"UniqueID": "7600", "PrimaryGroupID": "20"},
    "/Groups/wheel": {"PrimaryGroupID": "0"},
    "/Groups/admin": {"PrimaryGroupID": "80"},
    "/Groups/othergroup": {"PrimaryGroupID": "7602"},
}


def make(tmp_path: Path, **extra: str) -> dict[str, str]:
    """가짜 도구를 tmp_path/bin 에 만들고, 스크립트를 돌릴 환경을 돌려줍니다."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, body in SHELL_STUBS.items():
        path = bin_dir / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(0o755)
    (tmp_path / "defaults.py").write_text(DEFAULTS_PY, encoding="utf-8")
    dscl_state = tmp_path / "dscl.json"
    if not dscl_state.exists():
        dscl_state.write_text(json.dumps(DSCL_START), encoding="utf-8")
    env = {
        # 가짜 도구가 먼저, 그 뒤는 시험을 돌린 쪽의 PATH 그대로
        "PATH": f"{bin_dir}:{os.environ.get('PATH') or '/usr/sbin:/usr/bin:/sbin:/bin'}",
        "HOME": str(tmp_path),
        "STUB_DIR": str(tmp_path),
        "STUB_LOG": str(tmp_path / "calls.log"),
        "STUB_HERE": str(HERE),
        "STUB_PYTHON": sys.executable,
        "FAKE_DSCL_STATE": str(dscl_state),
        "FAKE_LAUNCHCTL_STATE": str(tmp_path / "launchctl.json"),
        # 설치 위치: 모두 tmp 아래 (시험이 진짜 /opt, /etc, /Library 를 건드리지 않게)
        "PREFIX": str(tmp_path / "opt" / "companion"),
        "ETC": str(tmp_path / "etc" / "companion"),
        "CONFIG": str(tmp_path / "etc" / "companion" / "config.yaml"),
        "STATE": str(tmp_path / "var" / "lib" / "companion"),
        "LOGDIR": str(tmp_path / "var" / "log" / "companion"),
        "DAEMONS": str(tmp_path / "Library" / "LaunchDaemons"),
        "EXPERIMENT_DIR": str(tmp_path / "var" / "run" / "companion-experiment"),
        "EXPERIMENT_PLIST": str(tmp_path / "var" / "run" / "companion-experiment" / "com.companion.audit.plist"),
        "SUDO_USER": "teamuser",
        "COMPANION_PYTHON": sys.executable,
    }
    env.update(extra)
    Path(env["DAEMONS"]).mkdir(parents=True, exist_ok=True)       # 진짜 맥에는 /Library/LaunchDaemons 가 늘 있습니다
    return env


def calls(tmp_path: Path) -> list[str]:
    try:
        return (tmp_path / "calls.log").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


def dscl(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "dscl.json").read_text(encoding="utf-8"))


def launchctl(tmp_path: Path) -> dict:
    try:
        return json.loads((tmp_path / "launchctl.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"loaded": {}, "linger": {}, "calls": []}


def owner(tmp_path: Path, path) -> tuple[str, str]:
    """가짜 chown 과 install 이 적어 둔 그 경로의 (주인, 그룹). 적힌 적이 없으면 ("root", "wheel")."""
    import fake_mactools
    try:
        records = json.loads((tmp_path / "owners.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        records = []
    return fake_mactools.owner_of(records, str(path))


def set_running(tmp_path: Path, lines: list[str]) -> None:
    """가짜 pgrep 이 보는 "돌고 있는 프로세스": 줄마다 "사용자 명령줄"."""
    (tmp_path / "running").write_text("".join(line + "\n" for line in lines), encoding="utf-8")
