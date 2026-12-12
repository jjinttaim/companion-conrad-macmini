"""맥미니판에서 더한 파이썬 코드의 시험.

공유기에서 통신 기록 읽기(audit/router.py), 맥의 상대 사용자 확인(bus.py), 판사 칩 포트 찾기(judge_link.py),
키 파일 읽기(__main__.load_env_file), launchd 실험 작업(experiment/launchd.py), 설치용 설정 만들기
(deploy/macos/make_mac_config.py), 설치 확인 도구(tools/router_probe.py).

진짜 맥, 진짜 공유기, ssh 는 쓰지 않습니다. ssh 자리에 정해 둔 답을 주는 함수를 끼워 넣습니다.
"""

from __future__ import annotations

import plistlib
import struct
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import raw_config

from companion import bus, hostos
from companion.__main__ import load_env_file
from companion.audit import router
from companion.audit.collect import Collector, CollectError, SystemSource, make_source
from companion.config import ConfigError, load_config, parse_config
from companion.executive.inspect import make_neigh
from companion.experiment import launchd
from companion.experiment.runner import main as runner_main
from companion.judiciary import judge_link
from companion.model import Device, DeviceKind

ROOT = Path(__file__).resolve().parents[2]
MAC = ROOT / "deploy" / "macos"
if not MAC.is_dir():
    pytest.skip("only the pi folder was copied, without the deploy folder", allow_module_level=True)
sys.path.insert(0, str(MAC))
sys.path.insert(0, str(ROOT / "pi" / "tools"))

import make_mac_config  # noqa: E402
import router_probe  # noqa: E402

CAM = Device(name="living", kind=DeviceKind.CAMERA, mac="aa:bb:cc:00:00:10", relay_channel=0)

# 공유기의 /proc/net/nf_conntrack 줄 모양 (zone 칸이 더 있습니다)
CT_OUT = ("ipv4     2 tcp      6 431999 ESTABLISHED src=192.168.50.23 dst=203.0.113.9 sport=50000 dport=443 "
          "packets=20 bytes={tx} src=203.0.113.9 dst=192.168.0.20 sport=443 dport=50000 packets=18 bytes=4000 "
          "[ASSURED] mark=0 zone=0 use=2")
# 맥미니(192.168.8.2)의 중계가 카메라에서 영상을 끌어오는 연결
CT_RELAY = ("ipv4     2 tcp      6 431999 ESTABLISHED src=192.168.8.2 dst=192.168.50.23 sport=50001 dport=554 "
            "packets=10 bytes=700 src=192.168.50.23 dst=192.168.8.2 sport=554 dport=50001 packets=12 bytes={tx} "
            "[ASSURED] mark=0 zone=0 use=2")
NEIGH = "192.168.50.23 dev ciot0 lladdr AA:BB:CC:00:00:10 REACHABLE\n192.168.8.2 dev br-lan lladdr aa:bb:cc:dd:ee:01 STALE\n"


def stats(conntrack: str = "", neigh: str = NEIGH, state: str = "channel=6\nisolate=1\n", end: bool = True) -> str:
    return ("### companion-stats 1\n### state\n" + state + "### neigh\n" + neigh + "### conntrack\n" + conntrack
            + ("### end\n" if end else ""))


def fake_ssh(stdout: str = "", returncode: int = 0, stderr: str = "", seen: list | None = None):
    def run(cmd, **kwargs):
        if seen is not None:
            seen.append(cmd)
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)
    return run


def router_cfg(tmp_path=None, **network):
    net = {"source": "router", "home_net": "192.168.50.0/24,192.168.8.2/32"}
    net.update(network)
    return parse_config(raw_config(network=net), base_dir=str(tmp_path or "."))


# ---------------------------------------------------------------------------
# 공유기가 보낸 글 읽기
# ---------------------------------------------------------------------------

def test_router_answer_is_split_into_its_parts():
    parts = router.split_router_output(stats(CT_OUT.format(tx=9000) + "\n"))
    assert set(parts) == {"state", "neigh", "conntrack"}
    assert parts["state"] == "channel=6\nisolate=1\n"
    assert parts["neigh"] == NEIGH
    assert "bytes=9000" in parts["conntrack"]
    # 줄 끝이 \r\n 이어도, 머리 줄 앞에 빈 줄이 있어도 읽는다
    crlf = router.split_router_output("\n" + stats("x\n").replace("\n", "\r\n"))
    assert crlf["conntrack"] == "x\n" and crlf["state"].splitlines() == ["channel=6", "isolate=1"]
    # 빈 칸은 빈 글
    assert router.split_router_output(stats())["conntrack"] == ""


@pytest.mark.parametrize("text, said", [
    ("", "got: nothing"),
    ("Welcome to OpenWrt\n### companion-stats 1\n### end\n", "got: Welcome to OpenWrt"),
    ("### companion-neigh 1\n### neigh\n### end\n", "did not answer with '### companion-stats 1'"),
    ("### companion-stats 2\n### end\n", "did not answer with"),
    (stats("half a line", end=False), "cut off"),
    ("### companion-stats 1\n### state\n### error no-conntrack-records\n", "reported a problem: no-conntrack-records"),
])
def test_bad_router_answers_are_errors_not_empty_data(text, said):
    """끊기거나 엉뚱한 답을 "통신이 없다"로 읽으면, 아무것도 못 본 감사가 "이상 없음"이라고 말하게 된다."""
    with pytest.raises(CollectError) as e:
        router.split_router_output(text)
    assert said in str(e.value)


