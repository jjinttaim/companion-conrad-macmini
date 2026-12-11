"""앱의 "AI 연결" (OpenRouter 로그인): 봉인, 로그인 주소, 키 보관, 행정이 머리를 바꾸는 흐름, 창구의 길.

OpenRouter 서버에는 닿지 않습니다(이 시험 컴퓨터의 인터넷이 막혀 있기도 함). code 를 키로 바꾸는 요청과
키 확인은 가짜 함수로 바꿔 끼우고, 우리 코드가 무엇을 누구에게 넘기는지만 봅니다.
"""

from __future__ import annotations

import os
import stat
import time
import urllib.parse

import pytest
from conftest import raw_config
from fakes import FakeAnthropic, text_block
from test_appgate import Gate

from companion import aiconnect
from companion.aiconnect import ConnectError, KeyBox, KeyStore, auth_url, pkce_pair, seal
from companion.bus import PUBLISH, SUBSCRIBE, BusDenied, LocalBus
from companion.config import parse_config
from companion.executive.brain import OpenRouterBrain, ScriptedBrain, brain_info, line, make_brain
from companion.executive.home import FakeHome
from companion.executive.service import ExecutiveService

pytest.importorskip("cryptography")

KEY = "sk-or-v1-" + "a1b2c3d4" * 8          # 모양만 맞춘 가짜 키
KEY2 = "sk-or-v1-" + "f9e8d7c6" * 8


# ---------------------------------------------------------------------------
# 봉인과 로그인 주소
# ---------------------------------------------------------------------------


def test_only_the_keybox_opens_what_was_sealed_for_it():
    box, other = KeyBox(), KeyBox()
    sealed = seal(box.pub, {"code": "abc12345", "verifier": "v" * 64})
    assert box.open(sealed) == {"code": "abc12345", "verifier": "v" * 64}
    assert "abc12345" not in sealed                       # 버스에 실리는 것은 읽을 수 없는 상자
    with pytest.raises(ConnectError) as e:
        other.open(sealed)                                # 다른 열쇠로는 열리지 않는다
    assert e.value.code == "bad_seal"
    broken = sealed[:-6] + ("A" if sealed[-6] != "A" else "B") + sealed[-5:]
    for bad in (broken, "", "!!!!", sealed[:40]):
        with pytest.raises(ConnectError):
            box.open(bad)
    with pytest.raises(ValueError):
        seal("short", {"x": 1})


def test_login_url_uses_pkce_and_a_local_callback():
    verifier, challenge = pkce_pair()
    assert 43 <= len(verifier) <= 128 and "=" not in challenge
    import base64
    import hashlib
    want = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    assert challenge == want
    url = auth_url(challenge, "http://localhost:8090/ai/callback/s" + "x" * 30)
    parts = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(parts.query))
    assert (parts.scheme, parts.netloc, parts.path) == ("https", "openrouter.ai", "/auth")
    assert q["code_challenge"] == challenge and q["code_challenge_method"] == "S256"
    assert q["callback_url"].startswith("http://localhost:8090/ai/callback/") and q["key_label"] == "CompAnIon"
    assert "callback_url" not in dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(auth_url(challenge)).query))
    assert aiconnect.API_BASE + "/v1/messages" == "https://openrouter.ai/api/v1/messages"


def test_exchange_and_check_read_openrouter_answers():
    seen = []

    def http(method, url, body=None, token="", timeout=15.0):
        seen.append((method, url, body, token))
        if url == aiconnect.EXCHANGE_URL:
            return (200, {"key": KEY}) if body["code"] == "good-code-1" else (403, {"error": "Invalid code"})
        return (200, {"data": {"label": "CompAnIon"}}) if token == KEY else (401, {})

    assert aiconnect.exchange("good-code-1", "v" * 64, http=http) == KEY
    assert seen[0][2] == {"code": "good-code-1", "code_verifier": "v" * 64, "code_challenge_method": "S256"}
    with pytest.raises(ConnectError) as e:
        aiconnect.exchange("bad-code-1", "v" * 64, http=http)
    assert e.value.code == "exchange_refused"
    with pytest.raises(ConnectError) as e:
        aiconnect.exchange("no", "v" * 64, http=http)          # 모양이 틀린 code 는 보내지도 않는다
    assert e.value.code == "bad_code" and len(seen) == 2
    assert aiconnect.check(KEY, http=http) == "ok"
    assert aiconnect.check(KEY2, http=http) == "rejected"
    assert seen[-1][1] == aiconnect.KEY_INFO_URL and seen[-1][3] == KEY2


