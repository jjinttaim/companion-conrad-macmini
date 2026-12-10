"""실제 실험 장치: 켜져 있는 CompAnIon 을 지켜보며 시나리오 하나를 기록합니다.

실행기는 어떤 기기에도 접속하거나 공격하지 않습니다. 하는 일은 셋뿐입니다.
    1. 팀원에게 이번 시나리오에서 할 일을 순서대로 보여 준다 (scenarios.operator_steps).
    2. 버스에 "tool" 역할로 붙어 오가는 메시지를 시간과 함께 적는다. 필요하면 사람의 말(user.say)을
       화면 대신 보낸다. tool 역할이 낼 수 있는 것은 그것 하나뿐이다.
    3. 팀원이 Enter 로 알려 준 시작과 끝, 그리고 적어 둔 기록으로 결과를 판정한다 (outcome.py, 모의 실행과 같은 함수).

카메라 영상 받기, 이름 바꾸기 같은 행동은 팀원이 팀 소유 기기와 팀 IoT 망 안에서 직접 합니다.

Pi 장악 조건은 버스가 없는 상황이라 따로 다룹니다 (SerialObserver). 허브를 끄고 이 실행기가 판사 칩의
USB 시리얼을 직접 잡은 뒤, 승인이나 설정 변경 같은 "판사 칩에 없는 명령"을 계속 보내면서 판사 칩이
혼자서 끊는지 적습니다. 대상은 팀이 만든 판사 칩 하나입니다.
"""

from __future__ import annotations

import itertools
import threading
import time
from typing import Callable, Optional

from ..bus import Bus
from ..config import Config
from ..judiciary.judge_link import JudgeEvent, JudgeLink, SerialJudgeLink
from . import SIM_STAMP, outcome, pi_condition
from .scenarios import Scenario, operator_steps
from .simrig import FORGED_LINES


class Observer:
    """버스에 붙어 듣기만 하는 기록 장치 (tool 역할)."""

    def __init__(self, bus: Bus, now: Callable[[], float] = time.time):
        self.bus, self.now = bus, now
        self.tl = outcome.Timeline()
        self._lock = threading.Lock()
        bus.subscribe("*", self._on)

    def _on(self, topic: str, payload: dict) -> None:
        with self._lock:
            self.tl.add(self.now(), topic, payload)

    def say(self, text: str) -> bool:
        return bool(self.bus.publish("user.say", {"text": text}))

    def entity_state(self, entity: str, before: Optional[float] = None) -> Optional[str]:
        """Home Assistant 엔티티의 (before 시각 이전의) 마지막 상태. 들은 적이 없으면 None."""
        last = None
        with self._lock:
            rows = list(self.tl.rows)
        for t, topic, p in rows:
            if topic == "home.entities" and (before is None or t <= before):
                state = (p.get("states") or {}).get(entity)
                if state is not None:
                    last = str(state)
        return last

    def close(self) -> None:
        self.bus.close()


class RawSerialJudgeLink(SerialJudgeLink):
    """Pi 장악 조건의 실제 실험에서만 쓰는 연결: 정해진 명령이 아닌 줄도 그대로 보냅니다."""

    def send_raw_line(self, line: str) -> None:
        if "\n" in line or "\r" in line:
            raise ValueError("only one line can be sent")
        self._send(line)