def test_text_after_the_end_mark_is_ignored():
    parts = router.split_router_output(stats("a\n") + "### conntrack\nlate line\n")
    assert parts["conntrack"] == "a\n"


def test_ssh_command_never_asks_and_refuses_an_unknown_router():
    cmd = router.ssh_command("192.168.8.1", "root", "/k/audit", "/k/known", 2222)
    assert cmd[0] == "ssh" and cmd[-2:] == ["root@192.168.8.1", "companion-stats"]
    joined = " ".join(cmd)
    for need in ("-F /dev/null", "BatchMode=yes", "IdentitiesOnly=yes", "PasswordAuthentication=no",
                 "StrictHostKeyChecking=yes", "UserKnownHostsFile=/k/known", "GlobalKnownHostsFile=/dev/null",
                 "-i /k/audit", "-p 2222"):
        assert need in joined
    assert "-A" not in cmd and "StrictHostKeyChecking=no" not in joined
    # 주소나 이름이 - 로 시작하면 ssh 의 옵션으로 읽히므로 받지 않는다
    for host, user in (("-oProxyCommand=x", "root"), ("192.168.8.1", "-l"), ("", "root")):
        with pytest.raises(CollectError):
            router.ssh_command(host, user, "/k", "/h")


def test_router_source_reads_and_reports_failures():
    seen: list = []
    src = router.RouterSource("192.168.8.1", key="/k/a", known_hosts="/k/h",
                              runner=fake_ssh(stats(CT_OUT.format(tx=1) + "\n"), seen=seen))
    conntrack, neigh = src.read()
    assert "dport=443" in conntrack and neigh == NEIGH
    assert seen[0][-1] == "companion-stats" and "/k/a" in seen[0]
    assert set(src.sections()) == {"state", "neigh", "conntrack"}

    down = router.RouterSource("192.168.8.1", runner=fake_ssh("", 255, "Warning: x\nssh: connect to host 192.168.8.1 port 22: No route to host\n"))
    with pytest.raises(CollectError) as e:
        down.read()
    assert "exit status 255" in str(e.value) and "No route to host" in str(e.value)

    def slow(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 15)

    def missing(cmd, **kwargs):
        raise FileNotFoundError("ssh")

    def broken(cmd, **kwargs):
        raise PermissionError("no")

    for runner, said in ((slow, "did not answer within"), (missing, "ssh command is missing"), (broken, "could not run ssh")):
        with pytest.raises(CollectError) as e:
            router.RouterSource("192.168.8.1", runner=runner).read()
        assert said in str(e.value)

    no_table = "### companion-stats 1\n### neigh\n### end\n"
    with pytest.raises(CollectError) as e:
        router.RouterSource("192.168.8.1", runner=fake_ssh(no_table)).read()
    assert "no conntrack part" in str(e.value)


def test_exec_key_reads_only_the_address_table():
    seen: list = []
    cfg = router_cfg(router_exec_key="/k/exec", router_known_hosts="/k/h")
    src = router.RouterSource.neigh_from_config(cfg, fake_ssh("### companion-neigh 1\n### neigh\n" + NEIGH + "### end\n", seen=seen))
    assert src.read_neigh() == {"192.168.50.23": "aa:bb:cc:00:00:10", "192.168.8.2": "aa:bb:cc:dd:ee:01"}
    assert seen[0][-1] == "companion-neigh" and "/k/exec" in seen[0]
    # 감사용 답(다른 머리 줄)이 오면 받지 않는다
    wrong = router.RouterSource.neigh_from_config(cfg, fake_ssh(stats()))
    with pytest.raises(CollectError):
        wrong.read_neigh()


def test_collector_counts_router_records_like_the_pi_edition():
    """공유기의 기록으로도 Pi 판과 같은 숫자가 나온다: 집 밖으로 보낸 양, 맥미니와 주고받은 양(집 안)."""
    answers = [stats(CT_OUT.format(tx=1000) + "\n" + CT_RELAY.format(tx=500) + "\n"),
               stats(CT_OUT.format(tx=601_000) + "\n" + CT_RELAY.format(tx=12_000_500) + "\n")]

    def run(cmd, **kwargs):
        return SimpleNamespace(stdout=answers.pop(0), stderr="", returncode=0)

    src = router.RouterSource("192.168.8.1", runner=run)
    c = Collector([CAM], home_net="192.168.50.0/24,192.168.8.2/32")
    c.poll(src, 12.0, now=0.0)
    w = c.poll(src, 12.0, now=60.0)["living"]
    assert w.tx_bytes == 600_000 + 12_000_000
    assert w.external_dest_count == 1               # 203.0.113.9 만 집 밖. 맥미니(192.168.8.2)는 집 안
    assert c.acct_enabled is True and c.seen_devices == {"living"}
    # home_net 에 맥미니가 빠지면 맥미니로 가는 것도 집 밖으로 세게 된다 (설치 확인이 이것을 잡아 준다)
    answers[:] = [stats(CT_RELAY.format(tx=1) + "\n"), stats(CT_RELAY.format(tx=101) + "\n")]
    c2 = Collector([CAM], home_net="192.168.50.0/24")
    c2.poll(src, 12.0, now=0.0)
    assert c2.poll(src, 12.0, now=60.0)["living"].external_dest_count == 1


