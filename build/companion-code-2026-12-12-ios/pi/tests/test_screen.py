"""화면: 모으는 곳(feed), 웹 서버, 그리고 브라우저에서 실제로 그려지는지.

브라우저 시험은 크롬이 있을 때만 돕니다 (없으면 건너뜀). 화면의 계산 부분은 Node 로 따로 시험합니다
(tests/screen_logic.test.js). Node 가 있으면 여기서 함께 돌립니다.
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import socket
import subprocess
import time

import pytest
from conftest import raw_config

from companion.bus import LocalBus
from companion.config import parse_config
from companion.hub import Hub
from companion.judiciary.judge_link import FakeJudgeLink
from companion.screen.feed import ScreenFeed
from companion.screen.server import ScreenServer, allowed_hosts

HERE = os.path.dirname(os.path.abspath(__file__))
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
NODE = shutil.which("node")


class Rig:
    def __init__(self, cfg, clock):
        self.cfg, self.clock = cfg, clock
        self.link = FakeJudgeLink({"living": (50000, 3, True), "fakeplug": (5000, 3, True),
                                   "door": (50000, 3, True), "desk_plug": (20000, 3, False)})
        self.core = LocalBus(cfg.device_names)
        self.hub = Hub(cfg, self.link, self.core, now=clock)
        self.said: list[dict] = []
        self.core.as_role("tool").subscribe("user.say", lambda t, p: self.said.append(p))
        self.hub.start()
        self.server = ScreenServer(cfg, self.core.as_role("screen"), port=0)
        assert self.server.start()
        self.port = self.server.bound_port
        self.feed = self.server.feed

    def step(self, sec: float = 1.0) -> None:
        for _ in range(int(sec)):
            self.link.advance(1000)
            self.clock.tick(1.0)
            self.hub.tick()

    def request(self, method: str, path: str, body: bytes = b"", headers: dict = None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=body or None, headers=headers or {})
            r = conn.getresponse()
            return r.status, dict((k.lower(), v) for k, v in r.getheaders()), r.read()
        finally:
            conn.close()

    def say(self, text, headers=None, raw: bytes = None):
        body = raw if raw is not None else json.dumps({"text": text}).encode()
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        status, _, data = self.request("POST", "/say", body, h)
        return status, json.loads(data)

    def close(self) -> None:
        self.server.stop()
        self.hub.stop()


@pytest.fixture
def rig(cfg, clock):
    r = Rig(cfg, clock)
    r.step(2)
    yield r
    r.close()


def read_events(port: int, want: int, timeout: float = 5.0, path: str = "/events") -> list[tuple[str, dict]]:
    """/events 에서 want 개의 사건을 읽습니다."""
    sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    try:
        sock.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAccept: text/event-stream\r\n\r\n".encode())
        buf, out, deadline = b"", [], time.monotonic() + timeout
        while len(out) < want and time.monotonic() < deadline:
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                break
            if not chunk:
                break
            buf += chunk
            text = buf.decode("utf-8", "replace")
            out = []
            for block in text.split("\n\n"):
                lines = [ln.strip("\r") for ln in block.split("\n")]
                ev = [ln[7:] for ln in lines if ln.startswith("event: ")]
                data = [ln[6:] for ln in lines if ln.startswith("data: ")]
                if ev and data:
                    try:
                        out.append((ev[0], json.loads(data[0])))
                    except ValueError:
                        pass                      # 아직 덜 온 줄
        return out
    finally:
        sock.close()


# ---------------------------------------------------------------------------
# 모으는 곳 (feed)
# ---------------------------------------------------------------------------

def test_feed_collects_what_the_screen_may_hear(cfg, clock):
    core = LocalBus(cfg.device_names)
    feed = ScreenFeed(cfg, core.as_role("screen"), now=clock)
    feed.start()
    assert [name for name, _ in feed.parts()] == ["config", "health", "findings", "view"]
    assert feed.config_part() == {"w": 0, "h": 0, "flip": "none", "lang": "en", "view": "auto", "rotate_sec": 8.0,
                                  "input": True, "protection": "separation"}

    core.as_role("hub").publish("state.snapshot", {"v": 3, "mode": "calm"})
    core.as_role("exec").publish("exec.health", {"code": "home_unreachable", "brain": "ok", "home": "unreachable"})
    core.as_role("audit").publish("audit.health", {"code": "practice_model"})
    core.as_role("exec").publish("exec.findings", {"findings": [
        {"code": "placeholder_mac", "severity": "high", "device": "living", "extra": "dropped"}, "junk"]})
    core.as_role("exec").publish("home.view", {"device": "door", "open": True})
    core.as_role("exec").publish("home.view", {"device": "nobody", "open": True})
    doc = feed.document()
    assert doc["state"] == {"v": 3, "mode": "calm"}                      # 버스가 붙인 _from 은 뺀다
    assert doc["health"] == {"exec": "home_unreachable", "audit": "practice_model", "brain": "ok", "home": "unreachable"}
    assert doc["findings"] == [{"code": "placeholder_mac", "severity": "high", "device": "living"}]
    assert doc["views"] == ["door"]
    core.as_role("exec").publish("home.view", {"device": "door", "open": False})
    assert feed.document()["views"] == []
    assert [name for name, _ in feed.parts()][-1] == "state"


def test_feed_cleans_audit_numbers(cfg, clock):
    core = LocalBus(cfg.device_names)
    feed = ScreenFeed(cfg, core.as_role("screen"), now=clock)
    feed.start()
    audit = core.as_role("audit")
    audit.publish("audit.verdict", {
        "device": "living", "verdict": "review", "auditor": "llm_a", "score": 0.71234, "threshold": 0.5,
        "action": "req", "latency_ms": 12.7, "stages": [{"auditor": "number", "verdict": "review", "score": 0.7},
                                                         "junk", {"auditor": "x" * 99, "verdict": None}],
        "numbers": {"tx_per_min": 348000, "tx_vs_usual": float("nan"), "external_ratio": "lots", "secret": 1}})
    audit.publish("audit.verdict", {"device": "not_ours", "verdict": "high_risk"})
    d = feed.document()["details"]
    assert set(d) == {"living"}
    living = d["living"]
    assert living["score"] == 0.712 and living["latency_ms"] == 12 and living["auditor"] == "llm_a"
    assert living["numbers"] == {"tx_per_min": 348000.0, "tx_vs_usual": 0.0, "external_ratio": 0.0}
    assert living["stages"] == [{"auditor": "number", "verdict": "review"}, {"auditor": "x" * 24, "verdict": ""}]
    json.dumps(d)                                                        # 브라우저에 보낼 수 있는 모양


def test_screen_role_cannot_command_the_judge(cfg):
    """화면은 보여 주기만 한다. 판사 칩에 가는 명령이나 감사 판정을 낼 수 없다."""
    from companion.bus import BusDenied
    screen = LocalBus(cfg.device_names).as_role("screen")
    for topic in ("judge.cmd", "audit.verdict", "exec.say", "state.snapshot"):
        with pytest.raises(BusDenied):
            screen.publish(topic, {"verb": "cut", "device": "living"})
    with pytest.raises(BusDenied):
        screen.subscribe("user.say", lambda t, p: None)
    assert screen.publish("user.say", {"text": "hi"})


def test_allowed_hosts_follow_the_bind_address(cfg):
    assert allowed_hosts(cfg) == ["127.0.0.1", "localhost"]
    cfg.screen.host = "0.0.0.0"
    assert allowed_hosts(cfg) == ["*"]
    cfg.screen.host = "192.168.50.1"
    assert "192.168.50.1" in allowed_hosts(cfg) and "localhost" in allowed_hosts(cfg)


# ---------------------------------------------------------------------------
# 웹 서버
# ---------------------------------------------------------------------------

def test_page_and_static_files_are_served_with_strict_headers(rig):
    status, headers, body = rig.request("GET", "/")
    assert status == 200 and headers["content-type"].startswith("text/html")
    page = body.decode("utf-8")
    assert '<script src="/static/app.js"></script>' in page and "<script>" not in page    # 끼워 넣은 스크립트 없음
    assert "http://" not in page.replace("http://www.w3.org/", "") and "https://" not in page   # 바깥 주소 없음
    csp = headers["content-security-policy"]
    assert "default-src 'none'" in csp and "script-src 'self'" in csp and "unsafe" not in csp
    assert headers["x-content-type-options"] == "nosniff" and headers["cache-control"] == "no-store"

    for path, kind in (("/static/app.js", "javascript"), ("/static/logic.js", "javascript"),
                       ("/static/style.css", "text/css"), ("/static/fonts/IBMPlexSans-Medium.woff2", "font/woff2"),
                       ("/static/fonts/OFL-LICENSE.txt", "text/plain")):
        status, headers, body = rig.request("GET", path)
        assert status == 200 and kind in headers["content-type"] and len(body) > 100, path
        assert "content-security-policy" in headers
    css = rig.request("GET", "/static/style.css")[2].decode("utf-8")
    assert "url(\"fonts/" in css and "http" not in css.replace("http://www.w3.org", "")
    assert "gradient" not in css and "text-shadow" not in css and "blur(" not in css     # 디자인 규칙: 빛 번짐 없음

    assert rig.request("GET", "/static/../server.py")[0] in (400, 404)
    assert rig.request("GET", "/static/%2e%2e/server.py")[0] in (400, 404)
    assert rig.request("GET", "/nothing")[0] == 404
    assert rig.request("POST", "/")[0] == 405


def test_wrong_host_header_is_refused(rig):
    """다른 이름으로 이 서버를 부르는 요청은 받지 않는다 (악성 웹페이지가 주소를 바꿔 치는 수법)."""
    status, _, _ = rig.request("GET", "/api/state", headers={"Host": "evil.example"})
    assert status == 400
    assert rig.request("GET", "/api/state", headers={"Host": f"localhost:{rig.port}"})[0] == 200


def test_state_document_and_event_stream(rig):
    status, _, body = rig.request("GET", "/api/state")
    doc = json.loads(body)
    assert status == 200 and doc["state"]["mode"] == "calm" and doc["config"]["view"] == "auto"
    assert {d["name"] for d in doc["state"]["devices"]} == rig.cfg.device_names

    events = read_events(rig.port, want=5)
    names = [name for name, _ in events]
    assert names[:4] == ["config", "health", "findings", "view"] and names[4] == "state"
    assert events[0][1]["lang"] == "en" and events[4][1]["mode"] == "calm"


def test_event_stream_pushes_changes_and_frees_the_client(rig):
    import threading
    got: list = []
    t = threading.Thread(target=lambda: got.extend(read_events(rig.port, want=40, timeout=4.0)))
    t.start()
    deadline = time.monotonic() + 3
    while rig.feed.client_count == 0 and time.monotonic() < deadline:
        time.sleep(0.02)
    assert rig.feed.client_count == 1
    rig.link.set_air("living", 400_000)
    rig.step(5)                                     # 판사 칩이 끊는다
    rig.core.as_role("audit").publish("audit.verdict", {"device": "living", "verdict": "high_risk",
                                                        "auditor": "number", "score": 0.97, "threshold": 0.5})
    t.join(timeout=8)
    states = [p for name, p in got if name == "state"]
    assert states[0]["mode"] == "calm" and states[-1]["mode"] == "blocked"
    assert states[-1]["headline"]["text"].startswith("Living room camera started sending")
    assert [p for name, p in got if name == "detail"][-1]["score"] == 0.97
    deadline = time.monotonic() + 3
    while rig.feed.client_count and time.monotonic() < deadline:
        rig.step(1)                                 # 끊긴 브라우저는 다음에 보낼 때 정리된다
        time.sleep(0.05)
    assert rig.feed.client_count == 0


def test_say_reaches_the_bus_and_bad_requests_do_not(rig):
    status, body = rig.say("  turn on   the desk lamp ")
    assert (status, body) == (200, {"ok": True})
    assert rig.said[-1]["text"] == "turn on the desk lamp" and rig.said[-1]["_from"] == "screen"

    time.sleep(0.55)
    assert rig.say("x", headers={"Content-Type": "text/plain"})[0] == 415           # 다른 사이트의 양식 제출 막기
    assert rig.say("x", headers={"Origin": "http://evil.example"})[0] == 403
    assert rig.say("x", headers={"Origin": f"http://127.0.0.1:{rig.port}"})[0] == 200
    time.sleep(0.55)
    assert rig.say("   ")[1]["code"] == "empty"
    assert rig.say(None, raw=b"{not json")[1]["code"] == "bad_json"
    assert rig.say(None, raw=b"[1, 2]")[1]["code"] == "bad_json"
    assert rig.say(None, raw=json.dumps({"text": 5}).encode())[1]["code"] == "empty"
    assert rig.say("y" * 5000)[0] == 413
    n = len(rig.said)
    status, body = rig.say("z" * 900)
    assert status == 200 and len(rig.said[-1]["text"]) == 500 and len(rig.said) == n + 1
    assert rig.say("again right away") == (429, {"ok": False, "code": "too_fast"})
    assert rig.request("GET", "/say")[0] == 405


def test_say_can_be_switched_off(cfg, clock):
    cfg.screen.allow_text_input = False
    r = Rig(cfg, clock)
    try:
        assert r.say("hello") == (403, {"ok": False, "code": "text_input_off"})
        assert r.said == []
        assert json.loads(r.request("GET", "/api/state")[2])["config"]["input"] is False
    finally:
        r.close()


def test_fixed_resolution_and_view_settings_reach_the_page(tmp_path, clock):
    cfg = parse_config(raw_config(screen={"resolution": "800x480", "flip": "vertical", "view": "face",
                                          "rotate_sec": 0, "language": "ko"}), base_dir=str(tmp_path))
    r = Rig(cfg, clock)
    try:
        c = json.loads(r.request("GET", "/api/state")[2])["config"]
        assert (c["w"], c["h"], c["flip"], c["view"], c["rotate_sec"], c["lang"]) == (800, 480, "vertical", "face", 0.0, "ko")
    finally:
        r.close()


# ---------------------------------------------------------------------------
# 계산 부분 (Node)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(NODE is None, reason="Node is not installed")
def test_screen_logic_in_node():
    done = subprocess.run([NODE, "--test", os.path.join(HERE, "screen_logic.test.js")],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-2000:]
    assert "# fail 0" in done.stdout


# ---------------------------------------------------------------------------
# 브라우저에서 실제로 그려지는가 (크롬)
# ---------------------------------------------------------------------------

def dump_dom(port: int, query: str, tmp_path) -> str:
    cmd = [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=854,480",
           f"--user-data-dir={tmp_path / 'chrome'}", "--virtual-time-budget=3000", "--dump-dom",
           f"http://127.0.0.1:{port}/?once=1&{query}"]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout


@pytest.mark.skipif(CHROME is None, reason="Chrome is not installed")
def test_browser_draws_the_blocked_home_and_powers(rig, tmp_path):
    rig.link.set_air("living", 400_000)
    rig.step(6)
    dom = dump_dom(rig.port, "view=home", tmp_path)
    assert 'data-view="home"' in dom and 'data-mood="blocked"' in dom and 'data-loaded="1"' in dom
    assert "Living room camera started sending a lot of data without approval" in dom
    assert '<b>Press the button</b><span> on the judge box to turn it back on</span>' in dom
    assert 'class="cell is-block"' in dom and "badge badge-block" in dom and ">Blocked<" in dom
    assert dom.count('class="cell-name"') == 4                      # 기기 띠는 네 칸까지

    dom = dump_dom(rig.port, "view=powers", tmp_path)
    assert 'data-view="powers"' in dom
    assert 'class="br judge is-solid"' in dom and ">Cut<" in dom     # 행동한 권력만 꽉 찬 색
    assert 'class="br exec"' in dom and dom.count("is-solid") == 1
    assert 'class="br audit is-off"' in dom and ">Off<" in dom       # 이 시험에는 감사 서비스가 없다
    # 끊긴 뒤쪽 세 가닥 + 꺼진 감사의 한 가닥이 회색
    assert 'class="w-cut"' in dom and dom.count('class="w-dead"') == 4
    assert 'class="w-exec"' in dom and 'class="w-judge"' in dom and 'class="w-audit"' not in dom

    dom = dump_dom(rig.port, "view=details&lang=ko", tmp_path)
    assert "거실 카메라" not in dom and "Living room camera 차단 이유" in dom     # 기기 이름은 설정의 것 그대로
    assert "<dt>차단 때 송신량</dt><dd>400 kB/s</dd>" in dom and "<dt>기준</dt><dd>50 kB/s</dd>" in dom


@pytest.mark.skipif(CHROME is None, reason="Chrome is not installed")
def test_browser_treats_speech_as_text_never_as_markup(rig, tmp_path):
    """캐릭터의 말은 LLM 이 지은 글일 수 있다. 그 안의 태그가 화면에서 실행되면 안 된다."""
    nasty = '<img src=x onerror="document.title=\'pwned\'"><script>document.title="pwned"</script>'
    rig.core.as_role("exec").publish("exec.say", {"text": nasty, "mood": "calm"})
    rig.step(1)
    dom = dump_dom(rig.port, "view=home", tmp_path)
    assert "<title>CompAnIon</title>" in dom
    assert "&lt;img src=x onerror=" in dom and "&lt;script&gt;" in dom
    assert "<img" not in dom and dom.count("<script") == 2          # 우리 스크립트 두 개뿐
    dom = dump_dom(rig.port, "view=face&flip=vertical", tmp_path)
    assert "scaleY(-1)" in dom and "&lt;img src=x" in dom and "<img" not in dom


@pytest.mark.skipif(CHROME is None, reason="Chrome is not installed")
def test_browser_shows_starting_text_before_any_state(cfg, clock, tmp_path):
    core = LocalBus(cfg.device_names)
    server = ScreenServer(cfg, core.as_role("screen"), port=0)
    assert server.start()
    try:
        dom = dump_dom(server.bound_port, "view=home", tmp_path)
        assert "Starting up." in dom and 'data-mood="calm"' in dom
    finally:
        server.stop()
