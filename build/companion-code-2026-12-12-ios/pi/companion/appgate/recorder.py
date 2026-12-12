"""버스에서 들은 것을 기록(store)에 넣고, 접속한 앱들에게 바로 밀어 줍니다.

화면의 ScreenFeed 를 그대로 물려받아 상태 한 장, 감사 판정의 숫자, 건강, 설치 점검, 원격 보기를 모으고,
그 위에 대화와 사건과 측정값을 store 에 쌓습니다.

주제마다 구독은 한 번만 겁니다. 소켓 버스에서 같은 주제를 두 번 구독하면 허브가 같은 메시지를 두 번 보내기
때문입니다 (그래서 화면 쪽 처리와 기록 쪽 처리를 한 손잡이 안에서 차례로 부릅니다).
"""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from ..aiconnect import clean_models
from ..bus import Bus
from ..config import Config
from ..screen.feed import ScreenFeed
from .store import Store

TICK_SEC = 2.5


def device_rows(cfg: Config) -> list[dict]:
    return [{"name": d.name, "label": d.display, "kind": d.kind.value, "can_cut": d.can_cut,
             "thresh_bps": int(d.thresh_bps), "enrolled": bool(d.enrolled),
             "relay": d.relay_channel if d.can_cut else -1} for d in list(cfg.devices)]


class AppFeed(ScreenFeed):
    """앱 화면에 보낼 것. 화면의 조각에 기록 조각(talk, log, live, minute)이 더해집니다."""

    def __init__(self, cfg: Config, bus: Bus, store: Store, now: Callable[[], float] = time.time):
        super().__init__(cfg, bus, now)
        self.store = store
        # 행정의 AI 연결: 지금 어떤 AI 인가(via, model, 키 끝 네 자리)와 행정의 공개키(봉인할 때 씀)
        self._ai: dict = {"via": "", "model": "", "tail": "", "state": "", "why": "",
                          "can_connect": bool(cfg.app.allow_ai_connect), "models": []}
        self.keybox = ""
        self.chatgpt = {"host": "", "client": ""}       # 행정이 알린 ChatGPT 로그인 이름 (비밀 아님)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        store.listeners.append(self._emit)

    def config_part(self) -> dict:
        return {"protection": self.cfg.protection, "input": bool(self.cfg.app.allow_text_input),
                "device_lang": self.cfg.executive.language, "devices": device_rows(self.cfg),
                "simulation": self.store.simulation, "keep_days": self.cfg.app.keep_days,
                "ai_connect": bool(self.cfg.app.allow_ai_connect)}

    def start(self) -> None:
        s = self.store
        both = {
            "state.snapshot": (self._on_state, s.on_snapshot),
            "audit.verdict": (self._on_verdict, s.on_audit_verdict),
            "audit.health": (lambda t, p: self._on_health("audit", p), s.on_audit_health),
            "exec.health": (self._on_exec_health, s.on_exec_health),
        }
        for topic, (feed_fn, store_fn) in both.items():
            self.bus.subscribe(topic, self._pair(feed_fn, store_fn))
        self.bus.subscribe("exec.findings", self._on_findings)
        self.bus.subscribe("exec.ai", self._on_ai_result)
        self.bus.subscribe("home.view", self._on_view)
        self.bus.subscribe("judge.devices", self._on_devices)
        for topic, fn in (("user.say", s.on_user_say), ("exec.say", s.on_exec_say),
                          ("exec.intent", s.on_exec_intent), ("judge.stat", s.on_judge_stat),
                          ("judge.event", s.on_judge_event), ("judge.link", s.on_judge_link),
                          ("hub.cmd", s.on_hub_cmd), ("hub.notice", s.on_hub_notice)):
            self.bus.subscribe(topic, lambda t, p, fn=fn: fn(p))
        self._thread = threading.Thread(target=self._tick_loop, name="appgate-tick", daemon=True)
        self._thread.start()

    def devices_changed(self) -> None:
        """판사 칩 버튼으로 기기가 붙거나 빠졌다: 기록의 기기 표를 맞추고 앱에 설정 조각을 다시 보낸다."""
        self.store.set_devices(device_rows(self.cfg))
        super().devices_changed()

    # ---- AI 연결 ----
    @staticmethod
    def _ai_fields(p: dict) -> dict:
        ai = p if isinstance(p, dict) else {}
        via = ai.get("via") if ai.get("via") in ("openrouter", "chatgpt", "anthropic", "stand_in") else ""
        model, tail = str(ai.get("model") or "")[:80], str(ai.get("tail") or "")[:8]
        return {"via": via, "model": model, "tail": tail}

    def _on_exec_health(self, topic: str, p: dict) -> None:
        self._on_health("exec", p)
        box = p.get("keybox")
        fields = self._ai_fields(p.get("ai"))
        cg = p.get("chatgpt") if isinstance(p.get("chatgpt"), dict) else {}
        with self._lock:
            self.keybox = box if isinstance(box, str) and len(box) <= 64 else ""
            self.chatgpt = {k: cg[k] if isinstance(cg.get(k), str) and len(cg[k]) <= 128 else "" for k in ("host", "client")}
            new = dict(self._ai, **fields, can_connect=bool(self.cfg.app.allow_ai_connect and self.keybox),
                       models=clean_models(p.get("models")))
            if new == self._ai:
                return
            self._ai = new
            out = dict(new)
        self._emit("ai", out)

    def _on_ai_result(self, topic: str, p: dict) -> None:
        state = p.get("state") if p.get("state") in ("connected", "connected_unsaved", "failed", "forgotten",
                                                      "model_set") else ""
        why = str(p.get("why") or "")[:24]
        if not state:
            return
        with self._lock:
            self._ai = dict(self._ai, **self._ai_fields(p), state=state, why=why)
            out = dict(self._ai)
        self._emit("ai", out)
        self.store.add_log("exec", "ai", "ai_" + state, why=why or None, via=out["via"] or None,
                           model=(out["model"] or None) if state == "model_set" else None)

    def ai_part(self) -> dict:
        with self._lock:
            return dict(self._ai)

    def parts(self) -> list[tuple[str, dict]]:
        return super().parts() + [("ai", self.ai_part())]

    @staticmethod
    def _pair(feed_fn, store_fn):
        def handler(topic: str, payload: dict) -> None:
            feed_fn(topic, payload)
            store_fn(payload)
        return handler

    def _tick_loop(self) -> None:
        while not self._stop.wait(TICK_SEC):
            try:
                self.store.tick()
            except Exception:                  # 기록이 멈춰도 앱 화면은 계속 돈다
                pass

    def stop(self) -> None:
        self._stop.set()
