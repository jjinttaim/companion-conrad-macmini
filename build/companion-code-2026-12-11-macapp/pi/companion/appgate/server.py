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
    POST /api/say          앱에 친 글을 행정 AI 에게 전합니다 (user.say)

이 서버가 버스에 내는 것은 POST /api/say 의 user.say 하나뿐입니다. 감사 설정을 바꾸거나 판사 칩에
명령하거나 끊긴 기기를 되살리는 길은 여기에도, 버스의 app 역할에도 없습니다.

바깥 인터넷에는 아무것도 요청하지 않습니다 (글꼴도 이 폴더 안의 파일).
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
import threading
import time
from typing import Optional

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .. import __version__ as COMPANION_VERSION
from ..bus import Bus
from ..config import Config
from ..messages import _LINES
from ..screen.feed import RESYNC
from ..screen.server import SECURITY_HEADERS, _sse
from .pairing import Pairing
from .recorder import AppFeed
from .store import RANGES, Store

log = logging.getLogger("companion.appgate")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
COOKIE = "companion_app"
KEEPALIVE_SEC = 15.0
SAY_MAX_BYTES = 4096
SAY_MAX_CHARS = 500
SAY_MIN_GAP_SEC = 0.5
APP_API_VERSION = 1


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


def create_app(cfg: Config, feed: AppFeed, store: Store, pairing: Pairing, bus: Bus) -> Starlette:
    last_say = {"t": -1e9}
    say_lock = threading.Lock()

    def session(request: Request) -> Optional[dict]:
        return pairing.check(request.cookies.get(COOKIE))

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
        """쓰는 요청은 같은 출처에서, 앱이 붙이는 머리말과 함께 온 것만 (다른 사이트가 몰래 보내는 것을 막음)."""
        if not same_origin(request) or request.headers.get("x-companion-app") != "1":
            return JSONResponse({"ok": False, "code": "other_origin"}, status_code=403)
        return None

    # ------------------------------------------------------------------
    async def index(request: Request) -> Response:
        return FileResponse(os.path.join(STATIC_DIR, "index.html"), media_type="text/html; charset=utf-8")

    async def hello(request: Request) -> Response:
        return JSONResponse({"product": "CompAnIon", "api": APP_API_VERSION, "version": COMPANION_VERSION,
                             "paired": session(request) is not None, "simulation": store.simulation,
                             "device_lang": cfg.executive.language})

    async def pair(request: Request) -> Response:
        bad = guard_post(request)
        if bad:
            return bad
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
        pairing.forget(request.cookies.get(COOKIE))
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(COOKIE, path="/")
        return resp

    async def state(request: Request) -> Response:
        sess = session(request)
        if sess is None:
            return denied()
        doc = feed.document()
        doc["live"] = store.live_samples(600)
        doc["health_now"] = store.health_now()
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
        try:
            sent = bus.publish("user.say", {"text": text})
        except Exception:
            log.exception("user.say publish failed")
            sent = False
        if not sent:
            return JSONResponse({"ok": False, "code": "hub_unreachable"}, status_code=503)
        return JSONResponse({"ok": True})

    routes = [
        Route("/", index),
        Route("/api/hello", hello),
        Route("/api/pair", pair, methods=["POST"]),
        Route("/api/unpair", unpair, methods=["POST"]),
        Route("/api/state", state),
        Route("/api/history", history),
        Route("/api/log", logs),
        Route("/api/stats", stats),
        Route("/api/lines", lines),
        Route("/api/events", events),
        Route("/api/say", say, methods=["POST"]),
        Mount("/static", StaticFiles(directory=STATIC_DIR), name="static"),
    ]
    app = Starlette(routes=routes)
    return _Guard(app, cfg.app.host)


class AppGate:
    """창구 하나: 기록, 연결 코드, 버스 구독, 웹 서버를 묶어 켜고 끕니다."""

    def __init__(self, cfg: Config, bus: Bus, port: Optional[int] = None, store: Optional[Store] = None,
                 pairing: Optional[Pairing] = None, host: Optional[str] = None):
        import uvicorn

        from .recorder import device_rows

        self.cfg, self.bus = cfg, bus
        data_dir = cfg.resolve(cfg.app.data_dir)
        self.store = store or Store(data_dir, device_rows(cfg), keep_days=cfg.app.keep_days,
                                    audit_alive_sec=max(180.0, 3 * float(cfg.audit.poll_interval_sec)))
        self.pairing = pairing or Pairing(data_dir)
        self.feed = AppFeed(cfg, bus, self.store)
        self.app = create_app(cfg, self.feed, self.store, self.pairing, bus)
        self.host = host or cfg.app.host or "127.0.0.1"
        self.port = cfg.app.port if port is None else port
        self._server = uvicorn.Server(uvicorn.Config(
            self.app, host=self.host, port=self.port, log_level="warning", access_log=False,
            timeout_graceful_shutdown=1))
        self._thread: Optional[threading.Thread] = None

    def start(self, wait_sec: float = 5.0) -> bool:
        self.feed.start()
        self._thread = threading.Thread(target=self._server.run, name="appgate-web", daemon=True)
        self._thread.start()
        deadline = time.monotonic() + wait_sec
        while time.monotonic() < deadline:
            if self._server.started:
                return True
            if not self._thread.is_alive():
                return False
            time.sleep(0.02)
        return False

    @property
    def bound_port(self) -> int:
        for server in getattr(self._server, "servers", []):
            for sock in server.sockets:
                return sock.getsockname()[1]
        return self.port

    def stop(self) -> None:
        self.feed.stop()
        self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=3)
