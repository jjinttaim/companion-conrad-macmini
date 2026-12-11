"""공유기 스크립트 시험용 가짜 공유기와 가짜 ssh. 진짜 OpenWrt 공유기가 아닙니다.

deploy/router 의 스크립트들을 공유기 없이 "끝까지 돌려 보기" 위한 것입니다.

    가짜 공유기 = 폴더 하나 (root). 그 안에 가짜 uci(fake_uci.py), iwinfo, wifi, sysctl, ip, /etc/init.d/*,
                  /proc/net/nf_conntrack, /etc/dropbear 가 있습니다.
    가짜 ssh    = 맥 쪽 PATH 앞에 두는 스크립트. "공유기에서 돌릴 명령"을 이 컴퓨터의 dash 셸로 돌립니다.
                  열쇠(-i)가 가짜 공유기의 authorized_keys 에 없으면 255 로 끝나고, 그 줄에 command="..." 가
                  있으면 보낸 명령 대신 그 명령만 돌립니다 (dropbear 의 forced command 를 흉내).

"공유기에서 도는" 명령은 가짜 공유기의 bin 폴더만 PATH 로 받습니다. 그 안에는 가짜 도구(uci, sysctl, ip ...)와
해롭지 않은 도구(cat, sed, grep ...)로 가는 링크만 있어서, 시험하는 컴퓨터의 진짜 sysctl 이나 ip 가 불릴 수 없습니다.
busybox 셸로 돌리지 않는 까닭도 같습니다: busybox 는 자기 안에 든 sysctl 과 ip 를 PATH 보다 먼저 써서, 가짜 도구를
건너뛰고 시험하는 컴퓨터의 설정을 실제로 바꿉니다. busybox 로는 문법만 확인합니다 (test_macmini_router.py).

이것으로 확인할 수 있는 것: 스크립트의 흐름, 따옴표 처리, 어떤 uci 이름에 어떤 값을 쓰는지, 열쇠 줄의 모양,
맥 쪽 파이썬이 공유기 쪽 스크립트의 출력을 읽어 내는지.
확인할 수 없는 것: 진짜 uci, netifd, 방화벽, 와이파이 드라이버, dropbear 가 그 값을 받아들이는지
(docs/VERIFICATION.md section 14).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# GL-MT300N-V2 의 처음 상태를 닮은 것 (빠른 길 flow_offloading 은 일부러 켜 둡니다: 스크립트가 끄는지 보려고)
UCI_START = {
    "network": [
        {".name": "lan", ".type": "interface", "proto": "static", "ipaddr": "192.168.8.1", "netmask": "255.255.255.0"},
        {".name": "wan", ".type": "interface", "proto": "dhcp"},
    ],
    "wireless": [
        {".name": "radio0", ".type": "wifi-device", "band": "2g", "channel": "auto", "htmode": "HT40", "disabled": "0"},
        {".name": "default_radio0", ".type": "wifi-iface", "device": "radio0", "mode": "ap", "network": "lan",
         "ssid": "GL-MT300N-V2-abc", "encryption": "psk2", "key": "goodlife"},
    ],
    "dhcp": [{".name": "lan", ".type": "dhcp", "interface": "lan", "start": "100", "limit": "150"}],
    "firewall": [
        {".name": None, ".type": "defaults", "input": "ACCEPT", "flow_offloading": "1", "flow_offloading_hw": "1"},
        {".name": None, ".type": "zone", "name": "lan", "network": "lan", "input": "ACCEPT", "forward": "ACCEPT"},
        {".name": None, ".type": "zone", "name": "wan", "network": "wan", "input": "REJECT", "masq": "1"},
    ],
    "__commits": [],
}

# /proc/net/nf_conntrack 의 줄 모양 (카메라 192.168.50.23 이 집 밖으로 9000 바이트, 맥미니와 1200 바이트)
CONNTRACK = (
    "ipv4     2 tcp      6 431999 ESTABLISHED src=192.168.50.23 dst=203.0.113.9 sport=50000 dport=443 packets=20 bytes=9000 "
    "src=203.0.113.9 dst=192.168.0.20 sport=443 dport=50000 packets=18 bytes=4000 [ASSURED] mark=0 zone=0 use=2\n"
    "ipv4     2 tcp      6 431999 ESTABLISHED src=192.168.8.2 dst=192.168.50.23 sport=50001 dport=554 packets=10 bytes=700 "
    "src=192.168.50.23 dst=192.168.8.2 sport=554 dport=50001 packets=12 bytes=1200 [ASSURED] mark=0 zone=0 use=2\n"
)
NEIGH = ("192.168.50.23 dev ciot0 lladdr aa:bb:cc:00:00:10 REACHABLE\n"
         "192.168.8.2 dev br-lan lladdr aa:bb:cc:dd:ee:01 REACHABLE\n")

ROUTER_TOOLS = {
    "uci": 'exec "$STUB_PYTHON" "$STUB_HERE/fake_uci.py" "$@"\n',
    # 전파가 실제로 나가는 채널: 설정을 그대로 따른다고 칩니다 (IWINFO_CHANNEL 로 다르게 할 수 있음)
    "iwinfo": ('ch=${IWINFO_CHANNEL:-$("$COMPANION_TEST_ROOT/bin/uci" -q get wireless.radio0.channel)}\n'
               'echo "ciot0     ESSID: \\"CompAnIon-IoT\\""\n'
               'echo "          Mode: Master  Channel: $ch (2.437 GHz)  HT Mode: HT20"\n'),
    "wifi": 'echo "wifi $*" >> "$COMPANION_TEST_ROOT/calls.log"\n',
    "sysctl": 'echo "sysctl $*" >> "$COMPANION_TEST_ROOT/calls.log"\n',
    "ip": 'if [ "$1 $2" = "neigh show" ]; then cat "$COMPANION_TEST_ROOT/neigh.txt"; else exit 1; fi\n',
}

# 가짜 공유기의 bin 에 링크로 넣어 주는 해롭지 않은 도구 (공유기 쪽 스크립트가 쓰는 것만)
SAFE_TOOLS = ("cat", "sed", "grep", "awk", "tr", "head", "mkdir", "chmod", "mv", "touch", "dirname", "basename", "mktemp")
# rm 은 링크가 아니라 "시험을 돌린 쪽의 rm" 을 부르는 껍데기로 둡니다. 지우기를 검사하는 rm 을 PATH 앞에 둔 환경에서는
# 그 검사를 그대로 거치게 하려는 것입니다 (공유기 쪽 스크립트가 지우는 것은 가짜 공유기 폴더 안의 파일뿐입니다)
RM = '#!/bin/sh\nPATH="$STUB_OUTER_PATH" exec rm "$@"\n'
SYSTEM_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"

# 가짜 ssh. 옵션은 건너뛰고, -i 열쇠와 "user@host 뒤의 명령"만 봅니다.
SSH = r'''#!/bin/bash
log="$COMPANION_TEST_ROOT/ssh.log"
key=""; args=("$@"); i=0; remote=""
while [ $i -lt ${#args[@]} ]; do
  a=${args[$i]}
  case "$a" in
    -o|-p|-F) i=$((i+1)) ;;
    -i) i=$((i+1)); key=${args[$i]} ;;
    -O) echo "ctl-exit" >> "$log"; exit 0 ;;
    -N|-f|-T|-q) ;;
    *@*) i=$((i+1)); remote="${args[*]:$i}"; break ;;
  esac
  i=$((i+1))
done
echo "key=$(basename "${key:-password}") remote=[$remote]" >> "$log"
if [ -n "${STUB_SSH_DOWN:-}" ]; then
  echo "ssh: connect to host 192.168.8.1 port 22: No route to host" >&2
  exit 255
fi
auth="$COMPANION_TEST_ROOT/etc/dropbear/authorized_keys"
if [ -n "$key" ]; then
  [ -r "$key" ] || { echo "Load key \"$key\": Permission denied" >&2; exit 255; }
  pub=$(awk '{print $2}' "$key.pub")
  line=$(grep -F "$pub" "$auth" 2>/dev/null) || exit 255      # 공유기가 모르는 열쇠
  forced=$(printf '%s\n' "$line" | sed -n 's/^command="\([^"]*\)".*/\1/p')
  if [ -n "$forced" ]; then
    # 공유기에 설치된 읽기 스크립트를 가짜 공유기의 도구와 /proc 를 보도록 고쳐서 돌립니다 (원본은 경로가 박혀 있음)
    patched=$(mktemp)
    sed -e "s|^PATH=.*|PATH=$COMPANION_TEST_ROOT/bin|" \
        -e "s|=/proc/|=$COMPANION_TEST_ROOT/proc/|" "$COMPANION_TEST_ROOT$forced" > "$patched"
    PATH="$COMPANION_TEST_ROOT/bin" "$COMPANION_TEST_ROOT/bin/sh" "$patched"; rc=$?
    rm -f "$patched"
    exit $rc
  fi
fi
[ -z "$remote" ] && exit 0
# 공유기에서 도는 명령은 가짜 공유기의 bin 만 봅니다 (그 안의 sh 는 dash)
PATH="$COMPANION_TEST_ROOT/bin" exec "$COMPANION_TEST_ROOT/bin/sh" -c "$remote"
'''


def available() -> bool:
    """이 시험들에 필요한 도구가 있는가 (dash 셸, ssh-keygen, bash)."""
    return bool(shutil.which("dash") and shutil.which("ssh-keygen") and shutil.which("bash"))


def make_router(root: Path) -> None:
    """가짜 공유기 폴더를 만듭니다."""
    for d in ("bin", "etc/dropbear", "etc/init.d", "etc/sysctl.d", "proc/net", "proc/sys/net/netfilter", "tmp", "usr/bin"):
        (root / d).mkdir(parents=True, exist_ok=True)
    for name, body in ROUTER_TOOLS.items():
        path = root / "bin" / name
        path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        path.chmod(0o755)
    # 공유기 쪽 명령이 볼 수 있는 것은 이 bin 뿐입니다: 위의 가짜 도구, 해롭지 않은 도구 몇 개, 그리고 sh (dash)
    for name in SAFE_TOOLS + ("sh",):
        real = shutil.which("dash" if name == "sh" else name)
        link = root / "bin" / name
        if real and not link.exists():
            link.symlink_to(real)
    (root / "bin" / "rm").write_text(RM, encoding="utf-8")
    (root / "bin" / "rm").chmod(0o755)
    for name in ("network", "firewall", "dnsmasq"):
        path = root / "etc" / "init.d" / name
        path.write_text(f'#!/bin/sh\necho "{name} $*" >> "$COMPANION_TEST_ROOT/calls.log"\n', encoding="utf-8")
        path.chmod(0o755)
    (root / "etc" / "openwrt_release").write_text("DISTRIB_ID='OpenWrt'\nDISTRIB_RELEASE='21.02-SNAPSHOT'\n", encoding="utf-8")
    (root / "etc" / "sysupgrade.conf").write_text("", encoding="utf-8")
    (root / "proc" / "net" / "nf_conntrack").write_text(CONNTRACK, encoding="utf-8")
    (root / "proc" / "sys" / "net" / "netfilter" / "nf_conntrack_acct").write_text("1\n", encoding="utf-8")
    (root / "neigh.txt").write_text(NEIGH, encoding="utf-8")
    (root / "state.json").write_text(json.dumps(UCI_START), encoding="utf-8")
    if not (root / "hostkey").exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(root / "hostkey")], check=True)


def make(tmp_path: Path, **extra: str) -> dict[str, str]:
    """가짜 공유기(tmp_path/router)와 가짜 ssh(tmp_path/macbin)를 만들고, 맥 쪽 스크립트를 돌릴 환경을 돌려줍니다."""
    root = tmp_path / "router"
    make_router(root)
    bin_dir = tmp_path / "macbin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "ssh").write_text(SSH, encoding="utf-8")
    (bin_dir / "ssh").chmod(0o755)
    hostkey = " ".join((root / "hostkey.pub").read_text(encoding="utf-8").split()[:2])
    (bin_dir / "ssh-keyscan").write_text(f'#!/bin/sh\necho "192.168.8.1 {hostkey}"\n', encoding="utf-8")
    (bin_dir / "ssh-keyscan").chmod(0o755)
    outer = os.environ.get("PATH") or SYSTEM_PATH
    env = {
        "PATH": f"{bin_dir}:{outer}",
        "STUB_OUTER_PATH": outer,
        "HOME": str(tmp_path),
        "COMPANION_TEST_ROOT": str(root),
        "FAKE_UCI_STATE": str(root / "state.json"),
        "STUB_HERE": str(HERE),
        "STUB_PYTHON": sys.executable,
        "ETC": str(tmp_path / "etc" / "companion"),
        # 리눅스에는 맥의 역할 사용자가 없어서, 열쇠 주인을 지금 사용자로 둡니다
        "AUDIT_USER": "root", "EXEC_USER": "root", "GROUP": "root",
        "BRAIN_MAC": "aa:bb:cc:dd:ee:01",
    }
    env.update(extra)
    return env


def uci(tmp_path: Path) -> dict:
    """가짜 공유기의 설정: {"wireless": {"companion_iot": {...}, ...}, ..., "__commits": [...]}."""
    raw = json.loads((tmp_path / "router" / "state.json").read_text(encoding="utf-8"))
    out: dict = {"__commits": raw.get("__commits", [])}
    for config, sections in raw.items():
        if config.startswith("__"):
            continue
        named: dict = {}
        for s in sections:
            same = [x for x in sections if x[".type"] == s[".type"]]
            named[s.get(".name") or f"@{s['.type']}[{same.index(s)}]"] = s
        out[config] = named
    return out


def ssh_log(tmp_path: Path) -> list[str]:
    try:
        return (tmp_path / "router" / "ssh.log").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
