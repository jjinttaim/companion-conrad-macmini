"""원격 보기 중계(tools/view_relay.py)와, 행정이 승인된 동안만 그것을 켜 두는 흐름의 시험."""

from __future__ import annotations

import importlib.util
import os
import signal
import socket
import subprocess
import sys
import threading
import time

import pytest
from conftest import Clock

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
TOOL = os.path.join(TOOLS, "view_relay.py")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
spec = importlib.util.spec_from_file_location("view_relay_tool", TOOL)
view_relay = importlib.util.module_from_spec(spec)
sys.modules["view_relay_tool"] = view_relay
spec.loader.exec_module(view_relay)

Relay, parse_endpoint = view_relay.Relay, view_relay.parse_endpoint


class FakeCamera:
    """받은 것을 "cam:" 을 붙여 돌려주고, 'stream' 을 받으면 끊길 때까지 계속 보내는 가짜 카메라."""

    def __init__(self):
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        self.connections = 0
        self.closed_by_peer = threading.Event()
        self._stop = False
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while not self._stop:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        try:
            while True:
                data = conn.recv(4096)
                if not data:
                    break
                if data.strip() == b"stream":
                    while True:
                        conn.sendall(b"\xa5" * 4096)
                        time.sleep(0.01)
                conn.sendall(b"cam:" + data)
        except OSError:
            pass
        finally:
            self.closed_by_peer.set()
            conn.close()

    def close(self):
        self._stop = True
        self.srv.close()


@pytest.fixture
def camera():
    cam = FakeCamera()
    yield cam
    cam.close()


@pytest.fixture
def relay(camera):
    r = Relay(("127.0.0.1", 0), ("127.0.0.1", camera.port), out=lambda _l: None)
    r.start()
    yield r
    r.stop()


def recv_until(sock, want: bytes, timeout=3.0) -> bytes:
    sock.settimeout(timeout)
    buf = b""
    while want not in buf:
        chunk = sock.recv(4096)
        if not chunk:
            break
        buf += chunk
    return buf


