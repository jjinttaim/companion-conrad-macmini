"""맥 앱 창구의 웹 서버. 맥 앱의 창(WKWebView)과 보통 브라우저가 같은 화면을 엽니다.

    GET  /                 앱 화면 (static/index.html)
    GET  /static/...       글꼴, CSS, 자바스크립트
    GET  /api/hello        이 창구가 CompAnIon 인지, 이 앱이 이미 연결됐는지 (연결 전에도 됨)
    POST /api/pair         연결 코드로 이 앱을 연결합니다 (세션 쿠키를 받음)
    POST /api/unpair       이 앱의 연결을 끊습니다
    GET  /api/state        지금 상태 한 장과 최근 실시간 측정값
    GET  /api/history      대화 기록 (사람의 말, 대답, 행정이 한 일)
    GET  /api/log          사건 기록 (판사 칩, 감사, 행정, 허브)
    GET  /api/stats        그래프용 숫자 (?range=1h|24h|7d|30d&device=)
    GET  /api/lines        사건 코드를 사람 말로 바꾸는 표 (영어, 한국어)
    GET  /api/events       바뀔 때마다 밀어 주는 줄 (Server-Sent Events)
    GET  /api/speech       행정의 대답 하나를 이 컴퓨터 안에서 읽은 소리 (?n=대답 번호&style=F1, WAV). 아무 글이나는 안 됨
                           (?sample=1&lang=ko 는 목소리 고르기용 정해진 인사말). 모델이 없으면 503 (speech.py).
                           폰에서 말로 물은 것의 대답은 나오자마자 미리 읽어 둡니다 (AppGate._speak_ahead)
    POST /api/say          앱에 친 글을 행정 AI 에게 전합니다 (user.say)
    POST /api/ai/connect   OpenRouter 나 ChatGPT 로그인 주소를 만듭니다 (PKCE, 10분). 본문 {"via": "chatgpt"}
    GET  /ai/callback/{s}  OpenRouter 가 로그인 뒤 돌려보내는 곳 (같은 맥의 브라우저)
    GET  /ai/chatgpt/callback  ChatGPT(OpenAI) 가 로그인 뒤 돌려보내는 곳 (OpenAI 가 정한 고정 주소, state 는 쿼리)
    POST /api/ai/code      다른 맥에서 연 앱이 OpenRouter 코드나 ChatGPT 가 돌려보낸 주소를 붙여 넣는 곳
    POST /api/ai/forget    행정에게 받은 키(또는 ChatGPT 로그인)를 지우라고 전합니다

이 서버가 버스에 내는 것은 user.say 와 user.ai_connect 둘뿐입니다. user.ai_connect 는 행정만 열 수 있게
봉인한 상자이고(행정이 알린 공개키로 X25519 + ChaCha20-Poly1305), 이 서버는 OpenRouter 키도 ChatGPT 토큰도 보지 못합니다.
코드를 키로 바꾸고 확인하고 저장하는 일은 행정이 합니다. 감사 설정을 바꾸거나 판사 칩에 명령하거나
끊긴 기기를 되살리는 길은 여기에도, 버스의 app 역할에도 없습니다.

iPhone 앱용 창구(phone.enabled)는 같은 기록과 같은 연결 표를 쓰는 두 번째 서버입니다. 다른 점은 넷:
HTTPS 로만 받고(phone.py 의 인증서), 세션 열쇠는 쿠키 대신 Authorization: Bearer 머리말로 받고,
연결은 코드 대신 "코드로 서명한 값"으로 합니다. 화면 파일(/, /static)과 AI 연결(/api/ai, /ai)은 열지 않고
보기와 말하기용 /api 만 엽니다(대답 목소리 /api/speech 는 보기에 듭니다). 그래서 폰 쪽에서 내는 것은 user.say 하나뿐입니다.

바깥 인터넷에는 아무것도 요청하지 않습니다 (글꼴도 이 폴더 안의 파일). OpenRouter 와 ChatGPT 로그인 화면은
사람의 브라우저가 엽니다.
"""

from __future__ import annotations

import asyncio
import html
import ipaddress
import json
import logging
import os
import re
import secrets
import threading
import time
from typing import Optional

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .. import __version__ as COMPANION_VERSION
from .. import aiconnect
from ..bus import Bus
from ..config import Config
from ..messages import _LINES
from ..screen.feed import RESYNC
from ..screen.server import SECURITY_HEADERS, _sse
from . import phone as phone_tls
from .pairing import Pairing
from .recorder import AppFeed
from .speech import SAMPLES, STYLES, Speech
from .store import RANGES, Store

log = logging.getLogger("companion.appgate")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
COOKIE = "companion_app"
KEEPALIVE_SEC = 15.0
SAY_MAX_BYTES = 4096
SAY_MAX_CHARS = 500
SAY_MIN_GAP_SEC = 0.5
APP_API_VERSION = 1
AI_PENDING_MAX = 4                 # 동시에 열어 둘 수 있는 로그인 (오래된 것부터 버림)
AI_MIN_GAP_SEC = 1.0
STATE_RE = re.compile(r"[A-Za-z0-9_\-]{20,64}")

