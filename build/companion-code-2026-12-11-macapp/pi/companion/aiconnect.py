"""행정의 AI 연결: 앱의 "AI 연결" 버튼으로 OpenRouter 나 ChatGPT 에 로그인하면, 그 연결을 행정에게 봉인해서 넘깁니다.

두 가지 길
    - OpenRouter: 로그인하면 OpenRouter 키가 생기고, 행정은 그 키로 Claude 를 부릅니다(사람의 OpenRouter 크레딧).
    - ChatGPT (Sign in with ChatGPT): 로그인하면 행정이 토큰을 받아 사람의 ChatGPT Plus/Pro 구독 사용량으로
      OpenAI Responses API 의 GPT 모델을 부릅니다. 아래 "ChatGPT" 절을 보세요.

흐름 (OpenRouter 의 OAuth PKCE)
    1. 앱 창구(appgate)가 한 번 쓰는 비밀(verifier)과 그 해시(challenge)를 만들고, 브라우저로 OpenRouter 로그인 주소를 엽니다.
    2. 사람이 로그인하고 허용을 누르면 OpenRouter 가 브라우저를 이 기기의 localhost 주소로 돌려보내며 code 를 줍니다.
       (다른 맥에서 붙은 앱이면 OpenRouter 화면에 code 가 보이고, 사람이 앱에 붙여 넣습니다.)
    3. 앱 창구는 {code, verifier} 를 행정의 공개키로 봉인해서 버스에 냅니다(user.ai_connect). 앱 창구는 키를 보지 못하고,
       인터넷에 나가지도 않습니다. 버스를 지나는 허브나 다른 역할은 봉인된 덩어리만 봅니다.
    4. 행정만 봉인을 엽니다. 행정이 OpenRouter 에 code 를 키로 바꾸고, 키가 맞는지 확인한 뒤 자기만 읽는 곳에 둡니다.

키는 사람의 OpenRouter 계정에 묶여 그 사람의 크레딧을 씁니다. 사람이 OpenRouter 에서 언제든 지울 수 있습니다.
봉인: X25519 (받는 쪽 공개키 + 한 번 쓰는 키) → HKDF-SHA256 → ChaCha20-Poly1305. cryptography 꾸러미를 씁니다.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import secrets
import ssl
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Callable, Optional

log = logging.getLogger("companion.aiconnect")

AUTH_URL = "https://openrouter.ai/auth"
EXCHANGE_URL = "https://openrouter.ai/api/v1/auth/keys"
KEY_INFO_URL = "https://openrouter.ai/api/v1/key"
API_BASE = "https://openrouter.ai/api"          # Anthropic Messages 모양을 받는 주소 (/v1/messages)
KEY_RE = re.compile(r"sk-or-v1-[A-Za-z0-9]{32,128}")
CODE_RE = re.compile(r"[A-Za-z0-9_\-.~]{8,512}")
KEYCHAIN_ACCOUNT = "openrouter-api-key"
MODEL_KEYCHAIN_ACCOUNT = "openrouter-model"      # 앱에서 고른 OpenRouter 모델 (비밀 아님)
MODELS_URL = "https://openrouter.ai/api/v1/models"
SEAL_INFO = b"companion exec keybox v1"
CODE_TTL_SEC = 600                              # OpenRouter 의 code 는 10분 뒤 못 씀

# 행정이 앱에 알리는 결과 (exec.ai 의 state, why)
RESULTS = ("connected", "connected_unsaved", "failed", "forgotten")
WHY = ("bad_seal", "bad_code", "exchange_refused", "unreachable", "rejected", "error", "crypto_missing")


class ConnectError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def looks_right(key: str) -> bool:
    return bool(key) and KEY_RE.fullmatch(key) is not None


def tail(key: str) -> str:
    return "…" + key[-4:] if key else ""


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ---- 1. 로그인 주소 ----

def pkce_pair() -> tuple[str, str]:
    """(verifier, challenge). challenge = base64url(SHA-256(verifier)), = 없이."""
    verifier = _b64(secrets.token_bytes(48))
    return verifier, _b64(hashlib.sha256(verifier.encode("ascii")).digest())


def auth_url(challenge: str, callback_url: Optional[str] = None, state: str = "") -> str:
    # key_label: OpenRouter 의 키 목록에서 사람이 이 키를 알아보고 지울 수 있게
    q = {"code_challenge": challenge, "code_challenge_method": "S256", "key_label": "CompAnIon"}
    if callback_url:
        q["callback_url"] = callback_url
    if state:
        q["state"] = state
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


# ---- 2. 봉인 ----

def crypto_available() -> bool:
    try:
        from cryptography.hazmat.primitives.asymmetric import x25519  # noqa: F401
        return True
    except ImportError:
        return False


def _derive(shared: bytes, eph_pub: bytes, to_pub: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=eph_pub + to_pub, info=SEAL_INFO).derive(shared)


def _raw_pub(key) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


class KeyBox:
    """행정만 가진 열쇠 상자. 비밀 반쪽은 메모리에만 있고, 행정이 켜질 때마다 새로 만듭니다."""

    def __init__(self):
        from cryptography.hazmat.primitives.asymmetric import x25519
        self._priv = x25519.X25519PrivateKey.generate()
        self.pub = _b64(_raw_pub(self._priv.public_key()))

    def open(self, sealed: str) -> dict:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.asymmetric import x25519
        from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
        try:
            raw = _unb64(sealed)
            eph_pub, nonce, ct = raw[:32], raw[32:44], raw[44:]
            if len(eph_pub) != 32 or len(nonce) != 12 or len(ct) < 16:
                raise ValueError
            shared = self._priv.exchange(x25519.X25519PublicKey.from_public_bytes(eph_pub))
            key = _derive(shared, eph_pub, _unb64(self.pub))
            data = json.loads(ChaCha20Poly1305(key).decrypt(nonce, ct, SEAL_INFO).decode("utf-8"))
        except (ValueError, InvalidTag, UnicodeDecodeError, TypeError):
            raise ConnectError("bad_seal") from None
        if not isinstance(data, dict):
            raise ConnectError("bad_seal")
        return data


def seal(to_pub: str, data: dict) -> str:
    """받는 쪽(행정) 공개키로 봉인합니다. 결과: base64url(한 번 쓰는 공개키 32 + nonce 12 + 암호문)."""
    from cryptography.hazmat.primitives.asymmetric import x25519
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    to_raw = _unb64(to_pub)
    if len(to_raw) != 32:
        raise ValueError("bad public key")
    eph = x25519.X25519PrivateKey.generate()
    eph_pub = _raw_pub(eph.public_key())
    key = _derive(eph.exchange(x25519.X25519PublicKey.from_public_bytes(to_raw)), eph_pub, to_raw)
    nonce = secrets.token_bytes(12)
    ct = ChaCha20Poly1305(key).encrypt(nonce, json.dumps(data).encode("utf-8"), SEAL_INFO)
    return _b64(eph_pub + nonce + ct)


# ---- 3. OpenRouter 에 묻기 (행정만 부름) ----

def _ssl() -> Optional[ssl.SSLContext]:
    from .certs import https_context
    return https_context()


def _http(method: str, url: str, body: Optional[dict] = None, token: str = "", timeout: float = 15.0,
          form: Optional[dict] = None):
    """(상태 코드, JSON 또는 None). 닿지 못하면 ConnectError("unreachable"). form 을 주면 폼 인코딩으로 보냅니다."""
    if form is not None:
        data = urllib.parse.urlencode(form).encode("ascii")
    else:
        data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded" if form is not None
                       else "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl()) as r:
            status, raw = r.status, r.read(1 << 20)
    except urllib.error.HTTPError as e:
        try:
            status, raw = e.code, e.read(65536)
        except OSError:
            status, raw = e.code, b""
    except (urllib.error.URLError, OSError, ValueError):
        raise ConnectError("unreachable") from None
    try:
        return status, json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        return status, None


def exchange(code: str, verifier: str, http: Callable = _http) -> str:
    """code 를 키로 바꿉니다. 실패하면 ConnectError."""
    if not isinstance(code, str) or not CODE_RE.fullmatch(code) or not isinstance(verifier, str) \
            or not CODE_RE.fullmatch(verifier):
        raise ConnectError("bad_code")
    status, data = http("POST", EXCHANGE_URL, {"code": code, "code_verifier": verifier,
                                               "code_challenge_method": "S256"})
    key = data.get("key") if isinstance(data, dict) else None
    if status != 200 or not isinstance(key, str):
        raise ConnectError("exchange_refused")
    if not looks_right(key):
        raise ConnectError("error")
    return key


def check(key: str, http: Callable = _http) -> str:
    """키가 살아 있는지 OpenRouter 에 묻습니다 (돈이 드는 요청이 아님). ok | rejected | unreachable | error."""
    try:
        status, _ = http("GET", KEY_INFO_URL, None, key)
    except ConnectError as e:
        return e.code
    if status == 200:
        return "ok"
    if status in (401, 403):
        return "rejected"
    return "error"


# ---- 4. 행정이 키를 두는 곳 ----

class KeyStore:
    """행정이 받은 OpenRouter 키를 두는 곳. 맥미니에서는 행정만 읽는 파일, 데모에서는 맥 키체인."""

    def __init__(self, path: str = "", keychain: bool = False, run=subprocess.run):
        self.path, self.keychain, self._run = path, keychain, run
        self._model = ""                         # 파일도 키체인도 없을 때 (이번 실행 동안만)

    @classmethod
    def for_demo(cls, fallback_path: str) -> "KeyStore":
        from .apikey import keychain_available
        return cls(keychain=True) if keychain_available() else cls(path=fallback_path)

    def where(self) -> str:
        return "keychain" if self.keychain else ("file" if self.path else "memory")

    def load(self) -> str:
        if self.keychain:
            from .apikey import keychain_get
            return keychain_get(self._run, account=KEYCHAIN_ACCOUNT, valid=looks_right)
        if not self.path:
            return ""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                key = f.read(512).strip()
        except OSError:
            return ""
        return key if looks_right(key) else ""

    def save(self, key: str) -> bool:
        if not looks_right(key):
            return False
        if self.keychain:
            from .apikey import keychain_put
            return keychain_put(key, self._run, account=KEYCHAIN_ACCOUNT, valid=looks_right)
        if not self.path:
            return False
        tmp = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.path) or ".", mode=0o700, exist_ok=True)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(key + "\n")
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
            return True
        except OSError as e:
            log.warning("could not save the AI key: %s", e.strerror or e)
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return False

    def forget(self) -> bool:
        self.save_model("")
        if self.keychain:
            from .apikey import keychain_forget
            return keychain_forget(self._run, account=KEYCHAIN_ACCOUNT)
        if not self.path:
            return False
        try:
            os.unlink(self.path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False

    # 앱에서 고른 OpenRouter 모델 (비밀이 아니어서 키와 따로 둠: 키체인 다른 항목, 또는 키 파일 옆 .model)
    def load_model(self) -> str:
        if self.keychain:
            from .apikey import keychain_get
            return keychain_get(self._run, account=MODEL_KEYCHAIN_ACCOUNT, valid=lambda v: MODEL_RE.fullmatch(v) is not None)
        if not self.path:
            return self._model
        try:
            with open(self.path + ".model", "r", encoding="utf-8") as f:
                mid = f.read(200).strip()
        except OSError:
            return ""
        return mid if MODEL_RE.fullmatch(mid) else ""

    def save_model(self, mid: str) -> bool:
        if mid and not MODEL_RE.fullmatch(mid):
            return False
        if self.keychain:
            from .apikey import keychain_forget, keychain_put
            if not mid:
                return keychain_forget(self._run, account=MODEL_KEYCHAIN_ACCOUNT)
            return keychain_put(mid, self._run, account=MODEL_KEYCHAIN_ACCOUNT,
                                valid=lambda v: MODEL_RE.fullmatch(v) is not None)
        if not self.path:
            self._model = mid
            return True
        target = self.path + ".model"
        try:
            if not mid:
                if os.path.exists(target):
                    os.unlink(target)
                return True
            os.makedirs(os.path.dirname(target) or ".", mode=0o700, exist_ok=True)
            fd = os.open(target + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(mid + "\n")
            os.replace(target + ".tmp", target)
            return True
        except OSError as e:
            log.warning("could not save the chosen model: %s", e.strerror or e)
            return False


# ======================================================================
# ChatGPT (Sign in with ChatGPT 의 "ChatGPT 구독 사용량")
#
# OpenAI 문서(developers.openai.com/siwc, 2026-12 확인)대로입니다.
#   1. 앱 창구가 PKCE, state, nonce 를 만들고 브라우저로 auth.openai.com 의 로그인 주소를 엽니다.
#      처음에는 client_id=dynamic_agent_client 로 등록하고, OpenAI 가 돌려준 client_id 를 다음 로그인에 다시 씁니다.
#      ext_agent_host_id 는 토큰이 사는 기기(행정)의 고정 이름입니다.
#   2. 돌아오는 주소는 http://127.0.0.1:{포트}/ai/chatgpt/callback 으로 고정입니다(포트만 바뀔 수 있음).
#      다른 맥에서 연 앱이면 그 맥의 127.0.0.1 에는 아무도 없으므로, 사람이 브라우저 주소창의 주소를 앱에 붙여 넣습니다.
#   3. 앱 창구는 {code, verifier, nonce, ...} 를 행정에게 봉인해 넘기고, 행정만 토큰으로 바꿉니다.
#      행정은 ID 토큰(서명, iss, aud, nonce, exp)과 chatgpt.tokens.use.direct 권한을 확인합니다.
#   4. 접근 토큰은 1시간짜리라 행정이 갱신 토큰으로 바꿔 씁니다(갱신 토큰은 바꿀 때마다 새것으로 교체).
# 모델 요청은 https://api.openai.com/v1/responses 에 store=false, stream=true 로만 보냅니다(brain.ChatGPTBrain).
# 저장하는 것: host, client, refresh, model. 접근 토큰과 ID 토큰은 메모리에만 둡니다.
# ======================================================================

CG_AUTHORIZE_URL = "https://auth.openai.com/api/accounts/authorize"
CG_TOKEN_URL = "https://auth.openai.com/api/accounts/oauth/token"
CG_OIDC_URL = "https://auth.openai.com/.well-known/openid-configuration"
CG_ISSUER = "https://auth.openai.com"
CG_RESOURCE = "https://api.openai.com/v1"
CG_API_BASE = "https://api.openai.com/v1"
CG_SCOPE = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
CG_PLAN_SCOPE = "chatgpt.tokens.use.direct"
CG_DYNAMIC_CLIENT = "dynamic_agent_client"
CG_APP_NAME = "CompAnIon"
CG_CALLBACK_PATH = "/ai/chatgpt/callback"
CG_KEYCHAIN_ACCOUNT = "chatgpt-session"
CG_REFRESH_EARLY_SEC = 300                      # 접근 토큰이 끝나기 5분 전에 미리 바꿈
CLIENT_RE = re.compile(r"[A-Za-z0-9_\-.]{4,128}")
# OpenAI 가 받는 기기 이름 형식 중 하나: urn:uuid: 뒤에 하이픈 붙은 UUIDv4 (그 밖의 글은 authorize 가 거절함)
HOST_ID_RE = re.compile(r"urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
TOKEN_RE = re.compile(r"[A-Za-z0-9_\-.~+/=]{8,16384}")
REDIRECT_RE = re.compile(r"http://127\.0\.0\.1:(\d{1,5})" + re.escape(CG_CALLBACK_PATH))
NONCE_RE = re.compile(r"[A-Za-z0-9_\-]{16,128}")
MODEL_RE = re.compile(r"[A-Za-z0-9_\-.:/]{1,80}")
_STORE_RE = re.compile(r"[A-Za-z0-9_\-]{20,12000}")       # 키체인에 넣는 base64url 덩어리
PLAN_LIMIT_CODES = ("subscription_sharing_usage_limit_exceeded", "subscription_sharing_usage_unavailable")


def new_host_id() -> str:
    """이 기기의 ext_agent_host_id. 사람을 알아볼 수 없는 값이어야 해서 무작위 UUIDv4 로 만듭니다."""
    return "urn:uuid:" + str(uuid.uuid4())


def chatgpt_redirect(port: int) -> str:
    return "http://127.0.0.1:%d%s" % (int(port), CG_CALLBACK_PATH)


def chatgpt_auth_url(challenge: str, state: str, nonce: str, redirect_uri: str, host_id: str,
                     client_id: str = "") -> str:
    """로그인 주소. client_id 가 없으면 새로 등록(dynamic_agent_client + agent_name_hint)."""
    q = {"response_type": "code", "client_id": client_id or CG_DYNAMIC_CLIENT, "redirect_uri": redirect_uri,
         "scope": CG_SCOPE, "resource": CG_RESOURCE, "state": state, "nonce": nonce,
         "code_challenge": challenge, "code_challenge_method": "S256", "ext_agent_host_id": host_id}
    if not client_id:
        q["agent_name_hint"] = CG_APP_NAME
    return CG_AUTHORIZE_URL + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


def parse_callback(params: dict, want_state: str, sent_client: str) -> tuple[str, str]:
    """돌아온 주소의 값(code, state, client_id, error)을 확인합니다. (code, client_id) 또는 ConnectError.

    sent_client: 로그인 주소에 넣은 client_id (처음 등록이면 빈 값). 다시 로그인할 때 다른 client_id 가 오면 거절.
    """
    def one(name: str) -> str:
        v = params.get(name, "")
        if isinstance(v, list):
            v = v[0] if v else ""
        return v.strip() if isinstance(v, str) else ""

    if one("state") != want_state:
        raise ConnectError("bad_state")
    if one("error"):
        raise ConnectError("denied" if one("error") == "access_denied" else "refused")
    code, client = one("code"), one("client_id")
    if not CODE_RE.fullmatch(code):
        raise ConnectError("bad_code")
    if sent_client:
        if client and client != sent_client:
            raise ConnectError("bad_client")
        client = sent_client
    elif not CLIENT_RE.fullmatch(client) or client == CG_DYNAMIC_CLIENT:
        raise ConnectError("bad_client")
    return code, client


def parse_pasted(text: str) -> dict:
    """사람이 붙여 넣은 주소(127.0.0.1 로 돌아간, 열리지 않은 페이지의 주소)에서 값을 꺼냅니다."""
    text = (text or "").strip()
    if len(text) > 8192:
        raise ConnectError("bad_code")
    parts = urllib.parse.urlsplit(text)
    if parts.path != CG_CALLBACK_PATH or not parts.query:
        raise ConnectError("bad_code")
    return urllib.parse.parse_qs(parts.query, keep_blank_values=True)


# ---- ID 토큰 확인 ----

def _jwt(token: str) -> tuple[dict, dict, bytes, bytes]:
    try:
        h, p, s = token.split(".")
        header, claims = json.loads(_unb64(h)), json.loads(_unb64(p))
        if not isinstance(header, dict) or not isinstance(claims, dict):
            raise ValueError
        return header, claims, _unb64(s), (h + "." + p).encode("ascii")
    except (ValueError, UnicodeDecodeError, TypeError):
        raise ConnectError("bad_token") from None


def jwt_claims_unverified(token: str) -> dict:
    """서명을 보지 않고 내용만 (접근 토큰의 scope 를 읽을 때만 씀. 믿을 근거로 쓰지 않음)."""
    try:
        return _jwt(token)[1]
    except ConnectError:
        return {}


def _verify_sig(header: dict, signed: bytes, sig: bytes, jwks: dict) -> None:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    alg, kid = header.get("alg"), header.get("kid")
    keys = [k for k in (jwks.get("keys") if isinstance(jwks, dict) else None) or [] if isinstance(k, dict)]
    keys = [k for k in keys if kid is None or k.get("kid") == kid]
    for k in keys:
        try:
            if alg == "RS256" and k.get("kty") == "RSA":
                pub = rsa.RSAPublicNumbers(int.from_bytes(_unb64(k["e"]), "big"),
                                           int.from_bytes(_unb64(k["n"]), "big")).public_key()
                pub.verify(sig, signed, padding.PKCS1v15(), hashes.SHA256())
                return
            if alg == "ES256" and k.get("kty") == "EC" and k.get("crv") == "P-256" and len(sig) == 64:
                pub = ec.EllipticCurvePublicNumbers(int.from_bytes(_unb64(k["x"]), "big"),
                                                    int.from_bytes(_unb64(k["y"]), "big"),
                                                    ec.SECP256R1()).public_key()
                der = encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big"))
                pub.verify(der, signed, ec.ECDSA(hashes.SHA256()))
                return
        except (InvalidSignature, KeyError, ValueError, TypeError):
            continue
    raise ConnectError("bad_token")


def verify_id_token(id_token: str, jwks: dict, client_id: str, nonce: str, now: float) -> dict:
    """ID 토큰의 서명(OpenAI 의 JWKS), 발급자, 받는 쪽(client_id), 기한, nonce 를 확인하고 내용을 돌려줍니다."""
    header, claims, sig, signed = _jwt(id_token)
    _verify_sig(header, signed, sig, jwks)
    aud = claims.get("aud")
    auds = aud if isinstance(aud, list) else [aud]
    exp = claims.get("exp")
    if claims.get("iss") != CG_ISSUER or client_id not in auds or not isinstance(exp, (int, float)) \
            or exp < now - 60 or claims.get("nonce") != nonce or not claims.get("sub"):
        raise ConnectError("bad_token")
    return claims


def _oidc(http: Callable) -> dict:
    """OpenAI 의 OIDC 설정(jwks_uri, revocation_endpoint). 주소는 auth.openai.com 아래만 믿습니다."""
    status, conf = http("GET", CG_OIDC_URL)
    if status != 200 or not isinstance(conf, dict):
        raise ConnectError("unreachable" if status >= 500 else "error")
    out = {}
    for name in ("jwks_uri", "revocation_endpoint"):
        v = conf.get(name)
        if isinstance(v, str) and v.startswith(CG_ISSUER + "/"):
            out[name] = v
    return out


def _jwks(http: Callable) -> dict:
    uri = _oidc(http).get("jwks_uri")
    if not uri:
        raise ConnectError("error")
    status, keys = http("GET", uri)
    if status != 200 or not isinstance(keys, dict):
        raise ConnectError("unreachable" if status >= 500 else "error")
    return keys


# ---- 토큰 바꾸기, 갱신, 취소 (행정만 부름) ----

def _granted(tok: dict) -> list[str]:
    scope = tok.get("scope")
    if not isinstance(scope, str):
        scope = jwt_claims_unverified(str(tok.get("access_token") or "")).get("scope")
    if isinstance(scope, list):
        return [str(s) for s in scope]
    return scope.split() if isinstance(scope, str) else []


def chatgpt_exchange(data: dict, host_id: str, http: Callable = _http, now: float = 0.0) -> dict:
    """봉인에서 꺼낸 값으로 토큰을 받고 확인합니다. 기록(record)을 돌려줍니다. 실패하면 ConnectError.

    record: {"v", "host", "client", "refresh", "access", "exp", "model", "sub"} (access, exp 는 저장하지 않음)
    """
    import time as _time
    now = now or _time.time()
    code, verifier, nonce = data.get("code"), data.get("verifier"), data.get("nonce")
    redirect, client, host = data.get("redirect"), data.get("client"), data.get("host")
    if not all(isinstance(v, str) for v in (code, verifier, nonce, redirect, client, host)) \
            or not CODE_RE.fullmatch(code) or not CODE_RE.fullmatch(verifier) or not NONCE_RE.fullmatch(nonce) \
            or not REDIRECT_RE.fullmatch(redirect) or not CLIENT_RE.fullmatch(client) \
            or client == CG_DYNAMIC_CLIENT:
        raise ConnectError("bad_code")
    if host != host_id:
        raise ConnectError("bad_host")
    status, tok = http("POST", CG_TOKEN_URL, form={"grant_type": "authorization_code", "client_id": client,
                                                   "code": code, "code_verifier": verifier,
                                                   "redirect_uri": redirect, "resource": CG_RESOURCE})
    if status != 200 or not isinstance(tok, dict):
        raise ConnectError("unreachable" if status >= 500 else "exchange_refused")
    access, refresh, id_token = tok.get("access_token"), tok.get("refresh_token"), tok.get("id_token")
    if not all(isinstance(v, str) and TOKEN_RE.fullmatch(v) for v in (access, refresh, id_token)):
        raise ConnectError("error")
    if CG_PLAN_SCOPE not in _granted(tok):
        raise ConnectError("no_plan")          # 로그인만 하고 구독 사용은 허락하지 않음
    claims = verify_id_token(id_token, _jwks(http), client, nonce, now)
    life = tok.get("expires_in") if isinstance(tok.get("expires_in"), (int, float)) else 3600
    return {"v": 1, "host": host, "client": client, "refresh": refresh, "access": access,
            "exp": now + float(life), "model": "", "sub": str(claims.get("sub"))[:128]}


def chatgpt_refresh(record: dict, http: Callable = _http, now: float = 0.0) -> dict:
    """갱신 토큰으로 새 접근 토큰을 받습니다. 새 갱신 토큰이 오면 그것으로 바꿉니다. 새 record 를 돌려줍니다."""
    import time as _time
    now = now or _time.time()
    status, tok = http("POST", CG_TOKEN_URL, form={"grant_type": "refresh_token", "client_id": record["client"],
                                                   "refresh_token": record["refresh"],
                                                   "resource": CG_RESOURCE})
    if status == 200 and isinstance(tok, dict) and isinstance(tok.get("access_token"), str) \
            and TOKEN_RE.fullmatch(tok["access_token"]):
        new = dict(record, access=tok["access_token"])
        if isinstance(tok.get("refresh_token"), str) and TOKEN_RE.fullmatch(tok["refresh_token"]):
            new["refresh"] = tok["refresh_token"]
        life = tok.get("expires_in") if isinstance(tok.get("expires_in"), (int, float)) else 3600
        new["exp"] = now + float(life)
        return new
    err = tok.get("error") if isinstance(tok, dict) else None
    if status in (400, 401) and err in ("invalid_grant", "invalid_client", "unauthorized_client"):
        raise ConnectError("signin_expired")
    raise ConnectError("unreachable" if status >= 500 else "error")


def chatgpt_revoke(record: dict, http: Callable = _http) -> bool:
    """갱신 토큰을 취소합니다(연결 끊기). 확인되면 True. 안 되면 사람이 ChatGPT 설정에서 앱 연결을 끊으면 됩니다."""
    try:
        url = _oidc(http).get("revocation_endpoint")
        if not url or not record.get("refresh"):
            return False
        status, _ = http("POST", url, form={"token": record["refresh"], "token_type_hint": "refresh_token",
                                            "client_id": record.get("client", "")})
    except ConnectError:
        return False
    return status == 200


def chatgpt_models(access: str, http: Callable = _http) -> list[dict]:
    """이 계정이 쓸 수 있는 모델 (GET /v1/models 의 models[], visibility == list, 서버가 준 순서).

    [{"id": slug, "name": display_name}] 로 돌려줍니다. 화면에는 name 을, 요청에는 id 를 씁니다(OpenAI 문서).
    """
    status, data = http("GET", CG_API_BASE + "/models", None, access)
    if status in (401, 403):
        raise ConnectError("rejected")
    if status != 200 or not isinstance(data, dict):
        raise ConnectError("unreachable" if status >= 500 else "error")
    rows = data.get("models") if isinstance(data.get("models"), list) else data.get("data")
    out = []
    for m in rows if isinstance(rows, list) else []:
        if not isinstance(m, dict) or m.get("visibility", "list") != "list":
            continue
        out.append({"id": m.get("slug") or m.get("id"), "name": m.get("display_name") or m.get("name")})
    out = clean_models(out)
    if not out:
        raise ConnectError("no_models")
    return out


def openrouter_models(http: Callable = _http, key: str = "") -> list[dict]:
    """OpenRouter 에서 고를 수 있는 Claude 모델 (도구를 쓰는 것만). 목록은 누구나 볼 수 있는 주소입니다."""
    status, data = http("GET", MODELS_URL, None, key)
    if status != 200 or not isinstance(data, dict):
        raise ConnectError("unreachable" if status == 0 or status >= 500 else "error")
    out = []
    for m in data.get("data") if isinstance(data.get("data"), list) else []:
        if not isinstance(m, dict) or not isinstance(m.get("id"), str) or not m["id"].startswith("anthropic/claude-"):
            continue
        params = m.get("supported_parameters")
        if isinstance(params, list) and "tools" not in params:
            continue
        name = m.get("name") if isinstance(m.get("name"), str) else ""
        out.append({"id": m["id"], "name": name.split(": ", 1)[-1] if name.startswith("Anthropic: ") else name})
    out = clean_models(out)
    if not out:
        raise ConnectError("no_models")
    return out


MODELS_MAX = 30
_NAME_RE = re.compile(r"[^\x00-\x1f\x7f<>]{1,60}")


def clean_models(rows) -> list[dict]:
    """버스와 앱으로 내보내도 되는 모양만: id 는 MODEL_RE, 이름은 60자 안쪽(없으면 id), 같은 id 는 한 번, 30개까지."""
    out, seen = [], set()
    for m in rows if isinstance(rows, list) else []:
        if not isinstance(m, dict):
            continue
        mid, name = m.get("id"), m.get("name")
        if not isinstance(mid, str) or not MODEL_RE.fullmatch(mid) or mid in seen:
            continue
        name = name.strip() if isinstance(name, str) else ""
        seen.add(mid)
        out.append({"id": mid, "name": name if _NAME_RE.fullmatch(name or "") else mid})
        if len(out) >= MODELS_MAX:
            break
    return out


# 행정은 집 기기를 다루고 대화하는 일이라 가장 똑똑한 모델이 필요 없습니다. 고른 것이 없으면 목록에서 가볍고 빠른 것을
# 이 순서로 찾습니다 (OpenAI: GPT-6.1 Terra 가 빠르고 효율적인 쪽, GPT-6 Luna 가 가장 가벼운 쪽, 2026-12 문서).
LIGHT_HINTS = ("terra", "mini", "haiku", "luna", "flash", "lite", "nano", "fast")


def light_model(models: list[dict]) -> str:
    ids = [m["id"] for m in models]
    for hint in LIGHT_HINTS:
        for mid in ids:
            if hint in mid.lower():
                return mid
    return ids[0]


def pick_model(models: list[dict], wanted: str = "") -> str:
    """설정이나 앱에서 고른 모델이 목록에 있으면 그것, 아니면 목록에서 가볍고 빠른 것."""
    ids = [m["id"] for m in models]
    return wanted if wanted and wanted in ids else light_model(models)


class ChatGPTSession:
    """행정이 쥔 ChatGPT 연결. 접근 토큰을 필요할 때 갱신하고, 바뀐 갱신 토큰은 바로 저장합니다."""

    def __init__(self, record: dict, store=None, http: Callable = _http, now: Callable[[], float] = None):
        import threading
        import time as _time
        self.record = dict(record)
        self.store = store
        self._http = http
        self._now = now or _time.time
        self._lock = threading.Lock()          # 갱신 토큰은 바꿀 때마다 새것으로 교체되므로 한 번에 하나만

    @property
    def model(self) -> str:
        return self.record.get("model", "")

    @property
    def host(self) -> str:
        return self.record.get("host", "")

    @property
    def client(self) -> str:
        return self.record.get("client", "")

    def access_token(self) -> str:
        with self._lock:
            r = self.record
            if not r.get("access") or self._now() >= float(r.get("exp", 0)) - CG_REFRESH_EARLY_SEC:
                self.record = chatgpt_refresh(r, self._http, self._now())
                if self.store is not None and not self.store.save(self.record):
                    log.warning("could not save the renewed ChatGPT sign-in; sign in again after a restart")
            return self.record["access"]

    def invalidate(self) -> None:
        with self._lock:
            self.record = dict(self.record, access="", exp=0)


class ChatGPTStore:
    """행정이 ChatGPT 연결(host, client, refresh, model, sub)을 두는 곳. 맥미니는 행정만 읽는 파일, 데모는 맥 키체인."""

    KEEP = ("v", "host", "client", "refresh", "model", "sub", "models")

    def __init__(self, path: str = "", keychain: bool = False, run=subprocess.run):
        self.path, self.keychain, self._run = path, keychain, run

    def where(self) -> str:
        return "keychain" if self.keychain else ("file" if self.path else "memory")

    @classmethod
    def _valid(cls, rec) -> bool:
        return isinstance(rec, dict) and rec.get("v") == 1 \
            and isinstance(rec.get("host"), str) and HOST_ID_RE.fullmatch(rec["host"]) is not None \
            and isinstance(rec.get("client"), str) and CLIENT_RE.fullmatch(rec["client"]) is not None \
            and isinstance(rec.get("refresh"), str) and TOKEN_RE.fullmatch(rec["refresh"]) is not None \
            and isinstance(rec.get("model", ""), str)

    def _pack(self, rec: dict) -> str:
        packed = {k: rec.get(k, "") for k in self.KEEP}
        packed["models"] = clean_models(rec.get("models"))         # 고를 수 있는 모델 (비밀 아님)
        return json.dumps(packed, separators=(",", ":"))

    def load(self) -> dict:
        text = ""
        if self.keychain:
            from .apikey import keychain_get
            blob = keychain_get(self._run, account=CG_KEYCHAIN_ACCOUNT,
                                valid=lambda s: _STORE_RE.fullmatch(s) is not None)
            try:
                text = _unb64(blob).decode("utf-8") if blob else ""
            except (ValueError, UnicodeDecodeError):
                text = ""
        elif self.path:
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    text = f.read(16384)
            except OSError:
                return {}
        try:
            rec = json.loads(text) if text else None
        except ValueError:
            return {}
        if not self._valid(rec):
            return {}
        rec = dict(rec)
        rec["models"] = clean_models(rec.get("models"))
        return rec

    def save(self, rec: dict) -> bool:
        if not self._valid(rec):
            return False
        packed = self._pack(rec)
        if self.keychain:
            from .apikey import keychain_put
            # security -i 는 한 줄을 띄어쓰기로 나누므로 띄어쓰기 없는 base64url 로 넣습니다
            return keychain_put(_b64(packed.encode("utf-8")), self._run, account=CG_KEYCHAIN_ACCOUNT,
                                valid=lambda s: _STORE_RE.fullmatch(s) is not None)
        if not self.path:
            return False
        tmp = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.path) or ".", mode=0o700, exist_ok=True)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(packed + "\n")
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
            return True
        except OSError as e:
            log.warning("could not save the ChatGPT sign-in: %s", e.strerror or e)
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return False

    def forget(self) -> bool:
        if self.keychain:
            from .apikey import keychain_forget
            return keychain_forget(self._run, account=CG_KEYCHAIN_ACCOUNT)
        if not self.path:
            return False
        try:
            os.unlink(self.path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False
