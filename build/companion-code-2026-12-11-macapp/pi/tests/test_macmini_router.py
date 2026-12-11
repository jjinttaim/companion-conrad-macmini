"""맥미니판의 공유기 스크립트(deploy/router)와 설치 확인(deploy/macos/check_install_mac.sh)을
가짜 공유기와 가짜 맥에서 끝까지 돌려 보는 시험.

    가짜 공유기 = tests/routerstubs.py 가 만드는 폴더 (가짜 uci, 가짜 sysctl, authorized_keys, /proc 의 표본)
    가짜 ssh    = 공유기에서 돌릴 명령을 그 폴더 안에서 dash 셸로 돌리고, 열쇠에 묶인 명령(forced command)을 흉내 냅니다
    가짜 맥     = tests/macstubs.py (dscl, launchctl, sudo, chown ...)

여기서 확인하는 것
- 설정 스크립트가 우리 이름이 붙은 설정만 만들고, 원래 있던 설정은 건드리지 않는가
- 와이파이 비밀번호가 명령줄이나 화면에 나오지 않고, 공유기에 남는 임시 파일이 없는가
- 감사와 행정의 열쇠가 읽기 명령 하나에 묶이는가. 맥 쪽 파이썬이 공유기 쪽 스크립트의 답을 그대로 읽어 내는가
- 설치 스크립트가 정한 권한이 설치 확인 스크립트가 기대하는 것과 맞는가. 실험 설정이 남았을 때 알려 주는가
- 이 시험들이 시험하는 컴퓨터의 진짜 설정(sysctl 등)을 건드리지 않는가

확인하지 못하는 것: 진짜 OpenWrt(uci, netifd, 방화벽, 와이파이 드라이버, dropbear)와 진짜 macOS 가 그 값을
어떻게 받아들이는지 (docs/VERIFICATION.md section 14).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import macstubs
import routerstubs
from companion.audit import router as router_source
from companion.audit.collect import parse_conntrack, parse_ip_neigh

ROOT = Path(__file__).resolve().parents[2]
MAC = ROOT / "deploy" / "macos"
ROUTER = ROOT / "deploy" / "router"
pytestmark = [
    pytest.mark.skipif(not ROUTER.is_dir(), reason="only the pi folder was copied, without the deploy folder"),
    pytest.mark.skipif(not routerstubs.available(), reason="dash, ssh-keygen or bash not found"),
]

PASSWORD = "pa$$ \"word' with spaces 123"        # 셸이 풀어 버리기 쉬운 글자들: 글자 그대로 들어가야 한다
ROLE_USERS = {f"/Users/_companion_{role}": {"UniqueID": str(7700 + n), "PrimaryGroupID": "7700"}
              for n, role in enumerate(("hub", "exec", "audit", "screen", "app"), 1)}


def run(env: dict, script: Path, *args: str, stdin: str = "", **extra: str) -> subprocess.CompletedProcess:
    e = dict(env)
    e.update(extra)
    return subprocess.run(["bash", str(script), *args], env=e, input=stdin, capture_output=True, text=True, timeout=180)


def both(tmp: Path) -> dict:
    """가짜 맥과 가짜 공유기를 한 환경으로: 맥의 가짜 도구가 먼저, 그다음 가짜 ssh."""
    env = macstubs.make(tmp)
    renv = routerstubs.make(tmp)
    for key in ("COMPANION_TEST_ROOT", "FAKE_UCI_STATE", "BRAIN_MAC", "STUB_OUTER_PATH"):
        env[key] = renv[key]
    env["PATH"] = f"{tmp}/bin:{tmp}/macbin:{renv['STUB_OUTER_PATH']}"
    return env


def setup_router(env: dict, *args: str, password: str = PASSWORD, **extra: str) -> subprocess.CompletedProcess:
    # 차례로: 공유기 열쇠를 적어 둘까요(y), 와이파이 비밀번호, 한 번 더
    return run(env, ROUTER / "setup_router.sh", *args, stdin=f"y\n{password}\n{password}\n", **extra)


def ctl(env: dict, *args: str, **extra: str) -> subprocess.CompletedProcess:
    return run(env, ROUTER / "router_ctl.sh", *args, **extra)


def fields(text: str) -> dict:
    return dict(line.strip().split("=", 1) for line in text.splitlines() if re.match(r"\s*[a-z_]+=", line))


@pytest.fixture
def fresh(tmp_path):
    """설치는 하지 않고 역할 사용자만 있는 가짜 맥 + 처음 상태의 가짜 공유기 (공유기 스크립트만 볼 때)."""
    state = dict(macstubs.DSCL_START)
    state.update(ROLE_USERS)
    state["/Groups/companion"] = {"PrimaryGroupID": "7700"}
    (tmp_path / "dscl.json").write_text(json.dumps(state))
    return both(tmp_path)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """가짜 맥에 설치하고(setup_mac.sh) 가짜 공유기를 설정한(setup_router.sh) 상태. 이 파일의 여러 시험이 같이 씁니다.

    공유기 상태를 바꾸는 시험은 끝날 때 되돌려 놓습니다.
    """
    tmp = tmp_path_factory.mktemp("site")
    env = both(tmp)
    # 가상 환경 자리에 시험용 파이썬을 부르는 껍데기를 미리 둡니다 (venv 만들기는 test_macmini_scripts.py 가 봅니다)
    venv_bin = Path(env["PREFIX"]) / "venv" / "bin"
    venv_bin.mkdir(parents=True)
    (venv_bin / "python").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    (venv_bin / "python").chmod(0o755)
    mac = run(env, MAC / "setup_mac.sh", "--skip-packages")
    assert mac.returncode == 0, mac.stdout[-3000:] + mac.stderr[-3000:]
    made = setup_router(env)
    assert made.returncode == 0, made.stdout[-3000:] + made.stderr[-3000:]
    # 설치된 설정은 진짜 경로(/etc/companion ...)를 가리킵니다. 시험에서는 임시 폴더의 것을 보게 고칩니다
    config = Path(env["CONFIG"])
    text = config.read_text(encoding="utf-8")
    text = text.replace("/etc/companion/", f"{tmp}/etc/companion/").replace("/var/lib/companion/", f"{tmp}/var/lib/companion/")
    text = re.sub(r"(?m)^  # (router_(?:key|exec_key|known_hosts): )", r"  \1", text)
    text = re.sub(r"00:00:00:00:00:0(\d)", r"aa:bb:cc:00:00:1\1", text)              # 예시 MAC 을 진짜처럼
    port = tmp / "dev" / "cu.usbmodem101"
    port.parent.mkdir()
    port.write_text("")
    text = re.sub(r"(?m)^  port: auto$", f"  port: {port}", text, count=1)
    config.write_text(text, encoding="utf-8")
    return SimpleNamespace(tmp=tmp, env=env, mac=mac, router=made, etc=Path(env["ETC"]), root=tmp / "router")


# ---------------------------------------------------------------------------
# 이 시험들 자체가 안전한가
# ---------------------------------------------------------------------------

def test_fake_router_cannot_reach_real_system_tools(site):
    """공유기 쪽 스크립트는 가짜 공유기의 bin 만 봅니다. 진짜 sysctl 이나 ip 가 불리면 시험하는 컴퓨터가 바뀝니다."""
    calls = (site.root / "calls.log").read_text().splitlines()
    assert "sysctl -q -w net.netfilter.nf_conntrack_acct=1" in calls          # 가짜 sysctl 이 받았다
    names = {p.name for p in (site.root / "bin").iterdir()}
    assert names == set(routerstubs.ROUTER_TOOLS) | set(routerstubs.SAFE_TOOLS) | {"sh", "rm"}
    assert "busybox" not in routerstubs.SSH           # busybox 는 자기 안의 sysctl, ip 를 가짜보다 먼저 쓴다
    side = (ROUTER / "router_side.sh").read_text(encoding="utf-8")
    assert '[ -n "$ROOT" ] && PATH="$ROOT/bin"\n' in side                     # 시험 때는 앞에 덧붙이지 않고 통째로 바꾼다
    # 맥 쪽 PATH 에 있는 것은 공유기 쪽에서 보이지 않는다
    marker = site.tmp / "real-tool-was-called"
    trap = site.tmp / "macbin" / "conntrack"
    trap.write_text(f'#!/bin/sh\necho called > "{marker}"\n')
    trap.chmod(0o755)
    try:
        out = subprocess.run(["ssh", "-i", str(site.etc / "keys" / "router_admin_ed25519"), "root@192.168.8.1",
                              "command -v conntrack || echo not-found"], env=site.env, capture_output=True, text=True)
        assert out.stdout.strip() == "not-found" and not marker.exists()
    finally:
        trap.unlink()


# ---------------------------------------------------------------------------
# setup_router.sh
# ---------------------------------------------------------------------------

def test_setup_makes_only_named_sections(site):
    uci = routerstubs.uci(site.tmp)
    wifi = uci["wireless"]["companion_iot"]
    assert wifi == {".name": "companion_iot", ".type": "wifi-iface", "device": "radio0", "mode": "ap", "network": "ciot",
                    "ifname": "ciot0", "ssid": "CompAnIon-IoT", "encryption": "psk2", "isolate": "1", "disabled": "0",
                    "key": PASSWORD}
    radio = uci["wireless"]["radio0"]
    assert (radio["channel"], radio["htmode"]) == ("6", "HT20")                # 판사 칩이 듣는 채널 하나, 폭 20MHz
    # 공유기에 원래 있던 것은 그대로
    assert uci["wireless"]["default_radio0"] == routerstubs.UCI_START["wireless"][1]
    assert uci["network"]["lan"] == routerstubs.UCI_START["network"][0]
    assert uci["network"]["wan"] == routerstubs.UCI_START["network"][1]
    assert uci["dhcp"]["lan"] == routerstubs.UCI_START["dhcp"][0]
    assert (uci["network"]["ciot"]["ipaddr"], uci["network"]["ciot"]["netmask"]) == ("192.168.50.1", "255.255.255.0")
    assert uci["dhcp"]["ciot"]["interface"] == "ciot"
    brain = uci["dhcp"]["companion_brain"]
    assert (brain["mac"], brain["ip"]) == ("aa:bb:cc:dd:ee:01", "192.168.8.2")
    # 방화벽: IoT 는 인터넷으로만. IoT 에서 맥미니(LAN)로 가는 길은 없고, 맥미니에서 IoT 로 가는 길은 있다
    fw = uci["firewall"]
    zone = fw["ciot"]
    assert (zone["input"], zone["forward"], zone["output"], zone["network"]) == ("REJECT", "REJECT", "ACCEPT", "ciot")
    forwardings = {(s["src"], s["dest"]) for s in fw.values() if s[".type"] == "forwarding"}
    assert forwardings == {("ciot", "wan"), ("lan", "ciot")}
    rules = {s["name"]: s for s in fw.values() if s[".type"] == "rule"}
    assert set(rules) == {"Allow-DHCP-ciot", "Allow-DNS-ciot"} and rules["Allow-DNS-ciot"]["dest_port"] == "53"
    assert not [s for s in fw.values() if s[".type"] == "redirect"]            # 밖에서 들어오는 포트는 하나도 열지 않는다
    defaults = fw["@defaults[0]"]
    assert (defaults["flow_offloading"], defaults["flow_offloading_hw"]) == ("0", "0")      # 켜 두면 바이트가 덜 세어진다
    assert defaults["input"] == "ACCEPT"                                       # 그 밖의 기본값은 그대로
    assert uci["__commits"][-4:] == ["network", "dhcp", "wireless", "firewall"]
    # 펌웨어를 올려도 남게 적어 둔다
    keep = (site.root / "etc" / "sysupgrade.conf").read_text().split()
    assert keep == ["/usr/bin/companion-stats", "/usr/bin/companion-neigh", "/etc/sysctl.d/90-companion.conf"]
    assert (site.root / "etc" / "sysctl.d" / "90-companion.conf").read_text() == "net.netfilter.nf_conntrack_acct=1\n"
    for name in ("companion-stats", "companion-neigh"):
        assert (site.root / "usr" / "bin" / name).read_text() == (ROUTER / name).read_text()
    assert "applied=yes" in site.router.stdout and "Problems:" not in site.router.stdout


def test_wifi_password_stays_off_command_lines_and_leaves_no_file(site):
    log = "\n".join(routerstubs.ssh_log(site.tmp))
    assert "remote=[" in log
    for piece in (PASSWORD, "pa$$", "with spaces 123"):
        assert piece not in log                                    # ssh 의 명령줄(다른 사용자가 ps 로 볼 수 있는 곳)에 없다
        assert piece not in site.router.stdout + site.router.stderr
    assert "sent the password to the router (hidden)" in site.router.stdout
    assert list((site.root / "tmp").iterdir()) == []               # 공유기의 임시 파일(비밀번호, 공개키)은 읽자마자 지운다
    assert not list(Path("/tmp").glob("companion-router.*"))       # 맥 쪽의 ssh 연결 폴더도 치운다


def test_each_key_is_tied_to_its_one_read_command(site):
    keys = site.etc / "keys"
    lines = (site.root / "etc" / "dropbear" / "authorized_keys").read_text().splitlines()
    limits = "no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty"
    by_name = {ln.split()[-1]: ln for ln in lines}
    assert set(by_name) == {"companion-audit", "companion-exec", "companion-admin"}
    assert by_name["companion-audit"].startswith(f'command="/usr/bin/companion-stats",{limits} ssh-ed25519 ')
    assert by_name["companion-exec"].startswith(f'command="/usr/bin/companion-neigh",{limits} ssh-ed25519 ')
    assert by_name["companion-admin"].startswith("ssh-ed25519 ")
    assert oct((site.root / "etc" / "dropbear" / "authorized_keys").stat().st_mode & 0o777) == "0o600"
    # 맥 쪽 열쇠 파일: 감사의 것은 감사만, 행정의 것은 행정만, 관리용은 root 만
    for name, owner, mode in (("router_audit_ed25519", "_companion_audit", "400"), ("router_exec_ed25519", "_companion_exec", "400"),
                              ("router_admin_ed25519", "root", "600")):
        assert oct((keys / name).stat().st_mode & 0o777)[2:] == mode
        assert macstubs.owner(site.tmp, keys / name) == (owner, "companion")
    assert "PRIVATE KEY" not in site.router.stdout + site.router.stderr
    for want in ("OK       audit key (_companion_audit): reads its one table and nothing else",
                 "OK       executive key (_companion_exec): reads its one table and nothing else",
                 "OK       admin key (root): can manage the router"):
        assert want in site.router.stdout

    def ssh(key: str, command: str) -> subprocess.CompletedProcess:
        return subprocess.run(["ssh", "-i", str(keys / key), "root@192.168.8.1", command], env=site.env, capture_output=True, text=True)

    # 감사의 열쇠로 다른 명령을 보내도 읽기 명령의 답만 온다
    audit = ssh("router_audit_ed25519", "uci set wireless.companion_iot.isolate=0; echo did-it")
    assert audit.stdout.startswith("### companion-stats 1\n") and "did-it" not in audit.stdout
    assert routerstubs.uci(site.tmp)["wireless"]["companion_iot"]["isolate"] == "1"
    execu = ssh("router_exec_ed25519", "cat /proc/net/nf_conntrack")
    assert execu.stdout.startswith("### companion-neigh 1\n") and "conntrack" not in execu.stdout and "dport" not in execu.stdout
    # 공유기가 모르는 열쇠는 거절
    other = site.tmp / "other_key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(other)], check=True)
    assert subprocess.run(["ssh", "-i", str(other), "root@192.168.8.1", "true"], env=site.env, capture_output=True).returncode == 255


def test_mac_side_reads_what_the_router_script_sends(site):
    """공유기 쪽 스크립트(companion-stats)가 보내는 모양을 맥 쪽 파이썬(audit/router.py)이 그대로 읽어 낸다."""
    def through_stub(cmd, **kwargs):
        return subprocess.run(cmd, env=site.env, **kwargs)

    keys = site.etc / "keys"
    src = router_source.RouterSource("192.168.8.1", key=str(keys / "router_audit_ed25519"),
                                     known_hosts=str(keys / "router_known_hosts"), runner=through_stub)
    conntrack, neigh = src.read()
    assert conntrack == routerstubs.CONNTRACK and neigh == routerstubs.NEIGH
    entries = parse_conntrack(conntrack)
    assert [(e.orig_src, e.orig_bytes, e.reply_bytes) for e in entries] == [("192.168.50.23", 9000, 4000), ("192.168.8.2", 700, 1200)]
    assert parse_ip_neigh(neigh) == {"192.168.50.23": "aa:bb:cc:00:00:10", "192.168.8.2": "aa:bb:cc:dd:ee:01"}
    state = fields(src.sections()["state"])
    assert state == {"ssid_set": "1", "disabled": "0", "isolate": "1", "channel": "6", "htmode": "HT20", "forwards": "0",
                     "offload": "0", "view_port": "0", "acct": "1"}
    exec_src = router_source.RouterSource("192.168.8.1", key=str(keys / "router_exec_ed25519"), known_hosts=str(keys / "router_known_hosts"),
                                          remote=router_source.NEIGH_COMMAND, header=router_source.NEIGH_HEADER, runner=through_stub)
    assert exec_src.read_neigh() == parse_ip_neigh(routerstubs.NEIGH)
    # 공유기에 연결 기록이 없으면 "통신 없음"이 아니라 오류로 읽는다
    table = site.root / "proc" / "net" / "nf_conntrack"
    hidden = table.with_name("nf_conntrack.hidden")
    table.rename(hidden)
    try:
        with pytest.raises(router_source.CollectError) as e:
            src.read()
        assert "no-conntrack-records" in str(e.value)
    finally:
        hidden.rename(table)


def test_setup_again_keeps_keys_and_password(fresh, tmp_path):
    first = setup_router(fresh)
    assert first.returncode == 0, first.stdout + first.stderr
    keys = Path(fresh["ETC"]) / "keys"
    before = {p.name: p.read_bytes() for p in keys.iterdir()}
    foreign = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIForeignKeyOfSomeoneElse someone@laptop"
    auth = tmp_path / "router" / "etc" / "dropbear" / "authorized_keys"
    auth.write_text(auth.read_text() + foreign + "\n")
    # 두 번째: 아무것도 묻지 않는다 (공유기 열쇠는 적혀 있고, 관리용 열쇠로 들어가고, 비밀번호는 이미 있다)
    second = run(fresh, ROUTER / "setup_router.sh", "--channel", "11", stdin="")
    assert second.returncode == 0, second.stdout + second.stderr
    for said in ("already recorded", "the router already knows the admin key", "already exists, kept",
                 "The IoT Wi-Fi already exists on this router", "already set on the router is kept"):
        assert said in second.stdout, said
    assert {p.name: p.read_bytes() for p in keys.iterdir()} == before
    uci = routerstubs.uci(tmp_path)
    assert uci["wireless"]["companion_iot"]["key"] == PASSWORD and uci["wireless"]["radio0"]["channel"] == "11"
    lines = auth.read_text().splitlines()
    assert len([ln for ln in lines if ln.split()[-1].startswith("companion-")]) == 3        # 우리 열쇠가 두 번 들어가지 않는다
    assert foreign in lines                                                                  # 남이 넣어 둔 열쇠는 그대로
    # --new-password 를 주면 다시 묻는다. 원래 와이파이도 끌 수 있다
    third = run(fresh, ROUTER / "setup_router.sh", "--new-password", "--main-wifi-off", stdin="another-password-123\nanother-password-123\n")
    assert third.returncode == 0, third.stdout + third.stderr
    uci = routerstubs.uci(tmp_path)
    assert uci["wireless"]["companion_iot"]["key"] == "another-password-123"
    assert uci["wireless"]["default_radio0"]["disabled"] == "1" and uci["wireless"]["companion_iot"]["disabled"] == "0"


def test_setup_dry_run_touches_nothing(fresh, tmp_path):
    r = run(fresh, ROUTER / "setup_router.sh", "--dry-run", "--channel", "1", stdin="", STUB_UID="501")
    assert r.returncode == 0, r.stderr
    assert "(--dry-run: the commands below are only shown, not run)" in r.stdout
    assert "+ on the router: apply CompAnIon-IoT 1 192.168.50.1 <this Mac's Ethernet address> 192.168.8.2 keep" in r.stdout
    assert "a Wi-Fi name or address not given as an option stays as it is there" in r.stdout
    assert not (Path(fresh["ETC"]) / "keys").exists() and routerstubs.ssh_log(tmp_path) == []
    assert json.loads((tmp_path / "router" / "state.json").read_text()) == routerstubs.UCI_START


@pytest.mark.parametrize("args, said", [
    (("--channel", "14"), "--channel must be 1 to 13"),
    (("--ssid", "bad name; reboot"), "--ssid may only use letters"),
    (("--ssid", "x" * 33), "longer than 32"),
    (("--router", "192.168.8.1; reboot"), "--router is not an IPv4 address"),
    (("--router", "192.168.300.1"), "--router is not an IPv4 address"),
    (("--brain-ip", "192.168.9.2"), "must be in the router's LAN range"),
    (("--brain-ip", "192.168.8.1"), "must differ from the router's own address"),
    (("--iot-ip", "192.168.60.1; reboot"), "--iot-ip is not an IPv4 address"),
    (("--iot-ip", "192.168.60.7"), "--iot-ip must be a private address that ends in .1"),
    (("--iot-ip", "8.8.8.1"), "--iot-ip must be a private address that ends in .1"),
    (("--iot-ip", "172.32.0.1"), "--iot-ip must be a private address that ends in .1"),
    (("--iot-ip", "192.168.8.1"), "must not be in the router's LAN range"),
])
def test_setup_refuses_odd_values_before_connecting(fresh, tmp_path, args, said):
    r = run(fresh, ROUTER / "setup_router.sh", *args, stdin="")
    assert r.returncode == 1 and said in r.stderr
    assert routerstubs.ssh_log(tmp_path) == [] and not (Path(fresh["ETC"]) / "keys").exists()


def test_setup_stops_cleanly_when_it_cannot_go_on(fresh, tmp_path):
    state = tmp_path / "router" / "state.json"
    r = run(fresh, ROUTER / "setup_router.sh", "--frobnicate")
    assert r.returncode == 2 and "Unknown option" in r.stderr
    r = run(fresh, ROUTER / "setup_router.sh", STUB_UID="501")
    assert r.returncode == 1 and "Root is required" in r.stderr
    # 역할 사용자가 아직 없으면 (setup_mac.sh 를 먼저)
    r = run(fresh, ROUTER / "setup_router.sh", AUDIT_USER="_companion_nobody")
    assert r.returncode == 1 and "Run deploy/macos/setup_mac.sh first" in r.stderr
    # 공유기의 열쇠를 보고 "아니오"
    r = run(fresh, ROUTER / "setup_router.sh", stdin="n\n")
    assert r.returncode == 1 and "Nothing was changed on the router" in r.stdout
    assert not (Path(fresh["ETC"]) / "keys" / "router_known_hosts").exists()
    # 공유기가 답하지 않으면 (열쇠는 적어 두었지만 로그인이 안 됨)
    r = run(fresh, ROUTER / "setup_router.sh", stdin="y\n", STUB_SSH_DOWN="1")
    assert r.returncode == 1 and "could not log in to the router" in r.stderr
    assert json.loads(state.read_text()) == routerstubs.UCI_START               # 여기까지 공유기는 그대로다
    assert not list(Path("/tmp").glob("companion-router.*"))                    # 맥 쪽의 ssh 연결 폴더도 치웠다
    # 비밀번호가 짧거나, 두 번이 다르면 다시 묻는다
    r = run(fresh, ROUTER / "setup_router.sh", stdin=f"y\nshort\n{PASSWORD}\nnot the same one\n{PASSWORD}\n{PASSWORD}\n")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "It must be 12 to 63 characters." in r.stdout and "The two did not match." in r.stdout
    assert routerstubs.uci(tmp_path)["wireless"]["companion_iot"]["key"] == PASSWORD


def _upper_network(tmp_path: Path, address: str) -> None:
    """가짜 공유기가 윗단 망에서 받은 주소 (OpenWrt 의 함수 묶음 흉내)."""
    functions = tmp_path / "router" / "lib" / "functions"
    functions.mkdir(parents=True, exist_ok=True)
    (functions / "network.sh").write_text(
        'network_flush_cache() { :; }\n'
        'network_find_wan() { eval "$1=wan"; }\n'
        f'network_get_ipaddr() {{ [ "$2" = wan ] && eval "$1={address}"; }}\n')


def test_setup_gives_the_iot_wifi_a_range_of_its_own(fresh, tmp_path):
    """윗단 망이 IoT 와이파이와 같은 범위를 쓰면 바꾸기 전에 멈추고, --iot-ip 로 다른 범위를 줄 수 있다."""
    state = tmp_path / "router" / "state.json"
    _upper_network(tmp_path, "192.168.50.7")              # 192.168.50.x 를 쓰는 가정용 공유기 아래에 놓였다
    r = setup_router(fresh)
    assert r.returncode == 1 and "uses the same range the IoT Wi-Fi would get" in r.stderr and "--iot-ip 192.168.60.1" in r.stderr
    assert json.loads(state.read_text()) == routerstubs.UCI_START                # 공유기는 그대로다
    _upper_network(tmp_path, "192.168.8.7")               # 윗단 망이 이 공유기의 LAN 과 같은 범위
    r = setup_router(fresh)
    assert r.returncode == 1 and "uses the same range as this router's own LAN" in r.stderr
    assert json.loads(state.read_text()) == routerstubs.UCI_START
    _upper_network(tmp_path, "192.168.50.7")
    r = setup_router(fresh, "--iot-ip", "192.168.60.1")
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    uci = routerstubs.uci(tmp_path)
    assert uci["network"]["ciot"]["ipaddr"] == "192.168.60.1" and uci["network"]["ciot"]["netmask"] == "255.255.255.0"
    assert 'network.home_net must be "192.168.60.0/24,192.168.8.2/32"' in r.stdout
    assert "IoT-only Wi-Fi (CompAnIon-IoT, channel 6, 192.168.60.0/24)" in r.stdout
    status = fields(ctl(fresh, "status").stdout)
    assert (status["iot_ip"], status["wan_ip"]) == ("192.168.60.1", "192.168.50.7")
    # 기기 주소를 받는 명령들도 새 범위를 따른다
    refused = ctl(fresh, "forget", "192.168.50.21")
    assert refused.returncode == 1 and "forget only takes an address on the IoT Wi-Fi (192.168.60.x)" in refused.stderr
    # 다시 돌릴 때: 옵션으로 주지 않은 이름과 주소는 공유기에 있는 값 그대로다 (기본값으로 되돌아가 기기들이 떨어지지 않게)
    again = run(fresh, ROUTER / "setup_router.sh", "--ssid", "Lab-IoT", "--brain-ip", "192.168.8.9", stdin="")
    assert again.returncode == 0, again.stdout[-2000:] + again.stderr[-2000:]
    assert "keeping the IoT address range already set on the router: 192.168.60.0/24 (--iot-ip to change it)" in again.stdout
    assert "keeping the Wi-Fi name" not in again.stdout and "keeping the address already reserved" not in again.stdout
    uci = routerstubs.uci(tmp_path)
    assert uci["network"]["ciot"]["ipaddr"] == "192.168.60.1" and uci["wireless"]["companion_iot"]["ssid"] == "Lab-IoT"
    assert uci["dhcp"]["companion_brain"]["ip"] == "192.168.8.9"
    # 맥미니로 가는 통로(원격 보기, 실험용)를 열어 둔다: 지금의 맥미니 주소를 가리킨다
    assert ctl(fresh, "view-port", "on").returncode == 0 and ctl(fresh, "forward", "add", "8555").returncode == 0
    uci = routerstubs.uci(tmp_path)
    assert uci["firewall"]["companion_view"]["dest_ip"] == "192.168.8.9" and uci["firewall"]["companion_fwd_8555"]["dest_ip"] == "192.168.8.9"
    plain = run(fresh, ROUTER / "setup_router.sh", stdin="")
    assert plain.returncode == 0, plain.stdout[-2000:] + plain.stderr[-2000:]
    for said in ("keeping the Wi-Fi name already set on the router: Lab-IoT (--ssid to change it)",
                 "keeping the IoT address range already set on the router: 192.168.60.0/24 (--iot-ip to change it)",
                 "keeping the address already reserved for this Mac: 192.168.8.9 (--brain-ip to change it)",
                 "IoT-only Wi-Fi (Lab-IoT, channel 6, 192.168.60.0/24)",
                 'network.home_net must be "192.168.60.0/24,192.168.8.9/32"'):
        assert said in plain.stdout, said
    uci = routerstubs.uci(tmp_path)
    assert uci["network"]["ciot"]["ipaddr"] == "192.168.60.1" and uci["wireless"]["companion_iot"]["ssid"] == "Lab-IoT"
    assert uci["dhcp"]["companion_brain"]["ip"] == "192.168.8.9" and uci["wireless"]["companion_iot"]["key"] == PASSWORD
    # 맥미니의 주소를 바꾸면 열려 있던 통로도 새 주소를 따라간다 (옛 주소를 가리킨 채 남지 않는다). 이름은 그대로
    moved = run(fresh, ROUTER / "setup_router.sh", "--brain-ip", "192.168.8.2", stdin="")
    assert moved.returncode == 0, moved.stdout[-2000:] + moved.stderr[-2000:]
    uci = routerstubs.uci(tmp_path)
    assert uci["dhcp"]["companion_brain"]["ip"] == "192.168.8.2" and uci["wireless"]["companion_iot"]["ssid"] == "Lab-IoT"
    assert uci["firewall"]["companion_view"]["dest_ip"] == "192.168.8.2" and uci["firewall"]["companion_fwd_8555"]["dest_ip"] == "192.168.8.2"
    # 윗단 망이 바뀌어 지금 범위와 겹치게 되면, 다시 돌릴 때 그것도 알려 주고 멈춘다 (공유기에 있는 범위로 비교한다)
    _upper_network(tmp_path, "192.168.60.7")
    clash = run(fresh, ROUTER / "setup_router.sh", stdin="")
    assert clash.returncode == 1 and "uses the same range the IoT Wi-Fi would get" in clash.stderr and "--iot-ip 192.168.70.1" in clash.stderr


@pytest.mark.parametrize("wireless, want", [
    ([{".name": "radio0", ".type": "wifi-device", "hwmode": "11g", "channel": "auto"}], "radio0"),                 # 예전 OpenWrt
    ([{".name": "radio0", ".type": "wifi-device", "band": "5g", "channel": "36"},
      {".name": "radio1", ".type": "wifi-device", "band": "2g", "channel": "1"}], "radio1"),                       # 두 대역 공유기
    ([{".name": "mt7628", ".type": "wifi-device", "channel": "auto"}], "mt7628"),                                  # 표시가 없지만 하나뿐
    ([{".name": "a", ".type": "wifi-device", "channel": "auto"}, {".name": "b", ".type": "wifi-device", "channel": "auto"}], ""),
])
def test_radio_detection(fresh, tmp_path, wireless, want):
    setup_router(fresh)                               # 열쇠를 넣어 두고 (router_ctl 이 쓸 수 있게)
    state = json.loads((tmp_path / "router" / "state.json").read_text())
    state["wireless"] = wireless
    (tmp_path / "router" / "state.json").write_text(json.dumps(state))
    key = Path(fresh["ETC"]) / "keys" / "router_admin_ed25519"
    side = (ROUTER / "router_side.sh").read_text()
    r = subprocess.run(["ssh", "-i", str(key), "root@192.168.8.1", f"COMPANION_TEST_ROOT={tmp_path}/router sh -s -- probe"],
                       env=fresh, input=side, capture_output=True, text=True)
    assert fields(r.stdout)["radio"] == want
    if not want:
        again = run(fresh, ROUTER / "setup_router.sh", stdin="")
        assert again.returncode == 1 and "no 2.4GHz radio was found" in again.stderr


def side(env: dict, tmp: Path, *args: str) -> subprocess.CompletedProcess:
    """router_side.sh 를 가짜 공유기에서 바로 돌립니다 (ssh 를 거치지 않고)."""
    e = dict(env, PATH=f"{tmp}/router/bin")
    return subprocess.run([f"{tmp}/router/bin/sh", "-s", "--", *args], env=e, capture_output=True, text=True,
                          input=(ROUTER / "router_side.sh").read_text())


def test_router_side_checks_its_own_input(fresh, tmp_path):
    """맥 쪽 스크립트가 이미 검사하지만, 공유기에서 root 로 도는 쪽도 받은 값을 다시 검사한다."""
    untouched = json.loads((tmp_path / "router" / "state.json").read_text())
    good = ["CompAnIon-IoT", "6", "192.168.50.1", "aa:bb:cc:dd:ee:01", "192.168.8.2", "keep"]
    for position, bad, said in ((0, "x;reboot", "Wi-Fi name"), (1, "0", "channel must be 1 to 13"), (2, "50.1;x", "IoT address"),
                                (3, "zz:zz", "MAC"), (4, "$(reboot)", "Mac mini's address"), (5, "maybe", "keep or off")):
        args = list(good)
        args[position] = bad
        r = side(fresh, tmp_path, "apply", *args)
        assert r.returncode == 1 and r.stdout.startswith("problem=") and said in r.stdout and "### failed" in r.stdout, (bad, r.stdout)
    assert "apply needs 6 values" in side(fresh, tmp_path, "apply", "a").stdout
    assert "no Wi-Fi password was given and none is set yet" in side(fresh, tmp_path, "apply", *good).stdout
    assert "unknown command" in side(fresh, tmp_path, "frobnicate").stdout
    for args, said in ((("isolation", "maybe"), "on or off"), (("channel", "99"), "1 to 13"), (("forward", "add", "80", "192.168.8.2"), "1024 to 65535"),
                       (("forward", "add", "8555", "x;y"), "Mac mini's address"), (("view", "on"), "Mac mini's address"),
                       (("isolation", "off"), "not set up yet"), (("channel", "3"), "not set up yet"),
                       (("forget",), "needs a device address"), (("forget", "50.23;x"), "needs a device address"),
                       (("forget", "192.168.50.23"), "not set up yet")):
        r = side(fresh, tmp_path, *args)
        assert r.returncode == 1 and said in r.stdout, (args, r.stdout)
    # 공개키 묶음이 셋이 아니면 열쇠 목록을 건드리지 않는다
    pub = tmp_path / "router" / "tmp" / ".companion_keys"
    pub.write_text("ssh-ed25519 AAAA companion-audit\nssh-rsa BBBB companion-exec\n")
    r = side(fresh, tmp_path, "install-keys")
    assert r.returncode == 1 and "expected exactly 3 keys" in r.stdout
    auth = tmp_path / "router" / "etc" / "dropbear" / "authorized_keys"
    assert not auth.exists() or auth.read_text() == ""
    assert not pub.exists()
    assert json.loads((tmp_path / "router" / "state.json").read_text()) == untouched


# ---------------------------------------------------------------------------
# router_ctl.sh
# ---------------------------------------------------------------------------

def test_router_status_and_experiment_switches(site):
    status = ctl(site.env, "status")
    assert status.returncode == 0, status.stderr
    got = fields(status.stdout)
    assert (got["configured"], got["ssid"], got["isolate"], got["channel"], got["channel_now"]) == ("yes", "CompAnIon-IoT", "1", "6", "6")
    assert (got["iot_ip"], got["lan_ip"], got["brain_ip"], got["brain_mac"]) == ("192.168.50.1", "192.168.8.1", "192.168.8.2", "aa:bb:cc:dd:ee:01")
    assert (got["acct"], got["offload"], got["forwards"], got["view_port"], got["other_wifi_on"], got["scripts"]) == ("1", "0", "", "off", "1", "yes")
    assert "Note:" not in status.stdout and PASSWORD not in status.stdout
    # 윗단 망에서 공유기를 부르는 주소: OpenWrt 의 함수 묶음이 없으면 빈칸, 있으면 그 답
    assert got["wan_ip"] == ""
    functions = site.root / "lib" / "functions"
    functions.mkdir(parents=True)
    (functions / "network.sh").write_text(
        ': "$NOT_SET_ANYWHERE"\n'                       # 진짜 파일은 set -u 를 생각하고 쓴 것이 아니다
        'network_flush_cache() { :; }\n'
        'network_find_wan() { eval "$1=wan"; }\n'
        'network_get_ipaddr() { [ "$2" = wan ] && eval "$1=192.168.0.37"; }\n')
    try:
        assert fields(ctl(site.env, "status").stdout)["wan_ip"] == "192.168.0.37"
    finally:
        shutil.rmtree(site.root / "lib")
    try:
        # 기기 간 격리 끄기 (실험): 상태에 남았다고 알려 준다
        off = ctl(site.env, "isolation", "off")
        assert off.returncode == 0 and "isolate=0" in off.stdout and "put it back" in off.stdout
        assert routerstubs.uci(site.tmp)["wireless"]["companion_iot"]["isolate"] == "0"
        assert "Note: client isolation is off." in ctl(site.env, "status").stdout
        # 채널 옮기기 (실험): 설정 파일과 다르다고 알려 준다
        moved = ctl(site.env, "channel", "11")
        assert moved.returncode == 0 and "channel=11" in moved.stdout
        assert "Note: the router is set to channel 11 but network.wifi_channel in the config says 6." in ctl(site.env, "status").stdout
        assert "Note: the radio is on channel 3 although channel 11 is set." in ctl(site.env, "status", IWINFO_CHANNEL="3").stdout
        # 실험용 중계 포트 열기
        fwd = ctl(site.env, "forward", "add", "8555")
        assert fwd.returncode == 0 and "now reaches 192.168.8.2:8555" in fwd.stdout
        rule = routerstubs.uci(site.tmp)["firewall"]["companion_fwd_8555"]
        assert (rule[".type"], rule["src"], rule["src_dport"], rule["dest_ip"], rule["dest_port"], rule["target"]) == \
            ("redirect", "wan", "8555", "192.168.8.2", "8555", "DNAT")
        assert "Note: experiment ports are still open (8555)." in ctl(site.env, "status").stdout
        # 제품의 원격 보기 포트는 실험용으로 열 수 없고, 따로 켠다
        refused = ctl(site.env, "forward", "add", "8554")
        assert refused.returncode == 1 and "the router did not do it" in refused.stderr and "remote-view port" in refused.stderr
        assert ctl(site.env, "forward", "add", "80").returncode == 1
        view = ctl(site.env, "view-port", "on")
        assert view.returncode == 0 and "view_port=on" in view.stdout
        assert routerstubs.uci(site.tmp)["firewall"]["companion_view"]["dest_port"] == "8554"
        assert "Note: the remote-view port (8554)" in ctl(site.env, "status").stdout
        # forward clear 는 실험용만 닫는다
        cleared = ctl(site.env, "forward", "clear")
        assert cleared.returncode == 0 and "cleared=1" in cleared.stdout
        fw = routerstubs.uci(site.tmp)["firewall"]
        assert "companion_fwd_8555" not in fw and "companion_view" in fw
    finally:
        for args in (("isolation", "on"), ("channel", "6"), ("forward", "clear"), ("view-port", "off")):
            assert ctl(site.env, *args).returncode == 0
    back = fields(ctl(site.env, "status").stdout)
    assert (back["isolate"], back["channel"], back["forwards"], back["view_port"]) == ("1", "6", "", "off")


FAKE_CONNTRACK = r'''#!/bin/sh
# 가짜 conntrack: -D -s 주소, -D -d 주소 만 압니다. 진짜처럼 원래 방향(줄에서 처음 나오는 src=, dst=)만 봅니다
echo "conntrack $*" >> "$COMPANION_TEST_ROOT/calls.log"
[ -n "${FAKE_CONNTRACK_DELETES_NOTHING:-}" ] && exit 1
f="$COMPANION_TEST_ROOT/proc/net/nf_conntrack"
case "$1 $2" in "-D -s") want="src=$3" ;; "-D -d") want="dst=$3" ;; *) exit 2 ;; esac
awk -v want="$want" '{
  first = ""
  for (i = 1; i <= NF; i++) if (substr($i, 1, 4) == substr(want, 1, 4)) { first = $i; break }
  if (first != want) print
}' "$f" > "$f.new"
mv "$f.new" "$f"
'''


def test_router_forgets_one_device_between_scenarios(site):
    """시나리오 사이에 그 기기의 연결 기록을 지운다 (라즈베리파이판의 conntrack -D 두 줄에 해당)."""
    records = site.root / "proc" / "net" / "nf_conntrack"
    tool = site.root / "bin" / "conntrack"
    calls = site.root / "calls.log"
    camera = "192.168.50.23"
    try:
        # conntrack 명령이 없는 공유기: OpenWrt 커널의 기능대로 그 파일에 주소를 씁니다.
        # (가짜 공유기의 그 파일은 보통 파일이라 주소만 남습니다. 진짜 커널이 기록을 지우는지는 여기서 알 수 없습니다)
        r = ctl(site.env, "forget", camera)
        assert r.returncode == 0, r.stderr
        assert f"Connection records that name {camera}: 2 before, 0 right after" in r.stdout
        assert "companionctl.sh restart audit" in r.stdout and "Note:" not in r.stdout
        assert records.read_text() == camera + "\n"
        # conntrack 명령이 있는 공유기: 그 기기가 연 것(-s)과 그 기기로 들어온 것(-d)을 지웁니다
        records.write_text(routerstubs.CONNTRACK)
        tool.write_text(FAKE_CONNTRACK)
        tool.chmod(0o755)
        before = len(calls.read_text().splitlines())
        r = ctl(site.env, "forget", camera)
        assert r.returncode == 0 and "2 before, 0 right after" in r.stdout, r.stdout + r.stderr
        assert calls.read_text().splitlines()[before:] == [f"conntrack -D -s {camera}", f"conntrack -D -d {camera}"]
        assert records.read_text() == ""
        # 다른 기기의 기록은 남는다
        other = routerstubs.CONNTRACK.replace("192.168.50.23", "192.168.50.99")
        records.write_text(routerstubs.CONNTRACK + other)
        assert ctl(site.env, "forget", camera).returncode == 0
        assert records.read_text() == other
        # 지워지지 않았으면 기다리라고 알려 준다
        records.write_text(routerstubs.CONNTRACK)
        r = ctl(site.env, "forget", camera, FAKE_CONNTRACK_DELETES_NOTHING="1")
        assert r.returncode == 0 and "2 before, 2 right after" in r.stdout
        assert "Note: nothing seems to have been deleted. Instead, wait 3 minutes" in r.stdout
        # IoT 와이파이의 기기 주소만 받는다
        for address, said in (("192.168.8.2", "only takes an address on the IoT Wi-Fi (192.168.50.x)"),
                              ("203.0.113.9", "only takes an address on the IoT Wi-Fi"),
                              ("192.168.50.1", "the router's own address")):
            r = ctl(site.env, "forget", address)
            assert r.returncode == 1 and "the router did not do it" in r.stderr and said in r.stderr, (address, r.stderr)
        assert records.read_text() == routerstubs.CONNTRACK
        # 지울 방법이 없는 공유기
        tool.unlink()
        records.unlink()
        r = ctl(site.env, "forget", camera)
        assert r.returncode == 1 and "can delete connection records neither with the conntrack command nor through" in r.stderr
    finally:
        tool.unlink(missing_ok=True)
        records.write_text(routerstubs.CONNTRACK)


def test_router_leases_list_only_the_iot_wifi(site):
    assert "No device has an address on the IoT Wi-Fi right now." in ctl(site.env, "leases").stdout
    leases = site.root / "tmp" / "dhcp.leases"
    leases.write_text("1765400000 aa:bb:cc:00:00:10 192.168.50.23 tapo-c200 01:aa\n"
                      "1765400000 aa:bb:cc:dd:ee:01 192.168.8.2 companion-brain *\n")
    try:
        out = ctl(site.env, "leases").stdout
        assert "aa:bb:cc:00:00:10 192.168.50.23   tapo-c200" in out and "192.168.8.2" not in out
    finally:
        leases.unlink()


def test_router_ctl_dry_run_and_bad_input(site):
    before = json.loads((site.root / "state.json").read_text())
    calls = len(routerstubs.ssh_log(site.tmp))
    for args in (("status",), ("isolation", "off"), ("channel", "1"), ("forward", "add", "9000"), ("forward", "clear"),
                 ("forget", "192.168.50.23"), ("view-port", "on"), ("remove",)):
        r = ctl(site.env, "--dry-run", *args, STUB_UID="501")
        assert r.returncode == 0 and "would run on the router (192.168.8.1)" in r.stdout, (args, r.stderr)
    assert len(routerstubs.ssh_log(site.tmp)) == calls and json.loads((site.root / "state.json").read_text()) == before
    for args, said in ((("isolation", "maybe"), "on or off"), (("channel", "40"), "1 to 13"), (("forward", "add", "x"), "port number"),
                       (("forward",), "add PORT or clear"), (("view-port",), "on or off"), (("forget",), "forget takes the address"),
                       (("forget", "192.168.50.23;reboot"), "forget takes the address"), (("forget", "camera"), "forget takes the address"),
                       (("frobnicate",), "Unknown command"), ((), "")):
        r = ctl(site.env, *args)
        assert r.returncode == 2 and said in r.stderr, (args, r.stderr)
    assert len(routerstubs.ssh_log(site.tmp)) == calls
    r = ctl(site.env, "status", STUB_UID="501")
    assert r.returncode == 1 and "root is required to read the admin key" in r.stderr
    r = ctl(site.env, "status", ETC=str(site.tmp / "nowhere"))
    assert r.returncode == 1 and "router_admin_ed25519 not found" in r.stderr
    r = ctl(site.env, "status", STUB_SSH_DOWN="1")
    assert r.returncode == 1 and "did not finish on the router" in r.stderr
    assert json.loads((site.root / "state.json").read_text()) == before


def test_remove_takes_only_our_settings_off(fresh, tmp_path):
    assert setup_router(fresh).returncode == 0
    assert ctl(fresh, "forward", "add", "8555").returncode == 0 and ctl(fresh, "view-port", "on").returncode == 0
    auth = tmp_path / "router" / "etc" / "dropbear" / "authorized_keys"
    foreign = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIForeignKeyOfSomeoneElse someone@laptop"
    auth.write_text(auth.read_text() + foreign + "\n")
    r = ctl(fresh, "remove")
    assert r.returncode == 0 and "removed=yes" in r.stdout, r.stdout + r.stderr
    uci = routerstubs.uci(tmp_path)
    names = {name for config in ("network", "wireless", "dhcp", "firewall") for name in uci[config]}
    assert not [n for n in names if "ciot" in n or "companion" in n]
    assert uci["wireless"]["default_radio0"] == routerstubs.UCI_START["wireless"][1]
    assert uci["network"]["lan"] == routerstubs.UCI_START["network"][0]
    assert auth.read_text().splitlines() == [foreign]
    assert not (tmp_path / "router" / "usr" / "bin" / "companion-stats").exists()
    assert not (tmp_path / "router" / "etc" / "sysctl.d" / "90-companion.conf").exists()
    assert (Path(fresh["ETC"]) / "keys" / "router_admin_ed25519").exists()         # 맥 쪽 열쇠는 남겨 둔다
    # 지운 뒤에는 관리용 열쇠로도 들어갈 수 없다
    again = ctl(fresh, "status")
    assert again.returncode == 1


# ---------------------------------------------------------------------------
# check_install_mac.sh
# ---------------------------------------------------------------------------

PYTHON_APP = "/Library/Frameworks/Python.framework/Versions/3.13/Resources/Python.app/Contents/MacOS/Python"
RUNNING = [
    f"_companion_hub {PYTHON_APP} -m companion hub --config /etc/companion/config.yaml",        # 맥의 파이썬은 이렇게 다시 뜬다
    "_companion_exec /opt/companion/venv/bin/python -m companion exec --config /etc/companion/config.yaml",
    "_companion_audit /opt/companion/venv/bin/python3.13 -m companion audit --config /etc/companion/config.yaml",
    "_companion_screen /opt/companion/venv/bin/python -m companion screen --config /etc/companion/config.yaml",
    "_companion_app /opt/companion/venv/bin/python -m companion app --config /etc/companion/config.yaml",
    "root sudo -u _companion_exec /opt/companion/venv/bin/python -m companion say hello",       # 도구를 부른 껍데기: 문제 아님
]


def check(site, **extra: str) -> tuple[int, list[str]]:
    r = run(site.env, Path(site.env["PREFIX"]) / "deploy" / "macos" / "check_install_mac.sh", **extra)
    assert r.returncode in (0, 1), r.stdout[-2000:] + r.stderr[-2000:]
    assert "command not found" not in r.stderr and "unbound variable" not in r.stderr and "syntax error" not in r.stderr, r.stderr
    return r.returncode, r.stdout.splitlines()


def test_install_check_agrees_with_what_setup_made(site):
    """설치 스크립트가 정한 주인과 권한, 공유기 설정이 설치 확인이 기대하는 것과 맞는다.

    가짜 환경에는 진짜 허브가 없어서 버스 소켓 한 가지만 PROBLEM 으로 남습니다 (그 부분은 실제 맥에서 봅니다).
    맥 앱 창구는 진짜 것을 설치된 설정으로 띄워서 봅니다 (빈 포트 하나에).
    """
    from companion.appgate.server import AppGate
    from companion.bus import LocalBus
    from companion.config import load_config

    macstubs.set_running(site.tmp, RUNNING)
    gate = AppGate(load_config(site.env["CONFIG"]), LocalBus().as_role("app"), port=0)
    assert gate.start()
    gate_port = gate.bound_port
    try:
        code, lines = check(site, APP_PORT=str(gate_port))
    finally:
        gate.stop()
    problems = [ln for ln in lines if ln.startswith("PROBLEM")]
    assert problems == ["PROBLEM  socket not found (the hub is off)"], "\n".join(problems)
    assert code == 1 and lines[-1] == "Problems: 1. Check the lines above that start with PROBLEM."
    assert "SKIPPED  no socket, so this could not be checked" in lines
    ok = [ln[9:] for ln in lines if ln.startswith("OK")]
    for want in (
        "hub: running as user _companion_hub", "no CompAnIon process running as root",
        "_companion_hub can write to its own records folder", "_companion_exec cannot change the audit's model and baseline",
        "_companion_audit cannot change the hub's case log", "_companion_exec cannot change the folder that holds the bus socket",
        "_companion_screen cannot change the program code", "_companion_audit cannot change the config file",
        "_companion_exec cannot change the audit log", "_companion_audit cannot change the exec log",
        "_companion_exec can read its own key file", "_companion_audit cannot read the executive's keys",
        "_companion_hub cannot read the audit's keys",
        "_companion_audit can read its router key (traffic records)", "_companion_exec cannot read the audit's router key",
        "_companion_exec can read its router key (address table)", "_companion_audit cannot read the executive's router key",
        "_companion_screen cannot read the router admin key",
        "the audit's key reads the traffic records (2 connections, 2 devices listed)",
        "the audit's key runs nothing but its one read command", "per-connection byte counting is on (the router's nf_conntrack_acct = 1)",
        "flow offloading is off (every packet is counted)", "the executive's key reads the address table",
        "the executive's key runs nothing but its one read command",
        "the audit service's log shows no read problem since it last started",
        "the hub holds the port open (it claims the port for itself while it runs)",
        "the IoT Wi-Fi is set up and on", "the router is set to channel 6 (same as the config)", "channel width 20MHz",
        "devices on the IoT Wi-Fi cannot talk to each other (client isolation)", "the radio is on channel 6 right now",
        "this Mac has the address reserved for it on the router (192.168.8.2)", "network.home_net lists this Mac (192.168.8.2/32)",
        "network.home_net covers the IoT Wi-Fi's addresses (192.168.50.x)",
        "config check passed", "no experiment options on the audit service", "protection separation (product)",
        "no experiment port is open on the router",
        "app: running as user _companion_app", "_companion_app can write to its own folder (history, connection code)",
        "_companion_app cannot change the audit's model and baseline", "_companion_exec cannot read the app gateway's folder (connection code)",
        "_companion_audit cannot read the app gateway's folder (connection code)", "_companion_app cannot read the executive's keys",
        "_companion_app cannot read the audit's router key", "_companion_app cannot change the config file",
        "_companion_app cannot change the folder that holds the bus socket",
        "the app gateway answers on port %d" % gate_port, "without the connection code it shows nothing (401)",
        "only apps on this Mac can reach the gateway (app.host 127.0.0.1)",
    ):
        assert want in ok, want
    notes = "\n".join(ln for ln in lines if ln.startswith("NOTE"))
    for want in ("macOS lets every user open a USB serial port", "the Mac may go to sleep by itself (pmset sleep = 1)",
                 "after a power cut the Mac stays off", "FileVault is on",
                 "this Mac's own Wi-Fi (en1) is on. Turn it off and keep it off",
                 "the router's original Wi-Fi is on. Whatever joins it sits on the same LAN as this Mac"):
        assert want in notes, want
    assert "remote-view port" not in notes
    # 확인은 아무것도 바꾸지 않는다
    assert routerstubs.uci(site.tmp)["wireless"]["companion_iot"]["isolate"] == "1"
    assert macstubs.launchctl(site.tmp)["calls"] == []


def test_app_code_is_read_as_the_app_user(site):
    """companionctl.sh app-code: 앱 창구의 숨은 사용자로 연결 코드를 읽어 보여 주고, --new 는 코드를 바꾼다."""
    script = Path(site.env["PREFIX"]) / "deploy" / "macos" / "companionctl.sh"
    first = run(site.env, script, "app-code")
    assert first.returncode == 0, first.stdout + first.stderr
    found = re.search(r"Code for the CompAnIon app:  ([A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4})$", first.stdout, re.M)
    assert found, first.stdout
    log = Path(site.env["STUB_LOG"]).read_text()
    assert "sudo as _companion_app: " in log and "-m companion app-code --config " + site.env["CONFIG"] in log
    again = run(site.env, script, "app-code")
    assert found.group(1) in again.stdout                                  # 읽기만 해서는 바뀌지 않는다
    pairing = site.tmp / "var" / "lib" / "companion" / "app" / "pairing.json"
    assert oct(pairing.stat().st_mode & 0o777) == "0o600"                   # 코드 파일은 앱 창구만 읽는다
    new = run(site.env, script, "app-code", "--new")
    assert new.returncode == 0 and "A new code was made" in new.stdout
    assert found.group(1) not in new.stdout and json.loads(pairing.read_text())["code"] in new.stdout
    bad = run(site.env, script, "app-code", "now")
    assert bad.returncode == 2 and "app-code takes only --new" in bad.stderr
    user = run(site.env, script, "app-code", STUB_UID="501")
    assert user.returncode == 1 and "Root is required" in user.stderr


def test_install_check_reports_leftovers_and_a_blocked_service(site):
    """실험 설정이 남았을 때, 그리고 터미널에서는 읽히는데 서비스만 공유기에 못 닿을 때를 알려 준다."""
    env = site.env
    log = Path(env["LOGDIR"]) / "audit.log"
    experiment = Path(env["EXPERIMENT_PLIST"])
    macstubs.set_running(site.tmp, RUNNING[:2] + [
        "_companion_audit /opt/companion/venv/bin/python -m companion audit --config /etc/companion/config.yaml --standin number=blind",
        f"root {PYTHON_APP} -m companion screen --config /etc/companion/config.yaml",             # root 로 뜬 화면
    ])
    try:
        for args in (("isolation", "off"), ("channel", "11"), ("forward", "add", "8555"), ("view-port", "on")):
            assert ctl(env, *args).returncode == 0
        experiment.parent.mkdir(parents=True, exist_ok=True)
        experiment.write_text("x")
        (site.tmp / "lsof_nothing").write_text("")
        state = json.loads((site.root / "state.json").read_text())
        original = next(x for x in state["wireless"] if x.get(".name") == "default_radio0")
        original["disabled"] = "1"                     # setup_router.sh --main-wifi-off 를 한 공유기
        (site.root / "state.json").write_text(json.dumps(state))
        log.write_text("2026-12-10 09:00:00,000 companion.audit INFO audit up: every 60 s\n"
                       "2026-12-10 09:01:00,000 companion.audit WARNING cannot read traffic records: ssh to the router "
                       "(root@192.168.8.1) failed (exit status 255: ssh: connect to host 192.168.8.1 port 22: No route to host)\n")
        code, lines = check(site, STUB_MY_IP="192.168.8.57", STUB_PMSET_SLEEP="0", STUB_PMSET_AUTORESTART="1", STUB_FILEVAULT="Off",
                            STUB_WIFI_POWER="Off")
    finally:
        for args in (("isolation", "on"), ("channel", "6"), ("forward", "clear"), ("view-port", "off")):
            assert ctl(env, *args).returncode == 0
        experiment.unlink(missing_ok=True)
        (site.tmp / "lsof_nothing").unlink(missing_ok=True)
        log.write_text("")
        state = json.loads((site.root / "state.json").read_text())
        next(x for x in state["wireless"] if x.get(".name") == "default_radio0").pop("disabled", None)
        (site.root / "state.json").write_text(json.dumps(state))
    problems = "\n".join(ln for ln in lines if ln.startswith("PROBLEM"))
    for want in (
        "screen: no process running as user _companion_screen",
        "a CompAnIon process is running as root (role separation is not in effect)",
        "the running audit service cannot read the router although the same read works from this Terminal. macOS may be blocking "
        "the service's local network access (deploy/macos/README.md section 9)",
        "No route to host",
        "the hub is running but does not hold",
        "the router is set to channel 11 but the config says 6",
        "client isolation is off on the IoT Wi-Fi",
        "the radio is on channel 11 right now although the config says 6",
        "this Mac does not have the address reserved for it on the router (192.168.8.2)",
        "the audit service has experiment options applied",
        "experiment ports are still open on the router (1)",
    ):
        assert want in problems, want
    assert code == 1
    notes = "\n".join(ln for ln in lines if ln.startswith("NOTE"))
    assert "the remote-view port (8554) is passed in" in notes and "FileVault" not in notes and "go to sleep" not in notes
    assert "original Wi-Fi" not in notes and "own Wi-Fi" not in notes
    assert "OK       the Mac does not go to sleep by itself" in lines and "OK       the Mac turns itself back on after a power cut" in lines
    assert "OK       this Mac's own Wi-Fi is off (it reaches everything through the cable to the IoT router)" in lines
    # 실험 파일은 치웠는데 감사가 아직 실험 옵션으로 돌고 있을 때도 잡는다. 와이파이 구멍이 없는 맥이면 그 줄은 건너뛴다
    code, lines = check(site, STUB_WIFI_POWER="none")
    assert any(ln.startswith("PROBLEM  the running audit was started with experiment options although the experiment file is gone") for ln in lines)
    assert "SKIPPED  no Wi-Fi port was found on this Mac, so its Wi-Fi was not checked" in lines
    macstubs.set_running(site.tmp, RUNNING)
    # 설정의 home_net 이 공유기의 IoT 범위를 담지 않을 때 (공유기를 --iot-ip 로 다른 범위에 두고 설정을 안 고친 경우)
    other = site.etc / "config-other.yaml"
    text = Path(env["CONFIG"]).read_text(encoding="utf-8")
    assert text.count("192.168.50.0/24,192.168.8.2/32") == 1
    other.write_text(text.replace("192.168.50.0/24,192.168.8.2/32", "192.168.60.0/24,192.168.8.2/32"), encoding="utf-8")
    try:
        code, lines = check(site, CONFIG=str(other))
    finally:
        other.unlink()
    assert any(ln.startswith("PROBLEM  network.home_net in the config (192.168.60.0/24,192.168.8.2/32) does not cover the IoT Wi-Fi's "
                             "addresses (192.168.50.x). Put 192.168.50.0/24 there") for ln in lines), "\n".join(lines)
    assert "OK       network.home_net lists this Mac (192.168.8.2/32)" in lines


def test_audit_log_check_looks_only_at_the_current_run(tmp_path):
    """서비스가 공유기를 못 읽는지는 그 서비스의 기록에서 본다: 마지막으로 켜진 뒤의 줄만, 그리고 다시 읽히면 괜찮은 것으로."""
    script = (MAC / "check_install_mac.sh").read_text(encoding="utf-8")
    program = re.search(r"failing=\$\(awk '([^']+)' \"\$LOGDIR/audit\.log\"\)", script).group(1)
    up, bad, good = (" companion.audit INFO audit up: every 60 s", " companion.audit WARNING cannot read traffic records: boom",
                     " companion.audit INFO traffic records readable again")

    def failing(*lines: str) -> str:
        path = tmp_path / "audit.log"
        path.write_text("".join(f"2026-12-10 10:00:0{n}{line}\n" for n, line in enumerate(lines)))
        return subprocess.run(["awk", program, str(path)], capture_output=True, text=True, check=True).stdout.strip()

    assert failing() == "" and failing(up) == ""
    assert failing(up, bad).endswith("cannot read traffic records: boom")
    assert failing(up, bad, good) == ""                    # 다시 읽혔다
    assert failing(up, bad, good, bad) != ""               # 또 끊겼다
    assert failing(up, bad, up) == ""                      # 그 뒤에 다시 켜졌고 그 뒤로는 문제가 없다
    assert failing(bad, up, bad) != ""
    # 서비스가 실제로 남기는 글과 같은 말을 찾고 있는가
    service = (ROOT / "pi" / "companion" / "audit" / "service.py").read_text(encoding="utf-8")
    main = (ROOT / "pi" / "companion" / "__main__.py").read_text(encoding="utf-8")
    assert "cannot read traffic records" in service and "traffic records readable again" in service
    assert "audit up: " in service + main


def test_install_check_needs_root_and_an_install(tmp_path):
    env = macstubs.make(tmp_path)
    r = run(env, MAC / "check_install_mac.sh", STUB_UID="501")
    assert r.returncode == 2 and "Root is required" in r.stderr
    r = run(env, MAC / "check_install_mac.sh")
    assert r.returncode == 2 and "run deploy/macos/setup_mac.sh first" in r.stderr
