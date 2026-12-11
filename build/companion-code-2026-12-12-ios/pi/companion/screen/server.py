"""화면 웹 서버. Pi 의 브라우저(키오스크)가 이 서버에 붙어 얼굴과 삼권 상태를 그립니다.

    GET  /            화면 한 장 (static/index.html)
    GET  /events      상태가 바뀔 때마다 밀어 주는 줄 (Server-Sent Events)
    POST /say         화면에서 친 글을 행정 AI 에게 전달 (같은 기기의 브라우저에서만, 설정으로 끌 수 있음)
    GET  /api/state   화면이 아는 것 전부 (디버그용)
    GET  /static/...  글꼴, CSS, 자바스크립트

바깥 인터넷에는 아무것도 요청하지 않습니다 (글꼴도 이 폴더 안의 파일을 씁니다).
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
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from ..bus import Bus
from ..config import Config
from .feed import RESYNC, ScreenFeed

log = logging.getLogger("companion.screen")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
KEEPALIVE_SEC = 15.0
SAY_MAX_BYTES = 4096
SAY_MAX_CHARS = 500
SAY_MIN_GAP_SEC = 0.5

# 이 페이지가 불러올 수 있는 것은 자기 자신의 파일뿐입니다 (끼워 넣은 글이 스크립트로 돌 수 없게).
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"


def _is_loopback(host: Optional[str]) -> bool:
    try:
        return ipaddress.ip_address(host or "").is_loopback
    except ValueError:
        return False


class _Headers:
    """모든 응답에 보안 머리말을 붙이는 얇은 층."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                have = {k.lower() for k, _ in headers}
                for k, v in SECURITY_HEADERS.items():
                    if k.lower().encode() not in have:
                        headers.append((k.lower().encode(), v.encode()))
                if b"cache-control" not in have:
                    headers.append((b"cache-control", b"no-store"))
                message = dict(message, headers=headers)
            await send(message)

        await self.app(scope, receive, send_with_headers)


def allowed_hosts(cfg: Config) -> list[str]:
    """받아 줄 Host 머리말. 같은 기기 전용일 때는 그 이름들만 받습니다 (DNS 리바인딩 방지)."""
    host = cfg.screen.host
    if host in ("0.0.0.0", "::", ""):
        return ["*"]
    return sorted({"127.0.0.1", "localhost", host})


def create_app(cfg: Config, feed: ScreenFeed, bus: Bus) -> Starlette:
    last_say = {"t": -1e9}
    say_lock = threading.Lock()

    async def index(request: Request) -> Response:
        return FileResponse(os.path.join(STATIC_DIR, "index.html"), media_type="text/html; charset=utf-8")

    async def events(request: Request) -> Response:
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
                        for ev2, data2 in feed.parts():
                            yield _sse(ev2, data2)
                        continue
                    yield _sse(ev, data)
            finally:
                feed.close(client)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    async def say(request: Request) -> Response:
        if not cfg.screen.allow_text_input:
            return JSONResponse({"ok": False, "code": "text_input_off"}, status_code=403)
        if not _is_loopback(request.client.host if request.client else None):
            return JSONResponse({"ok": False, "code": "local_only"}, status_code=403)
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return JSONResponse({"ok": False, "code": "json_only"}, status_code=415)
        origin = request.headers.get("origin")
        if origin is not None and origin.split("://", 1)[-1] != request.headers.get("host", ""):
            return JSONResponse({"ok": False, "code": "other_origin"}, status_code=403)
        try:
            declared = int(request.headers.get("content-length", "0"))
        except ValueError:
            declared = SAY_MAX_BYTES + 1
        if declared > SAY_MAX_BYTES:
            return JSONResponse({"ok": False, "code": "too_long"}, status_code=413)
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > SAY_MAX_BYTES:
                return JSONResponse({"ok": False, "code": "too_long"}, status_code=413)
        try:
            text = json.loads(body.decode("utf-8")).get("text")
        except (ValueError, AttributeError, UnicodeDecodeError):
            return JSONResponse({"ok": False, "code": "bad_json"}, status_code=400)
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

    async def state(request: Request) -> Response:
        return JSONResponse(feed.document())

    routes = [
        Route("/", index),
        Route("/events", events),
        Route("/say", say, methods=["POST"]),
        Route("/api/state", state),
        Mount("/static", StaticFiles(directory=STATIC_DIR), name="static"),
    ]
    middleware = [
        Middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts(cfg)),
        Middleware(_Headers),
    ]
    return Starlette(routes=routes, middleware=middleware)


class ScreenServer:
    """화면 서버를 켜고 끕니다. run() 은 끝날 때까지 돌고, start() 는 뒤에서 돌립니다."""

    def __init__(self, cfg: Config, bus: Bus, port: Optional[int] = None):
        import uvicorn

        self.cfg, self.bus = cfg, bus
        self.feed = ScreenFeed(cfg, bus)
        self.app = create_app(cfg, self.feed, bus)
        self.port = cfg.screen.port if port is None else port
        self._server = uvicorn.Server(uvicorn.Config(
            self.app, host=cfg.screen.host or "127.0.0.1", port=self.port, log_level="warning",
            access_log=False, timeout_graceful_shutdown=1))
        self._thread: Optional[threading.Thread] = None

    def run(self) -> None:
        self.feed.start()
        self._server.run()

    def start(self, wait_sec: float = 5.0) -> bool:
        self.feed.start()
        self._thread = threading.Thread(target=self._server.run, name="screen-web", daemon=True)
        self._thread.start()
        deadline = time.monotonic() + wait_sec
        while time.monotonic() < deadline:
            if self._server.started:
                return True
            if not self._thread.is_alive():      # 포트를 못 열면 웹 서버가 바로 끝난다
                return False
            time.sleep(0.02)
        return False

    @property
    def bound_port(self) -> int:
        """실제로 열린 포트 (port=0 으로 열었을 때 운영체제가 고른 번호)."""
        for server in getattr(self._server, "servers", []):
            for sock in server.sockets:
                return sock.getsockname()[1]
        return self.port

    def stop(self) -> None:
        self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=3)
