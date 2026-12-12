"""앱의 "ChatGPT 로 연결" (Sign in with ChatGPT 의 구독 사용량): 로그인 주소, 돌아온 값 확인, ID 토큰 확인,
토큰 바꾸기와 갱신, 보관, Responses API 머리, 행정의 머리 바꾸기, 창구의 길.

OpenAI 서버에는 닿지 않습니다(이 시험 컴퓨터는 auth.openai.com, api.openai.com 에 못 나감). OpenAI 의 답은
문서(developers.openai.com/siwc, 2026-12 확인)에 적힌 모양으로 흉내 내고, 우리 코드가 무엇을 보내고 무엇을 믿는지만 봅니다.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import stat
import threading
import time
import urllib.parse
import uuid

import pytest
from conftest import raw_config
from test_aiconnect import ExecRig, ai_gate

from companion import aiconnect
from companion.aiconnect import (CG_CALLBACK_PATH, ChatGPTSession, ChatGPTStore, ConnectError, KeyStore,
                                 chatgpt_auth_url, chatgpt_exchange, chatgpt_models, chatgpt_redirect,
                                 chatgpt_refresh, clean_models, parse_callback, parse_pasted, pick_model,
                                 verify_id_token)
from companion.config import parse_config
from companion.executive.brain import (BrainUnavailable, ChatGPTBrain, OpenRouterBrain, _HTTPStatus, _sse_data,
                                       brain_info, line, make_brain, responses_stream)
from companion.executive.service import ExecutiveService, exec_chatgpt_store

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature  # noqa: E402

HOST = "urn:uuid:3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b"
CLIENT = "oaiapp_test0123456789"
NONCE = "n" * 32
NOW = 1_800_000_000.0
REDIRECT = "http://127.0.0.1:8090" + CG_CALLBACK_PATH


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


class Issuer:
    """auth.openai.com 흉내: 서명 열쇠, JWKS, 토큰 발급."""

    def __init__(self, alg: str = "RS256"):
        self.alg = alg
        if alg == "RS256":
            self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            pub = self.key.public_key().public_numbers()
            jwk = {"kty": "RSA", "n": b64(pub.n.to_bytes((pub.n.bit_length() + 7) // 8, "big")),
                   "e": b64(pub.e.to_bytes(3, "big"))}
        else:
            self.key = ec.generate_private_key(ec.SECP256R1())
            pub = self.key.public_key().public_numbers()
            jwk = {"kty": "EC", "crv": "P-256", "x": b64(pub.x.to_bytes(32, "big")), "y": b64(pub.y.to_bytes(32, "big"))}
        self.jwks = {"keys": [dict(jwk, kid="k1", alg=alg, use="sig")]}
        self.calls: list[tuple] = []
        self.refresh_n = 0
        self.scope = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"

    def sign(self, claims: dict, kid: str = "k1") -> str:
        head = b64(json.dumps({"alg": self.alg, "kid": kid, "typ": "JWT"}).encode())
        body = b64(json.dumps(claims).encode())
        signed = (head + "." + body).encode()
        if self.alg == "RS256":
            sig = self.key.sign(signed, padding.PKCS1v15(), hashes.SHA256())
        else:
            r, s = decode_dss_signature(self.key.sign(signed, ec.ECDSA(hashes.SHA256())))
            sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        return head + "." + body + "." + b64(sig)

    def id_token(self, **over) -> str:
        claims = {"iss": "https://auth.openai.com", "aud": CLIENT, "sub": "user-123", "exp": NOW + 3600,
                  "iat": NOW, "nonce": NONCE, "email": "someone@example.com"}
        claims.update(over)
        return self.sign(claims)

    def http(self, method, url, body=None, token="", timeout=15.0, form=None):
        self.calls.append((method, url, form, token))
        if url == aiconnect.CG_OIDC_URL:
            return 200, {"issuer": "https://auth.openai.com", "jwks_uri": "https://auth.openai.com/.well-known/jwks.json",
                         "revocation_endpoint": "https://auth.openai.com/oauth/revoke"}
        if url == "https://auth.openai.com/.well-known/jwks.json":
            return 200, self.jwks
        if url == aiconnect.CG_TOKEN_URL and form["grant_type"] == "authorization_code":
            if form["code"] != "good-code-1":
                return 400, {"error": "invalid_grant"}
            return 200, {"access_token": "at-1." + "a" * 40, "refresh_token": "rt-1" + "r" * 40,
                         "id_token": self.id_token(), "token_type": "Bearer", "expires_in": 3600, "scope": self.scope}
        if url == aiconnect.CG_TOKEN_URL and form["grant_type"] == "refresh_token":
            if form["refresh_token"].startswith("dead"):
                return 400, {"error": "invalid_grant"}
            self.refresh_n += 1
            return 200, {"access_token": "at-%d." % (self.refresh_n + 1) + "a" * 40,
                         "refresh_token": "rt-%d" % (self.refresh_n + 1) + "r" * 40, "expires_in": 3600}
        if url == "https://auth.openai.com/oauth/revoke":
            return 200, None
        if url == aiconnect.CG_API_BASE + "/models":
            if not token.startswith("at-"):
                return 401, None
            return 200, {"models": [{"slug": "gpt-6.3-astra", "display_name": "GPT-6.3 Astra", "visibility": "list"},
                                    {"slug": "gpt-hidden", "visibility": "hide"},
                                    {"slug": "gpt-6.2-sol", "display_name": "GPT-6.2 Sol", "visibility": "list"},
                                    {"slug": "gpt-6.1-terra", "display_name": "GPT-6.1 Terra", "visibility": "list"}]}
        return 404, None


def bundle(**over) -> dict:
    d = {"via": "chatgpt", "code": "good-code-1", "verifier": "v" * 64, "nonce": NONCE, "redirect": REDIRECT,
         "client": CLIENT, "host": HOST}
    d.update(over)
    return d


# ---------------------------------------------------------------------------
# 로그인 주소와 돌아온 값
# ---------------------------------------------------------------------------


def test_sign_in_url_follows_the_openai_docs():
    url = chatgpt_auth_url("c" * 43, "s" * 32, NONCE, chatgpt_redirect(8090), HOST)
    parts = urllib.parse.urlsplit(url)
    assert (parts.scheme, parts.netloc, parts.path) == ("https", "auth.openai.com", "/api/accounts/authorize")
    q = dict(urllib.parse.parse_qsl(parts.query))
    assert q == {"response_type": "code", "client_id": "dynamic_agent_client", "agent_name_hint": "CompAnIon",
                 "redirect_uri": "http://127.0.0.1:8090/ai/chatgpt/callback",
                 "scope": "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct",
                 "resource": "https://api.openai.com/v1", "state": "s" * 32, "nonce": NONCE,
                 "code_challenge": "c" * 43, "code_challenge_method": "S256", "ext_agent_host_id": HOST}
    assert "+" not in parts.query                       # 띄어쓰기는 %20
    # 두 번째부터는 OpenAI 가 준 client_id 로, 이름 힌트 없이
    q2 = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(
        chatgpt_auth_url("c" * 43, "s" * 32, NONCE, chatgpt_redirect(9000), HOST, CLIENT)).query))
    assert q2["client_id"] == CLIENT and "agent_name_hint" not in q2
    assert q2["redirect_uri"] == "http://127.0.0.1:9000/ai/chatgpt/callback"   # 포트만 바뀜


def test_host_id_is_a_uuid_urn():
    # OpenAI 는 urn:uuid:<UUIDv4> (또는 JWK 지문 URI, did:key) 만 받음. 다른 글이면 authorize 가 ext_agent_host_id 로 거절
    ids = {aiconnect.new_host_id() for _ in range(50)}
    assert len(ids) == 50
    for h in ids:
        assert aiconnect.HOST_ID_RE.fullmatch(h) and h.startswith("urn:uuid:")
        assert uuid.UUID(h[len("urn:uuid:"):]).version == 4
    assert not aiconnect.HOST_ID_RE.fullmatch("companion-" + "h" * 24)      # 처음 판의 형식 (거절당한 것)
    q = urllib.parse.urlsplit(chatgpt_auth_url("c" * 43, "s" * 32, NONCE, chatgpt_redirect(8090), HOST)).query
    assert "ext_agent_host_id=urn%3Auuid%3A" in q


def test_callback_values_are_checked():
    st = "s" * 32
    assert parse_callback({"code": "good-code-1", "state": st, "client_id": CLIENT}, st, "") == ("good-code-1", CLIENT)
    assert parse_callback({"code": "good-code-1", "state": st}, st, CLIENT) == ("good-code-1", CLIENT)
    assert parse_callback({"code": ["good-code-1"], "state": [st], "client_id": [CLIENT]}, st, CLIENT)[1] == CLIENT
    cases = [({"code": "good-code-1", "state": "x" * 32, "client_id": CLIENT}, "", "bad_state"),
             ({"error": "access_denied", "state": st}, "", "denied"),
             ({"error": "server_error", "state": st}, "", "refused"),
             ({"code": "good-code-1", "state": st}, "", "bad_client"),             # 처음 등록인데 client_id 가 없음
             ({"code": "good-code-1", "state": st, "client_id": "dynamic_agent_client"}, "", "bad_client"),
             ({"code": "good-code-1", "state": st, "client_id": "oaiapp_other"}, CLIENT, "bad_client"),
             ({"code": "x", "state": st, "client_id": CLIENT}, "", "bad_code")]
    for params, sent, why in cases:
        with pytest.raises(ConnectError) as e:
            parse_callback(params, st, sent)
        assert e.value.code == why, params
    pasted = parse_pasted(f"http://127.0.0.1:8090/ai/chatgpt/callback?code=good-code-1&state={st}&client_id={CLIENT}")
    assert parse_callback(pasted, st, "") == ("good-code-1", CLIENT)
    for bad in ("good-code-1", "http://127.0.0.1:8090/elsewhere?code=a", "http://127.0.0.1:8090/ai/chatgpt/callback",
                "x" * 9000):
        with pytest.raises(ConnectError):
            parse_pasted(bad)


# ---------------------------------------------------------------------------
# ID 토큰, 토큰 바꾸기, 갱신, 모델
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("alg", ["RS256", "ES256"])
def test_id_token_signature_and_claims(alg):
    iss = Issuer(alg)
    assert verify_id_token(iss.id_token(), iss.jwks, CLIENT, NONCE, NOW)["sub"] == "user-123"
    assert verify_id_token(iss.id_token(aud=[CLIENT, "x"]), iss.jwks, CLIENT, NONCE, NOW)
    other = Issuer(alg)
    bad = [other.id_token(),                                   # 다른 열쇠로 서명
           iss.id_token(nonce="m" * 32), iss.id_token(aud="oaiapp_else"), iss.id_token(iss="https://evil.example"),
           iss.id_token(exp=NOW - 3600), iss.id_token(sub=""), iss.sign({"iss": "x"}, kid="nope"),
           "a.b", "", iss.id_token()[:-8] + "AAAAAAAA"]
    for tok in bad:
        with pytest.raises(ConnectError) as e:
            verify_id_token(tok, iss.jwks, CLIENT, NONCE, NOW)
        assert e.value.code == "bad_token"


def test_exchange_sends_the_documented_form_and_checks_everything():
    iss = Issuer()
    rec = chatgpt_exchange(bundle(), HOST, iss.http, NOW)
    assert rec["client"] == CLIENT and rec["host"] == HOST and rec["refresh"].startswith("rt-1")
    assert rec["access"].startswith("at-1") and rec["exp"] == NOW + 3600 and rec["sub"] == "user-123"
    form = [c for c in iss.calls if c[1] == aiconnect.CG_TOKEN_URL][0][2]
    assert form == {"grant_type": "authorization_code", "client_id": CLIENT, "code": "good-code-1",
                    "code_verifier": "v" * 64, "redirect_uri": REDIRECT, "resource": "https://api.openai.com/v1"}
    assert "client_secret" not in form
    for data, why in ((bundle(code="used-code-9"), "exchange_refused"), (bundle(host="urn:uuid:00000000-0000-4000-8000-000000000001"), "bad_host"),
                      (bundle(redirect="http://localhost:8090/ai/chatgpt/callback"), "bad_code"),
                      (bundle(client="dynamic_agent_client"), "bad_code"), (bundle(nonce="short"), "bad_code")):
        with pytest.raises(ConnectError) as e:
            chatgpt_exchange(data, HOST, iss.http, NOW)
        assert e.value.code == why
    iss.scope = "openid profile email offline_access"          # 로그인만 하고 구독 사용은 허락 안 함
    with pytest.raises(ConnectError) as e:
        chatgpt_exchange(bundle(), HOST, iss.http, NOW)
    assert e.value.code == "no_plan"


def test_refresh_rotates_and_saves_the_new_refresh_token(tmp_path):
    iss = Issuer()
    store = ChatGPTStore(path=str(tmp_path / "exec" / "chatgpt.json"))
    rec = chatgpt_exchange(bundle(), HOST, iss.http, NOW)
    clock = {"t": NOW}
    sess = ChatGPTSession(rec, store, iss.http, lambda: clock["t"])
    assert sess.access_token().startswith("at-1") and iss.refresh_n == 0      # 아직 유효
    clock["t"] = NOW + 3600 - 200                                            # 끝나기 5분 안
    assert sess.access_token().startswith("at-2") and iss.refresh_n == 1
    form = [c for c in iss.calls if c[2] and c[2].get("grant_type") == "refresh_token"][-1][2]
    assert form == {"grant_type": "refresh_token", "client_id": CLIENT, "refresh_token": rec["refresh"],
                    "resource": "https://api.openai.com/v1"}
    saved = store.load()
    assert saved["refresh"].startswith("rt-2") and "access" not in saved
    sess.invalidate()
    assert sess.access_token().startswith("at-3")
    dead = ChatGPTSession(dict(rec, refresh="dead" + "r" * 20, access=""), None, iss.http, lambda: NOW)
    with pytest.raises(ConnectError) as e:
        dead.access_token()
    assert e.value.code == "signin_expired"
    with pytest.raises(ConnectError):
        chatgpt_refresh(dict(rec), lambda *a, **k: (502, None), NOW)


def test_models_and_the_choice():
    iss = Issuer()
    listed = chatgpt_models("at-1." + "a" * 40, iss.http)
    assert listed == [{"id": "gpt-6.3-astra", "name": "GPT-6.3 Astra"}, {"id": "gpt-6.2-sol", "name": "GPT-6.2 Sol"},
                      {"id": "gpt-6.1-terra", "name": "GPT-6.1 Terra"}]                    # 서버가 준 순서, 숨긴 것은 뺌
    with pytest.raises(ConnectError) as e:
        chatgpt_models("wrong", iss.http)
    assert e.value.code == "rejected"
    with pytest.raises(ConnectError) as e:
        chatgpt_models("at-x", lambda *a, **k: (200, {"models": []}))
    assert e.value.code == "no_models"
    # 행정에게는 가볍고 빠른 모델: 맨 앞(가장 센 Astra)이 아니라 Terra. 설정이나 앱에서 고른 것이 목록에 있으면 그것
    assert pick_model(listed) == "gpt-6.1-terra" and pick_model(listed, "gpt-6.2-sol") == "gpt-6.2-sol"
    assert pick_model(listed, "gpt-gone") == "gpt-6.1-terra"
    rows = [{"id": "a-big", "name": "A"}, {"id": "a-mini", "name": "A mini"}]
    assert pick_model(rows) == "a-mini" and pick_model([{"id": "x", "name": "X"}]) == "x"     # 힌트가 없으면 맨 앞
    # 버스와 앱으로 나가는 목록은 모양을 다시 확인 (이상한 id, 긴 이름, 겹침)
    assert clean_models([{"id": "ok-1", "name": "OK"}, {"id": "bad id"}, {"id": "ok-1", "name": "again"},
                         {"id": "ok-2", "name": "<b>" * 30}, "junk"]) == [{"id": "ok-1", "name": "OK"},
                                                                          {"id": "ok-2", "name": "ok-2"}]


def test_store_is_private_and_keeps_no_access_token(tmp_path, monkeypatch):
    path = str(tmp_path / "exec" / "chatgpt.json")
    store = ChatGPTStore(path=path)
    rec = {"v": 1, "host": HOST, "client": CLIENT, "refresh": "rt-" + "r" * 40, "access": "at-secret" * 4,
           "exp": NOW, "model": "gpt-6.2-sol", "sub": "user-123"}
    assert store.save(rec) and stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode) == 0o700
    raw = open(path).read()
    assert "at-secret" not in raw and store.load() == dict({k: rec[k] for k in ChatGPTStore.KEEP if k != "models"}, models=[])
    assert not store.save({"v": 1, "host": "short"}) and store.where() == "file"
    assert store.forget() and store.load() == {} and store.forget()
    # 맥 키체인: security -i 의 한 줄에 띄어쓰기 없는 base64url 로 (인자로 넘기지 않음)
    calls = []

    def run(cmd, input=None, **kw):
        calls.append((cmd, input))

        class R:
            returncode = 0
            stdout = calls[0][1].split(" -w ")[1].strip() + "\n" if cmd[:2] == ["security", "find-generic-password"] else ""
        return R()

    from companion import apikey
    monkeypatch.setattr(apikey, "keychain_available", lambda: True)
    kc = ChatGPTStore(keychain=True, run=run)
    assert kc.save(rec)
    cmd, line_in = calls[0]
    assert cmd == ["security", "-i"] and "chatgpt-session" in line_in and "rt-" not in line_in
    blob = line_in.split(" -w ")[1].strip()
    assert " " not in blob and json.loads(base64.urlsafe_b64decode(blob + "=" * (-len(blob) % 4)))["refresh"] == rec["refresh"]
    assert kc.load()["client"] == CLIENT and kc.where() == "keychain"


# ---------------------------------------------------------------------------
# Responses API 머리
# ---------------------------------------------------------------------------


class FakeSession:
    def __init__(self, fail: str = ""):
        self.model, self.host, self.client = "gpt-6.2-sol", HOST, CLIENT
        self.record = {"refresh": "rt", "client": CLIENT}
        self.tokens, self.invalidated, self.fail = 0, 0, fail

    def access_token(self):
        if self.fail:
            raise ConnectError(self.fail)
        self.tokens += 1
        return "at-%d" % self.tokens

    def invalidate(self):
        self.invalidated += 1


def completed(output, usage=None) -> list[dict]:
    resp = {"id": "resp_1", "status": "completed", "output": output, "usage": usage or {"input_tokens": 10, "output_tokens": 5}}
    return [{"type": "response.created", "response": {"id": "resp_1"}},
            {"type": "response.output_text.delta", "delta": "x"},
            {"type": "response.completed", "response": resp}]


def message(text: str) -> dict:
    return {"id": "msg_1", "type": "message", "role": "assistant", "status": "completed",
            "content": [{"type": "output_text", "text": text, "annotations": []}]}


class Transport:
    def __init__(self, *turns):
        self.turns = list(turns)
        self.sent: list[tuple] = []

    def __call__(self, url, token, body, timeout):
        self.sent.append((url, token, json.loads(json.dumps(body))))
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        return iter(turn)


def test_chatgpt_brain_runs_tools_through_the_responses_api(cfg):
    from companion.executive.home import FakeHome
    from companion.executive.tools import Toolbox
    from companion.bus import LocalBus
    home = FakeHome(cfg.home_assistant.allow_entities)
    toolbox = Toolbox(cfg, home, LocalBus(cfg.device_names).as_role("exec"), snapshot=lambda: None,
                      request_view=lambda d: {}, inspect=lambda: [], close_view=lambda d: True)
    reasoning = {"id": "rs_1", "type": "reasoning", "summary": [], "encrypted_content": "gAAAA-secret"}
    call = {"id": "fc_1", "type": "function_call", "status": "completed", "call_id": "call_1",
            "name": "list_devices", "arguments": "{}"}
    t = Transport(completed([reasoning, call]), completed([message("You have a lamp and a plug.")]))
    brain = ChatGPTBrain(cfg, FakeSession(), transport=t)
    assert brain.respond("what devices do I have?", toolbox) == "You have a lamp and a plug."
    url, token, body = t.sent[0]
    assert url == "https://api.openai.com/v1/responses" and token == "at-1"
    assert body["store"] is False and body["stream"] is True and body["model"] == "gpt-6.2-sol"
    assert body["instructions"].startswith("You are Ion (in Korean, 이온), the voice of CompAnIon") and body["include"] == ["reasoning.encrypted_content"]
    for banned in ("max_output_tokens", "temperature", "top_p", "previous_response_id", "metadata", "user", "truncation"):
        assert banned not in body
    assert all(i.get("role") != "system" for i in body["input"])
    tool = [x for x in body["tools"] if x["name"] == "list_devices"][0]
    assert tool["type"] == "function" and tool["parameters"]["type"] == "object"
    # 두 번째 요청: 추론 항목과 함수 호출을 id 없이 돌려주고, 도구 결과를 붙임
    second = t.sent[1][2]["input"]
    assert second[0] == {"role": "user", "content": "what devices do I have?"}
    assert second[1] == {"type": "reasoning", "summary": [], "encrypted_content": "gAAAA-secret"}
    assert second[2] == {"type": "function_call", "call_id": "call_1", "name": "list_devices", "arguments": "{}"}
    assert second[3]["type"] == "function_call_output" and second[3]["call_id"] == "call_1"
    assert "lamp" in second[3]["output"] or "plug" in second[3]["output"]
    assert brain.last_usage == {"input": 10, "output": 5}
    # 다음 대화는 지난 말을 input 에 다시 넣음 (previous_response_id 없음)
    t.turns.append(completed([message("Done.")]))
    brain.respond("thanks", toolbox)
    third = t.sent[2][2]["input"]
    assert third[:2] == [{"role": "user", "content": "what devices do I have?"},
                         {"role": "assistant", "content": "You have a lamp and a plug."}]
    assert brain_info(brain, cfg) == {"via": "chatgpt", "model": "gpt-6.2-sol", "tail": ""}


def test_chatgpt_brain_errors(cfg):
    from companion.executive.tools import Toolbox
    tb = type("TB", (), {"specs": lambda self: [], "call_json": lambda self, n, a: "{}"})()
    limit = [{"type": "response.failed", "response": {"status": "failed",
                                                     "error": {"code": "subscription_sharing_usage_limit_exceeded"}}}]
    cases = [([limit], "cloud_limit"),
             ([_HTTPStatus(429, {"error": {"code": "rate_limit_exceeded"}})], "cloud_busy"),
             ([_HTTPStatus(429, {"error": {"code": "subscription_sharing_usage_unavailable"}})], "cloud_limit"),
             ([_HTTPStatus(403, None)], "cloud_signin"),
             ([_HTTPStatus(500, None)], "cloud_error"),
             ([OSError("down")], "cloud_unreachable"),
             ([[{"type": "response.created"}]], "cloud_error")]          # 끝나지 않고 끊긴 흐름
    for turns, code in cases:
        brain = ChatGPTBrain(cfg, FakeSession(), transport=Transport(*turns))
        with pytest.raises(BrainUnavailable) as e:
            brain.respond("hi", tb)
        assert e.value.code == code
    # 401 이면 접근 토큰을 새로 받아 한 번 더
    sess = FakeSession()
    t = Transport(_HTTPStatus(401, None), completed([message("Hello.")]))
    assert ChatGPTBrain(cfg, sess, transport=t).respond("hi", tb) == "Hello."
    assert sess.invalidated == 1 and [s[1] for s in t.sent] == ["at-1", "at-2"]
    for fail, code in (("signin_expired", "cloud_signin"), ("unreachable", "cloud_unreachable")):
        with pytest.raises(BrainUnavailable) as e:
            ChatGPTBrain(cfg, FakeSession(fail), transport=Transport()).respond("hi", tb)
        assert e.value.code == code
    refusal = {"type": "message", "role": "assistant", "content": [{"type": "refusal", "refusal": "no"}]}
    assert ChatGPTBrain(cfg, FakeSession(), transport=Transport(completed([refusal]))).respond("x", tb) == line("refused", "en")
    allow = ChatGPTBrain(cfg, FakeSession(), transport=Transport(completed([message("ALLOW")])))
    assert allow.self_review("person: hi") is True


def test_sse_reader_and_the_real_transport():
    lines = [b"event: response.created\n", b'data: {"type":"response.created"}\n', b"\n",
             b": keep-alive\n", b"\n", b'data: {"type":"response.completed",\n', b'data: "response":{}}\n', b"\n"]
    assert [json.loads(x)["type"] for x in _sse_data(lines)] == ["response.created", "response.completed"]
    seen = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen["auth"] = self.headers.get("Authorization")
            seen["accept"] = self.headers.get("Accept")
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if seen["body"].get("model") == "bad":
                out = json.dumps({"error": {"code": "subscription_sharing_usage_limit_exceeded"}}).encode()
                self.send_response(429)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for ev in completed([message("hi")]):
                self.wfile.write(b"event: " + ev["type"].encode() + b"\ndata: " + json.dumps(ev).encode() + b"\n\n")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        url = "http://127.0.0.1:%d/v1/responses" % srv.server_address[1]
        evs = list(responses_stream(url, "at-9", {"model": "m", "stream": True}, 5.0))
        assert [e["type"] for e in evs][-1] == "response.completed"
        assert seen["auth"] == "Bearer at-9" and seen["accept"] == "text/event-stream"
        with pytest.raises(_HTTPStatus) as e:
            list(responses_stream(url, "at-9", {"model": "bad"}, 5.0))
        assert e.value.status == 429 and e.value.body["error"]["code"].startswith("subscription_sharing")
    finally:
        srv.shutdown()


# ---------------------------------------------------------------------------
# 행정
# ---------------------------------------------------------------------------


def chatgpt_rig(cfg, tmp_path, keystore=None):
    rig = ExecRig(cfg, keystore)
    iss = Issuer()
    rig.iss = iss
    rig.svc.chatgpt_store = ChatGPTStore(path=str(tmp_path / "exec" / "chatgpt.json"))
    rig.svc._cg_http = iss.http
    rig.svc._cg_exchange = lambda data, host, http: chatgpt_exchange(data, host, http, time.time())
    rig.svc._cg_host = HOST
    rig.svc._publish_health()
    return rig


def test_executive_connects_with_a_chatgpt_plan(cfg, tmp_path):
    ks = KeyStore(path=str(tmp_path / "exec" / "openrouter.key"))
    ks.save("sk-or-v1-" + "a1b2c3d4" * 8)                   # 먼저 OpenRouter 로 연결돼 있었음
    rig = chatgpt_rig(cfg, tmp_path, ks)
    health = [p for t, p in rig.heard if t == "exec.health"][-1]
    assert health["chatgpt"] == {"host": HOST, "client": ""}
    # 서명한 ID 토큰의 nonce 가 맞도록 Issuer 가 같은 nonce 로 발급
    rig.send(bundle())
    result = rig.results()[-1]
    assert result == {"via": "chatgpt", "model": "gpt-6.1-terra", "tail": "", "state": "connected", "why": ""}
    assert isinstance(rig.svc.brain, ChatGPTBrain) and ks.load() == ""       # 연결은 한 번에 하나
    saved = rig.svc.chatgpt_store.load()
    assert saved["client"] == CLIENT and saved["model"] == "gpt-6.1-terra" and len(saved["models"]) == 3
    health = [p for t, p in rig.heard if t == "exec.health"][-1]
    assert health["chatgpt"] == {"host": HOST, "client": CLIENT} and health["ai"]["via"] == "chatgpt"
    assert [m["id"] for m in health["models"]] == ["gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra"]
    # 토큰은 버스 어디에도 실리지 않는다
    secrets_ = ("rt-1" + "r" * 40, "at-1." + "a" * 40, "user-123", "someone@example.com")
    assert not [1 for t, p in rig.heard for x in secrets_ if x in repr(p)]
    said = [p["text"] for t, p in rig.heard if t == "exec.say"]
    assert said[-1] == line("ai_connected", "en")
    # 다시 켜면 저장한 로그인으로 시작 (from_config 와 같은 길)
    brain, code = make_brain(cfg, "", ChatGPTSession(saved, rig.svc.chatgpt_store, rig.iss.http))
    assert isinstance(brain, ChatGPTBrain) and code == "ok"
    # 끊기: OpenAI 에 갱신 토큰 취소, 저장한 것 지움, client 도 잊음
    rig.send({"forget": True})
    assert rig.results()[-1]["state"] == "forgotten" and rig.svc.chatgpt_store.load() == {}
    revoke = [c for c in rig.iss.calls if c[1] == "https://auth.openai.com/oauth/revoke"]
    assert revoke and revoke[-1][2] == {"token": saved["refresh"], "token_type_hint": "refresh_token", "client_id": CLIENT}
    assert [p for t, p in rig.heard if t == "exec.health"][-1]["chatgpt"]["client"] == ""
    assert not isinstance(rig.svc.brain, ChatGPTBrain)


def test_executive_chatgpt_failures_keep_the_old_brain(cfg, tmp_path):
    rig = chatgpt_rig(cfg, tmp_path)
    for data, why in ((bundle(code="used-code-2"), "exchange_refused"), (bundle(host="urn:uuid:00000000-0000-4000-8000-000000000002"), "bad_host")):
        rig.send(data)
        assert rig.results()[-1]["state"] == "failed" and rig.results()[-1]["why"] == why
    rig.iss.scope = "openid"
    rig.send(bundle())
    assert rig.results()[-1]["why"] == "no_plan"
    assert not isinstance(rig.svc.brain, ChatGPTBrain) and rig.svc.chatgpt_store.load() == {}


def test_switching_from_chatgpt_to_openrouter_signs_out_of_chatgpt(cfg, tmp_path):
    rig = chatgpt_rig(cfg, tmp_path, KeyStore(path=str(tmp_path / "exec" / "openrouter.key")))
    rig.send(bundle())
    assert isinstance(rig.svc.brain, ChatGPTBrain)
    rig.send({"code": "good-code-5", "verifier": "v" * 64})     # 이번엔 OpenRouter
    assert isinstance(rig.svc.brain, OpenRouterBrain) and rig.svc.chatgpt_store.load() == {}
    assert [c for c in rig.iss.calls if c[1] == "https://auth.openai.com/oauth/revoke"]


def test_service_starts_with_the_saved_chatgpt_sign_in(tmp_path):
    from companion.bus import LocalBus
    cfg = parse_config(raw_config(executive={"provider": "scripted"}), base_dir=str(tmp_path))
    store = exec_chatgpt_store(cfg)
    assert store.path == os.path.join(os.path.dirname(cfg.resolve(cfg.executive.key_file)), "chatgpt.json")
    assert store.save({"v": 1, "host": HOST, "client": CLIENT, "refresh": "rt-" + "r" * 30, "model": "gpt-6.2-sol"})
    svc = ExecutiveService.from_config(cfg, LocalBus(cfg.device_names).as_role("exec"))
    assert isinstance(svc.brain, ChatGPTBrain) and svc._cg_host == HOST and svc._cg_client == CLIENT
    assert brain_info(svc.brain, cfg)["model"] == "gpt-6.2-sol"


def test_chatgpt_model_setting_is_checked(tmp_path):
    from companion.config import ConfigError
    cfg = parse_config(raw_config(executive={"chatgpt_model": "gpt-6.1-sol"}), base_dir=str(tmp_path))
    assert cfg.executive.chatgpt_model == "gpt-6.1-sol"
    with pytest.raises(ConfigError):
        parse_config(raw_config(executive={"chatgpt_model": "bad model; rm"}), base_dir=str(tmp_path))


# ---------------------------------------------------------------------------
# 창구
# ---------------------------------------------------------------------------


def cg_gate(cfg, clock):
    g = ai_gate(cfg, clock)
    exec_bus = g.core.as_role("exec")
    exec_bus.publish("exec.health", {"code": "scripted", "ai": {"via": "stand_in"}, "keybox": g.box.pub,
                                     "chatgpt": {"host": HOST, "client": ""}})
    deadline = time.monotonic() + 3
    while g.gate.feed.chatgpt.get("host") != HOST and time.monotonic() < deadline:
        time.sleep(0.02)
    return g


@pytest.fixture
def cgate(cfg, clock, monkeypatch):
    from companion.appgate import server
    monkeypatch.setattr(server, "AI_MIN_GAP_SEC", 0)          # 시험에서는 연달아 눌러도 됨
    g = cg_gate(cfg, clock)
    yield g
    g.close()


def test_chatgpt_sign_in_on_the_same_mac(cgate):
    g = cgate
    g.pair()
    status, _, data = g.post("/api/ai/connect", {"via": "chatgpt"}, host=f"localhost:{g.port}",
                             headers={"Origin": f"http://localhost:{g.port}"})
    assert status == 200 and data["via"] == "chatgpt" and data["mode"] == "callback"
    parts = urllib.parse.urlsplit(data["url"])
    q = dict(urllib.parse.parse_qsl(parts.query))
    assert parts.netloc == "auth.openai.com" and q["client_id"] == "dynamic_agent_client"
    assert q["redirect_uri"] == f"http://127.0.0.1:{g.port}/ai/chatgpt/callback" and q["ext_agent_host_id"] == HOST
    assert q["state"] == data["state"]
    # OpenAI 가 브라우저를 127.0.0.1 로 돌려보낸다 (쿠키 없이)
    cookie, g.cookie = g.cookie, ""
    path = f"/ai/chatgpt/callback?code=good-code-1&state={data['state']}&client_id={CLIENT}&scope=openid"
    status, hdrs, page = g.request("GET", path, headers={"Accept-Language": "ko"})
    assert status == 200 and "ChatGPT 로그인 완료".encode() in page and b"<script" not in page
    box = g.boxes[-1]
    assert box["via"] == "chatgpt" and box["code"] == "good-code-1" and box["client"] == CLIENT
    assert box["nonce"] == q["nonce"] and box["host"] == HOST and box["redirect"] == q["redirect_uri"]
    assert base64.urlsafe_b64encode(hashlib.sha256(box["verifier"].encode()).digest()).decode().rstrip("=") \
        == q["code_challenge"]
    assert g.request("GET", path)[0] == 410 and len(g.boxes) == 1               # 한 번만
    # OpenRouter 의 콜백으로 ChatGPT 의 state 를 쓸 수 없고, 그 반대도 마찬가지
    g.cookie = cookie
    st2 = g.post("/api/ai/connect", {"via": "chatgpt"})[2]["state"]
    assert g.request("GET", f"/ai/callback/{st2}?code=good-code-1")[0] == 410
    st3 = g.post("/api/ai/connect", {})[2]["state"]
    assert g.request("GET", f"/ai/chatgpt/callback?code=good-code-1&state={st3}&client_id={CLIENT}")[0] == 410
    # 취소하면 행정에게 아무것도 가지 않는다
    st4 = g.post("/api/ai/connect", {"via": "chatgpt"})[2]["state"]
    status, _, page = g.request("GET", f"/ai/chatgpt/callback?error=access_denied&state={st4}")
    assert status == 400 and b"did not send a code" in page and len(g.boxes) == 1


def test_chatgpt_reuses_the_issued_client(cgate):
    g = cgate
    g.core.as_role("exec").publish("exec.health", {"code": "ok", "ai": {"via": "chatgpt"}, "keybox": g.box.pub,
                                                   "chatgpt": {"host": HOST, "client": CLIENT}})
    deadline = time.monotonic() + 3
    while g.gate.feed.chatgpt.get("client") != CLIENT and time.monotonic() < deadline:
        time.sleep(0.02)
    g.pair()
    data = g.post("/api/ai/connect", {"via": "chatgpt"})[2]
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(data["url"]).query))
    assert q["client_id"] == CLIENT and "agent_name_hint" not in q
    # 다른 client_id 로 돌아오면 거절
    bad = f"/ai/chatgpt/callback?code=good-code-1&state={data['state']}&client_id=oaiapp_other"
    assert g.request("GET", bad)[0] == 400 and g.boxes == []


def test_chatgpt_from_another_mac_pastes_the_address(tmp_path, clock):
    cfg = parse_config(raw_config(app={"host": "0.0.0.0"}), base_dir=str(tmp_path))
    g = cg_gate(cfg, clock)
    try:
        lan = f"192.168.1.20:{g.port}"
        g.pair()
        post = lambda path, body: g.post(path, body, host=lan, headers={"Origin": "http://" + lan})  # noqa: E731
        status, _, data = post("/api/ai/connect", {"via": "chatgpt"})
        assert status == 200 and data["mode"] == "paste"
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(data["url"]).query))
        assert q["redirect_uri"] == f"http://127.0.0.1:{cfg.app.port}/ai/chatgpt/callback"
        st = data["state"]
        # 잘못 붙여 넣어도 기다리던 로그인은 남는다
        assert post("/api/ai/code", {"code": "good-code-1", "state": st})[2]["code"] == "bad_code"
        wrong = f"http://127.0.0.1:{cfg.app.port}/ai/chatgpt/callback?code=good-code-1&state={'q' * 32}&client_id={CLIENT}"
        assert post("/api/ai/code", {"code": wrong, "state": st})[2]["code"] == "bad_state"
        good = f"http://127.0.0.1:{cfg.app.port}/ai/chatgpt/callback?code=good-code-1&state={st}&client_id={CLIENT}"
        status, _, out = post("/api/ai/code", {"code": " " + good + " ", "state": st})
        assert status == 200 and out == {"ok": True} and g.boxes[-1]["client"] == CLIENT
        assert post("/api/ai/code", {"code": good, "state": st})[0] == 410
    finally:
        g.close()


def test_chatgpt_waits_for_the_executive_name(cfg, clock):
    g = ai_gate(cfg, clock)                           # 공개키는 알렸지만 chatgpt 이름은 아직
    try:
        g.pair()
        status, _, data = g.post("/api/ai/connect", {"via": "chatgpt"})
        assert status == 503 and data["code"] == "exec_not_ready"
        assert g.post("/api/ai/connect", {"via": "something"})[2]["via"] == "openrouter"
    finally:
        g.close()


def test_recorder_accepts_the_chatgpt_label(cgate):
    g = cgate
    g.core.as_role("exec").publish("exec.health", {"code": "ok", "keybox": g.box.pub,
                                                   "ai": {"via": "chatgpt", "model": "gpt-6.2-sol", "tail": ""},
                                                   "chatgpt": {"host": HOST, "client": CLIENT}})
    deadline = time.monotonic() + 3
    while g.gate.feed.ai_part().get("via") != "chatgpt" and time.monotonic() < deadline:
        time.sleep(0.02)
    assert g.gate.feed.ai_part()["via"] == "chatgpt" and g.gate.feed.ai_part()["model"] == "gpt-6.2-sol"
