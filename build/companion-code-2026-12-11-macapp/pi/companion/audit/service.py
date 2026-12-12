"""감사 서비스: 통신 통계를 모아 단계별 감사를 돌리고, 필요하면 판사 칩에 부탁합니다.

감사가 듣는 것 (버스가 그 밖의 주제는 구독조차 거절합니다)
    judge.stat    판사 칩이 전파로 직접 잰 기기별 송신량
    judge.event   판사 칩의 사건 (차단, 승인 등)
    exec.intent   행정이 지금 하려는 일의 "코드" (글자 설명은 오지 않습니다)

감사가 내는 것
    audit.verdict 기기별 판정 (정상, 검토, 위험)과 어느 감사자가 냈는지
    audit.window  기기별 숫자 12개 그대로 (실험 기록용. 버스 규칙상 행정과 화면은 들을 수 없고,
                  허브와 도구 역할만 들을 수 있습니다. 감사자가 무엇을 보는지 행정이 알 필요는 없으므로)
    audit.health  감사 자신의 상태
    judge.cmd     cut (위험일 때) 또는 req (검토일 때). 승인이나 복구는 낼 수 없습니다.

판정 주기는 1분(설정 가능)입니다. 판사 칩은 감사를 기다리지 않고 3초 만에 스스로 끊으므로,
감사는 "느리지만 여러 숫자를 함께 보는" 두 번째 눈입니다.
"""

from __future__ import annotations

import csv
import logging
import os
import threading
import time
from collections import deque
from typing import Callable, Optional

from ..bus import Bus
from ..config import Config
from ..enrolled import JudgeDevices
from ..model import DeviceKind, ExecAction, JudgeState, Verdict
from .audit_input import AuditInput
from .cascade import Cascade
from .collect import Baseline, CollectError, Collector, SystemSource, make_source
from .features import FEATURE_NAMES
from .llm_audit import build_auditors
from .number_auditor import MLPClassifier, load_auditor

log = logging.getLogger("companion.audit")


def sustained_max(values, n: int) -> int:
    """n 초 연속으로 유지된 송신량 가운데 가장 큰 값. 1초짜리 튐은 무시합니다 (판사 칩의 기준과 같은 생각)."""
    vals = list(values)
    if not vals:
        return -1
    n = max(1, min(n, len(vals)))
    return max(min(vals[i:i + n]) for i in range(len(vals) - n + 1))


_practice_cache: dict[int, object] = {}


def practice_model(seed: int = 0):
    """모의 데이터(synthetic.py)로 만든 연습용 숫자 감사관. 만드는 데 몇 초 걸려서 한 번 만들면 다시 씁니다."""
    if seed not in _practice_cache:
        from . import synthetic
        x, y = synthetic.make_dataset(n_per_class=synthetic.PRACTICE_ROWS_PER_CLASS, seed=seed)
        _practice_cache[seed] = MLPClassifier.train(x, y, epochs=250, lr=0.01, seed=seed,
                                                    class_weight=[1.0, 1.5, 1.5])
    return _practice_cache[seed]


def load_or_bootstrap(cfg: Config) -> tuple[object, str]:
    """숫자 감사관 모델을 불러옵니다. 파일이 없으면 모의 데이터로 연습용 모델을 만들어 씁니다.

    돌려주는 둘째 값은 상태 코드입니다: "ok" 또는 "practice_model".
    연습용 모델은 팀의 실제 통신을 배운 것이 아니라 rule.py 의 기준을 흉내 낸 것이므로, 실험 수치를
    내기 전에 반드시 `python -m companion train` 으로 바꿔야 합니다.
    """
    path = cfg.resolve(cfg.audit.model_path)
    if os.path.exists(path):
        return load_auditor(path), "ok"
    return practice_model(), "practice_model"


