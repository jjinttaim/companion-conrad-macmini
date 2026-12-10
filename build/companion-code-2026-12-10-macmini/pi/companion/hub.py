"""허브: 판사 칩으로 가는 단 하나의 문.

Pi 안에서 판사 칩의 시리얼 선을 잡고 있는 프로세스는 허브 하나뿐입니다. 행정과 감사는
허브에게 "judge.cmd" 로 부탁하고, 허브는 그것이 CUT, REQ, STATUS 중 하나인지 확인한 뒤에만
판사 칩에 전합니다. 판사 칩이 보낸 줄은 허브가 주제별로 나눠 다시 내보냅니다.

허브가 장악되면 어떻게 될까요? 판사 칩 펌웨어에는 승인이나 복구 명령이 아예 없어서,
허브가 무엇을 보내든 판사 칩을 더 위험한 쪽으로 움직일 수 없습니다. 허브의 확인은
버그와 실수를 걸러 주는 두 번째 울타리이고, 첫 번째 울타리는 판사 칩 자신입니다.
"""

from __future__ import annotations

import collections
import logging
import os
import re
import threading
import time
from typing import Callable, Optional

from .bus import Bus, LocalBus
from .caselog import CaseLog
from .config import Config
from .judiciary.judge_link import JudgeEvent, JudgeLink
from .judiciary.verify import HAVE_CRYPTO, ChainVerifier
from .model import DeviceKind
from .state import HomeState

log = logging.getLogger("companion.hub")
_REASON = re.compile(r"[a-z0-9_]{1,32}")
MIN_CMD_GAP_SEC = 1.0          # 같은 명령을 이보다 자주 보내면 버린다
SNAPSHOT_MIN_GAP_SEC = 0.2
SNAPSHOT_HEARTBEAT_SEC = 2.0


