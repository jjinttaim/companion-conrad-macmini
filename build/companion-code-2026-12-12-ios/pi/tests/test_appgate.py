"""맥 앱 창구(appgate): 버스 권한, 연결 코드, 기록과 통계, 웹 서버.

맥 앱(macapp/)은 이 창구가 내주는 화면을 창 하나에 띄울 뿐이라, 앱이 할 수 있는 일은 여기서 다 정해집니다.
핵심은 하나입니다: 앱은 보기와 행정에게 말하기만 할 수 있다. 감사 설정, 판사 칩 명령, 되살리기는 없다.
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import time

import pytest
from conftest import raw_config

from companion.appgate import pairing as pairing_mod
from companion.appgate.pairing import Pairing, new_code, normalize
from companion.appgate.recorder import device_rows
from companion.appgate.server import AppGate, lines_table
from companion.appgate.simulate import simulated_store
from companion.appgate.store import Store
from companion.bus import PUBLISH, SUBSCRIBE, BusDenied, LocalBus
from companion.config import ConfigError, parse_config
from companion.hub import Hub
from companion.judiciary.judge_link import FakeJudgeLink

# ---------------------------------------------------------------------------
# 버스의 app 역할
# ---------------------------------------------------------------------------


def test_app_role_publishes_only_what_a_person_types(cfg):
    core = LocalBus(cfg.device_names)
    app = core.as_role("app")
    heard = []
    core.as_role("exec").subscribe("user.say", lambda t, p: heard.append(p))
    assert app.publish("user.say", {"text": "turn off the desk lamp"})
    assert heard == [{"text": "turn off the desk lamp", "_from": "app"}]      # 누가 냈는지는 버스가 적는다
    # 사람이 친 글, 그리고 행정만 열 수 있게 봉인한 AI 연결 상자. 그 밖에는 없다
    assert PUBLISH["app"] == ("user.say", "user.ai_connect")
    for topic in ("judge.cmd", "audit.verdict", "audit.window", "audit.health", "exec.intent", "exec.say",
                  "home.cmd", "hub.notice", "hub.cmd", "state.snapshot", "case.open", "judge.event"):
        with pytest.raises(BusDenied):
            app.publish(topic, {"device": "living", "verb": "cut"})


def test_app_role_cannot_hear_what_the_auditor_sees(cfg):
    app = LocalBus(cfg.device_names).as_role("app")
    # 감사자가 보는 숫자 12개, 판사 칩에 가는 명령, 넓은 무늬는 거절
    for pattern in ("audit.window", "audit.*", "judge.cmd", "judge.*", "*", "case.open", "exec.*"):
        with pytest.raises(BusDenied):
            app.subscribe(pattern, lambda t, p: None)
    # 기록과 그래프에 쓰는 것은 들을 수 있다
    for pattern in SUBSCRIBE["app"]:
        app.subscribe(pattern, lambda t, p: None)
    assert "audit.window" not in SUBSCRIBE["app"] and "judge.cmd" not in SUBSCRIBE["app"]


def test_bus_users_accept_the_app_role():
    from companion.bus import uid_roles_from_users

    me = os.getuid()
    import pwd
    name = pwd.getpwuid(me).pw_name
    assert uid_roles_from_users({"app": name}) == {me: {"app"}}
    with pytest.raises(ValueError) as e:
        uid_roles_from_users({"window": name})
    assert "app" in str(e.value)


# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------


def test_app_config_defaults_and_checks(tmp_path):
    cfg = parse_config(raw_config(), base_dir=str(tmp_path))
    assert (cfg.app.host, cfg.app.port, cfg.app.keep_days, cfg.app.allow_text_input) == ("127.0.0.1", 8090, 30, True)
    assert cfg.resolve(cfg.app.data_dir) == os.path.join(str(tmp_path), "data", "app")
    for bad, said in (({"port": 8080}, "differ from screen.port"), ({"port": 0}, "1 to 65535"),
                      ({"port": True}, "1 to 65535"), ({"keep_days": 0}, "1 to 366"), ({"keep_days": 400}, "1 to 366"),
                      ({"host": "my-mac"}, "app.host"), ({"allow_text_input": "yes"}, "true or false")):
        with pytest.raises(ConfigError) as e:
            parse_config(raw_config(app=bad), base_dir=str(tmp_path))
        assert said in str(e.value), bad
    assert parse_config(raw_config(app={"host": "0.0.0.0"}), base_dir=str(tmp_path)).app.host == "0.0.0.0"


# ---------------------------------------------------------------------------
# 연결 코드
# ---------------------------------------------------------------------------


def test_code_looks_right_and_forgives_typing():
    code = new_code()
    assert len(code) == 14 and code.count("-") == 2
    assert not set(code.replace("-", "")) & set("IO01")                  # 헷갈리는 글자는 쓰지 않는다
    assert normalize("k7qf 3mzd-p2xw") == "K7QF3MZDP2XW"
    assert len({new_code() for _ in range(200)}) == 200


def test_pairing_keeps_only_hashes_and_survives_restarts(tmp_path):
    clock = [1000.0]
    p = Pairing(str(tmp_path / "app"), now=lambda: clock[0])
    code = p.code
    assert oct(os.stat(tmp_path / "app").st_mode & 0o777) == "0o700"
    assert oct(os.stat(tmp_path / "app" / "pairing.json").st_mode & 0o777) == "0o600"
    result, token = p.pair(code.lower().replace("-", " "), "Living room Mac")
    assert result == "ok" and len(token) >= 40
    text = (tmp_path / "app" / "pairing.json").read_text()
    assert token not in text and code in text                            # 세션 열쇠는 해시로만 남는다
    assert p.check(token)["name"] == "Living room Mac"
    assert p.check("not-a-token") is None and p.check(None) is None and p.check("x" * 500) is None
    again = Pairing(str(tmp_path / "app"), now=lambda: clock[0])         # 서비스를 다시 켜도
    assert again.code == code and again.check(token) is not None
    again.forget(token)
    assert p.check(token) is None                                        # 다른 쪽이 지운 것도 바로 반영


def test_wrong_codes_are_slowed_down(tmp_path):
    clock = [1000.0]
    p = Pairing(str(tmp_path), now=lambda: clock[0])
    for _ in range(pairing_mod.FAIL_MAX):
        assert p.pair("AAAA-AAAA-AAAA")[0] == "wrong_code"
    assert p.pair(p.code)[0] == "too_many_tries"                          # 맞는 코드라도 잠시 받지 않는다
    assert p.retry_after() > 0
    clock[0] += pairing_mod.FAIL_WINDOW_SEC + 1
    assert p.pair(p.code)[0] == "ok"


def test_new_code_from_the_terminal_reaches_the_running_service(tmp_path):
    service = Pairing(str(tmp_path))
    _, token = service.pair(service.code, "Mac")
    old = service.code
    time.sleep(0.01)
    terminal = Pairing(str(tmp_path))                                    # companionctl.sh app-code --new
    new = terminal.rotate()
    assert new != old
    assert service.check(token) is None                                  # 모든 앱이 다시 연결해야 한다
    assert service.pair(old)[0] == "wrong_code" and service.pair(new)[0] == "ok"


def test_too_many_apps_drop_the_oldest(tmp_path):
    clock = [1000.0]
    p = Pairing(None, now=lambda: clock[0])
    tokens = []
    for i in range(pairing_mod.MAX_SESSIONS + 3):
        clock[0] += 1
        tokens.append(p.pair(p.code, f"Mac {i}")[1])
    assert len(p.sessions()) == pairing_mod.MAX_SESSIONS
    assert p.check(tokens[0]) is None and p.check(tokens[-1]) is not None


# ---------------------------------------------------------------------------
# 기록과 통계
# ---------------------------------------------------------------------------


@pytest.fixture
def store(cfg, tmp_path, clock):
    return Store(str(tmp_path / "rec"), device_rows(cfg), keep_days=2, now=clock)


def test_store_labels_an_approved_view_apart_from_the_request(store):
    # 행정이 보기를 요청하고(버튼 필요), 버튼이 눌린 뒤 같은 행동이 approved 로 다시 온다
    store.on_exec_intent({"action": "remote_view", "device": "door"})
    store.on_exec_intent({"action": "remote_view", "device": "door", "again": True})
    store.on_exec_intent({"action": "remote_view", "device": "door", "approved": True})
    acts = [r["action"] for r in store.history()["items"] if r["kind"] == "action"]
    assert acts == ["remote_view_open", "remote_view"]                                  # 새것부터, 두 칩의 글이 다름


def test_store_records_talk_actions_and_cuts(store, clock):
    store.on_user_say({"text": "  good   night ", "_from": "app"})
    store.on_user_say({"text": "lights off", "_from": "tool"})
    store.on_exec_intent({"action": "turn_off", "device": "desk_lamp"})
    store.on_exec_intent({"action": "turn_off", "device": "desk_lamp", "again": True})   # 같은 행동의 되풀이는 세지 않는다
    store.on_exec_say({"text": "Done.", "mood": "calm"})
    store.on_judge_event({"what": "cut_by_rule", "device": "living"})
    store.on_audit_verdict({"device": "door", "verdict": "flag", "score": 0.82, "threshold": 0.6, "auditor": "number"})
    talk = store.history()["items"]
    assert [r["kind"] for r in talk] == ["reply", "action", "said", "said"]           # 새것부터
    assert talk[3]["text"] == "good night" and talk[3]["via"] == "app" and talk[2]["via"] == "terminal"
    assert store.history(via="app")["items"][0]["text"] == "good night"
    assert store.history(q="LIGHTS")["items"][0]["text"] == "lights off"
    log = store.log_items()["items"]
    assert {r["code"] for r in log} >= {"cut_by_rule", "turn_off"}
    assert [r["code"] for r in store.log_items(important=True)["items"]][0] in ("cut_by_rule", "flag")
    assert store.log_items(branch="judge")["items"][0]["device"] == "living"
    totals = store.stats("1h")["totals"]
    assert totals["cmd"] == 2 and totals["act"] == 1 and totals["cut"] == 1


def test_stats_have_gaps_not_zeros_and_no_fake_comparison(store, clock):
    store.on_judge_stat({"device": "living", "bps": 1200})
    store.on_judge_stat({"device": "living", "bps": 64000})
    store.on_judge_stat({"device": "unknown", "bps": 999})                # 설정에 없는 기기는 버린다
    s = store.stats("1h", "living")
    assert [d["name"] for d in s["devices"]] == ["living"]
    peak = s["traffic"]["living"]["peak"]
    assert peak[-1] == 64000 and peak[0] is None                           # 앱이 꺼져 있던 칸은 0 이 아니라 빈칸
    assert s["prev_totals"] is None                                         # 이전 기간 기록이 없으면 비교하지 않는다
    with pytest.raises(ValueError):
        store.stats("1y")
    clock.tick(3600 + 120)
    store.tick()
    assert store.stats("1h")["prev_totals"] is not None


def test_store_reads_back_what_it_wrote_and_forgets_old_days(cfg, tmp_path, clock):
    first = Store(str(tmp_path / "rec"), device_rows(cfg), keep_days=2, now=clock)
    first.on_user_say({"text": "hello", "_from": "app"})
    clock.tick(60)
    first.tick()
    second = Store(str(tmp_path / "rec"), device_rows(cfg), keep_days=2, now=clock)
    assert second.history()["items"][0]["text"] == "hello"
    clock.tick(3 * 86400)
    third = Store(str(tmp_path / "rec"), device_rows(cfg), keep_days=2, now=clock)
    assert third.history()["items"] == []


def test_every_event_code_has_both_languages():
    table = lines_table()
    assert table and all(set(v) == {"mood", "en", "ko"} and v["en"] and v["ko"] for v in table.values())


def test_simulated_store_is_marked_as_simulated(cfg):
    s = simulated_store(cfg, days=2)
    assert s.simulation is True and s.stats("24h")["simulation"] is True
    assert s.history()["items"] and s.log_items()["items"]


# ---------------------------------------------------------------------------
# 웹 서버
# ---------------------------------------------------------------------------


class Gate:
    def __init__(self, cfg, clock):
        self.link = FakeJudgeLink({"living": (50000, 3, True), "fakeplug": (5000, 3, True),
                                   "door": (50000, 3, True), "desk_plug": (20000, 3, False)})
        self.core = LocalBus(cfg.device_names)
        self.hub = Hub(cfg, self.link, self.core, now=clock)
        self.said: list[dict] = []
        self.core.as_role("exec").subscribe("user.say", lambda t, p: self.said.append(p))
        self.hub.start()
        self.gate = AppGate(cfg, self.core.as_role("app"), port=0)
        assert self.gate.start()
        self.port = self.gate.bound_port
        self.cookie = ""

    def request(self, method: str, path: str, body=None, headers: dict = None, host: str = ""):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if self.cookie:
            h["Cookie"] = self.cookie
        if body is not None:
            h["Content-Type"] = "application/json"
            body = json.dumps(body).encode()
        h.update(headers or {})
        try:
            conn.request(method, path, body=body, headers=h)
            r = conn.getresponse()
            data = r.read()
            hdrs = {k.lower(): v for k, v in r.getheaders()}
            try:
                return r.status, hdrs, json.loads(data)
            except ValueError:
                return r.status, hdrs, data
        finally:
            conn.close()

    def post(self, path: str, body: dict, **extra):
        headers = {"X-Companion-App": "1", "Origin": f"http://127.0.0.1:{self.port}"}
        headers.update(extra.pop("headers", {}))
        return self.request("POST", path, body, headers, **extra)

    def pair(self) -> None:
        status, hdrs, data = self.post("/api/pair", {"code": self.gate.pairing.code, "name": "Mac app"})
        assert status == 200 and data == {"ok": True}, data
        cookie = hdrs["set-cookie"]
        assert "HttpOnly" in cookie and "SameSite=strict" in cookie.replace("Strict", "strict")
        self.cookie = cookie.split(";", 1)[0]

    def close(self) -> None:
        self.gate.stop()
        self.hub.stop()


@pytest.fixture
def gate(cfg, clock):
    g = Gate(cfg, clock)
    yield g
    g.close()


def test_nothing_is_shown_before_pairing(gate):
    status, hdrs, data = gate.request("GET", "/api/hello")
    assert status == 200 and data["product"] == "CompAnIon" and data["paired"] is False
    csp = hdrs["content-security-policy"]
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp and "connect-src 'self'" in csp
    assert hdrs["x-content-type-options"] == "nosniff"
    assert hdrs["cache-control"] == "no-store"
    for path in ("/api/state", "/api/history", "/api/log", "/api/stats", "/api/events"):
        status, _, data = gate.request("GET", path)
        assert status == 401 and data["code"] == "not_paired", path
    status, _, data = gate.post("/api/say", {"text": "hi"})
    assert status == 401 and gate.said == []
    status, _, page = gate.request("GET", "/")
    assert status == 200 and b"CompAnIon" in page


def test_pairing_over_http(gate):
    status, _, data = gate.post("/api/pair", {"code": "AAAA-AAAA-AAAA"})
    assert status == 403 and data["code"] == "wrong_code"
    # 다른 사이트가 몰래 보내는 요청은 받지 않는다 (출처, 앱 머리말)
    code = gate.gate.pairing.code
    assert gate.post("/api/pair", {"code": code}, headers={"Origin": "http://evil.example"})[0] == 403
    assert gate.post("/api/pair", {"code": code}, headers={"X-Companion-App": "0"})[0] == 403
    assert gate.post("/api/pair", {"nope": 1})[0] == 400
    gate.pair()
    status, _, data = gate.request("GET", "/api/hello")
    assert data["paired"] is True
    status, _, data = gate.request("GET", "/api/state")
    assert status == 200 and data["session"]["name"] == "Mac app" and "health_now" in data
    assert gate.post("/api/unpair", {})[0] == 200
    assert gate.request("GET", "/api/state")[0] == 401


def test_dns_rebinding_host_is_refused(gate):
    status, _, _ = gate.request("GET", "/api/hello", host="evil.example:8090")
    assert status == 400
    assert gate.request("GET", "/api/hello", host=f"localhost:{gate.port}")[0] == 200


def test_say_goes_to_the_executive_as_the_app(gate):
    gate.pair()
    status, _, data = gate.post("/api/say", {"text": "  is   the door camera ok? "})
    assert status == 200 and data == {"ok": True}
    assert gate.said == [{"text": "is the door camera ok?", "_from": "app"}]
    time.sleep(0.6)
    assert gate.post("/api/say", {"text": "x" * 2000})[0] == 200
    assert len(gate.said[-1]["text"]) == 500
    assert gate.post("/api/say", {"text": "again"})[0] == 429             # 너무 빨리 연달아 보내면 거절
    time.sleep(0.6)
    assert gate.post("/api/say", {"text": "   "})[0] == 400
    assert gate.post("/api/say", {"text": "hi"}, headers={"X-Companion-App": ""})[0] == 403
    status, _, hist = gate.request("GET", "/api/history?via=app")
    assert status == 200 and hist["items"][-1]["text"] == "is the door camera ok?"


def test_text_input_can_be_switched_off(tmp_path, clock):
    cfg = parse_config(raw_config(app={"allow_text_input": False}), base_dir=str(tmp_path))
    g = Gate(cfg, clock)
    try:
        g.pair()
        status, _, data = g.post("/api/say", {"text": "hi"})
        assert status == 403 and data["code"] == "text_input_off" and g.said == []
    finally:
        g.close()


def test_no_route_to_change_the_audit_or_command_the_judge(gate):
    gate.pair()
    routes = {getattr(r, "path", "") for r in gate.gate.app.app.routes}       # _Guard 안의 Starlette
    assert routes == {"/", "/api/hello", "/api/pair", "/api/unpair", "/api/state", "/api/history", "/api/log",
                      "/api/stats", "/api/lines", "/api/events", "/api/speech", "/api/say", "/api/ai/connect",
                      "/ai/callback/{state}", "/ai/chatgpt/callback", "/api/ai/code", "/api/ai/forget", "/api/ai/model",
                      "/static"}
    for path in ("/api/restore", "/api/cut", "/api/judge", "/api/audit", "/api/config", "/api/approve"):
        assert gate.post(path, {"device": "living"})[0] in (404, 405), path
    assert not [p for p in gate.core._subs if p[0] == "app" and p[1] in ("audit.window", "judge.cmd")]


def test_stats_and_log_queries(gate):
    gate.pair()
    for rng in ("1h", "24h", "7d", "30d"):
        status, _, data = gate.request("GET", f"/api/stats?range={rng}")
        assert status == 200 and data["range"] == rng and len(data["t"]) == len(data["counts"]["cut"])
    assert gate.request("GET", "/api/stats?range=1y")[0] == 400
    assert gate.request("GET", "/api/stats?device=nope")[0] == 400
    assert gate.request("GET", "/api/stats?device=living")[2]["devices"][0]["name"] == "living"
    status, _, data = gate.request("GET", "/api/log?branch=judge&important=1&limit=abc")
    assert status == 200 and "items" in data
    status, _, data = gate.request("GET", "/api/lines")
    assert status == 200 and data == lines_table()


def test_event_stream_sends_the_config_and_new_talk(gate):
    gate.pair()
    sock = socket.create_connection(("127.0.0.1", gate.port), timeout=5)
    try:
        sock.sendall((f"GET /api/events HTTP/1.1\r\nHost: 127.0.0.1:{gate.port}\r\nCookie: {gate.cookie}\r\n"
                      "Accept: text/event-stream\r\n\r\n").encode())
        buf = b""
        deadline = time.monotonic() + 5
        while b"event: config" not in buf and time.monotonic() < deadline:
            buf += sock.recv(65536)
        assert b"event: config" in buf
        gate.core.as_role("exec").publish("exec.say", {"text": "The lamp is off.", "mood": "calm"})
        while b"The lamp is off." not in buf and time.monotonic() < deadline:
            buf += sock.recv(65536)
        assert b"event: talk" in buf and b"The lamp is off." in buf
    finally:
        sock.close()


# ---------------------------------------------------------------------------
# 실행 명령
# ---------------------------------------------------------------------------


def test_app_code_command(tmp_path, capsys):
    from companion import __main__ as cli

    path = tmp_path / "config.yaml"
    path.write_text(json.dumps(raw_config()), encoding="utf-8")
    assert cli.main(["app-code", "--config", str(path)]) == 0
    first = capsys.readouterr().out
    code = first.split("Code for the CompAnIon app:")[1].split()[0]
    assert Pairing(str(tmp_path / "data" / "app")).code == code
    assert cli.main(["app-code", "--config", str(path)]) == 0
    assert code in capsys.readouterr().out
    assert cli.main(["app-code", "--config", str(path), "--new"]) == 0
    out = capsys.readouterr().out
    assert "A new code was made" in out and code not in out
    if os.geteuid() == 0:
        return                                   # root 는 권한과 상관없이 읽으므로 아래는 보통 사용자일 때만 본다
    os.chmod(tmp_path / "data" / "app", 0o000)
    try:
        with pytest.raises(SystemExit) as e:
            cli.main(["app-code", "--config", str(path)])
        assert "companionctl.sh app-code" in str(e.value)
    finally:
        os.chmod(tmp_path / "data" / "app", 0o700)


# ---------------------------------------------------------------------------
# 앱 화면의 자바스크립트 (Node 가 있을 때만)
# ---------------------------------------------------------------------------

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "companion", "appgate", "static")
NODE = __import__("shutil").which("node")


@pytest.mark.skipif(not NODE, reason="node not found")
def test_app_scripts_parse_and_both_languages_have_every_word():
    import subprocess

    for name in ("app.js", "charts.js", "i18n.js"):
        r = subprocess.run([NODE, "--check", os.path.join(STATIC, name)], capture_output=True, text=True)
        assert r.returncode == 0, name + ": " + r.stderr
    script = ("global.window = {}; require(process.argv[1]); const I = window.I18N;"
              "const en = Object.keys(I.en).sort(), ko = Object.keys(I.ko).sort();"
              "const miss = en.filter(k => !(k in I.ko)).concat(ko.filter(k => !(k in I.en)));"
              "const empty = en.filter(k => I.en[k] === '' || I.ko[k] === '');"
              "console.log(JSON.stringify({n: en.length, miss, empty}));")
    r = subprocess.run([NODE, "-e", script, os.path.join(STATIC, "i18n.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)
    assert got["n"] > 100 and got["miss"] == [] and got["empty"] == []


def test_app_page_uses_only_local_files():
    page = open(os.path.join(STATIC, "index.html"), encoding="utf-8").read()
    css = open(os.path.join(STATIC, "app.css"), encoding="utf-8").read()
    for text in (page, css):
        text = text.replace("http://www.w3.org/2000/svg", "")            # SVG 이름표는 주소가 아니라 이름일 뿐
        assert "http://" not in text and "https://" not in text          # 글꼴도 바깥에서 받지 않는다
    for font in ("IBMPlexSans", "IBMPlexMono", "IBMPlexSansKR"):
        assert any(f.startswith(font) for f in os.listdir(os.path.join(STATIC, "fonts"))), font
