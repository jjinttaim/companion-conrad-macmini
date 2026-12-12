"""화면에 보낼 것을 모아 두었다가, 접속한 브라우저들에게 나눠 줍니다.

버스의 메시지는 버스 쪽 실행 흐름에서 오고, 브라우저와의 연결은 웹 서버의 실행 흐름(asyncio)에서
돕니다. 이 파일이 둘 사이의 다리입니다. 브라우저가 처음 붙으면 지금까지 모은 것을 한 번에 주고,
그 뒤로는 바뀐 것만 줍니다.

브라우저에 가는 조각(part)
    config    화면 설정 (한 번)
    state     허브의 상태 한 장 (state.snapshot 그대로)
    detail    기기별 감사 판정의 숫자 (세부 화면용)
    health    행정과 감사의 건강 상태 코드
    findings  설치 점검 결과
    view      원격 보기가 열린 기기
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Callable, Optional

from ..bus import Bus
from ..config import Config
from ..enrolled import JudgeDevices

RESYNC = "__resync__"
_QUEUE_MAX = 64
_NUMBER_KEYS = ("tx_per_min", "tx_vs_usual", "external_ratio", "new_destinations", "judge_bps")


def _num(v, default: float = 0.0) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
        return default
    return float(v)


def _word(v, limit: int = 32) -> str:
    return v[:limit] if isinstance(v, str) else ""


class Client:
    """브라우저 연결 하나."""

    def __init__(self, loop: asyncio.AbstractEventLoop):
        self.loop = loop
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=_QUEUE_MAX)

    def offer(self, item: tuple) -> None:
        """웹 서버의 실행 흐름에서만 부릅니다. 밀리면 쌓인 것을 버리고 처음부터 다시 주게 합니다."""
        try:
            self.queue.put_nowait(item)
        except asyncio.QueueFull:
            while not self.queue.empty():
                self.queue.get_nowait()
            self.queue.put_nowait((RESYNC, None))


class ScreenFeed:
    def __init__(self, cfg: Config, bus: Bus, now: Callable[[], float] = time.time):
        self.cfg, self.bus, self.now = cfg, bus, now
        self._lock = threading.Lock()
        self._state: Optional[dict] = None
        self._details: dict[str, dict] = {}
        self._health = {"exec": "", "audit": "", "brain": "", "home": ""}
        self._findings: list[dict] = []
        self._views: dict[str, bool] = {}
        self._clients: list[Client] = []
        self.states_seen = 0
        self._judge_devices = JudgeDevices(cfg)          # 판사 칩 버튼으로 등록한 기기 (enrolled.py)

    # ------------------------------------------------------------------
    def start(self) -> None:
        self.bus.subscribe("state.snapshot", self._on_state)
        self.bus.subscribe("audit.verdict", self._on_verdict)
        self.bus.subscribe("audit.health", lambda t, p: self._on_health("audit", p))
        self.bus.subscribe("exec.health", lambda t, p: self._on_health("exec", p))
        self.bus.subscribe("exec.findings", self._on_findings)
        self.bus.subscribe("home.view", self._on_view)
        self.bus.subscribe("judge.devices", self._on_devices)

    def _on_devices(self, topic: str, p: dict) -> None:
        """판사 칩의 기기 목록이 바뀌었다: 이름 검사에 쓰는 내 설정을 맞추고, 화면 설정 조각을 다시 보낸다."""
        if self._judge_devices.apply(p):
            self.devices_changed()

    def devices_changed(self) -> None:
        self._emit("config", self.config_part())

    def config_part(self) -> dict:
        s = self.cfg.screen
        w = h = 0
        if s.resolution != "auto":
            w, h = (int(x) for x in s.resolution.split("x"))
        return {"w": w, "h": h, "flip": s.flip, "lang": s.language, "view": s.view,
                "rotate_sec": float(s.rotate_sec), "input": bool(s.allow_text_input),
                "protection": self.cfg.protection}

    # ---- 버스에서 온 것 ----
    def _on_state(self, topic: str, p: dict) -> None:
        p = {k: v for k, v in p.items() if k != "_from"}
        with self._lock:
            self._state = p
            self.states_seen += 1
        self._emit("state", p)

    def _on_verdict(self, topic: str, p: dict) -> None:
        dev = p.get("device")
        if dev not in self.cfg.device_names:
            return
        numbers = p.get("numbers") if isinstance(p.get("numbers"), dict) else {}
        stages = p.get("stages") if isinstance(p.get("stages"), list) else []
        clean = {
            "device": dev, "verdict": _word(p.get("verdict"), 12), "auditor": _word(p.get("auditor"), 24),
            "score": round(_num(p.get("score")), 3), "threshold": round(_num(p.get("threshold")), 3),
            "action": _word(p.get("action"), 16), "latency_ms": int(_num(p.get("latency_ms"))),
            "stages": [{"auditor": _word(s.get("auditor"), 24), "verdict": _word(s.get("verdict"), 12)}
                       for s in stages[:4] if isinstance(s, dict)],
            "numbers": {k: round(_num(numbers.get(k)), 3) for k in _NUMBER_KEYS if k in numbers},
            "ts": round(self.now(), 2),
        }
        with self._lock:
            self._details[dev] = clean
        self._emit("detail", clean)

    def _on_health(self, who: str, p: dict) -> None:
        code = _word(p.get("code"), 48)
        with self._lock:
            new = dict(self._health)
            new[who] = code
            if who == "exec":                   # 행정은 머리와 집 연결의 상태를 따로도 알려 준다
                new["brain"] = _word(p.get("brain"), 32) or code
                new["home"] = _word(p.get("home"), 32) or "ok"
            if new == self._health:
                return
            self._health = new
            out = dict(new)
        self._emit("health", out)

    def _on_findings(self, topic: str, p: dict) -> None:
        raw = p.get("findings") if isinstance(p.get("findings"), list) else []
        clean = [{"code": _word(f.get("code"), 48), "severity": _word(f.get("severity"), 8),
                  "device": _word(f.get("device"), 15)} for f in raw[:40] if isinstance(f, dict)]
        with self._lock:
            self._findings = clean
        self._emit("findings", {"findings": clean})

    def _on_view(self, topic: str, p: dict) -> None:
        dev = p.get("device")
        if dev not in self.cfg.device_names:
            return
        with self._lock:
            if p.get("open"):
                self._views[dev] = True
            else:
                self._views.pop(dev, None)
            out = {"open": sorted(self._views)}
        self._emit("view", out)

    # ---- 브라우저 쪽 ----
    def parts(self) -> list[tuple[str, dict]]:
        """지금까지 모은 것 전부 (처음 붙은 브라우저에게 줄 것)."""
        with self._lock:
            out: list[tuple[str, dict]] = [("config", self.config_part())]
            out.append(("health", dict(self._health)))
            out.append(("findings", {"findings": list(self._findings)}))
            out.append(("view", {"open": sorted(self._views)}))
            for d in self._details.values():
                out.append(("detail", d))
            if self._state is not None:
                out.append(("state", self._state))
        return out

    def document(self) -> dict:
        """디버그용: 화면이 아는 것 전부를 한 장으로."""
        with self._lock:
            return {"config": self.config_part(), "state": self._state, "details": dict(self._details),
                    "health": dict(self._health), "findings": list(self._findings),
                    "views": sorted(self._views)}

    def open(self, loop: asyncio.AbstractEventLoop) -> Client:
        c = Client(loop)
        with self._lock:
            self._clients.append(c)
        return c

    def close(self, client: Client) -> None:
        with self._lock:
            if client in self._clients:
                self._clients.remove(client)

    @property
    def client_count(self) -> int:
        with self._lock:
            return len(self._clients)

    def _emit(self, event: str, data: dict) -> None:
        with self._lock:
            clients = list(self._clients)
        for c in clients:
            try:
                c.loop.call_soon_threadsafe(c.offer, (event, data))
            except RuntimeError:            # 웹 서버가 이미 멈췄다
                self.close(c)