class AuditService:
    def __init__(self, cfg: Config, bus: Bus, cascade: Cascade, collector: Collector, source,
                 now: Callable[[], float] = time.time, model_health: str = "ok",
                 window_log: Optional[str] = None):
        self.cfg, self.bus, self.cascade = cfg, bus, cascade
        self.collector, self.source, self.now = collector, source, now
        self.model_health = model_health
        self.window_log = window_log
        self._devices = [d for d in cfg.devices if d.mac and d.kind != DeviceKind.ROUTER]
        self._names = {d.name for d in self._devices}
        self._bps: dict[str, deque] = {d.name: deque(maxlen=600) for d in self._devices}
        self._judge_state: dict[str, JudgeState] = {d.name: JudgeState.NORMAL for d in self._devices}
        self._intent: dict[str, tuple[ExecAction, float]] = {}
        self._last_req: dict[str, float] = {}
        self._last_cut: dict[str, float] = {}
        self._pending: Optional[str] = None        # 판사 칩이 지금 버튼을 기다리고 있는 기기
        self._approved_seen: set[str] = set()      # 지난 판정 뒤로 한 번이라도 승인 상태였던 기기
        self._polls = 0
        self._collect_problem = ""           # 통신 기록을 못 읽고 있는 까닭 (읽히면 빈 글)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.last_results: dict[str, dict] = {}
        self._judge_devices = JudgeDevices(cfg)          # 판사 칩 버튼으로 등록한 기기 (enrolled.py)

    # ---- 구성 ----
    @classmethod
    def from_config(cls, cfg: Config, bus: Bus, source=None, now: Callable[[], float] = time.time,
                    rng=None) -> "AuditService":
        model, health = load_or_bootstrap(cfg)
        llm_a, llm_b = build_auditors(cfg.audit.llm)
        cascade = Cascade(model, llm_a, llm_b, spot_check_rate=cfg.audit.spot_check_rate,
                          rotate=cfg.audit.rotate, rng=rng)
        baseline = Baseline(cfg.resolve(cfg.network.baseline_path))
        collector = Collector(list(cfg.devices), cfg.network.home_net, baseline)
        window_log = cfg.window_log_path if cfg.audit.learn_baseline else None
        return cls(cfg, bus, cascade, collector, source or make_source(cfg),
                   now=now, model_health=health, window_log=window_log)

    def start(self) -> None:
        self.bus.subscribe("judge.stat", self._on_stat)
        self.bus.subscribe("judge.event", self._on_event)
        self.bus.subscribe("judge.devices", self._on_devices)
        self.bus.subscribe("exec.intent", self._on_intent)

    def _on_devices(self, topic: str, p: dict) -> None:
        if self._judge_devices.apply(p):
            self.refresh_devices()

    def refresh_devices(self) -> None:
        """기기 목록이 바뀌었다 (판사 칩 버튼 등록): 판정할 기기 표를 다시 만듭니다. 쌓아 둔 숫자는 그대로."""
        devices = [d for d in self.cfg.devices if d.mac and d.kind != DeviceKind.ROUTER]
        with self._lock:
            self._devices = devices
            self._names = {d.name for d in devices}
            self._bps = {d.name: self._bps.get(d.name) or deque(maxlen=600) for d in devices}
            self._judge_state = {d.name: self._judge_state.get(d.name, JudgeState.NORMAL) for d in devices}
            self.collector.devices = list(self.cfg.devices)

    # ---- 듣기 ----
    def _on_stat(self, topic: str, p: dict) -> None:
        name = p.get("device")
        if name not in self._names:
            return
        with self._lock:
            self._bps[name].append(int(p.get("bps", 0)))
            try:
                self._judge_state[name] = JudgeState(p.get("state"))
            except ValueError:
                pass
            if self._judge_state[name] == JudgeState.APPROVED:
                self._approved_seen.add(name)

    def _on_event(self, topic: str, p: dict) -> None:
        name, what = p.get("device"), str(p.get("what", ""))
        with self._lock:
            if what.startswith("boot_channel_"):
                self._pending = None
                for n in self._judge_state:
                    self._judge_state[n] = JudgeState.NORMAL
            if name not in self._names:
                return
            if what == "approval_requested":
                self._pending = name
            elif what in ("approved_by_button", "approval_timeout", "approval_cancelled"):
                if self._pending == name:
                    self._pending = None
            elif what == "req_busy":
                self._last_req.pop(name, None)     # 판사 칩이 바빠서 못 물었다: 다음 차례에 다시 부탁한다
            if what.startswith("cut_") and what != "cut_not_possible_no_relay":
                self._judge_state[name] = JudgeState.CUT
            elif what in ("approved_by_button", "restored_by_button", "approved"):
                self._judge_state[name] = JudgeState.APPROVED
                self._approved_seen.add(name)
            elif what in ("approval_expired", "approval_revoked_by_button", "normal"):
                self._judge_state[name] = JudgeState.NORMAL
            elif what == "cut":
                self._judge_state[name] = JudgeState.CUT

    def _on_intent(self, topic: str, p: dict) -> None:
        name = p.get("device")
        if name not in self._names:
            return
        try:
            action = ExecAction(p.get("action"))
        except ValueError:
            return
        with self._lock:
            self._intent[name] = (action, self.now())

    # ---- 한 번의 판정 ----
    def _hour(self, now: float) -> float:
        t = time.localtime(now)
        return t.tm_hour + t.tm_min / 60.0

    def poll_once(self) -> dict[str, dict]:
        """통계를 한 번 모아 기기마다 판정합니다. {기기 이름: 내보낸 판정} 을 돌려줍니다."""
        now = self.now()
        interval = self.cfg.audit.poll_interval_sec
        with self._lock:
            devices = list(self._devices)
            states = dict(self._judge_state)
            bps = {n: list(q) for n, q in self._bps.items()}
            for q in self._bps.values():
                q.clear()
            intents = {n: a for n, (a, ts) in self._intent.items() if now - ts <= 2 * interval}
            seen_approved = self._approved_seen
            self._approved_seen = {n for n, s in states.items() if s == JudgeState.APPROVED}
        # 이번 구간(지난 판정부터 지금까지)의 숫자에는 승인이 끝나기 전의 통신도 들어 있다. 구간 안에서
        # 한 번이라도 승인 상태였으면 승인된 구간으로 센다. 안 그러면 사람이 영상을 다 보고 승인을 거둔
        # 직후의 판정이 "승인 없는 대량 전송"으로 보여 멀쩡한 카메라를 끊게 된다.
        approved = {n: s == JudgeState.APPROVED or n in seen_approved for n, s in states.items()}
        learning = self.cfg.audit.learn_baseline
        try:
            ct, ng = self.source.read()
            windows = self.collector.collect(ct, ng, self._hour(now), approved,
                                             update_baseline=learning, now=now)
        except CollectError as e:
            # 흔한 까닭(명령이 없음, 권한이 없음, 핫스팟이 아직 없음)은 한 줄로, 까닭이 바뀔 때만 적는다
            if str(e) != self._collect_problem:
                log.warning("cannot read traffic records: %s", e)
            self._collect_problem = str(e)
            self.bus.publish("audit.health", {"code": "collect_failed"})
            return {}
        except Exception:
            log.exception("collect failed")
            self._collect_problem = "unexpected error"
            self.bus.publish("audit.health", {"code": "collect_failed"})
            return {}
        if self._collect_problem:
            log.info("traffic records readable again")
            self._collect_problem = ""
        self._polls += 1
        results: dict[str, dict] = {}
        ask: list[tuple[float, object]] = []       # 사람에게 물어볼 후보 (점수, 기기)
        if self._polls >= 2:                       # 첫 번째는 기준 잡기라 판정하지 않는다
            for d in devices:
                w = windows.get(d.name)
                if w is None or d.name not in self.collector.seen_devices:
                    continue                       # 망에 없는 기기는 판정할 숫자가 없다
                inp = AuditInput.from_window(
                    w, judge_bps=sustained_max(bps.get(d.name, ()), d.sustain_sec),
                    thresh_bps=int(d.thresh_bps), judge_state=states[d.name],
                    exec_action=intents.get(d.name, ExecAction.NONE))
                if learning:
                    # 정상 수집 기간: "평소"를 배우는 중이라 판정하지 않고 숫자만 쌓는다
                    if self.window_log:
                        self._log_window(now, d.name, inp)
                    continue
                res = self._evaluate(d, inp)
                out = {
                    "device": d.name, "verdict": res.final.value, "auditor": res.last_auditor,
                    "score": round(float(res.number.score), 4), "threshold": round(res.threshold, 4),
                    "action": res.action, "latency_ms": round(res.latency_ms, 1),
                    "stages": [s.to_dict() for s in res.stages],
                    "numbers": {"tx_per_min": int(inp.feature("tx_bytes")),
                                "tx_vs_usual": round(inp.feature("tx_vs_baseline"), 2),
                                "external_ratio": round(inp.feature("external_ratio"), 2),
                                "new_destinations": int(inp.feature("new_dest_count")),
                                "judge_bps": inp.judge_bps},
                }
                results[d.name] = out
                self.bus.publish("audit.verdict", out)
                self.bus.publish("audit.window", {"device": d.name, "verdict": res.final.value,
                                                  "vector": [round(float(x), 6) for x in inp.features]})
                if self._wants_request(d, res.final, states[d.name], now):
                    ask.append((float(res.number.score), d))
            self._request_one(ask, now)
            if learning:
                try:
                    self.collector.baseline.save()
                except OSError:
                    log.exception("baseline save failed")
        self.last_results = results
        self.bus.publish("audit.health", {"code": self._health(learning)})
        return results

    def _evaluate(self, device, inp: AuditInput):
        """한 기기의 판정. 감사자에게 넘어가는 것은 inp(숫자와 정해진 항목)뿐이고 기기 이름도 가지 않습니다.

        device 는 판정 절차를 바꿔 끼우는 비교 실험(experiment/single_ai.py)을 위한 자리입니다.
        """
        return self.cascade.evaluate(inp)

    def _health(self, learning: bool) -> str:
        if self.collector.acct_enabled is False:
            return "no_byte_counts"        # conntrack 바이트 세기가 꺼져 있다 (deploy/setup_pi.sh)
        if self._polls < 2:
            return "starting"
        if learning:
            return "learning_baseline"
        return self.model_health

    def _wants_request(self, d, final: Verdict, state: JudgeState, now: float) -> bool:
        """판정에 따라 판사 칩에 부탁합니다. 위험이면 바로 cut 을 내고, 검토이면 물어볼 후보인지 알려 줍니다.

        릴레이가 없는 기기(220V)는 판정만 내고 부탁하지 않습니다 (판사 칩이 끊을 수 없으므로).

        비교 실험용 방식에서는 다릅니다. none 은 아무것도 부탁하지 않고, single_ai 는 끊기만 합니다
        (사람에게 묻는 버튼 절차가 없는 방식이라서).
        """
        mode = self.cfg.protection
        if mode == "none" or not d.can_cut or state == JudgeState.CUT:
            return False
        if final == Verdict.HIGH_RISK:
            if now - self._last_cut.get(d.name, -1e9) >= 5.0:
                self._last_cut[d.name] = now
                self.bus.publish("judge.cmd", {"verb": "cut", "device": d.name, "reason": "audit_high_risk"})
            return False
        return (mode == "separation" and final == Verdict.REVIEW and state == JudgeState.NORMAL
                and now - self._last_req.get(d.name, -1e9) >= self.cfg.audit.review_cooldown_sec)

    def _request_one(self, ask: list, now: float) -> None:
        """검토 판정이 여럿이어도 한 번에 한 기기만 묻습니다 (판사 박스의 버튼은 하나).

        점수가 가장 높은 기기부터 묻고, 나머지는 다음 차례로 미룹니다.
        """
        with self._lock:
            busy = self._pending is not None
        if busy or not ask:
            return
        _score, d = max(ask, key=lambda x: x[0])
        self._last_req[d.name] = now
        self.bus.publish("judge.cmd", {"verb": "req", "device": d.name, "reason": "audit_review"})

    def _log_window(self, now: float, name: str, inp: AuditInput) -> None:
        """정상 수집 기간에 숫자 12개를 CSV 로 쌓습니다 (train 이 이 파일로 학습합니다)."""
        try:
            new = not os.path.exists(self.window_log)
            os.makedirs(os.path.dirname(self.window_log) or ".", exist_ok=True)
            with open(self.window_log, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["ts", "device", *FEATURE_NAMES])
                w.writerow([int(now), name, *[f"{x:.6g}" for x in inp.features]])
        except OSError:
            log.exception("window log failed")

    # ---- 계속 돌기 ----
    def run_forever(self) -> None:
        interval = max(1.0, float(self.cfg.audit.poll_interval_sec))
        self.bus.publish("audit.health", {"code": "starting"})
        while not self._stop.is_set():
            try:
                self.poll_once()
            except Exception:
                log.exception("audit poll failed")
            self._stop.wait(interval)

    def stop(self) -> None:
        self._stop.set()
