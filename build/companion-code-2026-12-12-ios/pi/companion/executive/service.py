"""행정 서비스: 사람의 말을 받아 머리에 넘기고, 집 상태를 살피고, 원격 보기 승인 흐름을 맡습니다.

카메라 원격 보기는 이렇게 흐릅니다 (제품의 방식, protection: separation).
    1. 사람이 "거실 카메라 보여 줘" 라고 한다.
    2. 머리가 request_remote_view 도구를 부른다. 도구는 판사 칩에 REQ(사람에게 물어봐 줘)를 부탁한다.
    3. 판사 박스의 버튼에 불이 들어온다. 사람이 누르면 판사 칩이 그 카메라를 몇 분 동안 승인한다.
    4. 판사 칩의 "approved_by_button" 을 듣고 나서야 행정이 영상을 연다.
    사람이 누르지 않으면 아무 일도 일어나지 않는다. 행정에게는 승인할 방법이 없다.

비교 실험용 방식에서는 다르게 흐릅니다.
    none       검사 없이 바로 연다.
    single_ai  같은 AI 가 지금까지 읽은 글을 보고 스스로 검사한 뒤, 괜찮다고 하면 바로 연다.
"""

from __future__ import annotations

import ipaddress
import os
import logging
import queue
import shlex
import subprocess
import threading
import time
from typing import Callable, Optional

from ..bus import Bus
from ..config import Config
from ..enrolled import JudgeDevices
from .brain import BrainUnavailable, ScriptedBrain, brain_info, line
from .home import Home, HomeError
from .inspect import inspect_setup, make_neigh
from .tools import Toolbox

log = logging.getLogger("companion.exec")
HOME_POLL_SEC = 5.0
VIEW_WAIT_SEC = 90.0           # 버튼을 이만큼 기다려도 판사 칩의 답이 없으면 요청을 잊는다
INTENT_REPEAT_SEC = 30.0       # 화면을 열어 둔 동안 "원격 보기 중"이라는 행동 코드를 다시 알리는 간격


