"""맥미니판 설치와 운영 스크립트(deploy/macos/*.sh)를 가짜 맥 도구로 끝까지 돌려 보는 시험.

tests/macstubs.py 가 dscl, launchctl, sudo, chown 같은 맥의 도구를 흉내 내는 작은 스크립트를 PATH 앞에 둡니다.
그래서 이 시험들은 리눅스에서도 돌고, 진짜 맥에서 돌려도 그 맥의 사용자, 서비스, 네트워크를 건드리지 않습니다
(설치 위치도 모두 임시 폴더로 돌려 둡니다).

여기서 확인하는 것: 스크립트의 흐름, 따옴표 처리, 무엇을 어떤 차례로 부르는지, 다시 돌려도 같은 결과인지,
틀린 입력에서 아무것도 바꾸지 않고 멈추는지.
확인하지 못하는 것: 진짜 macOS 의 dscl, launchd, 파일 권한이 그 명령을 어떻게 받아들이는지
(docs/VERIFICATION.md section 14). 그것은 실제 맥에서 deploy/macos/check_install_mac.sh 로 봅니다.
"""

from __future__ import annotations

import json
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import macstubs
from companion.config import load_config

ROOT = Path(__file__).resolve().parents[2]
MAC = ROOT / "deploy" / "macos"
ROUTER = ROOT / "deploy" / "router"
pytestmark = [
    pytest.mark.skipif(not MAC.is_dir(), reason="only the pi folder was copied, without the deploy folder"),
    pytest.mark.skipif(shutil.which("bash") is None, reason="bash not found"),
]

BASH_SCRIPTS = [MAC / "setup_mac.sh", MAC / "companionctl.sh", MAC / "audit_experiment_mac.sh", MAC / "kiosk_mac.sh",
                MAC / "check_install_mac.sh", ROUTER / "setup_router.sh", ROUTER / "router_ctl.sh", ROUTER / "common.sh"]
ROUTER_SIDE = [ROUTER / "router_side.sh", ROUTER / "companion-stats", ROUTER / "companion-neigh"]
ROLES = ("hub", "exec", "audit", "screen", "app")


def run(env: dict, script: Path, *args: str, stdin: str = "", **extra: str) -> subprocess.CompletedProcess:
    e = dict(env)
    e.update(extra)
    return subprocess.run(["bash", str(script), *args], env=e, input=stdin, capture_output=True, text=True, timeout=180)


def code_lines(path: Path) -> str:
    """주석 줄을 뺀 글 (줄 끝 주석은 남습니다)."""
    return "\n".join(ln for ln in path.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("#"))


def mode(path: Path) -> str:
    return oct(path.stat().st_mode & 0o7777)[2:]


# ---------------------------------------------------------------------------
# 문법, 그리고 맥의 오래된 bash(3.2)와 공유기의 셸에서 못 쓰는 것
# ---------------------------------------------------------------------------

# bash 4 이상에서만 되는 문법. 맥의 /bin/bash 는 3.2 라서 쓰면 그 자리에서 멈춥니다
BASH4_ONLY = [
    (r"\b(declare|local|typeset)\s+-[a-zA-Z]*[Aegn]", "associative arrays, declare -g and namerefs"),
    (r"\b(mapfile|readarray|coproc)\b", "mapfile, readarray, coproc"),
    (r"\$\{[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?(,,?|\^\^?)", "case conversion ${v,,} ${v^^}"),
    (r"\$\{[A-Za-z_][A-Za-z0-9_]*@[A-Za-z]\}", "${v@Q} style expansions"),
    (r"\|&|&>>", "|& and &>>"),
    (r";;&|;&", "case fall-through ;& and ;;&"),
    (r"\[\[\s+-v\s", "[[ -v name ]]"),
    (r"\bwait\s+-n\b", "wait -n"),
    (r"\$\{[A-Za-z_][A-Za-z0-9_]*\[-[0-9]+\]\}", "negative array index"),
    (r"\bread\b[^\n|;]*\s-t\s*0?\.[0-9]", "read -t with a fraction"),
    (r"\bshopt\s+-s\s+(globstar|lastpipe|inherit_errexit)", "shopt options newer than 3.2"),
    (r"\$EPOCH(SECONDS|REALTIME)|\$\{EPOCH", "EPOCHSECONDS"),
]