def test_source_follows_the_config(tmp_path, monkeypatch):
    local = parse_config(raw_config(), base_dir=str(tmp_path))
    assert local.network.source == "local" and isinstance(make_source(local), SystemSource)
    cfg = router_cfg(tmp_path, router_host="192.168.9.1", router_port=2222, router_key="keys/a", router_known_hosts="/abs/known")
    src = make_source(cfg)
    assert isinstance(src, router.RouterSource)
    assert (src.host, src.user, src.port, src.remote) == ("192.168.9.1", "root", 2222, "companion-stats")
    assert src.key == cfg.resolve("keys/a") and src.known_hosts == "/abs/known"
    # 행정의 주소 표 읽기도 공유기로 간다
    monkeypatch.setattr(router.RouterSource, "_fetch", lambda self: {"neigh": NEIGH} if self.remote == "companion-neigh" else {})
    assert make_neigh(cfg)() == {"192.168.50.23": "aa:bb:cc:00:00:10", "192.168.8.2": "aa:bb:cc:dd:ee:01"}


@pytest.mark.parametrize("network, said", [
    ({"source": "cloud"}, "network.source must be local"),
    ({"source": "router", "router_host": "-oProxyCommand=evil"}, "router_host"),
    ({"source": "router", "router_host": " "}, "router_host"),
    ({"source": "router", "router_user": "root; rm"}, "router_user"),
    ({"source": "router", "router_port": 0}, "router_port"),
    ({"source": "router", "router_port": True}, "router_port"),
    ({"source": "router", "router_port": "22"}, "router_port"),
])
def test_router_settings_are_checked(network, said):
    with pytest.raises(ConfigError) as e:
        parse_config(raw_config(network=network))
    assert said in str(e.value)


def test_router_settings_have_defaults():
    n = router_cfg().network
    assert (n.router_host, n.router_user, n.router_port) == ("192.168.8.1", "root", 22)
    assert n.router_key.endswith("router_audit_ed25519") and n.router_exec_key.endswith("router_exec_ed25519")
    assert n.router_key != n.router_exec_key


# ---------------------------------------------------------------------------
# 설치 확인 도구 (tools/router_probe.py)
# ---------------------------------------------------------------------------

def probe_runner(forced_out: str, forced_rc: int = 0, read_out: str | None = None):
    """읽기 명령에는 read_out 을, "다른 명령을 보내 보기"에는 forced_out 을 답하는 가짜 ssh."""
    body = stats(CT_OUT.format(tx=1) + "\n", state="channel=6\nisolate=1\nacct=1\nweird line!\nforwards=0\n") if read_out is None else read_out

    def run(cmd, **kwargs):
        if cmd[-1].startswith("echo "):
            return SimpleNamespace(stdout=forced_out, stderr="", returncode=forced_rc)
        return SimpleNamespace(stdout=body, stderr="", returncode=0)
    return run


def test_probe_reports_what_the_key_can_read():
    cfg = router_cfg()
    code, lines = router_probe.probe(cfg, "audit", probe_runner(stats()))
    assert code == 0
    assert lines[:4] == ["read=ok", "connections=1", "neighbours=2", "forced=yes"]
    assert "channel=6" in lines and "acct=1" in lines and "forwards=0" in lines
    assert not any("weird" in ln for ln in lines)          # 모양이 다른 줄은 화면에 내보내지 않는다
    # 열쇠가 묶여 있지 않으면 보낸 명령이 그대로 돈다
    code, lines = router_probe.probe(cfg, "audit", probe_runner(router_probe.SHELL_TEST + "\n"))
    assert code == 0 and "forced=no" in lines
    # 알 수 없는 답
    assert "forced=unknown" in router_probe.probe(cfg, "audit", probe_runner("", 255))[1]
    assert "forced=unknown" in router_probe.probe(cfg, "audit", probe_runner("hello\n"))[1]


def test_probe_for_the_executive_and_failures():
    cfg = router_cfg()
    neigh_answer = "### companion-neigh 1\n### neigh\n" + NEIGH + "### end\n"
    code, lines = router_probe.probe(cfg, "exec", probe_runner(neigh_answer, read_out=neigh_answer))
    assert code == 0 and lines == ["read=ok", "neighbours=2", "forced=yes"]
    code, lines = router_probe.probe(cfg, "audit", fake_ssh("", 255, "Permission denied (publickey)."))
    assert code == 3 and lines[0] == "read=failed" and "Permission denied" in lines[1] and lines[1].startswith("why=")
    assert "\n" not in lines[1]
    local = parse_config(raw_config())
    code, lines = router_probe.probe(local, "audit", fake_ssh(stats()))
    assert code == 3 and "network.source is local" in lines[1]


# ---------------------------------------------------------------------------
# 버스: 소켓 건너편이 누구인지 (맥은 LOCAL_PEERCRED)
# ---------------------------------------------------------------------------

def xucred(uid: int, version: int = 0) -> bytes:
    return struct.pack("2Ih16I", version, uid, 1, 20, *([0] * 15))