def test_key_file_is_private_and_can_be_forgotten(tmp_path):
    path = str(tmp_path / "exec" / "openrouter.key")
    ks = KeyStore(path=path)
    assert ks.load() == "" and ks.save("not a key") is False
    assert ks.save(KEY) and ks.load() == KEY
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode) == 0o700
    assert ks.forget() and not os.path.exists(path) and ks.load() == ""
    assert KeyStore().save(KEY) is False and KeyStore().where() == "memory"


# ---------------------------------------------------------------------------
# 버스 권한
# ---------------------------------------------------------------------------


def test_only_the_executive_hears_the_sealed_box(cfg):
    core = LocalBus(cfg.device_names)
    assert "user.ai_connect" in PUBLISH["app"] and "exec.ai" in SUBSCRIBE["app"]
    heard = []
    core.as_role("exec").subscribe("user.ai_connect", lambda t, p: heard.append(p))
    assert core.as_role("app").publish("user.ai_connect", {"sealed": "x" * 50})
    assert heard and heard[0]["_from"] == "app"
    for role in ("app", "audit", "screen"):
        with pytest.raises(BusDenied):
            core.as_role(role).subscribe("user.ai_connect", lambda t, p: None)
    for role in ("audit", "screen", "hub"):
        with pytest.raises(BusDenied):
            core.as_role(role).publish("user.ai_connect", {"sealed": "x" * 50})


# ---------------------------------------------------------------------------
# 행정
# ---------------------------------------------------------------------------


class ExecRig:
    def __init__(self, cfg, keystore=None):
        self.core = LocalBus(cfg.device_names)
        self.heard: list[tuple[str, dict]] = []
        self.core.as_role("tool").subscribe("*", lambda t, p: self.heard.append((t, p)))
        self.svc = ExecutiveService(cfg, self.core.as_role("exec"), FakeHome(cfg.home_assistant.allow_entities),
                                    ScriptedBrain(cfg), brain_health="scripted", keystore=keystore)
        self.exchanged: list[tuple] = []
        self.svc._ai_exchange = lambda code, verifier: (self.exchanged.append((code, verifier)), KEY)[1]
        self.svc._ai_check = lambda key: "ok"
        self.svc.start()

    def send(self, data: dict) -> None:
        health = [p for t, p in self.heard if t == "exec.health"][-1]
        self.core.as_role("app").publish("user.ai_connect", {"sealed": seal(health["keybox"], data)})
        self.svc.process_pending()

    def results(self) -> list[dict]:
        return [{k: v for k, v in p.items() if k != "_from"} for t, p in self.heard if t == "exec.ai"]


def test_executive_swaps_to_claude_through_openrouter(cfg, tmp_path):
    ks = KeyStore(path=str(tmp_path / "exec" / "openrouter.key"))
    rig = ExecRig(cfg, ks)
    health = [p for t, p in rig.heard if t == "exec.health"][-1]
    assert health["ai"] == {"via": "stand_in", "model": "", "tail": ""} and len(health["keybox"]) == 43
    rig.send({"code": "good-code-1", "verifier": "v" * 64})
    assert rig.exchanged == [("good-code-1", "v" * 64)]
    assert isinstance(rig.svc.brain, OpenRouterBrain) and ks.load() == KEY
    result = rig.results()[-1]
    assert result == {"via": "openrouter", "model": "anthropic/claude-haiku-5.5", "tail": "…" + KEY[-4:],
                      "state": "connected", "why": ""}
    # 키 자체는 버스 어디에도 실리지 않는다
    assert not [1 for t, p in rig.heard if KEY in repr(p)]
    said = [p["text"] for t, p in rig.heard if t == "exec.say"]
    assert said and said[-1] == line("ai_connected", "en")
    # 다시 켜도 저장한 키로 시작한다
    brain, code = make_brain(cfg, ks.load())
    assert isinstance(brain, OpenRouterBrain) and code == "ok"
    # 끊기: 키를 지우고 대역으로
    rig.send({"forget": True})
    assert rig.results()[-1]["state"] == "forgotten" and ks.load() == ""
    assert brain_info(rig.svc.brain, cfg)["via"] != "openrouter"