@pytest.mark.parametrize("script", BASH_SCRIPTS, ids=lambda p: p.name)
def test_bash_scripts_parse_and_avoid_bash4(script):
    r = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    text = code_lines(script)
    assert "`" not in text, "a ` inside double quotes runs as a command. Do not use one"
    for pattern, what in BASH4_ONLY:
        found = re.search(pattern, text)
        assert not found, f"{script.name} uses {what} ({found.group(0)!r}): macOS ships bash 3.2"
    # set -u 아래에서 bash 3.2 는 빈 배열 "${a[@]}" 를 펴다가 멈춥니다 ("$@" 도 버전에 따라 그렇습니다).
    # 그래서 배열은 비지 않는 SSH_OPTS 하나만 쓰고, 맨 바깥의 인자는 ${1+"$@"} 로 넘깁니다
    arrays = set(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\[[@*]\]", text))
    assert arrays <= {"SSH_OPTS", "BASH_SOURCE"}, f"{script.name} expands arrays that may be empty: {arrays}"
    if "set -euo pipefail" in text or "set -uo pipefail" in text:
        for n, line in enumerate(text.splitlines(), 1):
            if re.search(r'(?<!\+)"\$@"', line) and "()" not in line and "run " not in line and "exec " not in line:
                # 함수 안에서 인자를 그대로 넘기는 줄은 괜찮습니다 (그 함수는 늘 인자와 함께 불립니다)
                assert re.search(r"^\s+", line), f"{script.name}:{n} expands \"$@\" at the top level under set -u"


@pytest.mark.parametrize("script", ROUTER_SIDE, ids=lambda p: p.name)
def test_router_side_scripts_are_plain_sh(script):
    """공유기의 셸은 busybox ash 입니다. bash 에만 있는 문법을 쓰면 공유기에서 멈춥니다."""
    text = code_lines(script)
    assert script.read_text(encoding="utf-8").startswith("#!/bin/sh\n")
    assert "`" not in text
    for pattern, what in [(r"\[\[", "[[ ]]"), (r"\bfunction\s", "function keyword"), (r"(?<!\$)\(\(", "(( )) as a command"),
                          (r"\b(declare|typeset|local)\b", "declare, typeset, local"), (r"=\(", "arrays"),
                          (r"\$\{[A-Za-z_][A-Za-z0-9_]*(//|:[0-9])", "${v//a/b} and ${v:0:1}"),
                          (r"<<<|\bsource\s|&>|(?:^|[\s=(])\$'", "here-strings, source, &>, $'..'"),
                          (r"\[ [^\]]* == ", "== inside [ ]")]:
        found = re.search(pattern, text)
        assert not found, f"{script.name} uses {what} ({found.group(0)!r})"
    shells = [s for s in ("dash", "busybox") if shutil.which(s)]
    if not shells:
        pytest.skip("neither dash nor busybox is here to check the syntax")
    for shell in shells:
        cmd = ["busybox", "ash", "-n", str(script)] if shell == "busybox" else ["dash", "-n", str(script)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        assert r.returncode == 0, f"{shell}: {r.stderr}"


def test_router_read_scripts_take_no_input_and_change_nothing():
    """감사와 행정의 열쇠에 묶이는 두 스크립트: 인자도 환경도 보지 않고, 쓰는 명령이 없어야 한다."""
    for name in ("companion-stats", "companion-neigh"):
        text = re.sub(r"'[^']*'", "''", code_lines(ROUTER / name))       # 작은따옴표 안(awk 의 $1 등)은 셸이 풀지 않는다
        assert "PATH=/usr/sbin:/usr/bin:/sbin:/bin" in text            # 부른 쪽의 PATH 를 믿지 않는다
        for word in ("$1", "$@", "$*", "SSH_ORIGINAL_COMMAND", "eval", "COMPANION_TEST_ROOT"):
            assert word not in text, f"{name} looks at {word}"
        for writer in (" > ", ">>", "uci set", "uci commit", "uci -q set", "uci delete", "rm ", "mv ", "chmod", "wifi", "reboot", "sysctl -w"):
            assert writer not in text.replace("2>/dev/null", "").replace(">/dev/null 2>&1", ""), f"{name} contains {writer!r}"
    assert "conntrack" not in code_lines(ROUTER / "companion-neigh")      # 행정은 연결 기록을 받지 않는다


def test_help_texts_show_the_usage_block():
    for script, first in ((MAC / "setup_mac.sh", "CompAnIon Mac mini edition: setup script"),
                          (ROUTER / "setup_router.sh", "CompAnIon Mac mini edition: sets up the small OpenWrt router"),
                          (MAC / "companionctl.sh", "CompAnIon Mac mini edition: start, stop"),
                          (MAC / "audit_experiment_mac.sh", "CompAnIon experiment helper (Mac mini edition)"),
                          (ROUTER / "router_ctl.sh", "CompAnIon Mac mini edition: day-to-day control")):
        r = subprocess.run(["bash", str(script), "--help"], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        lines = r.stdout.splitlines()
        assert lines[0].startswith(first), lines[0]
        assert not any(ln.startswith("#") for ln in lines)
        # 도움말은 영어로만 (한글 주석 줄이 섞여 나오지 않는다)
        assert all(ord(ch) < 0x1100 for ch in r.stdout), f"{script.name} --help shows non-English text"
        assert lines[-1].strip(), f"{script.name} --help ends with an empty line: the usage block was cut wrong"


# ---------------------------------------------------------------------------
# setup_mac.sh
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    """가짜 맥에 한 번 설치하고, 같은 명령을 한 번 더 돌린 결과. (첫 실행, 두 번째 실행, 그 사이의 상태)를 담습니다."""
    tmp = tmp_path_factory.mktemp("mac")
    env = macstubs.make(tmp)
    first = run(env, MAC / "setup_mac.sh", "--skip-packages")
    assert first.returncode == 0, first.stdout[-3000:] + first.stderr[-3000:]
    creates = [c for c in macstubs.dscl(tmp)["__calls"] if "-create" in c]
    config = Path(env["CONFIG"])
    config.write_text(config.read_text(encoding="utf-8") + "\n# edited by the team\n", encoding="utf-8")
    exec_env = Path(env["ETC"]) / "exec.env"
    exec_env.chmod(0o600)
    exec_env.write_text("ANTHROPIC_API_KEY=sk-not-a-real-key\n", encoding="utf-8")
    exec_env.chmod(0o400)
    second = run(env, MAC / "setup_mac.sh", "--skip-packages", "--allow-router-lan")
    assert second.returncode == 0, second.stdout[-3000:] + second.stderr[-3000:]
    return {"tmp": tmp, "env": env, "first": first, "second": second, "creates_after_first": creates}


def test_setup_creates_hidden_users_with_free_ids(installed):
    state = macstubs.dscl(installed["tmp"])
    # 7600 은 다른 사용자가, 7602 는 다른 그룹이 쓰고 있다: 둘 다 피해서 고른다
    assert state["/Groups/companion"]["PrimaryGroupID"] == "7601"
    ids = [state[f"/Users/_companion_{role}"]["UniqueID"] for role in ROLES]
    assert ids == ["7603", "7604", "7605", "7606", "7607"]
    for role in ROLES:
        user = state[f"/Users/_companion_{role}"]
        assert user["PrimaryGroupID"] == "7601"
        assert user["UserShell"] == "/usr/bin/false" and user["NFSHomeDirectory"] == "/var/empty"
        assert user["Password"] == "*" and user["IsHidden"] == "1"       # 로그인할 수 없고 로그인 화면에 보이지 않는다
    assert state["/Users/_otherapp"] == macstubs.DSCL_START["/Users/_otherapp"]      # 남의 계정은 그대로
    assert (installed["tmp"] / "members").read_text().split() == ["teamuser", "companion"]
    assert "dscacheutil -flushcache" in macstubs.calls(installed["tmp"])


def test_setup_lays_out_files_so_roles_cannot_touch_each_other(installed):
    tmp, env = installed["tmp"], installed["env"]
    prefix, etc, state, logs = Path(env["PREFIX"]), Path(env["ETC"]), Path(env["STATE"]), Path(env["LOGDIR"])
    owner = lambda p: macstubs.owner(tmp, p)                                    # noqa: E731
    assert (prefix / "pi" / "companion" / "__main__.py").is_file() and (prefix / "deploy" / "macos" / "companionctl.sh").is_file()
    assert (prefix / "venv" / "bin" / "python").exists()
    assert not list(prefix.rglob(".pytest_cache"))
    assert owner(prefix / "pi" / "companion" / "bus.py") == ("root", "wheel")   # 코드는 root 것: 서비스가 고칠 수 없다
    assert (mode(etc), owner(etc)) == ("750", ("root", "companion"))
    assert (mode(etc / "keys"), owner(etc / "keys")) == ("750", ("root", "companion"))
    assert (mode(etc / "config.yaml"), owner(etc / "config.yaml")) == ("640", ("root", "companion"))
    assert (mode(etc / "exec.env"), owner(etc / "exec.env")) == ("400", ("_companion_exec", "wheel"))
    assert (mode(etc / "audit.env"), owner(etc / "audit.env")) == ("400", ("_companion_audit", "wheel"))
    assert (mode(state / "hub"), owner(state / "hub")) == ("750", ("_companion_hub", "companion"))
    assert (mode(state / "audit"), owner(state / "audit")) == ("750", ("_companion_audit", "companion"))
    assert (mode(state / "run"), owner(state / "run")) == ("750", ("_companion_hub", "companion"))
    assert (mode(state / "app"), owner(state / "app")) == ("700", ("_companion_app", "companion"))   # 연결 코드: 앱 창구만
    assert owner(logs) == ("root", "admin")
    for role in ROLES:
        assert (mode(logs / f"{role}.log"), owner(logs / f"{role}.log")) == ("640", (f"_companion_{role}", "admin"))
        plist = Path(env["DAEMONS"]) / f"com.companion.{role}.plist"
        assert (mode(plist), owner(plist)) == ("644", ("root", "wheel"))        # launchd 는 root 것만 받는다
        assert plistlib.loads(plist.read_bytes())["UserName"] == f"_companion_{role}"
    # 만든 설정은 그대로 읽힌다 (공유기에서 읽기, 맥의 사용자들)
    cfg = load_config(str(etc / "config.yaml"))
    assert cfg.network.source == "router" and cfg.bus.users["tool"] == "teamuser"
    assert cfg.bus.users["app"] == "_companion_app" and cfg.app.data_dir == "/var/lib/companion/app"
    # 서비스는 등록만 하고 켜지 않는다
    assert macstubs.launchctl(tmp)["calls"] == []
    assert "not started" in installed["first"].stdout and "companionctl.sh start" in installed["first"].stdout


def test_setup_twice_changes_nothing_that_exists(installed):
    tmp, env, second = installed["tmp"], installed["env"], installed["second"].stdout
    creates = [c for c in macstubs.dscl(tmp)["__calls"] if "-create" in c]
    assert creates == installed["creates_after_first"]               # 사용자와 그룹을 다시 만들지 않는다
    assert "group companion: already exists (id 7601)" in second
    assert "user _companion_audit: already exists (id 7605)" in second
    assert "teamuser: already in the group companion" in second
    # 팀이 고친 설정과 넣어 둔 키는 덮어쓰지 않는다
    assert "config.yaml: already exists, left as it is" in second and "exec.env: already exists, left as it is" in second
    assert Path(env["CONFIG"]).read_text(encoding="utf-8").endswith("# edited by the team\n")
    assert (Path(env["ETC"]) / "exec.env").read_text(encoding="utf-8") == "ANTHROPIC_API_KEY=sk-not-a-real-key\n"
    assert "sk-not-a-real-key" not in second + installed["second"].stderr          # 키를 화면에 찍지 않는다
    # --allow-router-lan: 공유기의 LAN 을 로컬 네트워크 확인에서 빼고, 다시 켜라고 알려 준다
    state = json.loads((tmp / "defaults.json").read_text())
    assert state == {"com.apple.network.local-network AllowedEthernetLocalNetworkAddresses": ["192.168.8.0/24"]}
    assert "Restart the Mac for this to take effect." in second
    assert "Local network exception" not in installed["first"].stdout    # 옵션을 주지 않으면 건드리지 않는다


@pytest.fixture
def mac(tmp_path):
    return macstubs.make(tmp_path)


def test_setup_dry_run_shows_the_plan_and_changes_nothing(tmp_path, mac):
    r = run(mac, MAC / "setup_mac.sh", "--dry-run", "--allow-router-lan", STUB_UID="501")      # root 가 아니어도 볼 수 있다
    assert r.returncode == 0, r.stderr
    assert "(--dry-run: the commands below are only shown, not run)" in r.stdout
    for line in ("+ dscl . -create /Groups/companion PrimaryGroupID 7601",
                 "+ dscl . -create /Users/_companion_hub UniqueID 7603",
                 "+ dscl . -create /Users/_companion_screen UniqueID 7606",
                 "+ dscl . -create /Users/_companion_app UniqueID 7607",
                 f"+ install -d -o _companion_app -g companion -m 700 {mac['STATE']}/app",
                 "+ dscl . -create /Users/_companion_exec IsHidden 1",
                 "+ dseditgroup -o edit -a teamuser -t user companion",
                 f"+ install -d -o _companion_audit -g companion -m 750 {mac['STATE']}/audit",
                 f"+ install -o _companion_exec -g wheel -m 400 {MAC}/exec.env.example {mac['ETC']}/exec.env",
                 "+ defaults write com.apple.network.local-network AllowedEthernetLocalNetworkAddresses -array 192.168.8.0/24"):
        assert line in r.stdout, line
    assert "launchctl bootstrap" not in r.stdout.split("What to do next")[0]      # 서비스를 켜는 명령은 계획에 없다
    assert not Path(mac["PREFIX"]).exists() and not Path(mac["ETC"]).exists()
    assert macstubs.dscl(tmp_path).get("/Groups/companion") is None
    assert not [c for c in macstubs.dscl(tmp_path)["__calls"] if "-create" in c or "-delete" in c]
    assert not (tmp_path / "defaults.json").exists() and list(Path(mac["DAEMONS"]).iterdir()) == []
    # 맥이 아닌 곳에서는 미리 보기만 된다
    linux = run(mac, MAC / "setup_mac.sh", "--dry-run", STUB_UNAME="Linux")
    assert linux.returncode == 0 and "(this is Linux, not macOS" in linux.stdout
    refused = run(mac, MAC / "setup_mac.sh", "--skip-packages", STUB_UNAME="Linux")
    assert refused.returncode == 1 and "this script is for macOS" in refused.stderr and "deploy/setup_pi.sh" in refused.stderr
    assert not Path(mac["PREFIX"]).exists()


def test_setup_repairs_a_half_made_account(tmp_path, mac):
    """앞선 실행이 중간에 끊겨 번호 없는 계정이 남아 있어도, 번호를 주고 나머지 값을 채운다."""
    state = dict(macstubs.DSCL_START)
    state["/Users/_companion_exec"] = {"RealName": "CompAnIon exec"}
    state["/Groups/companion"] = {"PrimaryGroupID": "7700", "RealName": "CompAnIon services", "Password": "*"}
    (tmp_path / "dscl.json").write_text(json.dumps(state))
    r = run(mac, MAC / "setup_mac.sh", "--dry-run")
    assert r.returncode == 0, r.stderr
    assert "group companion: already exists (id 7700)" in r.stdout
    assert "+ dscl . -create /Users/_companion_exec UniqueID 7603" in r.stdout
    assert "+ dscl . -create /Users/_companion_exec PrimaryGroupID 7700" in r.stdout
    assert "dscl . -create /Users/_companion_exec RealName" not in r.stdout        # 이미 맞는 값은 다시 쓰지 않는다
    assert "+ dscl . -create /Groups/companion\n" not in r.stdout


@pytest.mark.parametrize("already, expect", [
    (None, "-array 192.168.8.0/24"),
    (["169.254.0.0/16"], "-array-add 192.168.8.0/24"),
    (["169.254.0.0/16", "192.168.8.0/24"], "192.168.8.0/24: already in the list"),
])
def test_local_network_exception_keeps_other_entries(tmp_path, mac, already, expect):
    if already is not None:
        (tmp_path / "defaults.json").write_text(json.dumps(
            {"com.apple.network.local-network AllowedEthernetLocalNetworkAddresses": already}))
    r = run(mac, MAC / "setup_mac.sh", "--dry-run", "--allow-router-lan")
    assert r.returncode == 0, r.stderr
    tail = r.stdout.split("7. Local network exception")[1]
    assert expect in tail
    assert ("defaults write" in tail) == (already is None or "192.168.8.0/24" not in already)


def test_setup_stops_early_on_bad_input(tmp_path, mac):
    r = run(mac, MAC / "setup_mac.sh", "--frobnicate")
    assert r.returncode == 2 and "Unknown option: --frobnicate" in r.stderr
    r = run(mac, MAC / "setup_mac.sh", "--skip-packages", STUB_UID="501")
    assert r.returncode == 1 and "Root is required" in r.stderr and "--skip-packages" in r.stderr
    r = run(mac, MAC / "setup_mac.sh", "--skip-packages", COMPANION_PYTHON="/bin/false")
    assert r.returncode == 1 and "is not Python 3.11 or later" in r.stderr
    r = run(mac, MAC / "setup_mac.sh", "--skip-packages", PREFIX="opt/companion")
    assert r.returncode == 1 and "PREFIX must be a full path" in r.stderr
    assert not Path(mac["ETC"]).exists() and macstubs.dscl(tmp_path).get("/Groups/companion") is None


def register(env: dict, loaded: tuple = ()) -> None:
    """작업 파일 넷을 LaunchDaemons 자리에 두고, loaded 의 역할은 올라와 있는 것으로 해 둡니다."""
    for role in ROLES:
        shutil.copy(MAC / "launchd" / f"com.companion.{role}.plist", Path(env["DAEMONS"]) / f"com.companion.{role}.plist")
    for role in loaded:
        subprocess.run(["launchctl", "bootstrap", "system", str(Path(env["DAEMONS"]) / f"com.companion.{role}.plist")],
                       env=env, check=True)


def test_uninstall_unregisters_services_and_keeps_data(tmp_path, mac):
    register(mac, loaded=("hub", "audit"))
    etc = Path(mac["ETC"])
    etc.mkdir(parents=True)
    (etc / "config.yaml").write_text("x")
    experiment = Path(mac["EXPERIMENT_PLIST"])
    experiment.parent.mkdir(parents=True)
    experiment.write_text("x")
    r = run(mac, MAC / "setup_mac.sh", "--uninstall")
    assert r.returncode == 0, r.stderr
    state = macstubs.launchctl(tmp_path)
    assert state["loaded"] == {}
    assert [c for c in state["calls"] if c.startswith("bootout")] == ["bootout system/com.companion.audit", "bootout system/com.companion.hub"]
    assert list(Path(mac["DAEMONS"]).iterdir()) == [] and not experiment.exists()
    assert (etc / "config.yaml").read_text() == "x"                              # 설정, 키, 기록은 지우지 않는다
    assert not [c for c in macstubs.dscl(tmp_path).get("__calls", []) if "-delete" in c]
    for hint in ("router_ctl.sh remove", f"sudo rm -rf {mac['ETC']}", "sudo dscl . -delete /Users/_companion_hub",
                 "sudo defaults delete com.apple.network.local-network AllowedEthernetLocalNetworkAddresses"):
        assert hint in r.stdout


# ---------------------------------------------------------------------------
# companionctl.sh
# ---------------------------------------------------------------------------

def ctl(env: dict, *args: str, **extra: str) -> subprocess.CompletedProcess:
    return run(env, MAC / "companionctl.sh", *args, **extra)


def verbs(tmp_path: Path, *names: str) -> list[str]:
    return [c for c in macstubs.launchctl(tmp_path)["calls"] if c.split()[0] in names]


def test_services_start_hub_first_and_stop_hub_last(tmp_path, mac):
    register(mac)
    assert "hub     not loaded" in ctl(mac, "status").stdout
    r = ctl(mac, "start")
    assert r.returncode == 0, r.stderr
    daemons = mac["DAEMONS"]
    assert verbs(tmp_path, "bootstrap") == [f"bootstrap system {daemons}/com.companion.{role}.plist"
                                            for role in ("hub", "audit", "exec", "screen", "app")]
    assert "did not appear within 10 seconds" in r.stdout             # 가짜 환경에는 허브의 소켓이 없다: 알려 주고 계속한다
    assert "hub     running, pid 4242" in r.stdout
    again = ctl(mac, "start")
    assert again.returncode == 0 and "hub: already loaded" in again.stdout
    assert len(verbs(tmp_path, "bootstrap")) == 5                     # 이미 올라온 것은 다시 올리지 않는다
    r = ctl(mac, "stop")
    assert r.returncode == 0, r.stderr
    assert verbs(tmp_path, "bootout") == [f"bootout system/com.companion.{role}" for role in ("app", "screen", "exec", "audit", "hub")]
    assert macstubs.launchctl(tmp_path)["loaded"] == {}
    assert "audit: not loaded" in ctl(mac, "stop", "audit").stdout


def test_restart_waits_for_the_old_job_to_go(tmp_path, mac):
    register(mac, loaded=ROLES)
    # 진짜 launchctl 은 내려가는 중에도 36 을 내는 일이 있다: 그래도 사라질 때까지 기다렸다가 올린다
    r = ctl(mac, "restart", "audit", FAKE_LAUNCHCTL_BOOTOUT_RC="36")
    assert r.returncode == 0, r.stderr
    calls = macstubs.launchctl(tmp_path)["calls"]
    out, up = calls.index("bootout system/com.companion.audit"), max(i for i, c in enumerate(calls) if c.startswith("bootstrap"))
    assert calls[out + 1:up].count("print system/com.companion.audit") >= 3          # 가짜는 두 번 더 남아 있다가 사라진다
    assert macstubs.launchctl(tmp_path)["loaded"]["com.companion.audit"]["path"].endswith("LaunchDaemons/com.companion.audit.plist")
    # 내려가지 않으면 올리지 않고 멈춘다
    stuck = ctl(mac, "restart", "exec", FAKE_LAUNCHCTL_STUCK="com.companion.exec")
    assert stuck.returncode == 1 and "exec did not stop within 20 seconds" in stuck.stderr


def test_ctl_refuses_what_it_does_not_know(tmp_path, mac):
    register(mac)
    for args, code, said in ((("frobnicate",), 2, "Unknown command: frobnicate"), (("start", "judge"), 2, "Unknown service: judge"),
                             (("logs",), 2, "logs takes a service"), ((), 2, "")):
        r = ctl(mac, *args)
        assert r.returncode == code and said in r.stderr, (args, r.stderr)
    r = ctl(mac, "start", STUB_UID="501")
    assert r.returncode == 1 and "Root is required: sudo bash" in r.stderr
    assert verbs(tmp_path, "bootstrap", "bootout", "enable") == []
    dry = ctl(mac, "--dry-run", "restart", STUB_UID="501")
    assert dry.returncode == 0 and "+ launchctl bootout system/com.companion.hub" in dry.stdout
    assert verbs(tmp_path, "bootstrap", "bootout", "enable") == []
    (Path(mac["DAEMONS"]) / "com.companion.exec.plist").unlink()
    missing = ctl(mac, "start", "exec")
    assert missing.returncode == 1 and "com.companion.exec.plist not found" in missing.stderr
    refused = ctl(mac, "start", "screen", FAKE_LAUNCHCTL_REFUSE="com.companion.screen")
    assert refused.returncode == 1 and "launchd refused" in refused.stderr and "must belong to root" in refused.stderr


def test_logs_follow_the_role_file(tmp_path, mac):
    logs = Path(mac["LOGDIR"])
    logs.mkdir(parents=True)
    (logs / "audit.log").write_text("2026-12-10 10:00:00 audit INFO audit up: every 60 s\n")
    missing = ctl(mac, "logs", "hub")
    assert missing.returncode == 1 and "cannot read" in missing.stderr
    shim = tmp_path / "bin" / "tail"
    shim.write_text('#!/bin/sh\necho "tail $*"\n')
    shim.chmod(0o755)
    r = ctl(mac, "logs", "audit")
    assert r.returncode == 0 and r.stdout.strip() == f"tail -n 40 -f {logs}/audit.log"


# ---------------------------------------------------------------------------
# audit_experiment_mac.sh
# ---------------------------------------------------------------------------

@pytest.fixture
def experiment(tmp_path, mac):
    """설치된 것처럼: 작업 파일 넷이 올라와 있고, 코드는 이 저장소의 것을 그대로 씁니다."""
    register(mac, loaded=ROLES)
    etc = Path(mac["ETC"])
    etc.mkdir(parents=True)
    sys.path.insert(0, str(MAC))
    try:
        import make_mac_config
    finally:
        sys.path.remove(str(MAC))
    example = (ROOT / "pi" / "config.example.yaml").read_text(encoding="utf-8")
    (etc / "config.yaml").write_text(make_mac_config.convert(example, operator="teamuser"), encoding="utf-8")
    env = dict(mac)
    env.update(PREFIX=str(ROOT), PY=sys.executable)
    return env


def exp(env: dict, *args: str, **extra: str) -> subprocess.CompletedProcess:
    return run(env, MAC / "audit_experiment_mac.sh", *args, **extra)


def test_experiment_on_and_off(tmp_path, experiment):
    plist = Path(experiment["EXPERIMENT_PLIST"])
    assert "No experiment options (product state)." in exp(experiment, "status").stdout
    r = exp(experiment, "on", "--standin", "number=blind")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "this is not the product state" in r.stdout and "The audit service is running again." in r.stdout
    assert "Undo this when you finish" in r.stdout
    job = plistlib.loads(plist.read_bytes())
    assert job["ProgramArguments"][-2:] == ["--standin", "number=blind"] and job["UserName"] == "_companion_audit"
    assert mode(plist) == "644" and mode(plist.parent) == "755"
    loaded = macstubs.launchctl(tmp_path)["loaded"]["com.companion.audit"]
    assert loaded["path"] == str(plist) and loaded["args"][-1] == "number=blind"
    status = exp(experiment, "status").stdout
    assert "Experiment options are applied" in status and "| number=blind" in status and "Audit service: running" in status
    # 그 사이에 감사를 다시 켜도 실험 옵션이 그대로 걸린 채 켜지고, 그렇다고 알려 준다
    again = ctl(experiment, "restart", "audit")
    assert again.returncode == 0 and "experiment options are applied" in again.stdout
    assert macstubs.launchctl(tmp_path)["loaded"]["com.companion.audit"]["path"] == str(plist)
    assert "Note: experiment options are applied to the audit" in ctl(experiment, "status").stdout
    # 끄기
    off = exp(experiment, "off")
    assert off.returncode == 0, off.stdout + off.stderr
    assert not plist.exists() and not plist.parent.exists()
    loaded = macstubs.launchctl(tmp_path)["loaded"]["com.companion.audit"]
    assert loaded["path"].endswith("LaunchDaemons/com.companion.audit.plist") and "--standin" not in loaded["args"]
    twice = exp(experiment, "off")
    assert twice.returncode == 0 and "No experiment options are applied" in twice.stdout


def test_experiment_refuses_bad_options_before_touching_the_service(tmp_path, experiment):
    before = list(macstubs.launchctl(tmp_path)["calls"])
    for args, said in ((("on", "--standin", "number=sleepy"), "blind or review"), (("on",), "at least one"),
                       # 설정 파일도 같이 본다: 삼권분립 조건의 감사는 기기 이름을 받지 않는다
                       (("on", "--reported-name", "living=Cam"), "only has a meaning in the single-AI condition")):
        r = exp(experiment, *args)
        assert r.returncode == 2 and said in r.stderr, (args, r.stdout, r.stderr)
    assert macstubs.launchctl(tmp_path)["calls"] == before
    assert not Path(experiment["EXPERIMENT_PLIST"]).exists()
    for args, code, said in ((("frobnicate",), 2, "Unknown command"), ((), 2, "")):
        r = exp(experiment, *args)
        assert r.returncode == code and said in r.stderr
    r = exp(experiment, "on", "--standin", "number=blind", STUB_UID="501")
    assert r.returncode == 1 and "Root is required" in r.stderr
    dry = exp(experiment, "--dry-run", "on", "--standin", "number=blind", STUB_UID="501")
    assert dry.returncode == 0 and "+ launchctl bootstrap system" in dry.stdout
    assert macstubs.launchctl(tmp_path)["calls"] == before and not Path(experiment["EXPERIMENT_PLIST"]).exists()


def test_experiment_never_leaves_the_audit_off(tmp_path, experiment):
    """launchd 가 실험 작업을 거절하면, 실험 파일을 치우고 제품 감사를 다시 올린다."""
    r = exp(experiment, "on", "--standin", "number=blind", FAKE_LAUNCHCTL_REFUSE="companion-experiment")
    assert r.returncode == 1
    assert "launchd refused" in r.stderr and "The product audit was started again" in r.stderr
    assert not Path(experiment["EXPERIMENT_PLIST"]).exists() and not Path(experiment["EXPERIMENT_DIR"]).exists()
    loaded = macstubs.launchctl(tmp_path)["loaded"]["com.companion.audit"]
    assert loaded["path"].endswith("LaunchDaemons/com.companion.audit.plist")
    # 감사가 내려가지 않으면 아무것도 올리지 않는다
    stuck = exp(experiment, "on", "--standin", "number=blind", FAKE_LAUNCHCTL_STUCK="com.companion.audit")
    assert stuck.returncode == 1 and "did not stop within 20 seconds" in stuck.stderr
    assert macstubs.launchctl(tmp_path)["loaded"]["com.companion.audit"]["path"].endswith("LaunchDaemons/com.companion.audit.plist")


# ---------------------------------------------------------------------------
# companionctl.sh set-key: 행정의 키를 가려서 받고, 확인하고, 그 줄만 바꾸고, 행정만 다시 켠다
# ---------------------------------------------------------------------------

FAKE_KEY = "sk-ant-api03-" + "Ab3_" * 20


def keyed(tmp_path: Path, mac: dict) -> Path:
    """설치된 것처럼: PREFIX/pi 는 이 코드, PREFIX/venv/bin/python 은 키 확인만 흉내 내는 껍데기."""
    prefix = Path(mac["PREFIX"])
    (prefix / "venv" / "bin").mkdir(parents=True)
    (prefix / "pi").symlink_to(ROOT / "pi")
    shim = prefix / "venv" / "bin" / "python"
    shim.write_text('#!/bin/sh\n'
                    'if [ "$3" = api-key ] && [ "$4" = check ] && [ -n "${FAKE_KEYCHECK_RC:-}" ]; then\n'
                    '  read -r k; echo "fake check"; exit "$FAKE_KEYCHECK_RC"\nfi\n'
                    'exec "$STUB_PYTHON" "$@"\n')
    shim.chmod(0o755)
    etc = Path(mac["ETC"])
    etc.mkdir(parents=True)
    env_file = etc / "exec.env"
    env_file.write_text((MAC / "exec.env.example").read_text().replace("HA_TOKEN=", "HA_TOKEN=ha-123"))
    env_file.chmod(0o400)
    return env_file


def test_set_key_saves_only_that_line_and_restarts_exec(tmp_path, mac):
    register(mac, loaded=ROLES)
    env_file = keyed(tmp_path, mac)
    before = env_file.read_text()
    r = ctl(mac, "set-key", stdin=FAKE_KEY + "\n", FAKE_KEYCHECK_RC="0")
    assert r.returncode == 0, r.stderr
    after = env_file.read_text()
    assert f"ANTHROPIC_API_KEY={FAKE_KEY}" in after.splitlines() and "HA_TOKEN=ha-123" in after.splitlines()
    assert [ln for ln in before.splitlines() if not ln.startswith("ANTHROPIC_API_KEY")] == \
           [ln for ln in after.splitlines() if not ln.startswith("ANTHROPIC_API_KEY")]       # 다른 줄과 주석은 그대로
    assert mode(env_file) == "400" and macstubs.owner(tmp_path, env_file) == ("_companion_exec", "wheel")
    assert verbs(tmp_path, "bootout", "bootstrap")[-2:] == [
        "bootout system/com.companion.exec", f"bootstrap system {mac['DAEMONS']}/com.companion.exec.plist"]
    assert "ending in …" in r.stdout and "Done." in r.stdout
    seen = r.stdout + r.stderr + "\n".join(macstubs.calls(tmp_path))
    assert FAKE_KEY not in seen                                                          # 키는 화면에도, 명령 인자에도 없다


def test_set_key_keeps_the_old_file_when_the_key_is_refused(tmp_path, mac):
    register(mac, loaded=ROLES)
    env_file = keyed(tmp_path, mac)
    before = env_file.read_text()
    for rc, said in (("3", "not saved"), ("4", "not saved (could not check the key)")):
        r = ctl(mac, "set-key", stdin=FAKE_KEY + "\n", FAKE_KEYCHECK_RC=rc)
        assert r.returncode == 1 and said in r.stderr, (rc, r.stderr)
    bad = ctl(mac, "set-key", stdin="hello\n")                                           # 진짜 확인: 모양부터 아니다
    assert bad.returncode == 1 and "does not look like an Anthropic API key" in bad.stdout
    empty = ctl(mac, "set-key", stdin="")
    assert empty.returncode == 1 and "no key was given" in empty.stderr
    assert env_file.read_text() == before and verbs(tmp_path, "bootout") == []
    user = ctl(mac, "set-key", stdin=FAKE_KEY + "\n", STUB_UID="501")
    assert user.returncode == 1 and "Root is required" in user.stderr
    dry = ctl(mac, "--dry-run", "set-key", STUB_UID="501")
    assert dry.returncode == 0 and "would ask for the key" in dry.stdout
    extra = ctl(mac, "set-key", FAKE_KEY)                                                # 키를 인자로 주면 받지 않는다
    assert extra.returncode == 2 and "takes no options" in extra.stderr


# ---------------------------------------------------------------------------
# companionctl.sh voice-model: 대답 목소리 모델을 root 폴더에 받고, 앱 창구만 다시 켠다
# ---------------------------------------------------------------------------

def test_voice_model_fetches_into_a_root_folder_and_restarts_only_the_app(tmp_path, mac):
    register(mac, loaded=ROLES)
    before = verbs(tmp_path, "bootstrap", "bootout")
    dry = ctl(mac, "--dry-run", "voice-model", STUB_UID="501")
    assert dry.returncode == 0, dry.stderr
    state = mac.get("STATE", "/var/lib/companion")
    assert f"-m companion voice-model fetch --dir {state}/voice/supertonic-3" in dry.stdout
    assert f"+ install -d -o root -g wheel -m 755 {state}/voice" in dry.stdout
    assert "+ launchctl bootout system/com.companion.app" in dry.stdout
    assert "com.companion.hub" not in dry.stdout and "com.companion.exec" not in dry.stdout
    assert verbs(tmp_path, "bootstrap", "bootout") == before                  # --dry-run 은 보여 주기만
    user = ctl(mac, "voice-model", STUB_UID="501")
    assert user.returncode == 1 and "Root is required" in user.stderr
    extra = ctl(mac, "voice-model", "--fast")
    assert extra.returncode == 2 and "takes no options" in extra.stderr