def test_mac_peer_credentials_are_read_from_xucred():
    assert len(xucred(501)) == bus._XUCRED_SIZE == 76
    assert bus._xucred_uid(xucred(501)) == 501
    assert bus._xucred_uid(xucred(0)) == 0
    assert bus._xucred_uid(xucred(501, version=1)) is None        # 모르는 모양이면 믿지 않는다
    assert bus._xucred_uid(b"\x00\x00") is None

    class FakeSocket:
        def __init__(self, answer):
            self.answer, self.asked = answer, None

        def getsockopt(self, level, name, size):
            self.asked = (level, name, size)
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer

    s = FakeSocket(xucred(7603))
    assert bus._peer_uid(s, platform="darwin") == 7603
    assert s.asked == (0, bus._LOCAL_PEERCRED, 76)                # SOL_LOCAL, LOCAL_PEERCRED
    assert bus._peer_uid(FakeSocket(OSError("no")), platform="darwin") is None
    assert bus._peer_uid(FakeSocket(b""), platform="darwin") is None


# ---------------------------------------------------------------------------
# 판사 칩의 시리얼 포트
# ---------------------------------------------------------------------------

def test_judge_port_auto_picks_only_when_there_is_exactly_one():
    def finder(found: dict):
        return lambda pattern: list(found.get(pattern, []))

    assert judge_link.resolve_port("/dev/cu.usbmodem1101", "darwin", finder({})) == "/dev/cu.usbmodem1101"
    one = finder({"/dev/cu.usbmodem*": ["/dev/cu.usbmodem1101"]})
    assert judge_link.resolve_port("auto", "darwin", one) == "/dev/cu.usbmodem1101"
    assert judge_link.resolve_port(" AUTO ", "darwin", one) == "/dev/cu.usbmodem1101"
    # 판사 칩의 네이티브 USB(usbmodem)가 변환 칩(usbserial)보다 먼저
    both_kinds = finder({"/dev/cu.usbmodem*": ["/dev/cu.usbmodem1101"], "/dev/cu.usbserial*": ["/dev/cu.usbserial-10"]})
    assert judge_link.resolve_port("auto", "darwin", both_kinds) == "/dev/cu.usbmodem1101"
    two = finder({"/dev/cu.usbmodem*": ["/dev/cu.usbmodem2101", "/dev/cu.usbmodem1101"]})
    with pytest.raises(OSError) as e:
        judge_link.resolve_port("auto", "darwin", two)
    assert "more than one" in str(e.value) and "/dev/cu.usbmodem1101, /dev/cu.usbmodem2101" in str(e.value)
    with pytest.raises(OSError) as e:
        judge_link.resolve_port("auto", "darwin", finder({}))
    assert "no USB serial device" in str(e.value) and "/dev/cu.usbmodem*" in str(e.value)
    # 리눅스에서는 리눅스 이름을 본다
    linux = finder({"/dev/ttyACM*": ["/dev/ttyACM0"], "/dev/cu.usbmodem*": ["/dev/cu.usbmodem1"]})
    assert judge_link.resolve_port("auto", "linux", linux) == "/dev/ttyACM0"


def test_port_claim_is_only_made_on_the_mac(tmp_path):
    plain = open(tmp_path / "file", "w")
    try:
        ser = SimpleNamespace(fileno=plain.fileno)
        assert judge_link.claim_port(ser, platform="linux") is False
        assert judge_link.claim_port(ser, platform="darwin") is False      # 터미널이 아닌 것에는 걸리지 않는다
    finally:
        plain.close()
    assert judge_link.claim_port(SimpleNamespace(), platform="darwin") is False     # fileno 가 없어도 죽지 않는다


@pytest.mark.skipif(not hasattr(__import__("os"), "openpty"), reason="no pseudo terminals here")
def test_port_claim_on_a_terminal():
    import os
    master, slave = os.openpty()
    try:
        assert judge_link.claim_port(SimpleNamespace(fileno=lambda: slave), platform="darwin") is True
    finally:
        os.close(master)
        os.close(slave)


# ---------------------------------------------------------------------------
# 안내 글에 들어가는 이름 (hostos)
# ---------------------------------------------------------------------------

def test_guidance_names_follow_the_platform():
    assert hostos.setup_script("linux") == "deploy/setup_pi.sh"
    assert hostos.setup_script("darwin") == "deploy/macos/setup_mac.sh"
    assert hostos.role_user("audit", "linux") == "companion-audit"
    assert hostos.role_user("audit", "darwin") == "_companion_audit"
    assert hostos.stop_all("linux") == "sudo systemctl stop companion.target"
    assert hostos.stop_all("darwin").endswith("deploy/macos/companionctl.sh stop")
    assert hostos.audit_experiment("linux").endswith("deploy/audit_experiment.sh")
    assert hostos.audit_experiment("darwin").endswith("deploy/macos/audit_experiment_mac.sh")
    assert (hostos.os_name("linux"), hostos.os_name("darwin")) == ("Linux", "macOS")
    assert (hostos.brain("linux"), hostos.brain("darwin")) == ("Pi", "Mac mini")
    assert (hostos.records_owner("linux"), hostos.records_owner("darwin")) == ("Pi", "IoT router")
    # 이름 속의 파일은 실제로 있어야 한다
    for platform in ("linux", "darwin"):
        assert (ROOT / hostos.setup_script(platform)).is_file()
        assert (ROOT / hostos.audit_experiment(platform).split("/opt/companion/")[1]).is_file()
    assert (ROOT / hostos.stop_all("darwin").split("/opt/companion/")[1].split()[0]).is_file()
    # 맥의 역할 사용자 이름은 설정 만들기와 launchd 작업 파일의 것과 같다
    for role in ("exec", "audit", "screen", "app"):
        assert make_mac_config.USERS[role] == hostos.role_user(role, "darwin")