def test_executive_reports_failures_without_changing_brains(cfg, tmp_path):
    rig = ExecRig(cfg, KeyStore(path=str(tmp_path / "k")))

    def refuse(code, verifier):
        raise ConnectError("exchange_refused")

    rig.svc._ai_exchange = refuse
    rig.send({"code": "used-code-1", "verifier": "v" * 64})
    assert rig.results()[-1]["state"] == "failed" and rig.results()[-1]["why"] == "exchange_refused"
    rig.svc._ai_exchange = lambda code, verifier: KEY
    rig.svc._ai_check = lambda key: "rejected"
    rig.send({"code": "good-code-2", "verifier": "v" * 64})
    assert rig.results()[-1]["why"] == "rejected" and isinstance(rig.svc.brain, ScriptedBrain)
    # 다른 열쇠로 봉인한 상자, 모양이 틀린 것은 그냥 실패로 끝난다
    rig.core.as_role("app").publish("user.ai_connect", {"sealed": seal(KeyBox().pub, {"forget": True})})
    rig.core.as_role("app").publish("user.ai_connect", {"sealed": 7})
    rig.svc.process_pending()
    assert rig.results()[-1]["why"] == "bad_seal" and isinstance(rig.svc.brain, ScriptedBrain)


def test_unsaved_key_still_connects_for_now(cfg):
    rig = ExecRig(cfg, keystore=None)
    rig.send({"code": "good-code-3", "verifier": "v" * 64})
    assert rig.results()[-1]["state"] == "connected_unsaved" and isinstance(rig.svc.brain, OpenRouterBrain)


def test_demo_keeps_its_scene_lines_and_gets_its_brain_back(cfg):
    from companion.demo import SceneAwareBrain, scene_lines
    rig = ExecRig(cfg)
    base = rig.svc.brain
    rig.svc.wrap_brain = lambda b: SceneAwareBrain(b, ScriptedBrain(cfg), scene_lines(cfg))
    rig.send({"code": "good-code-4", "verifier": "v" * 64})
    assert isinstance(rig.svc.brain, SceneAwareBrain) and isinstance(rig.svc.brain.real, OpenRouterBrain)
    assert brain_info(rig.svc.brain, cfg)["via"] == "openrouter"
    rig.send({"forget": True})
    assert rig.svc.brain is base


def test_ai_connect_can_be_switched_off(tmp_path):
    cfg = parse_config(raw_config(app={"allow_ai_connect": False}), base_dir=str(tmp_path))
    rig = ExecRig(cfg)
    health = [p for t, p in rig.heard if t == "exec.health"][-1]
    assert not health.get("keybox")                       # 공개키를 알리지 않으면 아무도 봉인할 수 없다


