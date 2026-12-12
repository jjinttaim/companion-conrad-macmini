"""iPhone 앱 창구 (appgate/phone.py, phone.enabled): HTTPS, 인증서 고정, 코드로 서명한 연결, Bearer 열쇠.

폰 창구도 맥 앱 창구와 같은 규칙입니다: 보기와 행정에게 말하기만. 여기서는 폰에만 있는 것을 봅니다.
    - 폰이 본 인증서 값을 연결 코드로 서명해야 연결된다 (중간에 다른 인증서를 내민 기계는 통과 못 함)
    - 서버도 코드를 안다는 것을 서명으로 돌려준다
    - 세션 열쇠는 쿠키가 아니라 Authorization 머리말로만 받는다
    - 화면 파일(/static)과 AI 연결(/api/ai, /ai)은 열지 않는다
    - 맥 앱과 같은 연결 표를 써서 app-code --new 한 번에 모두 끊긴다

iOS 앱의 시험(ios/CompAnIonTests)이 같은 계산을 하는지는 아래 KNOWN_VECTOR 로 맞춰 봅니다.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import ssl
import stat
import time

import pytest
from conftest import raw_config

from companion.appgate import phone
from companion.appgate.pairing import Pairing
from companion.appgate.server import AppGate
from companion.bus import LocalBus
from companion.config import ConfigError, parse_config
from companion.hub import Hub
from companion.judiciary.judge_link import FakeJudgeLink

# iOS 앱의 단위 시험(PairingProofTests.swift)에 같은 값이 들어 있습니다. 한쪽을 바꾸면 다른 쪽도 바꿀 것.
KNOWN_VECTOR = {
    "code": "K7QF-3MZD-P2XW",
    "fingerprint": "3f" * 32,
    "nonce": "AAAAAAAAAAAAAAAAAAAAAA",
    "client": "bf88dfc7fb2de0d7ec0041cfaf8b899d36db4601a7f10ae1fecabd2d48549ef4",
    "server": "e83fea1e8455518c4f0e00141d2c1ec4e60551b5c3846bc666dfb167f57513e8",
}


def test_proof_matches_the_vector_shared_with_the_ios_app():
    v = KNOWN_VECTOR
    got = phone.proof(v["code"], v["fingerprint"], v["nonce"], "client")
    # 값 자체는 처음 한 번 계산해 적어 둔 것. 소문자, 줄표 없는 코드로 계산해도 같아야 한다
    assert got == phone.proof("k7qf3mzdp2xw", v["fingerprint"].upper(), v["nonce"], "client")
    assert len(got) == 64 and got != phone.proof(v["code"], v["fingerprint"], v["nonce"], "server")
    assert got == v["client"], f"update KNOWN_VECTOR and the Swift test together: {got}"
    assert phone.proof(v["code"], v["fingerprint"], v["nonce"], "server") == v["server"]


def test_phone_config_defaults_and_checks(tmp_path):
    cfg = parse_config(raw_config(), base_dir=str(tmp_path))
    assert (cfg.phone.enabled, cfg.phone.host, cfg.phone.port, cfg.phone.cert_dir) == (False, "0.0.0.0", 8443, "")
    for bad in ({"port": 8090}, {"port": 0}, {"port": True}, {"host": "phone.example"}, {"enabled": "yes"},
                {"nope": 1}):
        with pytest.raises(ConfigError):
            parse_config(raw_config(phone=bad), base_dir=str(tmp_path))


def test_certificate_is_made_once_and_the_key_stays_private(tmp_path):
    d = str(tmp_path / "tls")
    cert, key, fp = phone.ensure_cert(d)
    assert stat.S_IMODE(os.stat(key).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(d).st_mode) == 0o700
    again = phone.ensure_cert(d)
    assert again == (cert, key, fp)                              # 다시 켜도 같은 인증서 (폰의 고정 값이 유지됨)
    with open(cert, "rb") as f:
        der = ssl.PEM_cert_to_DER_cert(f.read().decode())
    assert fp == hashlib.sha256(der).hexdigest()


def test_bound_pairing_refuses_a_different_certificate(tmp_path):
    clock = [1000.0]
    p = Pairing(str(tmp_path / "app"), now=lambda: clock[0])
    real, fake = "ab" * 32, "cd" * 32
    nonce = "n" * 22
    # 중간자: 폰은 가짜 인증서 값으로 서명했고, 서버는 자기 진짜 값으로 확인한다
    mitm = phone.proof(p.code, fake, nonce, "client")
    assert p.pair_bound(nonce, mitm, real, "iPhone")[0] == "wrong_code"
    # 코드가 틀린 경우도 같은 답 (둘을 구별해 알려 주지 않는다)
    assert p.pair_bound("m" * 22, phone.proof("AAAA-AAAA-AAAA", real, "m" * 22, "client"), real)[0] == "wrong_code"
    ok_nonce = "o" * 22
    result, token, server_proof = p.pair_bound(ok_nonce, phone.proof(p.code, real, ok_nonce, "client"), real, "Jae's iPhone")
    assert result == "ok" and token and server_proof == phone.proof(p.code, real, ok_nonce, "server")
    assert p.check(token)["name"] == "Jae's iPhone" and p.check(token)["kind"] == "phone"
    # 같은 nonce 를 다시 쓰는 것은 거절
    assert p.pair_bound(ok_nonce, phone.proof(p.code, real, ok_nonce, "client"), real)[0] == "reused"
    # 맥 앱과 같은 표: 새 코드 한 번이면 폰도 끊긴다
    p.rotate()
    assert p.check(token) is None


def test_bound_pairing_is_slowed_down_like_the_mac_app(tmp_path):
    clock = [1000.0]
    p = Pairing(None, now=lambda: clock[0])
    real = "ab" * 32
    for i in range(5):
        assert p.pair_bound(f"{i:022d}", "0" * 64, real)[0] == "wrong_code"
    good = "g" * 22
    assert p.pair_bound(good, phone.proof(p.code, real, good, "client"), real)[0] == "too_many_tries"
    clock[0] += 61
    assert p.pair_bound(good, phone.proof(p.code, real, good, "client"), real)[0] == "ok"


def test_bearer_header_parsing():
    assert phone.bearer("Bearer abc") == "abc" and phone.bearer("bearer  abc ") == "abc"
    assert phone.bearer(None) is None and phone.bearer("Basic abc") is None and phone.bearer("Bearer ") is None


def test_pair_link_and_addresses():
    link = phone.pair_link("k7qf-3mzd-p2xw", ["192.168.1.37", "100.64.0.5"], 8443)
    assert link == "companion://pair?v=1&c=K7QF3MZDP2XW&a=192.168.1.37:8443,100.64.0.5:8443&n=CompAnIon"
    for a in phone.local_addresses():
        assert not a.startswith("127.")


# ---------------------------------------------------------------------------
# 실제 HTTPS 서버
# ---------------------------------------------------------------------------


class PhoneGate:
    def __init__(self, cfg, clock):
        self.link = FakeJudgeLink({"living": (50000, 3, True), "fakeplug": (5000, 3, True),
                                   "door": (50000, 3, True), "desk_plug": (20000, 3, False)})
        self.core = LocalBus(cfg.device_names)
        self.hub = Hub(cfg, self.link, self.core, now=clock)
        self.said: list[dict] = []
        self.core.as_role("exec").subscribe("user.say", lambda t, p: self.said.append(p))
        self.hub.start()
        self.gate = AppGate(cfg, self.core.as_role("app"), port=0, phone_port=0)
        assert self.gate.start() and self.gate.phone_server is not None
        self.port = self.gate.phone_bound_port
        self.token = ""
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE                 # 폰처럼: 공개 기관 대신 인증서 값을 직접 비교한다

    def seen_fingerprint(self) -> str:
        conn = http.client.HTTPSConnection("127.0.0.1", self.port, timeout=5, context=self.ctx)
        try:
            conn.connect()
            return hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest()
        finally:
            conn.close()

    def request(self, method: str, path: str, body=None, headers: dict = None, auth: bool = True):
        conn = http.client.HTTPSConnection("127.0.0.1", self.port, timeout=5, context=self.ctx)
        h = {"Host": f"127.0.0.1:{self.port}", "X-Companion-App": "1"}
        if self.token and auth:
            h["Authorization"] = f"Bearer {self.token}"
        if body is not None:
            h["Content-Type"] = "application/json"
            body = json.dumps(body).encode()
        h.update(headers or {})
        try:
            conn.request(method, path, body=body, headers=h)
            r = conn.getresponse()
            data = r.read()
            try:
                return r.status, json.loads(data)
            except ValueError:
                return r.status, data
        finally:
            conn.close()

    def pair(self, name: str = "Test iPhone") -> str:
        fp = self.seen_fingerprint()
        nonce = os.urandom(12).hex()[:22]
        status, data = self.request("POST", "/api/pair", {"nonce": nonce, "name": name,
                                                          "proof": phone.proof(self.gate.pairing.code, fp, nonce, "client")})
        assert status == 200 and data["ok"] is True, data
        assert data["server_proof"] == phone.proof(self.gate.pairing.code, fp, nonce, "server")
        self.token = data["token"]
        return fp

    def close(self) -> None:
        self.gate.stop()
        self.hub.stop()


@pytest.fixture
def pgate(cfg, clock):
    g = PhoneGate(cfg, clock)
    yield g
    g.close()


def test_phone_gateway_speaks_tls_with_the_pinned_certificate(pgate):
    assert pgate.seen_fingerprint() == pgate.gate.phone_fp
    status, data = pgate.request("GET", "/api/hello")
    assert status == 200 and data["product"] == "CompAnIon" and data["paired"] is False
    assert data["pair"] == "companion-pair-v1"
    # 평문 HTTP 로는 받지 않는다
    conn = http.client.HTTPConnection("127.0.0.1", pgate.port, timeout=5)
    try:
        conn.request("GET", "/api/hello")
        with pytest.raises((http.client.HTTPException, ConnectionError, OSError)):
            r = conn.getresponse()
            r.read()
            assert r.status != 200
            raise ConnectionError("plain HTTP was answered with an error, as it should be")
    finally:
        conn.close()


def test_phone_needs_the_bearer_key_and_never_gets_a_cookie(pgate):
    for path in ("/api/state", "/api/history", "/api/log", "/api/stats", "/api/events"):
        status, data = pgate.request("GET", path)
        assert status == 401 and data["code"] == "not_paired", path
    fp = pgate.pair()
    assert fp == pgate.gate.phone_fp
    status, data = pgate.request("GET", "/api/state")
    assert status == 200 and data["session"]["name"] == "Test iPhone"
    # 쿠키로는 안 된다 (같은 열쇠라도)
    status, _ = pgate.request("GET", "/api/state", auth=False, headers={"Cookie": f"companion_app={pgate.token}"})
    assert status == 401
    # 브라우저에서 온 듯한 요청(출처 머리말)은 거절
    status, _ = pgate.request("POST", "/api/say", {"text": "hi"}, headers={"Origin": "https://evil.example"})
    assert status == 403 and pgate.said == []
    # 화면 파일과 AI 연결(OpenRouter, ChatGPT 로그인, 모델 고르기)은 폰 창구에 없다. 연결된 폰이라도
    assert pgate.request("GET", "/static/app.css")[0] == 404
    for path in ("/api/ai/connect", "/api/ai/code", "/api/ai/forget", "/api/ai/model"):
        assert pgate.request("POST", path, {"code": "x"})[0] == 404, path
    assert pgate.request("GET", "/ai/callback/abc?code=x")[0] == 404
    assert pgate.request("GET", "/ai/chatgpt/callback?code=x&state=abc")[0] == 404
    assert pgate.said == []
    # 연결 끊기
    assert pgate.request("POST", "/api/unpair", {})[0] == 200
    assert pgate.request("GET", "/api/state")[0] == 401


def test_phone_pairing_with_a_wrong_certificate_value_fails(pgate):
    nonce = "x" * 22
    wrong_fp = "00" * 32
    status, data = pgate.request("POST", "/api/pair", {"nonce": nonce, "proof": phone.proof(pgate.gate.pairing.code,
                                                                                            wrong_fp, nonce, "client")})
    assert status == 403 and data["code"] == "wrong_code" and "token" not in data
    assert pgate.request("POST", "/api/pair", {"code": pgate.gate.pairing.code})[0] == 400    # 코드를 그대로 보내는 길은 없다
    assert pgate.request("POST", "/api/pair", {"nonce": "short", "proof": "0" * 64})[0] == 400


def test_voice_from_the_phone_reaches_the_executive_and_is_labelled(pgate):
    pgate.pair()
    status, data = pgate.request("POST", "/api/say", {"text": "  turn on the desk lamp ", "how": "voice"})
    assert status == 200 and data == {"ok": True}
    assert pgate.said[-1] == {"text": "turn on the desk lamp", "client": "phone", "how": "voice", "_from": "app"}
    time.sleep(0.6)
    status, data = pgate.request("POST", "/api/say", {"text": "good night"})
    assert status == 200 and pgate.said[-1]["how"] == "text"
    status, hist = pgate.request("GET", "/api/history?limit=10")
    vias = [i.get("via") for i in hist["items"] if i["kind"] == "said"]
    assert "voice" in vias and "phone" in vias
    status, hist = pgate.request("GET", "/api/history?via=voice")
    assert [i["text"] for i in hist["items"]] == ["turn on the desk lamp"]


def test_phone_and_mac_app_share_one_speed_limit_and_one_code(pgate):
    pgate.pair()
    assert pgate.request("POST", "/api/say", {"text": "one"})[0] == 200
    assert pgate.request("POST", "/api/say", {"text": "two"})[0] == 429          # 0.5초 안에 두 번
    # 맥 앱 창구도 같은 코드
    conn = http.client.HTTPConnection("127.0.0.1", pgate.gate.bound_port, timeout=5)
    try:
        body = json.dumps({"code": pgate.gate.pairing.code, "name": "Mac"}).encode()
        conn.request("POST", "/api/pair", body=body, headers={
            "Host": f"127.0.0.1:{pgate.gate.bound_port}", "Content-Type": "application/json", "X-Companion-App": "1"})
        assert conn.getresponse().status == 200
    finally:
        conn.close()
    kinds = sorted(s.get("kind", "") for s in pgate.gate.pairing.sessions())
    assert kinds == ["mac", "phone"]


def test_phone_code_command_prints_a_link(tmp_path, capsys):
    from companion.__main__ import main

    cfg_path = tmp_path / "config.yaml"
    import yaml
    cfg_path.write_text(yaml.safe_dump(raw_config(phone={"enabled": True})), encoding="utf-8")
    assert main(["phone-code", "--config", str(cfg_path), "--address", "192.168.1.37"]) == 0
    out = capsys.readouterr().out
    code = Pairing(str(tmp_path / "data" / "app")).code
    assert f"Code: {code}" in out and "192.168.1.37:8443" in out
    assert "companion://pair?v=1&c=" + code.replace("-", "") in out