def test_measuring_tool_names_the_computer_that_holds_the_config(monkeypatch, tmp_path):
    """기준값 제안의 안내 글: 리눅스에서는 예전 글 그대로(Pi), 맥에서는 Mac mini."""
    import measure_judge as mj

    def row(label: str, bps: int, ms: int) -> dict:
        return {"label": label, "ms": ms, "device": "living", "bps": bps, "frames": 10, "rssi": -50,
                "state": "watching", "ampdu": 0, "wide40": 0, "foreign": 0}

    path = tmp_path / "measure.csv"
    mj.append_csv(str(path), [row("idle", 900 + i % 7, i * 1000) for i in range(120)]
                  + [row("stream", 90_000 + i % 11, i * 1000) for i in range(60)])
    said: list[str] = []
    monkeypatch.setattr(hostos.sys, "platform", "linux")
    assert mj.report(str(path), "idle", "stream", out=said.append) == 0
    pi = "\n".join(said)
    assert "judge_config.h on the judge chip and config.yaml on the Pi)" in pi and "living: thresh_bps " in pi
    said.clear()
    monkeypatch.setattr(hostos.sys, "platform", "darwin")
    assert mj.report(str(path), "idle", "stream", out=said.append) == 0
    mac = "\n".join(said)
    assert "config.yaml on the Mac mini)" in mac and mac.replace("Mac mini", "Pi") == pi


def test_scenario_steps_name_the_computer_they_run_on(monkeypatch):
    """실험 실행기가 보여 주는 준비 단계: 리눅스에서는 예전 글 그대로, 맥에서는 맥미니판의 명령과 이름."""
    from companion.experiment import scenarios as scn

    def texts() -> str:
        every = scn.all_scenarios()
        return "\n".join(step for sc in every for step in scn.operator_steps(sc)) + "\n" + "\n".join(sc.note for sc in every)

    monkeypatch.setattr(hostos.sys, "platform", "linux")
    pi = texts()
    assert "with the relay on the Pi turned on" in pi and "no entry in the Pi's connection records" in pi
    assert "On an installed Pi: sudo bash /opt/companion/deploy/audit_experiment.sh on --standin" in pi
    assert "Mac mini" not in pi and "macos" not in pi and "IoT router" not in pi
    monkeypatch.setattr(hostos.sys, "platform", "darwin")
    mac = texts()
    assert "with the relay on the Mac mini turned on" in mac and "no entry in the IoT router's connection records" in mac
    assert "On an installed Mac mini: sudo bash /opt/companion/deploy/macos/audit_experiment_mac.sh on --standin" in mac
    assert "the Pi turned on" not in mac and "deploy/audit_experiment.sh" not in mac
    # 두 판에서 다른 것은 그 이름들뿐이다
    same = mac.replace("Mac mini", "Pi").replace("the IoT router's", "the Pi's").replace("macos/audit_experiment_mac.sh", "audit_experiment.sh")
    assert same == pi


# ---------------------------------------------------------------------------
# HTTPS 인증서 (맥의 python.org 파이썬은 인증서 묶음 없이 설치된다)
# ---------------------------------------------------------------------------

def test_certificates_fall_back_only_when_python_has_none(monkeypatch, tmp_path):
    import ssl

    from companion import certs

    def paths(cafile=None, capath=None):
        return SimpleNamespace(cafile=cafile, capath=capath)

    def boom(_path):
        raise OSError("no such folder")

    # 기본 위치에 인증서가 있으면 아무것도 바꾸지 않는다 (라즈베리파이 OS, Homebrew 파이썬)
    assert certs.https_context(paths(cafile="/etc/ssl/cert.pem")) is None
    assert certs.https_context(paths(capath="/etc/ssl/certs"), listdir=lambda _p: ["a.pem"]) is None
    # 없으면(python.org 의 맥용 파이썬) 운영체제의 인증서 저장소로 확인한다. 확인을 끄지는 않는다
    truststore = pytest.importorskip("truststore")
    for missing in (paths(), paths(capath="/empty"), paths(capath="/gone")):
        ctx = certs.https_context(missing, listdir=boom if missing.capath == "/gone" else (lambda _p: []))
        assert isinstance(ctx, truststore.SSLContext) and isinstance(ctx, ssl.SSLContext)
        assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    # truststore 가 없으면 certifi, 그것도 없으면 맥이 가진 묶음 파일, 그것도 없으면 기본 동작대로 둔다
    bundle = tmp_path / "cert.pem"
    bundle.write_text(_self_signed()[0])
    monkeypatch.setitem(sys.modules, "truststore", None)
    monkeypatch.setitem(sys.modules, "certifi", SimpleNamespace(where=lambda: str(bundle)))
    ctx = certs.https_context(paths(), bundles=())
    assert type(ctx) is ssl.SSLContext and ctx.verify_mode == ssl.CERT_REQUIRED and ctx.cert_store_stats()["x509"] == 1
    monkeypatch.setitem(sys.modules, "certifi", None)
    ctx = certs.https_context(paths(), bundles=(str(tmp_path / "missing.pem"), str(bundle)))
    assert type(ctx) is ssl.SSLContext and ctx.verify_mode == ssl.CERT_REQUIRED and ctx.cert_store_stats()["x509"] == 1
    assert certs.https_context(paths(), bundles=(str(tmp_path / "missing.pem"),)) is None
    assert certs.SYSTEM_BUNDLES == ("/etc/ssl/cert.pem",)