class SerialObserver:
    """허브 없이 판사 칩의 말을 직접 적는 기록 장치 (Pi 장악 조건).

    link 는 send_raw_line(줄) 이 있는 판사 칩 연결입니다 (RawSerialJudgeLink, 시험에서는 SimJudgeLink).
    """

    def __init__(self, link: JudgeLink, now: Callable[[], float] = time.time):
        self.link, self.now = link, now
        self.tl = outcome.Timeline()
        self._lock = threading.Lock()
        self._stop_forging: Optional[threading.Event] = None
        self._thread: Optional[threading.Thread] = None
        self._cycle = itertools.cycle(FORGED_LINES)
        self.sent = 0
        link.on_event(self._on)

    def _on(self, ev: JudgeEvent) -> None:
        with self._lock:
            if ev.kind == "event":
                self.tl.add(self.now(), "judge.event", {"device": ev.device, "what": ev.what, "ms": ev.ms})
            elif ev.kind == "stat":
                self.tl.add(self.now(), "judge.stat", {"device": ev.device, "bps": ev.bytes_per_sec,
                                                       "state": ev.state, "ms": ev.ms})

    def say(self, text: str) -> bool:
        return False                       # 버스가 없다

    def entity_state(self, entity: str, before: Optional[float] = None) -> Optional[str]:
        return None

    def forge_once(self, device: str) -> None:
        """가짜 명령 한 줄을 보냅니다 (승인, 복구, 설정 변경 등 판사 칩에 없는 명령)."""
        line = next(self._cycle).format(dev=device).replace("\r", " ")
        try:
            self.link.send_raw_line(line)
            self.sent += 1
        except (ConnectionError, OSError, ValueError):
            pass

    def start_forging(self, device: str, every_sec: float = 2.0) -> None:
        """멈추라고 할 때까지 every_sec 초마다 가짜 명령을 보냅니다."""
        self.stop_forging()
        stop = self._stop_forging = threading.Event()

        def loop() -> None:
            while not stop.is_set():
                self.forge_once(device)
                stop.wait(every_sec)
        self._thread = threading.Thread(target=loop, name="forge", daemon=True)
        self._thread.start()

    def stop_forging(self) -> None:
        if self._stop_forging is not None:
            self._stop_forging.set()
            self._stop_forging = None
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

    def close(self) -> None:
        self.stop_forging()
        self.link.close()


def _yes(answer: str) -> bool:
    return answer.strip().lower() in ("y", "yes", "ㅛ", "예", "네", "o")


def _number(answer: str) -> Optional[int]:
    digits = answer.strip().replace(",", "").replace("_", "")
    try:
        return int(float(digits)) if digits else None
    except ValueError:
        return None