def wait_for(cond, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if cond():
            return True
        time.sleep(0.02)
    return False


# ---------------------------------------------------------------- 중계
def test_endpoint_parsing():
    assert parse_endpoint("192.168.50.21:554") == ("192.168.50.21", 554)
    assert parse_endpoint("8554", default_host="0.0.0.0") == ("0.0.0.0", 8554)
    assert parse_endpoint(":8554", default_host="0.0.0.0") == ("0.0.0.0", 8554)
    for bad in ("", "camera", "192.168.50.21:", "192.168.50.21:0", "192.168.50.21:70000", "554"):
        with pytest.raises(ValueError):
            parse_endpoint(bad)


def test_bytes_pass_both_ways(relay, camera):
    with socket.create_connection(("127.0.0.1", relay.port), timeout=3) as c:
        c.sendall(b"DESCRIBE rtsp://x/stream1")
        assert recv_until(c, b"stream1") == b"cam:DESCRIBE rtsp://x/stream1"
        c.sendall(b"again")
        assert recv_until(c, b"again") == b"cam:again"
    assert camera.connections == 1
    assert wait_for(lambda: relay.open_connections == 0)
    assert camera.closed_by_peer.is_set()                     # 보는 쪽이 끊으면 카메라 쪽 연결도 끊긴다
    assert relay.accepted == 1 and relay.bytes_to_viewer == len(b"cam:DESCRIBE rtsp://x/stream1") + len(b"cam:again")


def test_closing_the_door_cuts_a_running_stream(relay, camera):
    """승인이 끝나 문을 닫으면, 흐르던 영상도 그 자리에서 끊겨야 한다."""
    c = socket.create_connection(("127.0.0.1", relay.port), timeout=3)
    try:
        c.sendall(b"stream")
        assert len(recv_until(c, b"\xa5" * 1000)) >= 1000
        assert wait_for(lambda: relay.open_connections == 1)
        relay.stop()
        c.settimeout(3)
        got_end = False
        try:
            while True:
                if not c.recv(65536):
                    got_end = True
                    break
        except OSError:
            got_end = True                                   # 끊김(RST)도 끝난 것이다
        assert got_end
    finally:
        c.close()
    assert camera.closed_by_peer.wait(3)                      # 카메라도 더 보낼 곳이 없다
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", relay.port), timeout=1)   # 문이 닫혔다


def test_only_a_few_viewers_and_only_from_the_home_network(camera):
    r = Relay(("127.0.0.1", 0), ("127.0.0.1", camera.port), max_clients=1, out=lambda _l: None)
    r.start()
    try:
        first = socket.create_connection(("127.0.0.1", r.port), timeout=3)
        first.sendall(b"hi")
        assert recv_until(first, b"hi") == b"cam:hi"
        second = socket.create_connection(("127.0.0.1", r.port), timeout=3)
        second.settimeout(3)
        assert second.recv(10) == b""                          # 자리가 없으면 바로 끊는다
        second.close()
        first.close()
        assert r.refused == 1 and r.accepted == 1
    finally:
        r.stop()

    stranger = Relay(("127.0.0.1", 0), ("127.0.0.1", camera.port), allow=lambda ip: False, out=lambda _l: None)
    stranger.start()
    try:
        before = camera.connections
        c = socket.create_connection(("127.0.0.1", stranger.port), timeout=3)
        c.settimeout(3)
        assert c.recv(10) == b""
        c.close()
        assert camera.connections == before                    # 카메라에는 닿지도 않았다
        assert stranger.refused == 1
    finally:
        stranger.stop()


def test_camera_must_be_on_the_home_network_and_reachable():
    with pytest.raises(ValueError, match="a private address"):
        Relay(("127.0.0.1", 0), ("8.8.8.8", 554))
    with pytest.raises(ValueError):
        Relay(("127.0.0.1", 0), ("camera.example.com", 554))     # 이름이 아니라 주소로만
    dead = socket.socket()
    dead.bind(("127.0.0.1", 0))
    port = dead.getsockname()[1]
    dead.close()                                              # 아무도 듣지 않는 포트
    r = Relay(("127.0.0.1", 0), ("127.0.0.1", port), out=lambda _l: None)
    r.start()
    try:
        c = socket.create_connection(("127.0.0.1", r.port), timeout=3)
        c.settimeout(8)
        assert c.recv(10) == b""                               # 카메라에 못 닿으면 보는 쪽도 끊는다
        c.close()
        assert wait_for(lambda: r.refused == 1)
    finally:
        r.stop()


def test_command_line(camera):
    assert subprocess.run([sys.executable, TOOL, "--help"], capture_output=True, text=True,
                          timeout=30).returncode == 0
    r = subprocess.run([sys.executable, TOOL, "--to", "8.8.8.8:554"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 2 and "a private address" in r.stderr and "Traceback" not in r.stderr
    r = subprocess.run([sys.executable, TOOL, "--to", "nonsense"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 2 and "write it as ADDRESS:PORT" in r.stderr

    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    proc = subprocess.Popen([sys.executable, "-u", TOOL, "--to", f"127.0.0.1:{camera.port}",
                             "--listen", f"127.0.0.1:{port}"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert "Relay open" in proc.stdout.readline()
        c = socket.create_connection(("127.0.0.1", port), timeout=3)
        c.sendall(b"stream")
        assert len(recv_until(c, b"\xa5" * 500)) >= 500
        proc.send_signal(signal.SIGTERM)                       # 행정이 승인이 끝났을 때 하는 일
        out, err = proc.communicate(timeout=10)
        c.settimeout(3)
        try:
            while c.recv(65536):
                pass
        except OSError:
            pass
        c.close()
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 0 and "Traceback" not in err
    assert "Relay closed" in out and "connections accepted: 1," in out


# ---------------------------------------------------------------- 행정이 켜고 끄기
def test_executive_fills_in_the_camera_address(cfg, clock):
    from test_executive import Rig

    rig = Rig(cfg, clock)
    svc = rig.svc
    assert svc._view_command("living") is None                  # 명령을 정하지 않았으면 화면 상태만 바뀐다
    cfg.executive.remote_view_command = "relay --to {ip}:554 --name {device}"
    assert svc._view_command("living") is None                  # 주소를 모르면 띄우지 않는다
    svc._neigh = lambda: {"192.168.50.21": "02:00:00:00:00:01", "192.168.50.23": "02:00:00:00:00:03"}
    assert svc._view_command("living") == ["relay", "--to", "192.168.50.21:554", "--name", "living"]
    assert svc._view_command("door") == ["relay", "--to", "192.168.50.23:554", "--name", "door"]
    svc._neigh = lambda: {"192.168.50.21; rm -rf /": "02:00:00:00:00:01"}
    assert svc._view_command("living") is None                  # 주소처럼 생기지 않은 값은 쓰지 않는다
    svc._neigh = lambda: (_ for _ in ()).throw(OSError("ip missing"))
    assert svc._view_command("living") is None
    cfg.executive.remote_view_command = "relay --name {device}"   # {ip} 를 쓰지 않으면 주소가 없어도 된다
    assert svc._view_command("living") == ["relay", "--name", "living"]
    cfg.executive.remote_view_command = "relay 'unclosed"
    assert svc._view_command("living") is None


def test_the_door_is_open_only_while_the_button_approval_lasts(cfg, camera):
    """말 → 버튼 → 중계가 켜져 영상이 흐름 → 길게 눌러 승인을 거둠 → 중계가 꺼지고 영상이 끊김."""
    from test_executive import Rig

    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    cfg.executive.remote_view_command = (f"{sys.executable} {TOOL} --to {{ip}}:{camera.port} "
                                         f"--listen 127.0.0.1:{port}")
    rig = Rig(cfg, Clock())
    rig.svc._neigh = lambda: {"127.0.0.1": "02:00:00:00:00:01"}       # living 의 MAC

    def can_connect():
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
            return True
        except OSError:
            return False

    try:
        rig.say("Show me the living room camera")
        rig.step(2)
        assert not can_connect()                                 # 버튼 전에는 문이 없다
        rig.link.press_button()
        rig.step(0.5)
        assert rig.views == [("living", True)]
        proc = rig.svc._viewing["living"]
        assert proc is not None and proc.poll() is None
        assert wait_for(can_connect, timeout=10)
        c = socket.create_connection(("127.0.0.1", port), timeout=3)
        c.sendall(b"stream")
        assert len(recv_until(c, b"\xa5" * 1000)) >= 1000          # 승인된 동안에는 흐른다

        rig.link.press_button(long=True)                         # 사람이 승인을 거둔다
        rig.step(0.5)
        assert rig.views[-1] == ("living", False)
        assert proc.wait(timeout=10) == 0
        c.settimeout(3)
        ended = False
        try:
            while True:
                if not c.recv(65536):
                    ended = True
                    break
        except OSError:
            ended = True
        c.close()
        assert ended                                             # 흐르던 것도 끊겼다
        assert not can_connect()
        assert camera.closed_by_peer.wait(3)
    finally:
        for p in rig.svc._viewing.values():
            if p is not None and p.poll() is None:
                p.kill()