def test_openrouter_brain_sends_only_the_bearer_key(cfg, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-should-not-leak")
    server = FakeAnthropic([([text_block("Hello.")], "end_turn")])
    try:
        monkeypatch.setattr(aiconnect, "API_BASE", server.url)
        brain = OpenRouterBrain(cfg, KEY)
        brain.client = brain.client.with_options(max_retries=0, timeout=5.0)
        out = brain._request([{"role": "user", "content": "hi"}])
        assert out.content[0].text == "Hello."
        rec = server.requests[-1]
        hdrs = {k.lower(): v for k, v in rec["headers"].items()}
        assert hdrs["authorization"] == "Bearer " + KEY and "x-api-key" not in hdrs
        assert hdrs.get("x-title") == "CompAnIon"
        assert rec["body"]["model"] == "anthropic/claude-haiku-5.5" and "output_config" not in rec["body"]
    finally:
        server.close()


# ---------------------------------------------------------------------------
# 창구 (웹 서버)
# ---------------------------------------------------------------------------


def ai_gate(cfg, clock) -> Gate:
    """창구 + 행정 흉내(공개키를 알리고, 받은 상자를 열어 둠)."""
    g = Gate(cfg, clock)
    g.box = KeyBox()
    g.boxes = []
    exec_bus = g.core.as_role("exec")
    exec_bus.subscribe("user.ai_connect", lambda t, p: g.boxes.append(g.box.open(p["sealed"])))
    exec_bus.publish("exec.health", {"code": "scripted", "ai": {"via": "stand_in"}, "keybox": g.box.pub})
    deadline = time.monotonic() + 3
    while not g.gate.feed.keybox and time.monotonic() < deadline:
        time.sleep(0.02)
    return g


@pytest.fixture
def gate(cfg, clock):
    g = ai_gate(cfg, clock)
    yield g
    g.close()


def test_connect_needs_pairing_and_the_app_header(gate):
    assert gate.post("/api/ai/connect", {})[0] == 401
    gate.pair()
    assert gate.post("/api/ai/connect", {}, headers={"X-Companion-App": ""})[0] == 403
    assert gate.post("/api/ai/connect", {}, headers={"Origin": "http://evil.example"})[0] == 403
    assert gate.post("/api/ai/forget", {}, headers={"X-Companion-App": ""})[0] == 403
    assert gate.boxes == []


def test_login_on_the_same_mac_comes_back_to_the_gateway(gate):
    gate.pair()
    status, _, data = gate.post("/api/ai/connect", {}, host=f"localhost:{gate.port}",
                                headers={"Origin": f"http://localhost:{gate.port}"})
    assert status == 200 and data["mode"] == "callback" and data["expires_in"] == 600
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(data["url"]).query))
    assert q["callback_url"] == f"http://localhost:{gate.port}/ai/callback/{data['state']}"
    # OpenRouter 가 브라우저를 돌려보낸다 (그 브라우저에는 앱의 쿠키가 없어도 된다)
    cookie, gate.cookie = gate.cookie, ""
    status, hdrs, page = gate.request("GET", f"/ai/callback/{data['state']}?code=good-code-1",
                                      host=f"localhost:{gate.port}", headers={"Accept-Language": "ko-KR"})
    assert status == 200 and hdrs["content-type"].startswith("text/html") and "로그인 완료".encode() in page
    assert b"<script" not in page and b"style=" not in page
    assert len(gate.boxes) == 1 and gate.boxes[0]["code"] == "good-code-1"
    _, challenge = q["code_challenge"], q["code_challenge"]
    import base64
    import hashlib
    v = gate.boxes[0]["verifier"]
    assert base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).decode().rstrip("=") == challenge
    # 같은 링크는 한 번만
    status, _, page = gate.request("GET", f"/ai/callback/{data['state']}?code=good-code-1",
                                   host=f"localhost:{gate.port}")
    assert status == 410 and b"expired" in page and len(gate.boxes) == 1
    # 모르는 state, 이상한 state
    assert gate.request("GET", "/ai/callback/" + "z" * 32 + "?code=good-code-1")[0] == 410
    assert gate.request("GET", "/ai/callback/%3Cscript%3E?code=x")[0] == 400
    gate.cookie = cookie