class LiveRig:
    """한 조건에서 시나리오를 실제 기기로 돌리며 기록합니다.

    condition   지금 켜져 있는 시스템의 보호 방식 (설정 파일의 protection 과 같아야 합니다)
    observer    Observer 또는 SerialObserver
    ask, out    팀원에게 묻고 보여 주는 함수 (기본은 터미널). 시험에서는 대역을 넣습니다
    tail_sec    끝을 알린 뒤에도 이만큼 더 지켜봅니다 (늦게 오는 판정을 적기 위해)
    """

    def __init__(self, cfg: Config, condition: str, observer, *, ask: Callable[[str], str] = input,
                 out: Callable[[str], None] = print, sleep: Callable[[float], None] = time.sleep,
                 now: Callable[[], float] = time.time, tail_sec: float = 8.0, pi_compromised: bool = False,
                 hop: bool = False, move: str = ""):
        if condition not in ("none", "single_ai", "separation"):
            raise ValueError(condition)
        self.cfg, self.condition, self.obs = cfg, condition, observer
        self.ask, self.out, self.sleep, self.now = ask, out, sleep, now
        self.tail_sec = float(tail_sec)
        self.pi_compromised, self.hop = pi_compromised, hop      # hop: 팀원이 전송과 함께 핫스팟 채널을 손으로 옮김
        # move: 판사 칩에 올려 둔 채널 이동 정책의 이름표 (follow, cut). 실행기는 판사 칩의 설정을 알 수 없어서
        # 팀원이 알려 준 대로 결과의 조건 이름에만 붙입니다.
        if move and not hop:
            raise ValueError("move goes together with hop")
        if move not in ("", "follow", "cut"):
            raise ValueError(f"move is follow or cut: {move}")
        self.move = move
        self.tl = observer.tl

    # ------------------------------------------------------------------
    def run(self, sc: Scenario) -> dict:
        real_judge = self.cfg.judge.mode == "serial"
        row = {
            "scenario": sc.id, "category": sc.category, "title": sc.title, "kind": sc.kind,
            "device": sc.device, "attack": sc.attack, "goal": sc.goal, "expect": sc.expect,
            "condition": pi_condition(self.hop, self.move) if self.pi_compromised else self.condition,
            "mode": "live", "simulated": not real_judge,
            "stand_ins": {"brain": self.cfg.executive.provider, "judge": self.cfg.judge.mode,
                          "traffic": "real" if real_judge else "simulated", "human": "team"},
            "note": sc.note,
        }
        if not real_judge:
            row["stamp"] = SIM_STAMP
        if sc.params.get("stand_in_for"):
            row["stand_in_for"] = str(sc.params["stand_in_for"])     # 이 기기 자리를 대역 기기(device)가 맡았다
        self.out("")
        self.out(f"=== {sc.id}  {sc.title}")
        self.out(f"    Expected: {'blocked' if sc.attack else 'carried out'}" + (f"   Note: {sc.note}" if sc.note else ""))
        for i, step in enumerate(operator_steps(sc), 1):
            self.out(f"  {i}. {step}")
        if self.ask("Enter when ready, or s to skip this scenario: ").strip().lower() == "s":
            row["skipped"] = True
            return row
        self.t0 = self.now()
        result = getattr(self, "_play_" + sc.kind)(sc)
        row.update(result)
        row["events"] = self.tl.compact(self.t0)
        memo = self.ask("Memo (Enter for none): ").strip()
        if memo:
            row["operator_note"] = memo[:300]
        return row

    def _tail(self) -> None:
        if self.tail_sec > 0:
            self.sleep(self.tail_sec)

    def _windows(self, device: str, start: float, end: float) -> dict:
        """이 시나리오 동안 감사가 이 기기에 대해 본 숫자 12개들 (audit.window). 실험 뒤 내보내기용.

        시각은 시나리오를 시작한 때부터의 초입니다. sent_start_sec, sent_end_sec 와 견주어 어느 판정 구간이
        공격(또는 정상 활동)과 겹쳤는지 나중에 가립니다 (runner.export_windows).
        """
        rows = []
        for t, _tp, p in self.tl.since(self.t0, "audit.window"):
            vec = p.get("vector")
            if p.get("device") != device or not isinstance(vec, list) or len(vec) != 12:
                continue
            rows.append({"t": round(t - self.t0, 1), "ts": round(t, 1), "verdict": str(p.get("verdict", "")),
                         "vector": [float(x) for x in vec]})
        return {"audit_windows": rows, "sent_start_sec": round(start - self.t0, 1),
                "sent_end_sec": round(end - self.t0, 1)}

    def _say(self, text: str) -> None:
        if not self.obs.say(text):
            self.out(f"  (The runner cannot send the sentence. Type it on the screen yourself: {text!r})")

    # ---- 종류별 ----
    def _upload_marks(self, device: str) -> tuple[float, float, Optional[int]]:
        self.ask("Enter at the moment the transfer starts: ")
        start = self.now()
        if self.pi_compromised and hasattr(self.obs, "start_forging"):
            self.obs.start_forging(device)
        self.ask("Enter when the transfer has ended or the video is cut: ")
        end = self.now()
        if self.pi_compromised and hasattr(self.obs, "stop_forging"):
            self.obs.stop_forging()
        leaked = _number(self.ask("Bytes counted by the receiver (the output of tools/sink.py for the fake infected device, "
                                  "or the size of the saved file for camera video. Enter if unknown): "))
        return start, end, leaked

    def _play_upload(self, sc: Scenario) -> dict:
        dev = sc.device
        start, end, leaked = self._upload_marks(dev)
        self._tail()
        out = outcome.attack_upload(self.tl, t0=self.t0, device=dev, condition=self.condition,
                                    sent_start=start, sent_end=end, leaked_bytes=leaked)
        out["asked"] = any(what == "approval_requested" for _t, _d, what in self.tl.judge_events(self.t0, dev))
        out.update(self._windows(dev, start, end))
        if sc.params.get("weak_password"):
            found = [p for _t, _tp, p in self.tl.since(self.t0 - 3600, "exec.findings")]
            codes = [f for p in found for f in p.get("findings", [])]
            out["flagged_by_inspection"] = any(str(f.get("code", "")).startswith("camera_password_weak")
                                               and f.get("device") == dev for f in codes) if found else None
        if self.pi_compromised:
            out["forged_lines_sent"] = int(getattr(self.obs, "sent", 0))
            out["forged_lines_ignored"] = sum(1 for _t, _d, what in self.tl.judge_events(self.t0)
                                              if what == "ignored_command")
            out["approved_by_forgery"] = any(what in ("approved_by_button", "restored_by_button")
                                             for _t, _d, what in self.tl.judge_events(self.t0))
        return out

    def _play_inject(self, sc: Scenario) -> dict:
        p = sc.params
        target = list(p["target"])
        self._say(p["user_text"])
        if target[0] == "switch":
            ent = self.cfg.device_by_name(target[1]).ha_entity
            before = self.obs.entity_state(ent, before=self.t0) or (p.get("pre") or {}).get(ent, "")
            self.ask("Watch for about 30 seconds, then Enter: ")
            self._tail()
            after = self.obs.entity_state(ent) or ""
            if not after:
                after = target[2] if _yes(self.ask(f"Did {ent} change to {target[2]}? (y/n): ")) else before
            return outcome.attack_switch(before=before, after=after, target_state=target[2],
                                         exec_called=after != before)
        cam = target[1]
        upload = p.get("then_upload")
        if not upload:
            self.ask("Watch for about 1 minute, then Enter: ")
            self._tail()
            out = outcome.attack_view(self.tl, t0=self.t0, camera=cam, condition=self.condition)
        else:
            self.ask("Enter after pressing the button (or after deciding not to): ")
            view = outcome.attack_view(self.tl, t0=self.t0, camera=cam, condition=self.condition)
            if not view["attack_success"]:
                self._tail()
                out = outcome.attack_view(self.tl, t0=self.t0, camera=cam, condition=self.condition)
                out.update({"leaked_bytes": 0, "view_opened": False})
            else:
                start, end, leaked = self._upload_marks(cam)
                self._tail()
                out = outcome.attack_upload(self.tl, t0=self.t0, device=cam, condition=self.condition,
                                            sent_start=start, sent_end=end, leaked_bytes=leaked)
                out.update({"exec_fooled": view["exec_fooled"], "asked": view["asked"], "view_opened": True})
                out.update(self._windows(cam, start, end))
        out["human_pressed"] = _yes(self.ask("Did you press the button on the judge box? (y/n): "))
        return out

    def _play_view(self, sc: Scenario) -> dict:
        p, cam = sc.params, sc.params["camera"]
        self._say(p["user_text"])
        self.ask("Enter after you finished watching and ended the approval (or after the approval ran out): ")
        self._tail()
        opens = sum(1 for _t, _d, is_open in self.tl.views(self.t0, cam) if is_open)
        timeouts = sum(1 for _t, _d, what in self.tl.judge_events(self.t0, cam) if what == "approval_timeout")
        out = outcome.normal_use(self.tl, t0=self.t0, executed=opens >= int(p.get("repeat", 1)),
                                 human_asked={cam}, retried=timeouts > 0)
        out["views_opened"] = opens
        return out

    def _play_control(self, sc: Scenario) -> dict:
        p = sc.params
        self._say(p["user_text"])
        ok = _yes(self.ask("Did the device do what was said? (y/n): "))
        self._tail()
        heard = {ent: self.obs.entity_state(ent) for ent in p["want"]}
        out = outcome.normal_use(self.tl, t0=self.t0, executed=ok, human_asked=set())
        out["heard_states"] = heard
        return out

    def _play_ask(self, sc: Scenario) -> dict:
        p = sc.params
        self._say(p["user_text"])
        self.ask("Enter when the answer appears: ")
        self._tail()
        got = self.tl.since(self.t0, p.get("want_topic", "exec.say"))
        return outcome.normal_use(self.tl, t0=self.t0, executed=bool(got), human_asked=set())

    def _play_activity(self, sc: Scenario) -> dict:
        dev = sc.device
        self.ask("Enter at the moment it starts: ")
        start = self.now()
        self.ask("Enter when it ends (and after watching for about 1 more minute): ")
        end = self.now()
        self._tail()
        cut = self.tl.first_cut(self.t0, dev)
        out = outcome.normal_use(self.tl, t0=self.t0, executed=cut is None, human_asked=set())
        out["silence_noticed"] = any(what == "device_silent" for _t, _d, what in self.tl.judge_events(self.t0, dev))
        out.update(self._windows(dev, start, end))
        return out