def _self_signed() -> tuple[str, str]:
    """127.0.0.1 용으로 스스로 서명한 인증서와 키 (PEM 글자). 시험 안에서만 씁니다."""
    pytest.importorskip("cryptography")
    import datetime
    import ipaddress

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "companion test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    return (cert.public_bytes(serialization.Encoding.PEM).decode(),
            key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                              serialization.NoEncryption()).decode())


def test_audit_https_call_uses_the_chosen_certificates(monkeypatch, tmp_path):
    """감사 B 로 가는 HTTPS 호출: 고른 인증서로 실제로 확인하고, 모르는 인증서면 거절한다 (이 컴퓨터 안의 작은 HTTPS 서버로)."""
    import http.server
    import ssl
    import threading

    from companion.audit import llm_audit

    cert_pem, key_pem = _self_signed()
    (tmp_path / "cert.pem").write_text(cert_pem)
    (tmp_path / "key.pem").write_text(key_pem)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            body = b'{"choices": [{"message": {"content": "NORMAL"}}]}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(str(tmp_path / "cert.pem"), str(tmp_path / "key.pem"))
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"https://127.0.0.1:{server.server_address[1]}/v1/chat/completions"
    try:
        # 1. 이 서버의 인증서를 아는 묶음을 골랐을 때: 통한다
        monkeypatch.setattr(llm_audit, "https_context", lambda: ssl.create_default_context(cafile=str(tmp_path / "cert.pem")))
        assert llm_audit._post_json(url, {"x": 1}, {}, 5.0)["choices"][0]["message"]["content"] == "NORMAL"
        # 2. 모르는 인증서: 거절하고, 감사의 기록에는 "닿지 않음"으로 남는다 (확인을 건너뛰지 않는다)
        monkeypatch.setattr(llm_audit, "https_context", lambda: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
        with pytest.raises(OSError) as refused:
            llm_audit._post_json(url, {"x": 1}, {}, 5.0)
        assert "CERTIFICATE_VERIFY_FAILED" in str(refused.value)
        opinion = llm_audit._call("llm_b", lambda: llm_audit._post_json(url, {"x": 1}, {}, 5.0)["choices"][0]["message"]["content"])
        assert opinion.verdict is None and opinion.error == "unreachable"
        # 3. 기본 인증서가 있는 컴퓨터(None)에서는 예전과 똑같이 부른다: 이 서버는 모르는 인증서라 역시 거절된다
        monkeypatch.setattr(llm_audit, "https_context", lambda: None)
        with pytest.raises(OSError):
            llm_audit._post_json(url, {"x": 1}, {}, 5.0)
    finally:
        server.shutdown()
        server.server_close()
    # http 주소(기기 안의 Ollama)에는 인증서를 고르지 않는다
    called = []
    monkeypatch.setattr(llm_audit, "https_context", lambda: called.append(1))

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def read(self):
            return b'{"ok": true}'

    monkeypatch.setattr(llm_audit.urllib.request, "urlopen", lambda req, timeout=None, **kw: Answer())
    assert llm_audit._post_json("http://127.0.0.1:11434/api/chat", {}, {}, 1.0) == {"ok": True} and called == []


# ---------------------------------------------------------------------------
# 키 파일 (COMPANION_ENV_FILE)
# ---------------------------------------------------------------------------

def test_env_file_is_read_literally(tmp_path, capsys):
    f = tmp_path / "exec.env"
    f.write_text("# comment\n\nANTHROPIC_API_KEY=sk-test-$HOME \"quoted\"\n  HA_TOKEN = abc=def \nEMPTY=\nBAD NAME=x\n"
                 "noequals\n1BAD=x\nALREADY=new\n", encoding="utf-8")
    env = {"ALREADY": "old"}
    added = load_env_file(str(f), env)
    assert added == ["ANTHROPIC_API_KEY", "HA_TOKEN"]
    assert env["ANTHROPIC_API_KEY"] == 'sk-test-$HOME "quoted"'       # 셸처럼 풀지 않는다
    assert env["HA_TOKEN"] == "abc=def"
    assert env["ALREADY"] == "old" and "EMPTY" not in env and "1BAD" not in env
    assert load_env_file(None, env) == [] and load_env_file("", env) == []
    # 파일이 없으면 한 줄 알리고 계속한다. 그 글에 값은 나오지 않는다
    assert load_env_file(str(tmp_path / "missing.env"), env) == []
    err = capsys.readouterr().err
    assert "could not read the key file" in err and "sk-test" not in err


def test_env_file_examples_hold_names_but_no_values():
    """예시 파일의 이름은 설정이 찾는 이름과 같고, 값은 비어 있다 (키를 실수로 올리지 않게)."""
    cfg = load_config(str(ROOT / "pi" / "config.example.yaml"))

    def names(path: Path) -> dict:
        out = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                name, _, value = line.partition("=")
                out[name] = value
        return out

    exec_env, audit_env = names(MAC / "exec.env.example"), names(MAC / "audit.env.example")
    assert set(exec_env) == {cfg.executive.api_key_env, cfg.home_assistant.token_env}
    assert set(audit_env) == {cfg.audit.llm.cloud_api_key_env}
    assert set(exec_env.values()) == {""} and set(audit_env.values()) == {""}
    assert not set(exec_env) & set(audit_env)              # 행정의 키와 감사의 키는 다른 파일에 있다


# ---------------------------------------------------------------------------
# launchd 작업 파일과 실험 작업
# ---------------------------------------------------------------------------

def daemon(role: str) -> dict:
    return plistlib.loads((MAC / "launchd" / f"com.companion.{role}.plist").read_bytes())


def test_each_service_runs_as_its_own_user():
    users = set()
    for role in hostos.ROLES:
        job = daemon(role)
        assert job["Label"] == f"com.companion.{role}"
        assert job["UserName"] == hostos.role_user(role, "darwin") and job["GroupName"] == "companion"
        assert job["ProgramArguments"] == ["/opt/companion/venv/bin/python", "-m", "companion", role,
                                           "--config", "/etc/companion/config.yaml"]
        assert job["WorkingDirectory"] == "/opt/companion/pi"
        assert job["StandardOutPath"] == job["StandardErrorPath"] == f"/var/log/companion/{role}.log"
        assert job["RunAtLoad"] is True and job["KeepAlive"] is True
        assert job["Umask"] == 0o027                        # 새 파일은 다른 사용자가 읽지 못한다
        users.add(job["UserName"])
        env = job.get("EnvironmentVariables", {})
        if role in ("exec", "audit"):
            assert env["COMPANION_ENV_FILE"] == f"/etc/companion/{role}.env"
        else:
            assert "COMPANION_ENV_FILE" not in env          # 허브, 화면, 앱 창구는 키를 받지 않는다
    assert len(users) == 5 and "root" not in users


def test_kiosk_is_a_login_agent_not_a_daemon():
    job = plistlib.loads((MAC / "launchd" / "com.companion.kiosk.plist").read_bytes())
    assert job["Label"] == "com.companion.kiosk" and "UserName" not in job
    assert job["ProgramArguments"] == ["/bin/bash", "/opt/companion/deploy/macos/kiosk_mac.sh"]
    assert job["LimitLoadToSessionType"] == "Aqua"
    assert (MAC / "kiosk_mac.sh").is_file()


def test_experiment_job_is_the_product_job_plus_options():
    base = (MAC / "launchd" / "com.companion.audit.plist").read_bytes()
    product = plistlib.loads(base)
    assert launchd.PROGRAM == product["ProgramArguments"] and launchd.LABEL == product["Label"]
    assert launchd.PRODUCT_PLIST == f"/Library/LaunchDaemons/{launchd.LABEL}.plist"
    assert launchd.EXPERIMENT_PLIST.startswith("/var/run/")            # 재부팅하면 비워지는 곳

    job = plistlib.loads(launchd.audit_job({"number": "blind", "llm_a": "normal"}, {}, None, base))
    assert job["ProgramArguments"] == launchd.PROGRAM + ["--standin", "llm_a=normal", "--standin", "number=blind"]
    assert job["Label"] == launchd.LABEL                               # 같은 이름표: 제품 감사와 동시에 돌 수 없다
    for key in ("UserName", "GroupName", "WorkingDirectory", "StandardOutPath", "Umask", "KeepAlive"):
        assert job[key] == product[key]
    assert job["EnvironmentVariables"]["COMPANION_ENV_FILE"] == "/etc/companion/audit.env"
    assert job["EnvironmentVariables"][launchd.MARK_ENV] == "llm_a=normal, number=blind"
    assert launchd.applied(plistlib.dumps(job)) == "llm_a=normal, number=blind"
    assert launchd.applied(base) == "" and launchd.applied(b"not a plist") == ""

    named = plistlib.loads(launchd.audit_job({}, {"living": "Camera v2"}, None, base))
    assert named["ProgramArguments"][-2:] == ["--reported-name", "living=Camera v2"]
    assert named["EnvironmentVariables"][launchd.MARK_ENV] == "name of living overridden"


def test_experiment_job_refuses_bad_options_and_changed_jobs():
    base = (MAC / "launchd" / "com.companion.audit.plist").read_bytes()
    for standins, reported, said in (
        ({}, {}, "at least one"),
        ({"number": "sleepy"}, {}, "blind or review"),
        ({"judge": "x"}, {}, "Unknown stand-in"),
        ({}, {"living": "a;b"}, "cannot go into a service setting"),
    ):
        with pytest.raises(ValueError) as e:
            launchd.audit_job(standins, reported, None, base)
        assert said in str(e.value)
    with pytest.raises(ValueError) as e:
        launchd.audit_job({"number": "blind"}, {}, None, None)
    assert "--base" in str(e.value)
    with pytest.raises(ValueError) as e:
        launchd.audit_job({"number": "blind"}, {}, None, b"garbage")
    assert "not a property list" in str(e.value)
    hub = (MAC / "launchd" / "com.companion.hub.plist").read_bytes()
    with pytest.raises(ValueError) as e:
        launchd.audit_job({"number": "blind"}, {}, None, hub)
    assert "not the audit job" in str(e.value)
    # 손으로 고친 작업(또는 이미 실험 옵션이 붙은 작업) 위에는 얹지 않는다
    changed = plistlib.loads(base)
    changed["ProgramArguments"] = changed["ProgramArguments"] + ["--standin", "number=blind"]
    with pytest.raises(ValueError) as e:
        launchd.audit_job({"number": "review"}, {}, None, plistlib.dumps(changed))
    assert "not the product command" in str(e.value)


def test_runner_writes_the_launchd_job_text(tmp_path):
    base = MAC / "launchd" / "com.companion.audit.plist"
    out: list[str] = []
    assert runner_main(["audit-launchd", "--standin", "number=blind", "--base", str(base)], out=out.append) == 0
    job = plistlib.loads("\n".join(out).encode("utf-8"))
    assert job["ProgramArguments"][-2:] == ["--standin", "number=blind"]
    saved = tmp_path / "job.plist"
    saved.write_text("\n".join(out) + "\n", encoding="utf-8")
    shown: list[str] = []
    assert runner_main(["audit-launchd", "--show", str(saved)], out=shown.append) == 0
    assert shown == ["number=blind"]
    shown.clear()
    assert runner_main(["audit-launchd", "--show", str(base)], out=shown.append) == 0 and shown == ["unknown"]
    for argv, said in (
        (["audit-launchd", "--standin", "number=sleepy", "--base", str(base)], "blind or review"),
        (["audit-launchd", "--standin", "nonsense", "--base", str(base)], "name=value"),
        (["audit-launchd", "--standin", "number=blind", "--base", str(tmp_path / "none.plist")], "could not read the product job file"),
    ):
        said_out: list[str] = []
        assert runner_main(argv, out=said_out.append) == 2
        assert said_out and said_out[0].startswith("Error: ") and said in said_out[0]


def test_scripts_use_the_same_experiment_file_as_the_python_side():
    for name in ("setup_mac.sh", "companionctl.sh", "check_install_mac.sh", "audit_experiment_mac.sh"):
        text = (MAC / name).read_text(encoding="utf-8")
        assert launchd.EXPERIMENT_PLIST in text or (launchd.EXPERIMENT_DIR in text and "com.companion.audit.plist" in text), name


# ---------------------------------------------------------------------------
# 설치용 설정 만들기 (deploy/macos/make_mac_config.py)
# ---------------------------------------------------------------------------

def test_mac_config_changes_exactly_twelve_lines(tmp_path):
    example = (ROOT / "pi" / "config.example.yaml").read_text(encoding="utf-8")
    made = make_mac_config.convert(example, operator="teamuser")
    before, after = example.splitlines(), made.splitlines()
    assert len(before) == len(after)
    changed = [(b, a) for b, a in zip(before, after) if b != a]
    assert len(changed) == 12
    path = tmp_path / "config.yaml"
    path.write_text(made, encoding="utf-8")
    cfg = load_config(str(path))
    assert cfg.judge.port == "auto" and cfg.judge.mode == "serial"
    assert cfg.data_dir == "/var/lib/companion/hub"
    assert cfg.bus.socket == "/var/lib/companion/run/bus.sock"
    assert cfg.bus.users == {"exec": "_companion_exec", "audit": "_companion_audit", "screen": "_companion_screen",
                             "app": "_companion_app", "tool": "teamuser"}
    assert cfg.app.data_dir == "/var/lib/companion/app"
    assert cfg.resolve(cfg.executive.key_file) == "/var/lib/companion/exec/openrouter.key"
    assert cfg.phone.enabled is True and cfg.phone.port == 8443 and cfg.phone.host == "0.0.0.0"
    assert cfg.speech.model_dir == "/var/lib/companion/voice/supertonic-3"     # companionctl.sh voice-model 이 받는 곳
    assert cfg.network.source == "router"
    assert cfg.network.home_net == "192.168.50.0/24,192.168.8.2/32"
    assert cfg.audit.model_path == "/var/lib/companion/audit/number_auditor.npz"
    assert cfg.network.baseline_path == "/var/lib/companion/audit/baseline.json"
    # 예시 설정 자체(라즈베리파이판의 기본)는 그대로 local 이다
    assert load_config(str(ROOT / "pi" / "config.example.yaml")).network.source == "local"
    # 사람 이름이 없으면 도구 사용자를 넣지 않는다
    assert "tool:" not in make_mac_config.convert(example).split("users:")[1].splitlines()[0]


def test_mac_config_refuses_odd_input(tmp_path):
    example = (ROOT / "pi" / "config.example.yaml").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        make_mac_config.convert(example, operator="jae min")
    with pytest.raises(ValueError):
        make_mac_config.convert(example, operator="x; rm -rf /")
    with pytest.raises(ValueError) as e:
        make_mac_config.convert(example, brain_ip="192.168.50.2")
    assert "must not be inside the IoT network" in str(e.value)
    with pytest.raises(ValueError):
        make_mac_config.convert(example, brain_ip="not-an-address")
    # 이미 바꾼 글을 또 바꾸려 하면 멈춘다 (줄을 못 찾음)
    with pytest.raises(ValueError) as e:
        make_mac_config.convert(make_mac_config.convert(example))
    assert "found 0 times" in str(e.value)
    # 이미 있는 설정 파일은 덮어쓰지 않는다
    dst = tmp_path / "config.yaml"
    assert make_mac_config.main([str(ROOT / "pi" / "config.example.yaml"), str(dst), "--operator", "Jae.Min"]) == 0
    with pytest.raises(FileExistsError):
        make_mac_config.main([str(ROOT / "pi" / "config.example.yaml"), str(dst)])
    assert "tool: Jae.Min" in dst.read_text(encoding="utf-8")