def test_app_on_another_mac_pastes_the_code(tmp_path, clock):
    from companion.appgate.server import _loopback_host
    assert not _loopback_host("192.168.1.20:8090") and _loopback_host("[::1]:8090") and _loopback_host("localhost")
    cfg = parse_config(raw_config(app={"host": "0.0.0.0"}), base_dir=str(tmp_path))
    g = ai_gate(cfg, clock)
    try:
        lan = f"192.168.1.20:{g.port}"
        g.pair()
        post = lambda path, body: g.post(path, body, host=lan, headers={"Origin": "http://" + lan})  # noqa: E731
        status, _, data = post("/api/ai/connect", {})
        # 다른 맥의 브라우저는 이 창구의 localhost 로 돌아올 수 없으니, OpenRouter 가 코드를 보여 주게 한다
        assert status == 200 and data["mode"] == "code"
        assert "callback_url" not in dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(data["url"]).query))
        state = data["state"]
        assert post("/api/ai/code", {"code": "x", "state": state})[2]["code"] == "bad_code"
        assert post("/api/ai/code", {"code": "good-code-2", "state": "nope"})[0] == 410
        status, _, out = post("/api/ai/code", {"code": " good-code-2 ", "state": state})
        assert status == 200 and out == {"ok": True} and g.boxes[-1]["code"] == "good-code-2"
        assert post("/api/ai/code", {"code": "good-code-2", "state": state})[0] == 410   # 한 번만
    finally:
        g.close()


def test_forget_and_the_switch(gate, tmp_path, clock):
    gate.pair()
    assert gate.post("/api/ai/forget", {})[2] == {"ok": True} and gate.boxes[-1] == {"forget": True}
    status, _, doc = gate.request("GET", "/api/state")
    assert doc["ai"]["can_connect"] is True and doc["config"]["ai_connect"] is True
    cfg = parse_config(raw_config(app={"allow_ai_connect": False}), base_dir=str(tmp_path))
    g = Gate(cfg, clock)
    try:
        g.pair()
        status, _, data = g.post("/api/ai/connect", {})
        assert status == 403 and data["code"] == "ai_connect_off"
    finally:
        g.close()


def test_connect_waits_for_the_executive(cfg, clock):
    g = Gate(cfg, clock)                                    # 행정이 아직 공개키를 알리지 않음
    try:
        g.pair()
        status, _, data = g.post("/api/ai/connect", {})
        assert status == 503 and data["code"] == "exec_not_ready"
    finally:
        g.close()


def test_pending_logins_are_few_and_short_lived(gate, monkeypatch):
    from companion.appgate import server
    gate.pair()
    assert gate.post("/api/ai/connect", {})[0] == 200
    assert gate.post("/api/ai/connect", {})[2]["code"] == "too_fast"          # 1초에 한 번
    monkeypatch.setattr(server, "AI_MIN_GAP_SEC", 0.0)
    states = [gate.post("/api/ai/connect", {})[2]["state"] for _ in range(server.AI_PENDING_MAX + 1)]
    # 열어 둘 수 있는 것은 몇 개뿐: 오래된 것부터 밀려난다
    assert gate.post("/api/ai/code", {"code": "good-code-9", "state": states[0]})[0] == 410
    assert gate.post("/api/ai/code", {"code": "good-code-9", "state": states[-1]})[0] == 200
    # 10분이 지나면 쓸 수 없다 (OpenRouter 의 code 도 10분)
    monkeypatch.setattr(aiconnect, "CODE_TTL_SEC", 0)
    assert gate.post("/api/ai/code", {"code": "good-code-9", "state": states[-2]})[0] == 410


def test_mac_app_opens_only_the_two_sign_in_sites():
    """맥 앱(macapp/src/main.c)은 화면이 부탁한 바깥 주소 가운데 OpenRouter 와 ChatGPT(OpenAI) 로그인만 브라우저로 엽니다."""
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "macapp" / "src" / "main.c").read_text(encoding="utf-8")
    m = re.search(r'static const char \*const OUTSIDE\[\] = \{([^}]*)\};', src)
    assert m
    allowed = re.findall(r'"([^"]+)"', m.group(1))
    assert allowed == ["https://openrouter.ai/", "https://auth.openai.com/"]
    assert aiconnect.AUTH_URL.startswith(allowed[0]) and aiconnect.CG_AUTHORIZE_URL.startswith(allowed[1])
    assert "!outside_ok(u)) return;" in src
    js = (Path(aiconnect.__file__).parent / "appgate" / "static" / "app.js").read_text(encoding="utf-8")
    assert '"__open__" + url' in js and "kind: \"status\"" in js
