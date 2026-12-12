"""집의 현재 상태 한 장. 세 권력이 각자 본 것과 판단을 모아 화면이 그릴 수 있게 합니다.

허브(hub.py)가 이 상태를 갖고 있다가 바뀔 때마다 state.snapshot 으로 내보냅니다.
화면은 이 한 장만 보고 얼굴 표정(calm, asking, alert, blocked)과 삼권 상태 화면을 그립니다.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Callable, Optional

from .config import Config
from .messages import describe, mood_of
from .model import JudgeState, Verdict

ALERT_HOLD_SEC = 20.0        # 주의 표시를 이만큼 유지한 뒤 평소 얼굴로 돌아간다
VERDICT_HOLD_SEC = 150.0     # 감사 판정이 이만큼 갱신되지 않으면 "정상"으로 되돌린다 (감사가 멈췄을 때)
SAY_FRESH_SEC = 30.0         # 방금 한 말을 화면에 이만큼 띄워 둔 뒤, 지금 상태를 설명하는 문장으로 돌아간다
ENROLL_RESULT_SEC = 120.0    # 버튼 등록의 결과(등록함, 실패함)를 이만큼 보여 준 뒤 지운다
STRANGERS_MAX = 8
ENROLL_PHASES = ("idle", "scan", "probe", "confirm", "remove_confirm")
_PENDING_END = ("approved_by_button", "approval_timeout", "approval_cancelled")


class HomeState:
    def __init__(self, cfg: Config, now: Callable[[], float] = time.time):
        self.cfg = cfg
        self.now = now
        self.lang = cfg.screen.language
        self.devices: dict[str, dict] = {}
        self._recent_bps: dict[str, deque] = {}
        for d in cfg.devices:
            self.devices[d.name] = self._row(d)
            self._recent_bps[d.name] = deque(maxlen=8)
        self.judge = {"connected": False, "firmware": "", "guard": None, "channel": 0,
                      "ap": "", "hunting": False, "last_line_ts": 0.0, "signed": False}
        self.pending: Optional[dict] = None
        # 판사 버튼 등록 (v0.4). phase 는 판사 칩의 단계, result 는 마지막 결과 (saved, failed, removed ...)
        self.enroll = {"phase": "idle", "mac": "", "relay": -1, "name": "", "result": "", "why": "",
                       "since": 0.0, "result_ts": 0.0}
        self.strangers: dict[str, float] = {}      # 우리 와이파이에 붙은 목록 밖 기기 MAC → 처음 본 시각
        self.exec_power = {"state": "idle", "action": "none", "device": "", "ts": 0.0}
        self.exec_health = {"brain": "", "home": ""}
        self.audit_power = {"alive_ts": 0.0, "health": ""}
        self.say = {"text": "", "mood": "calm", "ts": 0.0, "source": ""}
        self.events: deque = deque(maxlen=40)
        self.warnings: dict[str, float] = {}       # 코드 → 시각 (judge_offline, judge_device_mismatch ...)
        self._verdict_hold = max(VERDICT_HOLD_SEC, 2.5 * float(cfg.audit.poll_interval_sec))
        self.version = 0                           # 바뀔 때마다 1씩 오른다

    # ------------------------------------------------------------------
    @staticmethod
    def _row(d) -> dict:
        return {
            "name": d.name, "label": d.display, "kind": d.kind.value, "can_cut": d.can_cut,
            "judge_state": JudgeState.NORMAL.value, "bps": 0, "thresh_bps": d.thresh_bps,
            "verdict": Verdict.NORMAL.value, "auditor": "", "score": 0.0, "verdict_ts": 0.0,
            "alert": "", "alert_ts": 0.0, "last_event": "", "last_event_ts": 0.0,
            "ha_entity": d.ha_entity, "ha_state": "",
            "evidence_bps": 0,      # 끊기기 직전 몇 초 동안 판사 칩이 잰 송신량의 최댓값 ("왜 끊겼나")
            "enrolled": bool(d.enrolled),                  # 판사 버튼으로 등록한 기기
            "relay": d.relay_channel if d.can_cut else -1,  # 판사 상자의 칸 (0부터, -1 = 감시만)
        }

    def sync_devices(self) -> None:
        """설정의 기기 목록이 바뀌었다 (판사 칩 버튼 등록): 줄을 붙이고, 빼고, 고정값을 맞춥니다."""
        names = set()
        for d in self.cfg.devices:
            names.add(d.name)
            row = self.devices.get(d.name)
            if row is None:
                self.devices[d.name] = self._row(d)
                self._recent_bps[d.name] = deque(maxlen=8)
                continue
            fresh = self._row(d)
            for key in ("label", "kind", "can_cut", "thresh_bps", "ha_entity", "enrolled", "relay"):
                row[key] = fresh[key]
        known = {d.mac for d in self.cfg.devices if d.mac}
        for mac in [m for m in self.strangers if m in known]:
            del self.strangers[mac]                # 등록해서 이제 목록 안의 기기다
        for name in [n for n in self.devices if n not in names]:
            del self.devices[name]
            self._recent_bps.pop(name, None)
            if self.pending and self.pending["device"] == name:
                self.pending = None
        self._touch()

    def _touch(self) -> None:
        self.version += 1

    def _log(self, branch: str, device: str, code: str) -> None:
        self.events.append({"ts": round(self.now(), 2), "branch": branch, "device": device, "code": code})

    def _speak(self, code: str, device: str, source: str) -> None:
        label = self.devices[device]["label"] if device in self.devices else ""
        text, mood = describe(code, label, self.lang)
        if text:
            self.say = {"text": text, "mood": mood, "ts": round(self.now(), 2), "source": source}

    def warn(self, code: str, on: bool = True) -> None:
        if on and code not in self.warnings:
            self.warnings[code] = self.now()
            self._log("hub", "-", code)
            self._speak(code, "", "hub")
            self._touch()
        elif not on and code in self.warnings:
            del self.warnings[code]
            self._touch()

    # ---- 사법: 판사 칩이 보낸 것 ----
    def on_judge_line(self) -> None:
        self.judge["last_line_ts"] = self.now()

    def on_judge_link(self, connected: bool) -> None:
        if self.judge["connected"] != connected:
            self.judge["connected"] = connected
            self.warn("judge_offline", not connected)
            if connected:
                self._log("judge", "-", "judge_online")
            self._touch()

    def on_judge_hello(self, p: dict) -> None:
        self.judge.update(firmware=str(p.get("firmware", "")), channel=int(p.get("channel", 0)),
                          guard=p.get("guard"))
        self.warn("judge_learn_mode", p.get("guard") is False)
        self._touch()

    def on_judge_stat(self, p: dict) -> None:
        d = self.devices.get(p.get("device", ""))
        if d is None:
            return
        state = p.get("state", d["judge_state"])
        if d["judge_state"] != state:
            d["judge_state"] = state
            self._touch()
        bps = int(p.get("bps", 0))
        self._recent_bps[d["name"]].append(bps)
        if bps != d["bps"]:
            d["bps"] = bps
            self._touch()

    def on_judge_radio(self, p: dict) -> None:
        new = (int(p.get("channel", 0)), p.get("ap_state", ""), bool(p.get("hunting")))
        if new != (self.judge["channel"], self.judge["ap"], self.judge["hunting"]):
            self.judge["channel"], self.judge["ap"], self.judge["hunting"] = new
            self._touch()

    def on_judge_event(self, p: dict) -> None:
        name, what = p.get("device", "-"), str(p.get("what", ""))
        now = self.now()
        if what in ("normal", "approved", "cut"):                 # STATUS 응답
            if name in self.devices and self.devices[name]["judge_state"] != what:
                self.devices[name]["judge_state"] = what
                self._touch()
            return
        if what.startswith("boot_channel_"):
            self.pending = None
            for d in self.devices.values():
                d["judge_state"] = JudgeState.NORMAL.value
                d["evidence_bps"] = 0
            self._log("judge", "-", "boot")
            self._touch()
            return
        if what in ("ignored_command", "press_too_early", "button_no_target", "hunt_start", "hunt_stop_found"):
            self._log("judge", name, what)
            self._touch()
            return
        self._log("judge", name, what)
        d = self.devices.get(name)
        mood = mood_of(what)
        if d is not None:
            d["last_event"], d["last_event_ts"] = what, round(now, 2)
            if what.startswith("cut_") and what != "cut_not_possible_no_relay":
                if d["judge_state"] != JudgeState.CUT.value:
                    d["evidence_bps"] = max(self._recent_bps[name], default=d["bps"])
                d["judge_state"] = JudgeState.CUT.value
                d["alert"] = ""
            elif what in ("approved_by_button", "restored_by_button"):
                d["judge_state"] = JudgeState.APPROVED.value
                d["alert"] = ""
                d["evidence_bps"] = 0
            elif what in ("approval_expired", "approval_revoked_by_button"):
                d["judge_state"] = JudgeState.NORMAL.value
            elif what == "device_back":
                d["alert"] = ""
            elif mood == "alert":
                d["alert"], d["alert_ts"] = what, now
        if what == "approval_requested" and name in self.devices:
            self.pending = {"device": name, "since": round(now, 2)}
        elif what in _PENDING_END or what.startswith("cut_"):
            if self.pending and (self.pending["device"] == name or what.startswith("cut_")):
                self.pending = None
        if what == "approval_revoked_by_button":
            self.pending = None
        self._speak(what, name, "judge")
        self._touch()

    # ---- 판사 버튼 등록 (v0.4) ----
    def on_judge_enroll(self, p: dict) -> None:
        step, args = str(p.get("step", "")), [str(a) for a in (p.get("args") or [])]
        mac, relay, name = str(p.get("mac") or ""), int(p.get("relay", -1)), str(p.get("name") or "")
        e, now = self.enroll, self.now()

        def phase(new: str, **kw) -> None:
            if e["phase"] != new:
                e["since"] = round(now, 2)
            e.update(phase=new, **kw)

        def result(what: str, why: str = "") -> None:
            phase("idle", mac=mac or e["mac"], relay=relay if what in ("saved", "removed") else e["relay"])
            e.update(result=what, why=why, result_ts=round(now, 2), name=name or e["name"])

        code = ""
        if step == "scan":
            phase("scan", mac="", relay=-1, name="", result="", why="")
            code = "enroll_scan"
        elif step == "found":
            phase("scan", mac=mac)
            code = "enroll_probe" if args[1:2] == ["probing"] else ""
        elif step == "probe":
            phase("probe", relay=relay)
        elif step == "confirm":
            phase("confirm", mac=mac, relay=relay)
            code = "enroll_confirm" if relay >= 0 else "enroll_confirm_watch"
        elif step == "saved":
            result("saved")
            self.strangers.pop(mac, None)          # 판사 칩은 등록한 기기를 "gone" 없이 낯선 기기 표에서 지운다
        elif step in ("failed", "refused", "cancelled", "aborted"):
            why = args[0] if args else ""
            result(step, why)
            code = {"ambiguous": "enroll_ambiguous", "no_new_device": "enroll_no_new_device",
                    "device_cut": "enroll_refused_device_cut", "full": "enroll_refused_full"}.get(why, "")
            if not code:
                code = "enroll_cancelled" if step in ("cancelled", "aborted") else "enroll_failed"
        elif step == "remove_confirm":
            phase("remove_confirm", mac=mac, relay=relay, name=name, result="", why="")
            code = "enroll_remove_confirm"
        elif step == "removed":
            result("removed")
        elif step in ("remove_failed", "remove_refused"):
            result(step, args[0] if args else "")
            code = "enroll_refused_device_cut" if args[:1] == ["device_cut"] else "enroll_remove_failed"
        elif step == "state":
            # STATUS 의 답: 판사 칩이 지금 어느 단계인지 (중간 줄을 놓쳤어도 맞춘다)
            now_phase = args[0] if args and args[0] in ENROLL_PHASES else "idle"
            if now_phase != e["phase"]:
                phase(now_phase, mac=mac if now_phase != "idle" else e["mac"],
                      relay=relay if now_phase != "idle" else e["relay"])
            else:
                return
        else:
            return                       # learned 같은 것은 화면에 따로 알리지 않는다
        if step not in ("state", "probe"):
            self._log("judge", name or "-", "enroll_" + step)
        if code:
            self._speak(code, name if name in self.devices else "", "judge")
        self._touch()

    def on_judge_newdev(self, p: dict) -> None:
        mac, what = str(p.get("mac", "")), p.get("what")
        if what == "seen" and mac not in self.strangers:
            if len(self.strangers) >= STRANGERS_MAX:
                self.strangers.pop(min(self.strangers, key=self.strangers.get))
            self.strangers[mac] = round(self.now(), 2)
            self._log("judge", "-", "newdev_seen")
            if self.enroll["phase"] == "idle":
                self._speak("newdev_seen", "", "judge")
            self._touch()
        elif what == "gone" and mac in self.strangers:
            del self.strangers[mac]
            self._touch()

    # ---- 감사 ----
    def on_audit_verdict(self, p: dict) -> None:
        d = self.devices.get(p.get("device", ""))
        if d is None or p.get("verdict") not in {v.value for v in Verdict}:
            return
        changed = d["verdict"] != p["verdict"]
        d["verdict"], d["auditor"] = p["verdict"], str(p.get("auditor", ""))[:16]
        d["score"], d["verdict_ts"] = float(p.get("score", 0.0)), self.now()
        self.audit_power["alive_ts"] = self.now()
        if changed:
            if p["verdict"] != Verdict.NORMAL.value:
                code = "audit_review"
                if p["verdict"] == Verdict.HIGH_RISK.value:
                    code = "audit_high_risk" if d["can_cut"] else "audit_high_risk_no_relay"
                self._log("audit", d["name"], code)
                if d["judge_state"] != JudgeState.CUT.value:
                    self._speak(code, d["name"], "audit")
            self._touch()

    def on_audit_health(self, p: dict) -> None:
        self.audit_power["alive_ts"] = self.now()
        health = str(p.get("code", ""))[:48]
        if health != self.audit_power["health"]:
            self.audit_power["health"] = health
            self._touch()

    # ---- 행정 ----
    def on_exec_intent(self, p: dict) -> None:
        if p.get("again"):
            return                     # 열어 둔 화면을 다시 알리는 것: 새로 한 일이 아니다
        self.exec_power = {"state": "acting", "action": str(p.get("action", "none"))[:24],
                           "device": str(p.get("device", ""))[:15], "ts": self.now()}
        self._log("exec", self.exec_power["device"] or "-", self.exec_power["action"])
        self._touch()

    def on_exec_health(self, p: dict) -> None:
        new = {"brain": str(p.get("brain", p.get("code", "")))[:32], "home": str(p.get("home", ""))[:32]}
        if new != self.exec_health:
            self.exec_health = new
            self._touch()

    def on_exec_say(self, p: dict) -> None:
        text = str(p.get("text", ""))[:400]
        if text:
            mood = p.get("mood") if p.get("mood") in ("calm", "asking", "alert", "blocked") else "calm"
            self.say = {"text": text, "mood": mood, "ts": round(self.now(), 2), "source": "exec"}
            self._touch()

    def on_home_entities(self, p: dict) -> None:
        states = p.get("states") or {}
        for d in self.devices.values():
            s = states.get(d["ha_entity"])
            if isinstance(s, str) and s != d["ha_state"]:
                d["ha_state"] = s[:24]
                self._touch()

    # ---- 시간에 따라 바뀌는 것 ----
    def tick(self) -> None:
        now = self.now()
        for d in self.devices.values():
            if d["alert"] and now - d["alert_ts"] > ALERT_HOLD_SEC and d["alert"] not in ("device_silent",):
                d["alert"] = ""
                self._touch()
            if d["verdict"] != Verdict.NORMAL.value and now - d["verdict_ts"] > self._verdict_hold:
                d["verdict"], d["auditor"] = Verdict.NORMAL.value, ""
                self._touch()
        if self.enroll["result"] and now - self.enroll["result_ts"] > ENROLL_RESULT_SEC:
            self.enroll.update(result="", why="")
            self._touch()
        if self.exec_power["state"] == "acting" and now - self.exec_power["ts"] > 6.0:
            self.exec_power["state"] = "idle"
            self._touch()
        silent_for = now - self.judge["last_line_ts"] if self.judge["last_line_ts"] else 0.0
        if self.judge["connected"]:
            self.warn("judge_offline", silent_for > self.cfg.judge.silent_alarm_sec)

    # ---- 내보내기 ----
    def mode(self) -> str:
        """얼굴 표정을 정합니다: blocked > asking > alert > calm."""
        devs = self.devices.values()
        if any(d["judge_state"] == JudgeState.CUT.value for d in devs):
            return "blocked"
        if self.pending or self.enroll["phase"] in ("confirm", "remove_confirm"):
            return "asking"                        # 버튼을 기다린다 (승인, 또는 새 기기 등록과 빼기의 확정)
        if (any(d["alert"] or d["verdict"] != Verdict.NORMAL.value for d in devs) or self.warnings
                or self.judge["hunting"] or self.judge["ap"] == "lost"):
            return "alert"
        return "calm"

    def headline(self) -> dict:
        """화면이 지금 띄울 한 문장과 얼굴 표정.

        방금 한 말이 있으면 그 말을 띄우고, 시간이 지나면 "지금 상태"를 설명하는 정해진 문장으로
        돌아갑니다. 그래서 카메라가 끊긴 채로 다른 대화를 해도, 조금 뒤에는 화면이 다시
        "끊겨 있으니 버튼을 누르라"고 알려 줍니다. 평소에는 빈 문장입니다.
        """
        now, mode = self.now(), self.mode()
        if self.say["text"] and now - self.say["ts"] <= SAY_FRESH_SEC:
            mood = mode if mode != "calm" else self.say["mood"]
            return {"text": self.say["text"], "mood": mood, "source": self.say["source"]}
        code, dev, source = "", None, ""
        devs = list(self.devices.values())
        if mode == "blocked":
            cut = [d for d in devs if d["judge_state"] == JudgeState.CUT.value]
            dev = max(cut, key=lambda d: d["last_event_ts"])
            code = dev["last_event"] if dev["last_event"].startswith("cut_") else "cut_by_pi_request"
            source = "judge"
        elif mode == "asking" and self.pending:
            dev, code, source = self.devices.get(self.pending["device"]), "approval_requested", "judge"
        elif mode == "asking":
            e = self.enroll
            dev, source = self.devices.get(e["name"]), "judge"
            code = "enroll_remove_confirm" if e["phase"] == "remove_confirm" else \
                ("enroll_confirm" if e["relay"] >= 0 else "enroll_confirm_watch")
        elif mode == "alert":
            alerting = [d for d in devs if d["alert"]]
            judged = [d for d in devs if d["verdict"] != Verdict.NORMAL.value]
            if alerting:
                dev = max(alerting, key=lambda d: d["alert_ts"])
                code, source = dev["alert"], "judge"
            elif judged:
                dev = max(judged, key=lambda d: (Verdict(d["verdict"]).rank, d["verdict_ts"]))
                code, source = "audit_review", "audit"
                if dev["verdict"] == Verdict.HIGH_RISK.value:
                    code = "audit_high_risk" if dev["can_cut"] else "audit_high_risk_no_relay"
            elif self.warnings:
                first = "judge_offline" if "judge_offline" in self.warnings else sorted(self.warnings)[0]
                code, source = first, "hub"
            else:
                code, source = "ap_lost", "judge"
        text = describe(code, dev["label"] if dev else "", self.lang)[0] if code else ""
        return {"text": text, "mood": mode, "source": source if text else ""}

    def powers(self) -> dict:
        """삼권 상태 화면의 세 칸. 각 칸은 낱말 하나(state)와 관련 기기만 가집니다."""
        devs = list(self.devices.values())
        worst = max(devs, key=lambda d: (Verdict(d["verdict"]).rank, d["verdict_ts"]), default=None)
        audit_state = worst["verdict"] if worst else Verdict.NORMAL.value
        cut = [d["name"] for d in devs if d["judge_state"] == JudgeState.CUT.value]
        approved = [d["name"] for d in devs if d["judge_state"] == JudgeState.APPROVED.value]
        if not self.judge["connected"] or "judge_offline" in self.warnings:
            judge = {"state": "offline", "device": ""}
        elif cut:
            judge = {"state": "cut", "device": cut[0]}
        elif self.pending:
            judge = {"state": "asking", "device": self.pending["device"]}
        elif approved:
            judge = {"state": "approved", "device": approved[0]}
        else:
            judge = {"state": "normal", "device": ""}
        return {
            "exec": {"state": self.exec_power["state"], "action": self.exec_power["action"],
                     "device": self.exec_power["device"], "brain": self.exec_health["brain"],
                     "home": self.exec_health["home"]},
            "audit": {"state": audit_state, "auditor": worst["auditor"] if worst else "",
                      "device": worst["name"] if worst and audit_state != "normal" else "",
                      "health": self.audit_power["health"]},
            "judge": judge,
        }

    def snapshot(self) -> dict:
        return {
            "v": self.version, "ts": round(self.now(), 2), "mode": self.mode(),
            "protection": self.cfg.protection,
            "judge": {k: v for k, v in self.judge.items() if k != "last_line_ts"},
            "pending": self.pending,
            "devices": [{k: v for k, v in d.items() if not k.endswith("_ts")} for d in self.devices.values()],
            "powers": self.powers(),
            "say": self.say,
            "headline": self.headline(),
            "warnings": sorted(self.warnings),
            "events": list(self.events)[-12:],
            "enroll": dict(self.enroll),
            "strangers": sorted(self.strangers, key=self.strangers.get),
        }