class Hub:
    def __init__(self, cfg: Config, link: JudgeLink, core: LocalBus,
                 caselog: Optional[CaseLog] = None, now: Callable[[], float] = time.time):
        self.cfg = cfg
        self.link = link
        self.core = core
        self.bus: Bus = core.as_role("hub")
        self.caselog = caselog or CaseLog(None)
        self.now = now
        self.state = HomeState(cfg, now)
        self._lock = threading.RLock()
        self._last_cmd: dict[tuple, float] = {}
        self._last_snapshot_v = -1
        self._last_snapshot_t = 0.0
        self._seen_devices: set[str] = set()
        self._started_at = 0.0
        self._mismatch_checked = False
        self._verifier: Optional[ChainVerifier] = None
        self._outbox: collections.deque = collections.deque(maxlen=64)   # 판사 칩에 보낼 명령 대기줄
        self._stop = threading.Event()

    # ------------------------------------------------------------------
    def start(self) -> None:
        self._started_at = self.now()
        self.bus.subscribe("judge.cmd", self._on_cmd)
        self.bus.subscribe("audit.verdict", lambda t, p: self._with_state(self.state.on_audit_verdict, p))
        self.bus.subscribe("audit.health", lambda t, p: self._with_state(self.state.on_audit_health, p))
        self.bus.subscribe("exec.intent", lambda t, p: self._with_state(self.state.on_exec_intent, p))
        self.bus.subscribe("exec.say", lambda t, p: self._with_state(self.state.on_exec_say, p))
        self.bus.subscribe("exec.health", lambda t, p: self._with_state(self.state.on_exec_health, p))
        self.bus.subscribe("home.entities", lambda t, p: self._with_state(self.state.on_home_entities, p))
        self.link.on_event(self._on_judge)
        with self._lock:
            self.state.on_judge_link(bool(getattr(self.link, "connected", True)))
        try:
            self.link.status()
        except Exception:
            log.warning("judge link not ready yet")

    def _with_state(self, fn, payload: dict) -> None:
        with self._lock:
            fn(payload)

    # ---- 판사 칩 → 버스 ----
    def _on_judge(self, ev: JudgeEvent) -> None:
        with self._lock:
            self.state.on_judge_line()
            if ev.kind == "stat":
                self._seen_devices.add(ev.device)
                p = {"device": ev.device, "bps": ev.bytes_per_sec, "frames": ev.frames, "rssi": ev.rssi,
                     "state": ev.state, "kind": ev.device_kind, "ampdu": ev.ampdu, "wide40": ev.wide40,
                     "foreign": ev.foreign, "ms": ev.ms}
                self.state.on_judge_stat(p)
                self.bus.publish("judge.stat", p)
            elif ev.kind == "event":
                self.caselog.judge_line(ev.raw)
                if self._verifier is not None:
                    self._verifier.feed(ev.raw)
                p = {"device": ev.device, "what": ev.what, "ms": ev.ms}
                if ev.what in ("normal", "approved", "cut"):
                    self._seen_devices.add(ev.device)
                else:
                    self.caselog.case("judge", "event", device=ev.device, what=ev.what, ms=ev.ms)
                self.state.on_judge_event(p)
                self.bus.publish("judge.event", p)
            elif ev.kind == "radio":
                p = {"channel": ev.channel, "beacons": ev.beacons, "ap_state": ev.ap_state,
                     "hunting": ev.hunting, "ms": ev.ms}
                self.state.on_judge_radio(p)
                self.bus.publish("judge.radio", p)
            elif ev.kind == "hello":
                self.caselog.judge_line(ev.raw)
                p = {"firmware": ev.what, "channel": ev.channel, "guard": ev.state == "on"}
                self.state.on_judge_hello(p)
                self.bus.publish("judge.hello", p)
                if ev.channel and ev.channel != self.cfg.network.wifi_channel:
                    self.state.warn("judge_channel_mismatch")
            elif ev.kind == "sig":
                self.caselog.judge_line(ev.raw)
                self.state.judge["signed"] = True
                if self._verifier is not None:
                    result = self._verifier.feed(ev.raw)
                    if result not in (None, "ok"):
                        self.state.warn("judge_log_signature_problem")
                        self.bus.publish("hub.notice", {"code": "judge_log_signature_problem", "detail": result})
            elif ev.kind == "pubkey":
                self.caselog.judge_line(ev.raw)
                self._on_pubkey(ev.what)
            elif ev.kind == "link":
                connected = ev.what == "link_up"
                self.state.on_judge_link(connected)
                self.bus.publish("judge.link", {"connected": connected})
                self.caselog.case("judge", "link", connected=connected)

    def _on_pubkey(self, hex_xy: str) -> None:
        """처음 본 공개키를 적어 두고, 그 뒤로 다른 키가 오면 알립니다."""
        if not HAVE_CRYPTO:
            return
        path = os.path.join(self.cfg.resolve(self.cfg.data_dir), "judge_pubkey.hex")
        saved = ""
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = f.read().strip()
        except OSError:
            pass
        if not saved:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(hex_xy + "\n")
                saved = hex_xy
                self.bus.publish("hub.notice", {"code": "judge_pubkey_saved"})
            except OSError:
                saved = hex_xy
        if saved != hex_xy:
            self.state.warn("judge_pubkey_changed")
            self.bus.publish("hub.notice", {"code": "judge_pubkey_changed"})
        try:
            self._verifier = ChainVerifier(saved)      # 적어 둔 키로 확인한다 (새로 온 키가 아니라)
        except ValueError:
            self._verifier = None

    # ---- 행정, 감사 → 판사 칩 ----
    def _on_cmd(self, topic: str, payload: dict) -> None:
        """부탁을 확인해서 대기줄에 넣습니다. 실제로 보내는 것은 pump() 입니다.

        바로 보내지 않는 이유: 판사 칩이 보낸 줄을 처리하던 중에(같은 실행 흐름 안에서) 감사가
        곧바로 명령을 부탁하는 일이 있습니다. 그 자리에서 시리얼에 쓰면 읽기와 쓰기가 서로를
        기다리며 멈출 수 있어서, 한 박자 뒤에 보냅니다 (지연은 0.1초 이하).
        """
        sender = payload.get("_from", "")
        verb = payload.get("verb")
        device = payload.get("device", "")
        reason = payload.get("reason", "")
        if not isinstance(reason, str) or not _REASON.fullmatch(reason):
            reason = "unspecified"
        code = self._check(sender, verb, device)
        if code == "queued":
            with self._lock:
                self._outbox.append((sender, verb, device if verb != "status" else "", reason))
            return
        self._report(sender, verb, device, reason, code)

    def _report(self, sender: str, verb, device, reason: str, code: str) -> None:
        result = {"verb": str(verb)[:8], "device": str(device)[:15], "by": sender, "reason": reason,
                  "ok": code == "sent", "code": code}
        self.bus.publish("hub.cmd", result)
        if code != "duplicate":
            self.caselog.case(sender or "?", "judge_cmd", **{k: v for k, v in result.items() if k != "by"})

    def _check(self, sender: str, verb, device) -> str:
        if sender not in ("exec", "audit"):
            return "sender_denied"
        if verb not in ("cut", "req", "status"):
            return "verb_denied"            # 승인, 복구 같은 명령은 여기서도 없다
        if verb != "status" and (not isinstance(device, str) or device not in self.cfg.device_names):
            return "unknown_device"
        # 비교 실험용 방식. none: 아무도 지키지 않는다. single_ai: 한 AI 가 감시도 맡아 스스로 끊을 수는
        # 있지만(릴레이를 소프트웨어로), 사람에게 묻는 버튼 절차는 없다.
        if verb != "status" and (self.cfg.protection == "none"
                                 or (self.cfg.protection == "single_ai" and verb != "cut")):
            return "protection_off"
        key = (sender, verb, device if verb != "status" else "")
        now = self.now()
        with self._lock:
            if now - self._last_cmd.get(key, -1e9) < MIN_CMD_GAP_SEC:
                return "duplicate"
            self._last_cmd[key] = now
        return "queued"

    def pump(self) -> int:
        """대기줄의 명령을 판사 칩에 보냅니다. 보낸 개수를 돌려줍니다."""
        sent = 0
        while True:
            with self._lock:
                if not self._outbox:
                    return sent
                sender, verb, device, reason = self._outbox.popleft()
            try:
                if verb == "cut":
                    self.link.cut(device)
                elif verb == "req":
                    self.link.request(device)
                else:
                    self.link.status()
                code = "sent"
                sent += 1
            except Exception:
                log.exception("judge link send failed")
                code = "link_error"
            self._report(sender, verb, device, reason, code)

    # ---- 주기 작업 ----
    def _check_devices(self) -> None:
        """판사 칩이 아는 기기와 설정의 기기가 같은지 한 번 확인합니다 (이름 오타를 일찍 찾기 위해)."""
        expected = {d.name for d in self.cfg.devices if d.mac and d.kind != DeviceKind.ROUTER}
        if self._seen_devices and self._seen_devices != expected:
            self.state.warn("judge_device_mismatch")
            self.bus.publish("hub.notice", {
                "code": "judge_device_mismatch",
                "only_in_config": sorted(expected - self._seen_devices),
                "only_on_judge": sorted(self._seen_devices - expected)})
        self._mismatch_checked = True

    def tick(self) -> None:
        self.pump()
        with self._lock:
            now = self.now()
            self.state.tick()
            if not self._mismatch_checked and self._seen_devices and now - self._started_at > 3.0:
                self._check_devices()
            changed = self.state.version != self._last_snapshot_v
            if (changed and now - self._last_snapshot_t >= SNAPSHOT_MIN_GAP_SEC) or \
                    now - self._last_snapshot_t >= SNAPSHOT_HEARTBEAT_SEC:
                self._last_snapshot_v, self._last_snapshot_t = self.state.version, now
                snap = self.state.snapshot()
            else:
                snap = None
        if snap is not None:
            self.bus.publish("state.snapshot", snap)

    def run_forever(self, period: float = 0.1) -> None:
        while not self._stop.is_set():
            self.tick()
            time.sleep(period)

    def stop(self) -> None:
        self._stop.set()
        self.bus.close()