CALLBACK_WORDS = {      # {via} 는 OpenRouter 또는 ChatGPT (둘 다 모음으로 끝나 조사는 "가", "로")
    "en": {"title": "CompAnIon",
           "sent": ("Signed in to {via}", "The executive is checking the sign-in now. Close this tab and go back "
                    "to CompAnIon; Preferences shows the result in a few seconds."),
           "expired": ("This sign-in link has expired", "It was already used, or it is more than 10 minutes old. "
                       "Go back to CompAnIon and press Connect with {via} again."),
           "refused": ("{via} did not send a code", "The sign-in was cancelled or refused. Go back to "
                       "CompAnIon and try again."),
           "busy": ("The executive is not ready", "CompAnIon could not hand the code over. Check that the "
                    "services are running, then try again.")},
    "ko": {"title": "CompAnIon",
           "sent": ("{via} 로그인 완료", "행정이 지금 연결을 확인하고 있어요. 이 탭을 닫고 CompAnIon 으로 돌아가면 "
                    "몇 초 뒤 환경설정에 결과가 보여요."),
           "expired": ("이 로그인 링크는 끝났어요", "이미 썼거나 10분이 지났어요. CompAnIon 으로 돌아가 "
                       "{via} 로 연결을 다시 눌러 주세요."),
           "refused": ("{via} 가 코드를 보내지 않았어요", "로그인을 취소했거나 거절됐어요. CompAnIon 으로 "
                       "돌아가 다시 해 주세요."),
           "busy": ("행정이 아직 준비되지 않았어요", "코드를 넘기지 못했어요. 서비스가 켜져 있는지 확인하고 "
                    "다시 해 주세요.")},
}
VIA_NAMES = {"openrouter": "OpenRouter", "chatgpt": "ChatGPT"}


def host_allowed(host_header: str, bind_host: str) -> bool:
    """Host 머리말 검사 (DNS 리바인딩 방지). 이름으로 붙는 것은 localhost 와 .local 만 받습니다.

    같은 맥 전용(127.0.0.1)이면 127.0.0.1, localhost, ::1 만. 다른 맥도 받을 때(0.0.0.0)는 IP 주소와 .local 이름.
    남의 웹사이트가 자기 도메인 이름을 이 기기 주소로 바꿔치기해 들어오는 길을 막습니다.
    """
    host = (host_header or "").strip().lower()
    if host.startswith("["):                       # [::1]:8090
        host = host[1:].split("]", 1)[0]
    elif host.count(":") == 1:
        host = host.rsplit(":", 1)[0]
    if not host:
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    local_only = bind_host not in ("0.0.0.0", "::", "")
    if local_only:
        return host == "localhost" or (ip is not None and ip.is_loopback)
    if ip is not None:
        return True
    return host == "localhost" or (host.endswith(".local") and len(host) <= 253)


