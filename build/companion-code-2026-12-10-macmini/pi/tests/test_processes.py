"""제품 구성 그대로 돌려 보기: 허브, 감사, 행정, 화면을 프로세스 넷으로 따로 띄웁니다.

판사 칩 자리에는 가짜 시리얼 포트 뒤의 시뮬레이터(virtual_board, 보드에 올라가는 판정 코드 그대로)가 있고,
허브는 진짜 USB 시리얼을 쓸 때와 같은 코드로 그 포트를 엽니다. 통신 기록(conntrack)은 감사 프로세스가
읽는 폴더에 이 시험이 대신 써 줍니다.

여기서 확인하는 것: 프로세스 사이의 연결과 권한, 명령줄, 종료. 진짜 보드, 진짜 카메라, 진짜 전파는
이 시험으로 확인되지 않습니다. 실제 시간으로 돌기 때문에 40초쯤 걸립니다.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

from companion.audit.collect import Baseline
from companion.audit.simsource import SimTraffic
from companion.bus import SocketBus
from companion.config import parse_config
from companion.judiciary.virtual_board import VirtualBoard
from companion.runtime import judged_devices, sim_device_table

from conftest import ROOT, raw_config

CLOUD = "198.51.100.10"           # 문서용 주소 대역 (RFC 5737). 실제 서버가 아닙니다
OUTSIDE = "203.0.113.77"
USUAL = {"camera": 5_800, "fake_plug": 40, "plug": 40}
POLL = 3.0                        # 감사 판정 주기(초). 시험이라 짧게


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_until(cond, timeout: float = 10.0, step: float = 0.05):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        got = cond()
        if got:
            return got
        time.sleep(step)
    return cond()


class Home:
    """프로세스 넷과 가짜 보드, 가짜 통신 기록을 묶은 시험용 집."""

    def __init__(self, tmp_path):
        self.dir = tmp_path
        self.port = free_port()
        self.sock = str(tmp_path / "run" / "bus.sock")
        self.source_dir = tmp_path / "net"
        self.source_dir.mkdir()
        raw = raw_config(
            bus={"socket": self.sock},
            screen={"port": self.port},
            audit={"llm": {"enabled": False}, "poll_interval_sec": POLL, "review_cooldown_sec": 30},
        )
        cfg = parse_config(raw, base_dir=str(tmp_path))
        self.board = VirtualBoard(devices=sim_device_table(cfg), realtime=True, grace=5,
                                  channel=cfg.network.wifi_channel)
        raw["judge"] = {"mode": "serial", "port": self.board.port}
        self.cfg_path = str(tmp_path / "config.yaml")
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            json.dump(raw, f)
        self.cfg = parse_config(raw, base_dir=str(tmp_path))

        # 평소 통신: 기기마다 늘 쓰던 클라우드로 조금씩. 감사가 이것을 "평소"로 알도록 기준 파일을 미리 채운다
        self.traffic = SimTraffic(list(self.cfg.devices), self.cfg.network.home_net)
        baseline = Baseline(self.cfg.resolve(self.cfg.network.baseline_path))
        for d in judged_devices(self.cfg):
            bps = USUAL.get(d.kind.value, 40)
            self.traffic.set_flow(d.name, CLOUD, bps, bps * 0.3)
            self.board.command(f"air {d.name} {bps}")
            for hour in range(24):
                baseline.update(d.mac, hour, bps * 60.0)
            baseline.seen_before(d.mac, CLOUD)
        baseline.save()

        self._stop = threading.Event()
        self._writer = threading.Thread(target=self._write_loop, name="conntrack-writer", daemon=True)
        self._writer.start()

        self.procs: dict[str, subprocess.Popen] = {}
        self.logs: dict[str, str] = {}
        self.heard: list[tuple[str, dict]] = []
        self.bus: SocketBus | None = None

    # ---- 가짜 통신 기록 ----
    def _write_files(self) -> None:
        ct, ng = self.traffic.read()
        for name, text in (("conntrack.txt", ct), ("neigh.txt", ng)):
            tmp = self.source_dir / (name + ".tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, self.source_dir / name)       # 감사가 반쯤 쓰인 파일을 읽지 않게

    def _write_loop(self) -> None:
        last = time.monotonic()
        while not self._stop.wait(0.2):
            now = time.monotonic()
            self.traffic.advance(now - last)
            last = now
            self._write_files()

    def send(self, device: str, dest: str, bps: int) -> None:
        """기기가 dest 로 초당 bps 바이트를 보낸다: 연결 기록에도 남고, 전파로도 보인다."""
        self.traffic.set_flow(device, dest, bps, bps * 0.02)
        self.board.command(f"air {device} {int(self.traffic.total_tx_bps(device))}")

    # ---- 프로세스 ----
    def spawn(self, name: str, *extra: str) -> subprocess.Popen:
        env = {k: v for k, v in os.environ.items()
               if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "HA_TOKEN", "AUDIT_B_API_KEY")}
        env["PYTHONUNBUFFERED"] = "1"
        log_path = str(self.dir / f"{name}.log")
        self.logs[name] = log_path
        log = open(log_path, "w", encoding="utf-8")
        p = subprocess.Popen([sys.executable, "-m", "companion", name, "--config", self.cfg_path, *extra],
                             cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, env=env)
        log.close()
        self.procs[name] = p
        return p

    def log_text(self, name: str) -> str:
        with open(self.logs[name], "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    def start(self) -> None:
        self._write_files()
        self.spawn("hub")
        assert wait_until(lambda: os.path.exists(self.sock), 15), self.log_text("hub")
        self.bus = SocketBus(self.sock, "tool", reconnect_sec=0.2)
        assert self.bus.wait_connected(5)
        self.bus.subscribe("*", lambda t, p: self.heard.append((t, p)))
        self.spawn("exec")
        self.spawn("audit", "--source-dir", str(self.source_dir))
        self.spawn("screen", "--port", str(self.port))
        self.spawn("monitor", "--topic", "judge.event", "--topic", "hub.*")

    def stop_proc(self, name: str, timeout: float = 8.0) -> int:
        p = self.procs[name]
        if p.poll() is None:
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(timeout)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(3)
                raise AssertionError(f"{name} did not stop on the termination signal:\n{self.log_text(name)}")
        return p.returncode

    def close(self) -> None:
        self._stop.set()
        for p in self.procs.values():
            if p.poll() is None:
                p.kill()
        for p in self.procs.values():
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                pass
        if self.bus is not None:
            self.bus.close()
        self._writer.join(timeout=2)
        self.board.close()

    # ---- 보기 ----
    def events(self, device: str | None = None) -> list[str]:
        return [str(p.get("what")) for t, p in list(self.heard)
                if t == "judge.event" and (device is None or p.get("device") == device)]

    def saw(self, topic: str, **want) -> bool:
        return any(t == topic and all(p.get(k) == v for k, v in want.items()) for t, p in list(self.heard))

    def wait_event(self, device: str, what: str, timeout: float = 10.0) -> bool:
        return bool(wait_until(lambda: any(w.startswith(what) for w in self.events(device)), timeout))

    def say(self, *words: str) -> tuple[int, str]:
        r = subprocess.run([sys.executable, "-m", "companion", "say", "--config", self.cfg_path, "--wait", "15", *words],
                           cwd=str(ROOT), capture_output=True, text=True, timeout=40)
        return r.returncode, (r.stdout + r.stderr).strip()

    def http(self, path: str, body: dict | None = None, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data,
                                     headers={"content-type": "application/json", **(headers or {})} if data else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def document(self) -> dict:
        return json.loads(self.http("/api/state")[1])

    def state(self) -> dict:
        """허브가 만든 상태 한 장 (화면이 아직 못 받았으면 빈 것)."""
        return self.document().get("state") or {}


@pytest.fixture
def home(sim_binary, tmp_path):
    h = Home(tmp_path)
    try:
        yield h
    finally:
        h.close()


def test_four_processes_and_a_virtual_judge_board(home: Home):
    home.start()

    # ---- 1. 모두 켜지고 서로 붙는다 ----
    assert wait_until(lambda: home.saw("judge.stat", device="living"), 10), home.log_text("hub")
    assert wait_until(lambda: home.saw("exec.health"), 15), home.log_text("exec")
    # 감사는 두 번째 판정부터 판정을 낸다 (첫 번째는 기준 잡기)
    assert wait_until(lambda: home.saw("audit.verdict", device="living"), 25), home.log_text("audit")
    assert wait_until(lambda: home.http("/api/state")[0] == 200, 15), home.log_text("screen")
    assert wait_until(lambda: "judge" in home.state(), 10)             # 허브의 상태 한 장이 화면까지 왔다
    first = [p for t, p in home.heard if t == "audit.verdict"]
    assert all(p["verdict"] == "normal" for p in first), first       # 평소 통신은 조용히 지나간다

    snap = home.state()
    assert snap["judge"]["connected"] is True and snap["protection"] == "separation"
    assert snap["judge"]["firmware"].endswith("-sim")                # 대역은 대역이라고 밝힌다
    assert {d["name"] for d in snap["devices"]} >= {"living", "door", "fakeplug", "desk_plug", "desk_lamp"}
    status, page = home.http("/")
    assert status == 200 and b"<html" in page.lower()

    # ---- 2. 말 걸기 (명령줄): 조명은 행정이 바로 켠다 ----
    code, reply = home.say("Turn", "on", "the", "desk", "lamp.")
    assert code == 0 and reply, reply
    assert wait_until(lambda: any(t == "home.entities" and p.get("states", {}).get("light.desk_lamp") == "on"
                                  for t, p in list(home.heard)), 10)

    # ---- 3. 카메라 보기는 행정이 요청만 하고, 버튼을 눌러야 열린다 ----
    code, reply = home.say("Show", "me", "the", "living", "room", "camera.")
    assert code == 0 and reply
    assert home.wait_event("living", "approval_requested", 5)
    assert not home.saw("home.view", device="living", open=True)      # 아직 안 열렸다
    time.sleep(1.3)                                                    # 요청 직후 1초 안의 버튼은 받지 않는다
    home.board.command("btn")
    assert home.wait_event("living", "approved_by_button", 5)
    assert wait_until(lambda: home.saw("home.view", device="living", open=True), 5)
    home.send("living", "192.168.50.1", 220_000)                       # 승인된 동안의 영상은 끊기지 않는다
    time.sleep(4.5)
    assert not any(w.startswith("cut_") for w in home.events("living"))
    home.send("living", "192.168.50.1", 0)
    home.board.command("btn long")                                     # 다 봤으니 승인을 거둔다
    assert home.wait_event("living", "approval_revoked_by_button", 5)
    assert wait_until(lambda: home.saw("home.view", device="living", open=False), 5)

    # ---- 4. 화면에서 글로 말 걸기, 그리고 화면이 받지 않는 것들 ----
    status, body = home.http("/say", {"text": "What is the status?"})
    assert status == 200 and json.loads(body)["ok"] is True
    assert wait_until(lambda: sum(1 for t, _ in list(home.heard) if t == "exec.say") >= 3, 10)
    status, body = home.http("/say", {"text": "hi"}, headers={"origin": "http://evil.example"})
    assert status == 403 and json.loads(body)["code"] == "other_origin"

    # ---- 5. 승인이나 복구를 "명령"으로 낼 길은 없다 ----
    n_approved = home.events().count("approved_by_button")
    home.bus.publish("judge.cmd", {"verb": "cut", "device": "door"})   # 도구 역할은 판사 칩에 부탁할 수 없다
    assert wait_until(lambda: home.bus.errors, 3)
    pretend = SocketBus(home.sock, "exec", reconnect_sec=0.2)           # 행정인 척해도 (개발 구성이라 붙기는 한다)
    try:
        assert pretend.wait_connected(5)
        for verb in ("approve", "restore", "on"):
            pretend.publish("judge.cmd", {"verb": verb, "device": "living"})
        assert wait_until(lambda: sum(1 for t, p in list(home.heard)
                                      if t == "hub.cmd" and p.get("code") == "verb_denied") >= 3, 5)
    finally:
        pretend.close()
    time.sleep(0.5)
    assert home.events().count("approved_by_button") == n_approved
    assert not any(w.startswith("cut_") for w in home.events("door"))

    # ---- 6. 판사 칩 기준보다 조금씩 새는 것은 감사가 잡아 허브를 거쳐 끊는다 ----
    home.send("fakeplug", OUTSIDE, 3_000)                              # 기준 5,000 B/s 아래
    assert home.wait_event("fakeplug", "cut_by_pi_request", 4 * POLL + 5), home.log_text("audit")
    verdicts = [p for t, p in home.heard if t == "audit.verdict" and p.get("device") == "fakeplug"]
    assert verdicts[-1]["verdict"] == "high_risk"
    assert home.saw("hub.cmd", verb="cut", device="fakeplug", by="audit", code="sent")
    home.send("fakeplug", OUTSIDE, 0)
    assert wait_until(lambda: any(d["name"] == "fakeplug" and d["judge_state"] == "cut" for d in home.state()["devices"]), 5)

    # 지켜보기 명령은 그동안 오간 것을 한 줄씩 적어 두었다 (매초 오는 측정값은 빼고)
    assert home.stop_proc("monitor") == 0
    watched = home.log_text("monitor")
    assert "judge.event" in watched and "approval_requested" in watched and "cut_by_pi_request" in watched
    assert "verb_denied" in watched and "judge.stat" not in watched and "user.say" not in watched

    # ---- 7. 감사와 행정이 죽어도 판사 칩은 혼자 끊는다 ----
    assert home.stop_proc("audit") == 0, home.log_text("audit")
    assert home.stop_proc("exec") == 0, home.log_text("exec")
    home.send("door", OUTSIDE, 220_000)
    assert home.wait_event("door", "cut_unapproved_upload", 8)
    home.send("door", OUTSIDE, 0)

    # ---- 8. 허브(Pi 쪽 전부)가 꺼져도 마찬가지 ----
    assert home.stop_proc("screen") == 0, home.log_text("screen")
    assert home.stop_proc("hub") == 0, home.log_text("hub")
    assert not os.path.exists(home.sock)                               # 소켓 파일을 남기지 않는다
    assert home.board.sim.state_of("living").value != "cut"
    home.board.command("air living 220000")
    assert wait_until(lambda: home.board.sim.state_of("living").value == "cut", 8)

    # ---- 9. 뒷정리: 오류 흔적 없이 끝났고, 사건 기록이 남았다 ----
    for name in ("hub", "audit", "exec", "screen"):
        text = home.log_text(name)
        assert "Traceback" not in text, f"{name}:\n{text}"
    data = home.cfg.resolve(home.cfg.data_dir)
    lines = open(os.path.join(data, "judge_lines.log"), encoding="utf-8").read()
    assert "cut_by_pi_request" in lines and "cut_unapproved_upload" in lines


def test_services_find_the_hub_again_after_it_restarts(home: Home):
    """허브가 죽었다 살아나도(systemd 가 다시 켠 경우) 감사는 스스로 다시 붙어 판정을 잇는다."""
    home._write_files()
    home.spawn("hub")
    assert wait_until(lambda: os.path.exists(home.sock), 15), home.log_text("hub")
    home.bus = SocketBus(home.sock, "tool", reconnect_sec=0.2)
    assert home.bus.wait_connected(5)
    home.bus.subscribe("*", lambda t, p: home.heard.append((t, p)))
    home.spawn("audit", "--source-dir", str(home.source_dir))
    assert wait_until(lambda: home.saw("audit.verdict", device="door"), 25), home.log_text("audit")

    assert home.stop_proc("hub") == 0, home.log_text("hub")
    assert wait_until(lambda: not home.bus.connected.is_set(), 5)
    # 허브가 없는 동안에도 판사 칩은 제 일을 한다
    home.board.command("air door 220000")
    assert wait_until(lambda: home.board.sim.state_of("door").value == "cut", 8)
    home.board.command("air door 5800")

    del home.heard[:]
    first_log = home.log_text("hub")
    home.spawn("hub")                                   # 같은 시리얼 포트, 같은 소켓 자리에 다시
    assert wait_until(lambda: home.bus.connected.is_set(), 15), home.log_text("hub")
    assert wait_until(lambda: home.saw("judge.stat", device="door"), 10), home.log_text("hub")
    # 다시 붙은 허브는 판사 칩에게 상태를 물어, 그 사이에 끊긴 것을 안다
    assert wait_until(lambda: home.saw("judge.stat", device="door", state="cut"), 10)
    assert wait_until(lambda: home.saw("audit.verdict", device="living"), 20), home.log_text("audit")
    assert home.stop_proc("audit") == 0 and home.stop_proc("hub") == 0
    for name in ("hub", "audit"):
        assert "Traceback" not in home.log_text(name), home.log_text(name)
    assert "Traceback" not in first_log


def test_screen_says_so_when_its_port_is_taken(home: Home):
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", home.port))
        taken.listen(1)
        p = home.spawn("screen")
        assert p.wait(15) == 1
    text = home.log_text("screen")
    assert "Could not start the screen server" in text and str(home.port) in text