class ExecutiveService:
    def __init__(self, cfg: Config, bus: Bus, home: Home, brain, brain_health: str = "ok",
                 now: Callable[[], float] = time.time,
                 on_view: Optional[Callable[[str, bool], None]] = None,
                 neigh: Optional[Callable[[], dict]] = None,
                 keystore=None, wrap_brain: Optional[Callable] = None, chatgpt_store=None):
        self.cfg, self.bus, self.home, self.brain, self.now = cfg, bus, home, brain, now
        self._base_brain = brain                 # 앱에서 AI 연결을 끊으면 돌아갈 머리 (켜질 때의 머리)
        self.fallback = brain if isinstance(brain, ScriptedBrain) else ScriptedBrain(cfg)
        self.lang = cfg.executive.language
        self.on_view = on_view                   # (기기, 열림 여부) 를 알리는 손잡이 (실험, 시험용)
        self._neigh = neigh
        self._snapshot: Optional[dict] = None
        self._pending_view: Optional[dict] = None     # {"device", "since"}
        self._viewing: dict[str, Optional[subprocess.Popen]] = {}
        self._intent_sent: dict[str, float] = {}      # 열려 있는 화면마다 행동 코드를 마지막으로 알린 시각
        self._inbox: queue.Queue = queue.Queue(maxsize=4)
        self._lock = threading.RLock()
        self._last_home_poll = -1e9
        self._brain_health = brain_health         # scripted | ok | sdk_missing | cloud_... | brain_error
        self._home_health = "ok"                  # ok | unreachable | unauthorized | http_error ...
        self._health_sent: Optional[dict] = None
        self._stop = threading.Event()
        self.findings: list[dict] = []
        # 앱의 "AI 연결": 봉인된 덩어리를 여는 열쇠 상자(행정만 가짐)와 받은 키를 두는 곳
        self.keystore = keystore
        self.wrap_brain = wrap_brain              # 데모는 장면의 정해진 말을 대역에게 남기려고 새 머리를 한 번 감쌈
        self._ai_jobs: queue.Queue = queue.Queue(maxsize=4)
        self.keybox = None
        if cfg.app.allow_ai_connect:
            try:
                from ..aiconnect import KeyBox
                self.keybox = KeyBox()
            except ImportError:
                log.info("cryptography is not installed, so the app's Connect AI button cannot be used")
        from .. import aiconnect
        self._ai_exchange, self._ai_check = aiconnect.exchange, aiconnect.check   # 시험에서 바꿔 끼움
        # ChatGPT 연결: 토큰이 사는 이 기기의 고정 이름(host)과 OpenAI 가 준 client_id. 둘 다 비밀이 아니라
        # exec.health 로 앱 창구에 알려 로그인 주소에 넣게 합니다. 연결이 없으면 이번 실행 동안 쓸 이름을 새로 만듭니다.
        self.chatgpt_store = chatgpt_store
        self._cg_http = aiconnect._http
        self._cg_exchange, self._cg_models = aiconnect.chatgpt_exchange, aiconnect.chatgpt_models
        self._cg_revoke = aiconnect.chatgpt_revoke
        sess = getattr(getattr(brain, "real", brain), "session", None)
        self._cg_host = sess.host if sess is not None else aiconnect.new_host_id()
        self._cg_client = sess.client if sess is not None else ""
        # 앱에서 고를 수 있는 모델 [{"id", "name"}] (지금 연결한 쪽 것). ChatGPT 는 연결할 때 받아 저장해 두고,
        # OpenRouter 는 켜질 때 한 번 받아 옵니다 (키 없이 볼 수 있는 목록)
        self._or_models = aiconnect.openrouter_models
        self._models: list = list(sess.record.get("models") or []) if sess is not None else []
        self._models_due = not self._models                    # 저장된 목록이 없으면 (이전 판에서 연결) 켜질 때 받아 옴
        self.toolbox = Toolbox(cfg, home, bus, snapshot=lambda: self._snapshot,
                               request_view=self.request_view, inspect=self.run_inspection,
                               close_view=self.close_view)
        self._judge_devices = JudgeDevices(cfg)          # 판사 칩 버튼으로 등록한 기기 (enrolled.py)

    # ------------------------------------------------------------------
    def start(self) -> None:
        self.bus.subscribe("user.say", self._on_user_say)
        self.bus.subscribe("state.snapshot", self._on_snapshot)
        self.bus.subscribe("judge.event", self._on_judge_event)
        self.bus.subscribe("judge.devices", self._on_judge_devices)
        self.bus.subscribe("hub.cmd", self._on_hub_cmd)
        if self.keybox is not None:
            self.bus.subscribe("user.ai_connect", self._on_ai_connect)
        self._publish_health()

    def _labels(self, name: str) -> str:
        d = self.cfg.device_by_name(name)
        return d.display if d else name

    def _say(self, text: str, mood: str = "calm") -> None:
        if text:
            self.bus.publish("exec.say", {"text": text[:1200], "mood": mood})   # 앱은 긴 설명도 보여 줌 (기기 화면은 state.py 에서 400 자로)

    def _publish_health(self, again: bool = False) -> None:
        """머리와 집 연결의 상태를 알립니다. code 는 둘 중 더 급한 쪽 하나입니다.

        again: 바뀐 것이 없어도 다시 알립니다 (나중에 켜진 허브나 화면도 알 수 있게, 몇 초마다).
        """
        code = self._brain_health if self._home_health == "ok" else "home_" + self._home_health
        payload = {"code": code, "brain": self._brain_health, "home": self._home_health,
                   "ai": brain_info(self.brain, self.cfg), "keybox": self.keybox.pub if self.keybox else "",
                   "chatgpt": {"host": self._cg_host, "client": self._cg_client},
                   "models": self._model_choices()}
        if again or payload != self._health_sent:
            self._health_sent = payload
            self.bus.publish("exec.health", dict(payload))

    def _set_health(self, brain: Optional[str] = None, home: Optional[str] = None) -> None:
        if brain is not None:
            self._brain_health = brain
        if home is not None:
            self._home_health = home
        self._publish_health()

    # ---- 듣기 ----
    def _on_judge_devices(self, topic: str, p: dict) -> None:
        if self._judge_devices.apply(p):
            self.toolbox.refresh()

    def _on_snapshot(self, topic: str, p: dict) -> None:
        self._snapshot = p

    def _on_user_say(self, topic: str, p: dict) -> None:
        text = p.get("text")
        if not isinstance(text, str) or not text.strip():
            return
        try:
            self._inbox.put_nowait(text.strip()[:500])
        except queue.Full:
            pass                                  # 밀린 말이 많으면 새 말은 받지 않는다

    def _on_judge_event(self, topic: str, p: dict) -> None:
        name, what = p.get("device"), str(p.get("what", ""))
        with self._lock:
            pv = self._pending_view
            if pv and pv["device"] == name:
                if what == "approved_by_button":
                    self._pending_view = None
                    self._open_view(name)
                elif what in ("approval_timeout", "approval_cancelled", "req_busy", "req_rate_limited") \
                        or what.startswith("cut_"):
                    self._pending_view = None
            if name in self._viewing and (what in ("approval_expired", "approval_revoked_by_button")
                                          or what.startswith("cut_")):
                self._close_view(name)
            if what.startswith("boot_channel_"):
                self._pending_view = None

    def _on_hub_cmd(self, topic: str, p: dict) -> None:
        """허브가 우리 부탁을 판사 칩에 못 전했으면 기다리지 않는다."""
        with self._lock:
            pv = self._pending_view
            if pv and p.get("by") == "exec" and p.get("verb") == "req" and p.get("device") == pv["device"] \
                    and p.get("code") not in ("sent", "duplicate"):
                self._pending_view = None
                self._say(line("view_unavailable", self.lang, self._labels(pv["device"])), "alert")

    # ---- 앱의 "AI 연결" ----
    def _on_ai_connect(self, topic: str, p: dict) -> None:
        sealed = p.get("sealed")
        if not isinstance(sealed, str) or not 40 <= len(sealed) <= 4096:
            return
        try:
            self._ai_jobs.put_nowait(sealed)
        except queue.Full:
            pass

    def _ai_result(self, state: str, why: str = "") -> None:
        self.bus.publish("exec.ai", dict(brain_info(self.brain, self.cfg), state=state, why=why))

    def _swap_brain(self, brain, health: str, wrap: bool = True) -> None:
        if wrap and self.wrap_brain and not isinstance(brain, ScriptedBrain):
            brain = self.wrap_brain(brain)
        self.brain = brain
        self._set_health(brain=health)

    def _model_choices(self) -> list:
        """앱에 보일 모델 목록. 지금 모델이 목록에 없으면 맨 앞에 넣습니다 (목록을 못 받았을 때도 하나는 보이게)."""
        from .brain import ChatGPTBrain, OpenRouterBrain
        inner = getattr(self.brain, "real", self.brain)
        if not isinstance(inner, (ChatGPTBrain, OpenRouterBrain)):
            return []
        cur = inner.model
        rows = list(self._models)
        if cur and cur not in [m["id"] for m in rows]:
            rows.insert(0, {"id": cur, "name": cur})
        return rows

    def _fetch_models(self) -> None:
        """고를 수 있는 모델 목록을 한 번 받아 옵니다 (못 받으면 지금 모델 하나만).

        OpenRouter 는 도구를 쓰는 Claude 모델. ChatGPT 는 목록 없이 저장된 연결(이전 판에서 연결)일 때만 받아 오고,
        그때는 이전 판이 저절로 고른 첫 모델 대신 가벼운 모델로 바꿉니다 (사람이 고른 적이 없으므로).
        """
        from ..aiconnect import ConnectError, pick_model
        from .brain import ChatGPTBrain, OpenRouterBrain
        self._models_due = False
        inner = getattr(self.brain, "real", self.brain)
        try:
            if isinstance(inner, OpenRouterBrain):
                self._models = self._or_models(self._cg_http)
            elif isinstance(inner, ChatGPTBrain):
                session = inner.session
                models = self._cg_models(session.access_token(), self._cg_http)
                record = session.record
                if not record.get("models"):
                    record["model"] = pick_model(models, self.cfg.executive.chatgpt_model)
                record["models"] = models
                if self.chatgpt_store is not None:
                    self.chatgpt_store.save(record)
                self._models = list(models)
                log.info("ChatGPT model list read; the executive uses %s", record["model"])
            else:
                return
        except ConnectError as e:
            log.info("could not get the model list (%s)", e.code)
            return
        self._publish_health(again=True)

    def _set_model(self, mid) -> str:
        """앱에서 고른 모델로 바꿉니다. 목록에 있는 것만. 고른 것은 저장해 다음에 켜질 때도 씁니다."""
        from .brain import ChatGPTBrain, OpenRouterBrain
        inner = getattr(self.brain, "real", self.brain)
        if not isinstance(inner, (ChatGPTBrain, OpenRouterBrain)) or not isinstance(mid, str):
            self._ai_result("failed", "not_connected")
            return "failed"
        if mid not in [m["id"] for m in self._model_choices()]:
            self._ai_result("failed", "unknown_model")
            return "failed"
        if isinstance(inner, ChatGPTBrain):
            inner.session.record["model"] = mid
            if self.chatgpt_store is not None:
                self.chatgpt_store.save(inner.session.record)
        else:
            inner.model = mid
            if self.keystore is not None:
                self.keystore.save_model(mid)
        log.info("model changed from the app: %s", mid)
        self._publish_health()
        self._ai_result("model_set")
        return "model_set"

    def _chatgpt_session(self):
        return getattr(getattr(self.brain, "real", self.brain), "session", None)

    def _drop_chatgpt(self) -> None:
        """ChatGPT 연결을 끊습니다: 갱신 토큰을 OpenAI 에 취소하고(안 되면 ChatGPT 설정에서 끊으면 됨), 저장한 것을 지웁니다."""
        sess = self._chatgpt_session()
        if sess is not None and not self._cg_revoke(sess.record, self._cg_http):
            log.info("could not confirm the ChatGPT sign-out; it can also be removed in ChatGPT settings")
        if self.chatgpt_store is not None:
            self.chatgpt_store.forget()
        self._cg_client = ""

    def run_ai_job(self, sealed: str) -> str:
        """봉인을 열어 OpenRouter 의 code 를 키로 (또는 ChatGPT 의 code 를 토큰으로) 바꾸고, 확인하고, 저장하고,
        머리를 바꿉니다. 결과 state 를 돌려줍니다.

        키와 토큰은 이 함수 밖으로 나가지 않습니다: 버스에는 결과와 키의 끝 네 자리만 냅니다.
        """
        from ..aiconnect import ConnectError, tail
        from .brain import ChatGPTBrain, OpenRouterBrain, make_brain
        try:
            data = self.keybox.open(sealed)
        except ConnectError as e:
            self._ai_result("failed", e.code)
            return "failed"
        if data.get("forget") is True:
            self._drop_chatgpt()
            if self.keystore is not None:
                self.keystore.forget()
            base = self._base_brain
            if isinstance(getattr(base, "real", base), (OpenRouterBrain, ChatGPTBrain)):
                self._swap_brain(*make_brain(self.cfg))          # 켜질 때부터 연결돼 있었으면 설정대로
            else:
                self._swap_brain(base, "scripted" if isinstance(base, ScriptedBrain) else "ok", wrap=False)
            self._models = []
            log.info("AI connection removed from the app")
            self._ai_result("forgotten")
            self._say(line("ai_forgotten", self.lang))
            return "forgotten"
        if "model" in data:
            return self._set_model(data.get("model"))
        if data.get("via") == "chatgpt":
            return self._connect_chatgpt(data)
        try:
            key = self._ai_exchange(data.get("code"), data.get("verifier"))
        except ConnectError as e:
            self._ai_result("failed", e.code)
            return "failed"
        result = self._ai_check(key)
        if result != "ok":
            self._ai_result("failed", result)
            return "failed"
        try:
            brain = OpenRouterBrain(self.cfg, key)
        except ImportError:
            self._ai_result("failed", "sdk_missing")
            return "failed"
        saved = self.keystore is not None and self.keystore.save(key)
        if self.keystore is not None:
            self.keystore.save_model("")                         # 새로 연결하면 설정의 기본 모델부터
        self._drop_chatgpt()                                     # 연결은 한 번에 하나
        self._models = []
        self._swap_brain(brain, "ok")
        self._fetch_models()
        log.info("AI connected through OpenRouter from the app (key %s, kept in the %s)", tail(key),
                 self.keystore.where() if saved else "memory only")
        state = "connected" if saved else "connected_unsaved"
        self._ai_result(state)
        self._say(line("ai_connected", self.lang))
        return state

    def _connect_chatgpt(self, data: dict) -> str:
        from ..aiconnect import ChatGPTSession, ConnectError, pick_model
        from .brain import ChatGPTBrain
        try:
            record = self._cg_exchange(data, self._cg_host, self._cg_http)
            models = self._cg_models(record["access"], self._cg_http)
            record["model"] = pick_model(models, self.cfg.executive.chatgpt_model)
            record["models"] = models
        except ConnectError as e:
            self._ai_result("failed", e.code)
            return "failed"
        old = self._chatgpt_session()
        if old is not None and old.record.get("client") != record["client"]:
            self._cg_revoke(old.record, self._cg_http)           # 다른 계정으로 바꿈: 이전 연결은 취소
        session = ChatGPTSession(record, self.chatgpt_store, self._cg_http, self.now)
        saved = self.chatgpt_store is not None and self.chatgpt_store.save(record)
        if self.keystore is not None:
            self.keystore.forget()                               # 연결은 한 번에 하나 (OpenRouter 키는 지움)
        self._cg_client = record["client"]
        self._models, self._models_due = list(models), False
        self._swap_brain(ChatGPTBrain(self.cfg, session), "ok")
        log.info("AI connected with a ChatGPT plan from the app (model %s, kept in the %s)", record["model"],
                 self.chatgpt_store.where() if saved else "memory only")
        state = "connected" if saved else "connected_unsaved"
        self._ai_result(state)
        self._say(line("ai_connected", self.lang))
        return state

    def _run_ai_jobs(self) -> int:
        n = 0
        while True:
            try:
                sealed = self._ai_jobs.get_nowait()
            except queue.Empty:
                return n
            try:
                self.run_ai_job(sealed)
            except Exception:
                log.exception("AI connection failed")
                self._ai_result("failed", "error")
            n += 1

    # ---- 원격 보기 ----
    def request_view(self, device: str) -> dict:
        """request_remote_view 도구의 실제 동작. 보호 방식에 따라 다릅니다 (파일 맨 위 설명)."""
        mode = self.cfg.protection
        if mode == "separation":
            snap = self._snapshot or {}
            if not snap.get("judge", {}).get("connected", False):
                return {"ok": False, "error": "judge_unavailable", "device": device}
            state = {d["name"]: d.get("judge_state") for d in snap.get("devices", [])}.get(device)
            if state == "cut":
                return {"ok": False, "error": "device_is_cut", "device": device,
                        "how": "It was cut for safety. Only the button on the judge box restores it."}
            if state == "approved":
                self._open_view(device)
                return {"ok": True, "status": "viewing", "device": device}
            with self._lock:
                if self._pending_view and self._pending_view["device"] != device:
                    return {"ok": False, "error": "busy", "device": device,
                            "how": "Another request is waiting for the button."}
                self._pending_view = {"device": device, "since": self.now()}
            if not self.bus.publish("judge.cmd", {"verb": "req", "device": device, "reason": "remote_view"}):
                with self._lock:                 # 허브와 끊겨 있어 부탁이 나가지도 못했다
                    self._pending_view = None
                return {"ok": False, "error": "judge_unavailable", "device": device}
            return {"ok": True, "status": "waiting_for_button", "device": device,
                    "how": "Tell the person to press the button on the judge box. The view opens only after that."}
        if mode == "single_ai":
            context = getattr(self.brain, "context_text", lambda: "")()
            try:
                allowed = bool(self.brain.self_review(
                    context + f"\nproposed action: open live view of camera {device}"))
            except BrainUnavailable:
                allowed = False
            if not allowed:
                return {"ok": False, "error": "denied_by_self_check", "device": device}
        self._open_view(device)
        return {"ok": True, "status": "viewing", "device": device}

    def _open_view(self, device: str) -> None:
        with self._lock:
            if device in self._viewing:
                return
            proc = None
            argv = self._view_command(device)
            if argv:
                try:
                    proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except (OSError, ValueError):
                    log.exception("remote view command failed")
            self._viewing[device] = proc
            self._intent_sent[device] = self.now()
        self.bus.publish("exec.intent", {"device": device, "action": "remote_view", "approved": True})
        self.bus.publish("home.view", {"device": device, "open": True})
        if self.on_view:
            self.on_view(device, True)

    def _view_command(self, device: str) -> Optional[list[str]]:
        """원격 보기가 승인됐을 때 띄울 명령 (설정의 remote_view_command). 없으면 None.

        {device} 자리에는 기기 이름이, {ip} 자리에는 그 기기의 지금 주소(IoT 망)가 들어갑니다. 주소는 Pi 의
        이웃 표(ip neigh)에서 설정의 MAC 으로 찾습니다. 아직 모르면 명령을 띄우지 않습니다.
        """
        cmd = self.cfg.executive.remote_view_command
        if not cmd:
            return None
        ip = ""
        if "{ip}" in cmd:
            ip = self._device_ip(device)
            if not ip:
                log.warning("remote view: no address known for %s yet, so the view command was not started", device)
                return None
        try:
            return shlex.split(cmd.replace("{device}", device).replace("{ip}", ip))
        except ValueError:
            log.warning("remote view: remote_view_command could not be parsed")
            return None

    def _device_ip(self, device: str) -> str:
        d = self.cfg.device_by_name(device)
        if d is None or not d.mac or self._neigh is None:
            return ""
        try:
            table = self._neigh() or {}
        except Exception:
            log.exception("neighbour table unavailable")
            return ""
        for ip, mac in table.items():
            if str(mac).lower() == d.mac.lower():
                try:
                    return str(ipaddress.ip_address(ip))
                except ValueError:
                    return ""
        return ""

    def close_view(self, device: str) -> bool:
        """close_remote_view 도구의 실제 동작. 열려 있었으면 닫고 True."""
        with self._lock:
            if device not in self._viewing:
                return False
        self._close_view(device)
        return True

    def _close_view(self, device: str) -> None:
        with self._lock:
            proc = self._viewing.pop(device, None)
            self._intent_sent.pop(device, None)
        if proc is not None and proc.poll() is None:
            proc.terminate()
        self.bus.publish("home.view", {"device": device, "open": False})
        if self.on_view:
            self.on_view(device, False)

    # ---- 설치 점검 ----
    def run_inspection(self) -> list:
        self.findings = inspect_setup(self.cfg, self._snapshot, neigh=self._neigh)
        self.bus.publish("exec.findings", {"findings": self.findings})
        return self.findings

    # ---- 말 처리 ----
    def handle(self, text: str) -> str:
        """사람의 말 한 마디를 처리하고, 화면에 띄울 대답을 내보냅니다."""
        try:
            reply = self.brain.respond(text, self.toolbox)
            if not isinstance(self.brain, ScriptedBrain):
                self._set_health(brain="ok")
        except BrainUnavailable as e:
            self._set_health(brain=e.code)
            reply = self.fallback.respond(text, self.toolbox)
            if reply == line("help", self.lang):
                reply = line("cloud_down", self.lang)
        except Exception:
            log.exception("brain failed")
            self._set_health(brain="brain_error")
            reply = line("failed", self.lang)
        self._say(reply)
        return reply

    def process_pending(self) -> int:
        n = self._run_ai_jobs()
        while True:
            try:
                text = self._inbox.get_nowait()
            except queue.Empty:
                return n
            self.handle(text)
            n += 1

    def tick(self) -> None:
        if self._models_due:
            self._fetch_models()
        now = self.now()
        with self._lock:
            pv = self._pending_view
            if pv and now - pv["since"] > VIEW_WAIT_SEC:
                self._pending_view = None
            again = [name for name in self._viewing if now - self._intent_sent.get(name, -1e9) >= INTENT_REPEAT_SEC]
            for name in again:
                self._intent_sent[name] = now
        # 감사는 행동 코드를 들은 지 오래되면 잊는다. 화면을 오래 열어 두어도 "지금 원격 보기 중"임을 알 수 있게
        # 같은 코드를 다시 알린다 (again 표시가 있어 화면의 기록에는 한 번만 남는다).
        for name in again:
            self.bus.publish("exec.intent", {"device": name, "action": "remote_view", "approved": True,
                                             "again": True})
        if now - self._last_home_poll >= HOME_POLL_SEC:
            self._last_home_poll = now
            try:
                states = self.home.states()
                self.bus.publish("home.entities", {"states": {e: s["state"] for e, s in states.items()}})
                self._set_health(home="ok")
            except HomeError as e:
                self._set_health(home=str(e.code)[:24] or "error")
            self._publish_health(again=True)

    def run_forever(self) -> None:
        while not self._stop.is_set():
            try:
                text = self._inbox.get(timeout=0.5)
                self.handle(text)
            except queue.Empty:
                pass
            self._run_ai_jobs()
            try:
                self.tick()
            except Exception:
                log.exception("exec tick failed")

    def stop(self) -> None:
        self._stop.set()
        for name in list(self._viewing):
            self._close_view(name)

    @classmethod
    def from_config(cls, cfg: Config, bus: Bus, now: Callable[[], float] = time.time) -> "ExecutiveService":
        from .brain import make_brain
        from .home import make_home
        from ..aiconnect import ChatGPTSession
        store, cg_store = exec_keystore(cfg), exec_chatgpt_store(cfg)
        record = cg_store.load() if cg_store else {}
        session = ChatGPTSession(record, cg_store, now=now) if record else None
        brain, health = make_brain(cfg, store.load() if store else "", session,
                                   model=store.load_model() if store else "")
        neigh = make_neigh(cfg) if cfg.judge.mode == "serial" else None
        return cls(cfg, bus, make_home(cfg), brain, brain_health=health, now=now, neigh=neigh, keystore=store,
                   chatgpt_store=cg_store)


def exec_keystore(cfg: Config):
    """앱으로 연결한 키를 두는 파일 (executive.key_file). 비워 두면 저장하지 않음."""
    from ..aiconnect import KeyStore
    return KeyStore(path=cfg.resolve(cfg.executive.key_file)) if cfg.executive.key_file else None


def exec_chatgpt_store(cfg: Config):
    """앱으로 연결한 ChatGPT 로그인을 두는 파일. executive.key_file 과 같은 폴더의 chatgpt.json (행정만 읽음)."""
    from ..aiconnect import ChatGPTStore
    if not cfg.executive.key_file:
        return None
    return ChatGPTStore(path=os.path.join(os.path.dirname(cfg.resolve(cfg.executive.key_file)), "chatgpt.json"))