class _Guard:
    """모든 응답에 보안 머리말을 붙이고, 모르는 Host 이름은 받지 않는 층."""

    def __init__(self, app, bind_host: str):
        self.app, self.bind_host = app, bind_host

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        if not host_allowed(headers.get("host", ""), self.bind_host):
            await PlainTextResponse("Invalid host", status_code=400)(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                hs = list(message.get("headers", []))
                have = {k.lower() for k, _ in hs}
                for k, v in SECURITY_HEADERS.items():
                    if k.lower().encode() not in have:
                        hs.append((k.lower().encode(), v.encode()))
                if b"cache-control" not in have:
                    hs.append((b"cache-control", b"no-store"))
                message = dict(message, headers=hs)
            await send(message)

        await self.app(scope, receive, send_with_headers)


def _num(v: Optional[str]) -> Optional[float]:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def lines_table() -> dict:
    return {code: {"mood": mood, "en": en, "ko": ko} for code, (mood, en, ko) in _LINES.items()}


def _loopback_host(host_header: str) -> bool:
    host = (host_header or "").strip().lower()
    if host.startswith("["):
        host = host[1:].split("]", 1)[0]
    elif host.count(":") == 1:
        host = host.rsplit(":", 1)[0]
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _host_port(host_header: str, fallback: int) -> int:
    h = (host_header or "").strip()
    tail = h.rsplit("]", 1)[-1] if h.startswith("[") else h
    if ":" in tail:
        try:
            return int(tail.rsplit(":", 1)[1])
        except ValueError:
            pass
    return fallback


CALLBACK_STEPS = {     # 로그인 완료 탭에 보이는 세 단계 (끝난 것, 지금, 남은 것)
    "en": ("Signed in to {via}", "The executive checks it", "See the result in CompAnIon"),
    "ko": ("{via} 로그인", "행정이 확인하는 중", "CompAnIon 에서 결과 보기"),
}


def _face_svg() -> str:
    """앱의 캐릭터 얼굴(index.html 의 t-face 틀)을 그대로 가져옵니다. 한 곳에서만 그리도록."""
    try:
        with open(os.path.join(STATIC_DIR, "index.html"), "r", encoding="utf-8") as f:
            page = f.read()
    except OSError:
        return ""
    m = re.search(r'<template id="t-face">\s*(<svg.*?</svg>)\s*</template>', page, re.S)
    return m.group(1) if m else ""


FACE_SVG = _face_svg()
CHARACTER_NAME = {"en": "Ion", "ko": "이온"}           # 캐릭터 이름 (2026-12-12 팀 결정)


def callback_page(kind: str, lang: str, via: str = "openrouter") -> str:
    """브라우저 로그인 뒤 돌아오는 탭. 캐릭터 이온의 얼굴(왼눈 행정, 오른눈 감사, 입 사법)과 결과. 스크립트 없음."""
    lang = "ko" if lang == "ko" else "en"
    words = CALLBACK_WORDS[lang]
    name = VIA_NAMES.get(via, "OpenRouter")
    head, body = (part.replace("{via}", name) for part in words[kind])
    ok = kind == "sent"
    steps = ""
    if ok:
        items = zip(("done", "now", ""), CALLBACK_STEPS[lang])
        steps = "<ol class=\"callback-steps\">\n%s</ol>\n" % "".join(
            "<li%s><i aria-hidden=\"true\"></i>%s</li>\n" % (' class="%s"' % c if c else "", html.escape(t.replace("{via}", name)))
            for c, t in items)
    return ("<!doctype html>\n<html lang=\"%s\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<meta name=\"color-scheme\" content=\"dark\">\n<title>%s</title>\n"
            "<link rel=\"stylesheet\" href=\"/static/app.css\">\n</head>\n"
            "<body class=\"callback-page\">\n<div class=\"callback-wrap\">\n"
            "<figure class=\"callback-ion\">\n<div class=\"face-slot callback-face\" data-mood=\"%s\">%s</div>\n"
            "<figcaption>%s</figcaption>\n</figure>\n"
            "<main class=\"callback\">\n"
            "<p class=\"callback-brand\">CompAnIon</p>\n<h1 class=\"callback-%s\">%s</h1>\n<p>%s</p>\n%s"
            "</main>\n</div>\n</body>\n</html>\n") % (
        lang, html.escape(words["title"]), "calm" if ok else "alert", FACE_SVG, CHARACTER_NAME[lang],
        "ok" if ok else "warn", html.escape(head), html.escape(body), steps)


def create_app(cfg: Config, feed: AppFeed, store: Store, pairing: Pairing, bus: Bus,
               phone_fp: Optional[str] = None, bind_host: Optional[str] = None,
               last_say: Optional[dict] = None, say_lock: Optional[threading.Lock] = None,
               speech: Optional[Speech] = None) -> Starlette:
    """phone_fp 가 있으면 iPhone 용 창구(HTTPS, Bearer 열쇠, 코드로 서명한 연결)를 만듭니다. 그 값은 이 서버 인증서의 SHA-256."""
    last_say = {"t": -1e9} if last_say is None else last_say      # 맥 앱과 폰이 같은 속도 제한을 나눠 씀
    say_lock = say_lock or threading.Lock()
    ai_pending: dict = {}             # state -> {"via", "verifier", "t"} (+ ChatGPT: nonce, redirect, client, host)
    ai_lock = threading.Lock()
    last_ai = {"t": -1e9}
    is_phone = phone_fp is not None

    def token_of(request: Request) -> Optional[str]:
        if is_phone:
            return phone_tls.bearer(request.headers.get("authorization"))
        return request.cookies.get(COOKIE)

    def session(request: Request) -> Optional[dict]:
        return pairing.check(token_of(request))

    def denied() -> JSONResponse:
        return JSONResponse({"ok": False, "code": "not_paired"}, status_code=401)

    def same_origin(request: Request) -> bool:
        origin = request.headers.get("origin")
        return origin is None or origin.split("://", 1)[-1] == request.headers.get("host", "")

    async def read_json(request: Request, limit: int = SAY_MAX_BYTES) -> Optional[dict]:
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return None
        try:
            if int(request.headers.get("content-length", "0")) > limit:
                return None
        except ValueError:
            return None
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > limit:
                return None
        try:
            data = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def guard_post(request: Request) -> Optional[JSONResponse]:
        """쓰는 요청은 같은 출처에서, 앱이 붙이는 머리말과 함께 온 것만 (다른 사이트가 몰래 보내는 것을 막음).

        폰 창구는 브라우저가 아니라 앱이 직접 부르고 열쇠를 쿠키가 아닌 머리말로 보냅니다. 브라우저는 다른 사이트를 위해
        Authorization 머리말을 붙여 주지 않으므로 몰래 보내기가 성립하지 않습니다. 그래도 출처 머리말이 붙어 온 요청은 거절합니다.
        """
        if is_phone:
            if request.headers.get("origin") is not None or request.headers.get("x-companion-app") != "1":
                return JSONResponse({"ok": False, "code": "other_origin"}, status_code=403)
            return None
        if not same_origin(request) or request.headers.get("x-companion-app") != "1":
            return JSONResponse({"ok": False, "code": "other_origin"}, status_code=403)
        return None

    # ------------------------------------------------------------------
    async def index(request: Request) -> Response:
        return FileResponse(os.path.join(STATIC_DIR, "index.html"), media_type="text/html; charset=utf-8")

    async def hello(request: Request) -> Response:
        doc = {"product": "CompAnIon", "api": APP_API_VERSION, "version": COMPANION_VERSION,
               "paired": session(request) is not None, "simulation": store.simulation,
               "device_lang": cfg.executive.language}
        if is_phone:
            doc["pair"] = phone_tls.PROOF_LABEL
        return JSONResponse(doc)

    async def pair_phone(request: Request) -> Response:
        data = await read_json(request, 1024)
        if data is None or not phone_tls.valid_nonce(data.get("nonce")) or not phone_tls.valid_proof(data.get("proof")):
            return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
        result, token, server_proof = pairing.pair_bound(data["nonce"], data["proof"], phone_fp, str(data.get("name", "")))
        if result == "too_many_tries":
            return JSONResponse({"ok": False, "code": result, "retry_after": round(pairing.retry_after())},
                                status_code=429)
        if result != "ok":
            return JSONResponse({"ok": False, "code": result}, status_code=403)
        return JSONResponse({"ok": True, "token": token, "server_proof": server_proof})

    async def pair(request: Request) -> Response:
        bad = guard_post(request)
        if bad:
            return bad
        if is_phone:
            return await pair_phone(request)
        data = await read_json(request, 1024)
        if data is None or not isinstance(data.get("code"), str):
            return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
        result, token = pairing.pair(data["code"], str(data.get("name", "")))
        if result == "too_many_tries":
            return JSONResponse({"ok": False, "code": result, "retry_after": round(pairing.retry_after())},
                                status_code=429)
        if result != "ok":
            return JSONResponse({"ok": False, "code": result}, status_code=403)
        resp = JSONResponse({"ok": True})
        resp.set_cookie(COOKIE, token, max_age=365 * 86400, httponly=True, samesite="strict", path="/")
        return resp

    async def unpair(request: Request) -> Response:
        bad = guard_post(request)
        if bad:
            return bad
        pairing.forget(token_of(request))
        resp = JSONResponse({"ok": True})
        if not is_phone:
            resp.delete_cookie(COOKIE, path="/")
        return resp

    async def state(request: Request) -> Response:
        sess = session(request)
        if sess is None:
            return denied()
        doc = feed.document()
        doc["live"] = store.live_samples(600)
        doc["health_now"] = store.health_now()
        doc["ai"] = feed.ai_part()
        doc["speech"] = speech.info() if speech is not None else {"ready": False, "state": "off"}
        doc["session"] = {"name": sess.get("name", ""), "since": sess.get("created")}
        doc["server_time"] = round(time.time(), 3)
        return JSONResponse(doc)

    async def history(request: Request) -> Response:
        if session(request) is None:
            return denied()
        q = request.query_params
        try:
            limit = int(q.get("limit", "100"))
        except ValueError:
            limit = 100
        return JSONResponse(store.history(_num(q.get("before")), limit, q.get("via", "")[:16], q.get("q", "")[:80]))

    async def logs(request: Request) -> Response:
        if session(request) is None:
            return denied()
        q = request.query_params
        try:
            limit = int(q.get("limit", "200"))
        except ValueError:
            limit = 200
        return JSONResponse(store.log_items(_num(q.get("before")), limit, q.get("branch", "")[:8],
                                            q.get("device", "")[:15], q.get("important") == "1"))

    async def stats(request: Request) -> Response:
        if session(request) is None:
            return denied()
        rng = request.query_params.get("range", "24h")
        if rng not in RANGES:
            return JSONResponse({"ok": False, "code": "bad_range"}, status_code=400)
        device = request.query_params.get("device", "")
        if device and device not in cfg.device_names:
            return JSONResponse({"ok": False, "code": "unknown_device"}, status_code=400)
        return JSONResponse(store.stats(rng, device))

    async def lines(request: Request) -> Response:
        return JSONResponse(lines_table())

    async def events(request: Request) -> Response:
        if session(request) is None:
            return denied()
        client = feed.open(asyncio.get_running_loop())

        async def stream():
            try:
                yield "retry: 2000\n\n"
                for ev, data in feed.parts():
                    yield _sse(ev, data)
                while True:
                    try:
                        ev, data = await asyncio.wait_for(client.queue.get(), timeout=KEEPALIVE_SEC)
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
                        continue
                    if ev == RESYNC:
                        yield _sse("resync", {})
                        for ev2, data2 in feed.parts():
                            yield _sse(ev2, data2)
                        continue
                    yield _sse(ev, data)
            finally:
                feed.close(client)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    async def speech_audio(request: Request) -> Response:
        """대답 하나를 소리로. 기록에 있는 행정의 대답(kind=reply)만, 또는 정해진 인사말만 읽습니다."""
        if session(request) is None:
            return denied()
        q = request.query_params
        style = q.get("style", "")
        if style and style not in STYLES:
            return JSONResponse({"ok": False, "code": "bad_style"}, status_code=400)
        if q.get("sample") == "1":
            text = SAMPLES["ko" if q.get("lang") == "ko" else "en"]
        else:
            try:
                n = int(q.get("n", ""))
            except ValueError:
                return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
            rec = store.talk_item(n)
            if rec is None or rec.get("kind") != "reply" or not rec.get("text"):
                return JSONResponse({"ok": False, "code": "not_found"}, status_code=404)
            text = rec["text"]
        if speech is None or not speech.info()["ready"]:
            state = speech.info()["state"] if speech is not None else "off"
            return JSONResponse({"ok": False, "code": "speech_unavailable", "state": state}, status_code=503)
        try:
            data = await asyncio.to_thread(speech.wav, text, style)
        except Exception:
            log.exception("speech failed")
            data = None
        if not data:
            return JSONResponse({"ok": False, "code": "speech_unavailable", "state": speech.info()["state"]},
                                status_code=503)
        return Response(data, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    async def say(request: Request) -> Response:
        if session(request) is None:
            return denied()
        bad = guard_post(request)
        if bad:
            return bad
        if not cfg.app.allow_text_input:
            return JSONResponse({"ok": False, "code": "text_input_off"}, status_code=403)
        data = await read_json(request)
        if data is None:
            return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            return JSONResponse({"ok": False, "code": "empty"}, status_code=400)
        text = " ".join(text.split())[:SAY_MAX_CHARS]
        with say_lock:
            now = time.monotonic()
            if now - last_say["t"] < SAY_MIN_GAP_SEC:
                return JSONResponse({"ok": False, "code": "too_fast"}, status_code=429)
            last_say["t"] = now
        message = {"text": text}
        if is_phone:
            # 폰에서 왔다는 것과 말로 했는지 글로 쳤는지는 기록의 '어디서' 칸에만 쓰입니다 (행정은 text 만 읽음)
            message["client"] = "phone"
            message["how"] = "voice" if data.get("how") == "voice" else "text"
        try:
            sent = bus.publish("user.say", message)
        except Exception:
            log.exception("user.say publish failed")
            sent = False
        if not sent:
            return JSONResponse({"ok": False, "code": "hub_unreachable"}, status_code=503)
        return JSONResponse({"ok": True})

    # ---- AI 연결 (OpenRouter, ChatGPT) ----
    def ai_refuse() -> Optional[JSONResponse]:
        if not cfg.app.allow_ai_connect:
            return JSONResponse({"ok": False, "code": "ai_connect_off"}, status_code=403)
        if not aiconnect.crypto_available():
            return JSONResponse({"ok": False, "code": "crypto_missing"}, status_code=503)
        if not feed.keybox:
            return JSONResponse({"ok": False, "code": "exec_not_ready"}, status_code=503)
        return None

    def ai_peek(state: str, via: str) -> Optional[dict]:
        with ai_lock:
            item = ai_pending.get(state)
        if item is None or item["via"] != via or time.monotonic() - item["t"] > aiconnect.CODE_TTL_SEC:
            return None
        return item

    def ai_take(state: str, via: str = "openrouter") -> Optional[dict]:
        """state 로 기다리던 로그인을 꺼냅니다(한 번만). 10분이 지났거나 다른 길의 것이면 None."""
        with ai_lock:
            item = ai_pending.get(state)
            if item is None or item["via"] != via:
                return None
            ai_pending.pop(state, None)
        if time.monotonic() - item["t"] > aiconnect.CODE_TTL_SEC:
            return None
        return item

    def chatgpt_bundle(item: dict, code: str, client: str) -> dict:
        return {"via": "chatgpt", "code": code, "verifier": item["verifier"], "nonce": item["nonce"],
                "redirect": item["redirect"], "client": client, "host": item["host"]}

    def ai_hand_over(data: dict) -> bool:
        """행정만 열 수 있게 봉인해 버스에 냅니다."""
        box = feed.keybox
        if not box:
            return False
        try:
            sealed = aiconnect.seal(box, data)
        except (ValueError, ImportError):
            return False
        try:
            return bool(bus.publish("user.ai_connect", {"sealed": sealed}))
        except Exception:
            log.exception("user.ai_connect publish failed")
            return False

    def ai_page_lang(request: Request) -> str:
        accept = request.headers.get("accept-language", "").strip().lower()
        if accept:
            return "ko" if accept.startswith("ko") else "en"
        return "ko" if cfg.executive.language == "ko" else "en"

    async def ai_connect(request: Request) -> Response:
        if session(request) is None:
            return denied()
        bad = guard_post(request) or ai_refuse()
        if bad:
            return bad
        data = await read_json(request, 512)
        via = data.get("via") if isinstance(data, dict) and data.get("via") in VIA_NAMES else "openrouter"
        reg = dict(feed.chatgpt)
        if via == "chatgpt" and not aiconnect.HOST_ID_RE.fullmatch(reg.get("host", "")):
            return JSONResponse({"ok": False, "code": "exec_not_ready"}, status_code=503)
        with ai_lock:
            now = time.monotonic()
            if now - last_ai["t"] < AI_MIN_GAP_SEC:
                return JSONResponse({"ok": False, "code": "too_fast"}, status_code=429)
            last_ai["t"] = now
            for old in [k for k, v in ai_pending.items() if now - v["t"] > aiconnect.CODE_TTL_SEC]:
                ai_pending.pop(old, None)
            while len(ai_pending) >= AI_PENDING_MAX:
                ai_pending.pop(min(ai_pending, key=lambda k: ai_pending[k]["t"]))
            state = secrets.token_urlsafe(24)
            verifier, challenge = aiconnect.pkce_pair()
            ai_pending[state] = {"via": via, "verifier": verifier, "t": now}
        host = request.headers.get("host", "")
        if via == "chatgpt":
            # OpenAI 는 http://127.0.0.1:{포트}/ai/chatgpt/callback 만 받습니다. 같은 맥이면 브라우저가 이 창구로
            # 바로 돌아오고, 다른 맥이면 그 맥의 127.0.0.1 에는 아무도 없어 사람이 주소를 붙여 넣습니다.
            loop = _loopback_host(host)
            redirect = aiconnect.chatgpt_redirect(_host_port(host, cfg.app.port) if loop else cfg.app.port)
            client = reg.get("client", "") if aiconnect.CLIENT_RE.fullmatch(reg.get("client", "")) else ""
            nonce = secrets.token_urlsafe(24)
            with ai_lock:
                ai_pending[state].update(nonce=nonce, redirect=redirect, client=client, host=reg["host"])
            url = aiconnect.chatgpt_auth_url(challenge, state, nonce, redirect, reg["host"], client)
            return JSONResponse({"ok": True, "via": via, "url": url, "mode": "callback" if loop else "paste",
                                 "state": state, "expires_in": aiconnect.CODE_TTL_SEC})
        if _loopback_host(host):
            # 같은 맥의 브라우저가 로그인 뒤 이 창구로 바로 돌아옵니다 (OpenRouter 는 localhost 를 받음)
            port = _host_port(host, cfg.app.port)
            url = aiconnect.auth_url(challenge, "http://localhost:%d/ai/callback/%s" % (port, state))
            mode = "callback"
        else:
            # 다른 맥에서 연 앱: OpenRouter 가 보여 주는 코드를 앱에 붙여 넣습니다
            url = aiconnect.auth_url(challenge)
            mode = "code"
        return JSONResponse({"ok": True, "via": via, "url": url, "mode": mode, "state": state,
                             "expires_in": aiconnect.CODE_TTL_SEC})

    async def ai_callback(request: Request) -> Response:
        lang = ai_page_lang(request)
        state = request.path_params.get("state", "")
        code = request.query_params.get("code", "")
        if not STATE_RE.fullmatch(state):
            return HTMLResponse(callback_page("expired", lang), status_code=400)
        item = ai_take(state)
        if item is None:
            return HTMLResponse(callback_page("expired", lang), status_code=410)
        if not aiconnect.CODE_RE.fullmatch(code):
            return HTMLResponse(callback_page("refused", lang), status_code=400)
        if ai_refuse() is not None or not ai_hand_over({"code": code, "verifier": item["verifier"]}):
            return HTMLResponse(callback_page("busy", lang), status_code=503)
        return HTMLResponse(callback_page("sent", lang))

    async def chatgpt_callback(request: Request) -> Response:
        lang = ai_page_lang(request)
        state = request.query_params.get("state", "")
        if not STATE_RE.fullmatch(state):
            return HTMLResponse(callback_page("expired", lang, "chatgpt"), status_code=400)
        item = ai_take(state, "chatgpt")
        if item is None:
            return HTMLResponse(callback_page("expired", lang, "chatgpt"), status_code=410)
        try:
            code, client = aiconnect.parse_callback(dict(request.query_params), state, item["client"])
        except aiconnect.ConnectError:
            return HTMLResponse(callback_page("refused", lang, "chatgpt"), status_code=400)
        if ai_refuse() is not None or not ai_hand_over(chatgpt_bundle(item, code, client)):
            return HTMLResponse(callback_page("busy", lang, "chatgpt"), status_code=503)
        return HTMLResponse(callback_page("sent", lang, "chatgpt"))

    async def ai_code(request: Request) -> Response:
        if session(request) is None:
            return denied()
        bad = guard_post(request) or ai_refuse()
        if bad:
            return bad
        data = await read_json(request, 10240)
        if data is None or not isinstance(data.get("code"), str) or not isinstance(data.get("state"), str):
            return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
        code, state = data["code"].strip(), data["state"]
        if not STATE_RE.fullmatch(state):
            return JSONResponse({"ok": False, "code": "expired"}, status_code=410)
        if ai_peek(state, "chatgpt") is not None:
            # ChatGPT: 브라우저 주소창의 주소를 통째로 붙여 넣음. 틀리게 붙여 넣으면 기다리던 로그인은 그대로 둠
            try:
                params = aiconnect.parse_pasted(code)
                code, client = aiconnect.parse_callback(params, state, ai_peek(state, "chatgpt")["client"])
            except (aiconnect.ConnectError, TypeError) as e:
                return JSONResponse({"ok": False, "code": getattr(e, "code", "bad_code")}, status_code=400)
            item = ai_take(state, "chatgpt")
            if item is None:
                return JSONResponse({"ok": False, "code": "expired"}, status_code=410)
            if not ai_hand_over(chatgpt_bundle(item, code, client)):
                return JSONResponse({"ok": False, "code": "hub_unreachable"}, status_code=503)
            return JSONResponse({"ok": True})
        if ai_peek(state, "openrouter") is None:
            return JSONResponse({"ok": False, "code": "expired"}, status_code=410)
        if not aiconnect.CODE_RE.fullmatch(code):
            return JSONResponse({"ok": False, "code": "bad_code"}, status_code=400)
        item = ai_take(state)
        if item is None:
            return JSONResponse({"ok": False, "code": "expired"}, status_code=410)
        if not ai_hand_over({"code": code, "verifier": item["verifier"]}):
            return JSONResponse({"ok": False, "code": "hub_unreachable"}, status_code=503)
        return JSONResponse({"ok": True})

    async def ai_forget(request: Request) -> Response:
        if session(request) is None:
            return denied()
        bad = guard_post(request) or ai_refuse()
        if bad:
            return bad
        if not ai_hand_over({"forget": True}):
            return JSONResponse({"ok": False, "code": "hub_unreachable"}, status_code=503)
        return JSONResponse({"ok": True})

    async def ai_model(request: Request) -> Response:
        """앱에서 모델 고르기. 행정이 알린 목록에 있는 것만 받고, 다른 AI 명령처럼 봉인해 행정에게 넘깁니다."""
        if session(request) is None:
            return denied()
        bad = guard_post(request) or ai_refuse()
        if bad:
            return bad
        data = await read_json(request, 512)
        mid = data.get("model") if isinstance(data, dict) else None
        if not isinstance(mid, str) or not aiconnect.MODEL_RE.fullmatch(mid):
            return JSONResponse({"ok": False, "code": "bad_request"}, status_code=400)
        if mid not in [m["id"] for m in feed.ai_part().get("models", [])]:
            return JSONResponse({"ok": False, "code": "unknown_model"}, status_code=400)
        if not ai_hand_over({"model": mid}):
            return JSONResponse({"ok": False, "code": "hub_unreachable"}, status_code=503)
        return JSONResponse({"ok": True})

    async def phone_root(request: Request) -> Response:
        return JSONResponse({"product": "CompAnIon", "api": APP_API_VERSION})

    routes = [
        Route("/", phone_root if is_phone else index),
        Route("/api/hello", hello),
        Route("/api/pair", pair, methods=["POST"]),
        Route("/api/unpair", unpair, methods=["POST"]),
        Route("/api/state", state),
        Route("/api/history", history),
        Route("/api/log", logs),
        Route("/api/stats", stats),
        Route("/api/lines", lines),
        Route("/api/events", events),
        Route("/api/speech", speech_audio),
        Route("/api/say", say, methods=["POST"]),
    ]
    if not is_phone:
        # AI 연결과 화면 파일은 맥 앱 창구에만 (폰 창구는 보기와 말하기만)
        routes += [
            Route("/api/ai/connect", ai_connect, methods=["POST"]),
            Route("/ai/callback/{state}", ai_callback),
            Route(aiconnect.CG_CALLBACK_PATH, chatgpt_callback),
            Route("/api/ai/code", ai_code, methods=["POST"]),
            Route("/api/ai/forget", ai_forget, methods=["POST"]),
            Route("/api/ai/model", ai_model, methods=["POST"]),
            Mount("/static", StaticFiles(directory=STATIC_DIR), name="static"),
        ]
    app = Starlette(routes=routes)
    return _Guard(app, bind_host if bind_host is not None else cfg.app.host)


VOICE_REPLY_WAIT = 120.0     # 폰에서 말로 물은 뒤 이 안에 온 첫 대답만 미리 읽음 (초)


class AppGate:
    """창구 하나: 기록, 연결 코드, 버스 구독, 웹 서버를 묶어 켜고 끕니다."""

    def __init__(self, cfg: Config, bus: Bus, port: Optional[int] = None, store: Optional[Store] = None,
                 pairing: Optional[Pairing] = None, host: Optional[str] = None, phone_port: Optional[int] = None):
        import uvicorn

        from .recorder import device_rows

        self.cfg, self.bus = cfg, bus
        data_dir = cfg.resolve(cfg.app.data_dir)
        self.store = store or Store(data_dir, device_rows(cfg), keep_days=cfg.app.keep_days,
                                    audit_alive_sec=max(180.0, 3 * float(cfg.audit.poll_interval_sec)))
        self.pairing = pairing or Pairing(data_dir)
        self.feed = AppFeed(cfg, bus, self.store)
        self._last_say, self._say_lock = {"t": -1e9}, threading.Lock()
        self.speech = Speech.from_config(cfg)      # 맥 앱 창구와 폰 창구가 같은 목소리(모델 한 벌)를 씀
        self.app = create_app(cfg, self.feed, self.store, self.pairing, bus,
                              last_say=self._last_say, say_lock=self._say_lock, speech=self.speech)
        self.host = host or cfg.app.host or "127.0.0.1"
        self.port = cfg.app.port if port is None else port
        self._server = uvicorn.Server(uvicorn.Config(
            self.app, host=self.host, port=self.port, log_level="warning", access_log=False,
            timeout_graceful_shutdown=1))
        self._thread: Optional[threading.Thread] = None
        # iPhone 창구 (phone.enabled). 같은 기록, 같은 연결 표, 같은 말하기 속도 제한
        self.phone_server: Optional[object] = None
        self.phone_fp = ""
        self.phone_host, self.phone_port = cfg.phone.host, cfg.phone.port if phone_port is None else phone_port
        self._phone_thread: Optional[threading.Thread] = None
        if cfg.phone.enabled or phone_port is not None:
            cert_dir = cfg.resolve(cfg.phone.cert_dir) if cfg.phone.cert_dir else os.path.join(data_dir, "tls")
            cert, key, self.phone_fp = phone_tls.ensure_cert(cert_dir)
            phone_app = create_app(cfg, self.feed, self.store, self.pairing, bus, phone_fp=self.phone_fp,
                                   bind_host=self.phone_host, last_say=self._last_say, say_lock=self._say_lock,
                                   speech=self.speech)
            self.phone_server = uvicorn.Server(uvicorn.Config(
                phone_app, host=self.phone_host, port=self.phone_port, log_level="warning", access_log=False,
                timeout_graceful_shutdown=1, ssl_certfile=cert, ssl_keyfile=key))
        self._voice_asked = 0.0                  # 폰에서 말로 물은 때 (time.monotonic, 대답이 오면 0)
        self.store.listeners.append(self._speak_ahead)

    def _speak_ahead(self, event: str, rec: dict) -> None:
        """폰에서 말로 물었으면 그 뒤 첫 대답을 맥미니가 미리 읽어 둡니다. 폰이 대답 목소리를 기다리지 않게.

        폰은 말로 물은 것의 대답만 소리로 읽으므로 다른 대답(데모 장면, 맥 앱, 홀로그램)은 미리 읽지 않습니다.
        아무도 듣지 않을 소리를 만드느라 CPU 를 쓰면 창구가 느려집니다 (12/12 CI: 데모 장면을 읽느라 폰 요청이 끊김).
        """
        if event != "talk" or self.phone_server is None:
            return
        kind, via = rec.get("kind"), rec.get("via")
        if kind == "said" and via in ("voice", "phone"):
            self._voice_asked = time.monotonic() if via == "voice" else 0.0
        elif kind == "reply" and rec.get("text") and self._voice_asked:
            fresh = time.monotonic() - self._voice_asked < VOICE_REPLY_WAIT
            self._voice_asked = 0.0
            if fresh:
                self.speech.prefetch(rec["text"])

    def start(self, wait_sec: float = 5.0) -> bool:
        self.feed.start()
        self.speech.warm()
        self._thread = threading.Thread(target=self._server.run, name="appgate-web", daemon=True)
        self._thread.start()
        if not self._wait(self._server, self._thread, wait_sec):
            return False
        if self.phone_server is not None:
            self._phone_thread = threading.Thread(target=self.phone_server.run, name="appgate-phone", daemon=True)
            self._phone_thread.start()
            if not self._wait(self.phone_server, self._phone_thread, wait_sec):
                # 폰 창구만 못 열면 맥 앱 창구는 그대로 둡니다 (알리는 것은 부르는 쪽)
                log.warning("phone gateway could not open port %s", self.phone_port)
                self.phone_server = None
        return True

    @staticmethod
    def _wait(server, thread: threading.Thread, wait_sec: float) -> bool:
        deadline = time.monotonic() + wait_sec
        while time.monotonic() < deadline:
            if server.started:
                return True
            if not thread.is_alive():
                return False
            time.sleep(0.02)
        return False

    @property
    def bound_port(self) -> int:
        return self._port_of(self._server, self.port)

    @property
    def phone_bound_port(self) -> int:
        return self._port_of(self.phone_server, self.phone_port) if self.phone_server is not None else 0

    @staticmethod
    def _port_of(server, default: int) -> int:
        for srv in getattr(server, "servers", []) or []:
            for sock in srv.sockets:
                return sock.getsockname()[1]
        return default

    def stop(self) -> None:
        if self._speak_ahead in self.store.listeners:
            self.store.listeners.remove(self._speak_ahead)
        self.feed.stop()
        self._server.should_exit = True
        if self.phone_server is not None:
            self.phone_server.should_exit = True
        for t in (self._thread, self._phone_thread):
            if t is not None:
                t.join(timeout=3)
