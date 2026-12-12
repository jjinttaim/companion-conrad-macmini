"""맥 앱의 기록: 대화, 사건, 그래프용 숫자를 쌓고 꺼냅니다.

파일 세 개를 덧붙이기만 합니다 (앱 서비스의 폴더, app.data_dir).

    talk.jsonl     사람의 말(어디서 했는지), 캐릭터의 대답, 행정이 한 일
    log.jsonl      판사 칩의 사건, 감사 판정이 바뀐 때, 판사 칩에 간 부탁과 결과, 허브의 알림, 연결 상태
    minutes.jsonl  1분마다 한 줄: 기기별 송신량(판사 칩이 잰 값)의 최댓값과 평균, 감사 점수, 사건 수, 세 권력의 건강

이 기록은 앱에 보여 주려고 앱 서비스가 따로 적는 사본입니다. 증거로 쓰는 원본은 허브의 사건 기록
(cases.jsonl, judge_lines.log)과 판사 칩의 서명입니다. 앱 서비스는 허브의 기록을 읽을 수도 고칠 수도 없습니다.

숫자는 앱 서비스가 켜져 있던 동안 들은 것만 있습니다. 꺼져 있던 시간은 그래프에서 빈칸으로 남깁니다
(0 으로 채우지 않습니다. "아무 일도 없었다"와 "모른다"는 다르기 때문입니다).
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
from collections import deque
from typing import Callable, Optional

# 범위 → (길이 초, 막대 하나의 초)
RANGES: dict[str, tuple[int, int]] = {
    "1h": (3600, 60),
    "24h": (86400, 900),
    "7d": (7 * 86400, 7200),
    "30d": (30 * 86400, 86400),
}
LAT_BINS = (100, 250, 500, 1000, 2000, 5000)     # 감사 응답 시간 칸의 위쪽 끝 (ms). 마지막 칸은 5초 넘음
LIVE_STEP = 5                                    # 실시간 그래프의 한 칸 (초)
LIVE_KEEP = 720                                  # 실시간 칸을 이만큼(1시간) 기억
MAX_FILE_BYTES = 20_000_000
VERDICT_RANK = {"normal": 0, "review": 1, "high_risk": 2}
COUNT_KEYS = ("cut", "req", "ok", "flag", "act", "cmd")
#   cut  판사 칩이 끊음          req  버튼 승인 요청        ok   버튼으로 승인하거나 되살림
#   flag 감사가 이상을 알림      act  행정이 한 일          cmd  사람이 한 말
STATUS_REPLIES = ("normal", "approved", "cut")  # STATUS 에 대한 판사 칩의 답 (사건이 아님)
QUIET_EVENTS = ("press_too_early", "button_no_target", "ignored_command")
IMPORTANT_CODES = ("approval_requested", "approved_by_button", "restored_by_button", "judge_offline",
                   "relay_fault_still_transmitting", "judge_pubkey_changed", "judge_log_signature_problem",
                   "audit_review", "audit_high_risk", "audit_high_risk_no_relay",
                   "enrolled_by_button", "removed_by_button")
VIA = {"screen": "screen", "app": "app", "tool": "terminal", "voice": "voice", "phone": "phone"}
EXEC_OK = ("ok", "scripted")


def _f(v, default: float = 0.0) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (math.inf, -math.inf):
        return default
    return float(v)


def _w(v, limit: int = 48) -> str:
    return v[:limit] if isinstance(v, str) else ""


def is_cut(code: str) -> bool:
    return code.startswith("cut_") and code != "cut_not_possible_no_relay"


def is_important(rec: dict) -> bool:
    code = rec.get("code", "")
    return (is_cut(code) or code in IMPORTANT_CODES or rec.get("kind") == "notice"
            or (rec.get("kind") == "cmd" and rec.get("verb") == "cut"))


class Store:
    def __init__(self, directory: Optional[str], devices: list[dict], keep_days: int = 30,
                 now: Callable[[], float] = time.time, audit_alive_sec: float = 180.0,
                 simulation: bool = False):
        self.dir = directory
        self.devices = {d["name"]: dict(d) for d in devices}
        self.keep = int(keep_days) * 86400
        self.now = now
        self.audit_alive_sec = float(audit_alive_sec)
        self.simulation = simulation
        self._lock = threading.RLock()
        self.talk: list[dict] = []
        self.log: list[dict] = []
        self.minutes: list[dict] = []
        self.live: deque = deque(maxlen=LIVE_KEEP)
        self._seq = 0
        self._cur: Optional[dict] = None
        self._cur_live: Optional[dict] = None
        self._last_verdict: dict[str, str] = {}
        self._audit_thr: dict[str, float] = {}
        self._judge_ok: Optional[bool] = None
        self._exec = {"brain": "", "home": ""}
        self._audit_health = ""
        self._audit_seen = 0.0
        self._last_prune = 0.0
        self.listeners: list[Callable[[str, dict], None]] = []
        if directory:
            os.makedirs(directory, exist_ok=True)
            self._load()

    # ------------------------------------------------------------------ 파일
    def _path(self, name: str) -> Optional[str]:
        return os.path.join(self.dir, name) if self.dir else None

    def _write(self, name: str, rec: dict) -> None:
        path = self._path(name)
        if not path:
            return
        try:
            if os.path.exists(path) and os.path.getsize(path) > MAX_FILE_BYTES:
                os.replace(path, path + ".1")
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps({k: v for k, v in rec.items() if k != "n"}, ensure_ascii=False,
                                   separators=(",", ":")) + "\n")
        except OSError:
            pass                                  # 기록이 안 돼도 보호 동작과 앱 화면은 계속 돈다

    def _read(self, name: str) -> list[dict]:
        out: list[dict] = []
        path = self._path(name)
        if not path:
            return out
        cutoff = self.now() - self.keep
        for p in (path + ".1", path):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    for line in f:
                        try:
                            rec = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(rec, dict) and _f(rec.get("ts")) >= cutoff:
                            out.append(rec)
            except OSError:
                continue
        out.sort(key=lambda r: r["ts"])
        return out

    def _load(self) -> None:
        for rec in self._read("talk.jsonl"):
            self._number(rec)
            self.talk.append(rec)
        for rec in self._read("log.jsonl"):
            self._number(rec)
            self.log.append(rec)
            if rec.get("kind") == "verdict" and rec.get("device"):
                self._last_verdict[rec["device"]] = rec.get("verdict", "normal")
        self.minutes = self._read("minutes.jsonl")

    def _number(self, rec: dict) -> dict:
        self._seq += 1
        rec["n"] = self._seq
        return rec

    def _emit(self, event: str, data: dict) -> None:
        for fn in list(self.listeners):
            try:
                fn(event, data)
            except Exception:
                pass

    def set_devices(self, devices: list[dict]) -> None:
        """기기 표를 바꿉니다 (판사 칩 버튼으로 기기가 붙거나 빠졌을 때). 지난 기록은 그대로 둡니다."""
        with self._lock:
            self.devices = {d["name"]: dict(d) for d in devices}

    # ------------------------------------------------------------------ 분 단위 누적
    def _acc(self, m: float) -> dict:
        return {"ts": m, "dev": {}, "c": dict.fromkeys(COUNT_KEYS, 0),
                "h": {"exec": [0, 0], "audit": [0, 0], "judge": [0, 0]},
                "lat": [0] * (len(LAT_BINS) + 1), "aud": {}}

    def _dev_acc(self, name: str) -> dict:
        assert self._cur is not None
        return self._cur["dev"].setdefault(name, {"bmax": 0, "bsum": 0.0, "bn": 0, "s": None, "v": "normal", "u": ""})

    @staticmethod
    def _finish(acc: dict) -> dict:
        out: dict = {"ts": acc["ts"], "d": {}}
        for name, d in acc["dev"].items():
            rec: dict = {}
            if d["bn"]:
                rec["b"], rec["a"] = int(d["bmax"]), int(round(d["bsum"] / d["bn"]))
            if d["s"] is not None:
                rec["s"], rec["v"], rec["u"] = round(d["s"], 4), d["v"], d["u"]
            if rec:
                out["d"][name] = rec
        counts = {k: v for k, v in acc["c"].items() if v}
        if counts:
            out["c"] = counts
        health = {k: round(ok / n, 3) for k, (ok, n) in acc["h"].items() if n}
        if health:
            out["h"] = health
        if any(acc["lat"]):
            out["l"] = list(acc["lat"])
        if acc["aud"]:
            out["u"] = dict(acc["aud"])
        return out

    def _roll(self, now: float) -> None:
        """분이 바뀌었으면 지난 분을 마감하고, 실시간 칸이 바뀌었으면 지난 칸을 내보냅니다."""
        m = math.floor(now / 60) * 60
        if self._cur is None:
            self._cur = self._acc(m)
        elif self._cur["ts"] < m:
            rec = self._finish(self._cur)
            self.minutes.append(rec)
            self._write("minutes.jsonl", rec)
            self._emit("minute", rec)
            self._cur = self._acc(m)
        step = math.floor(now / LIVE_STEP) * LIVE_STEP
        if self._cur_live is None:
            self._cur_live = {"ts": step, "b": {}}
        elif self._cur_live["ts"] < step:
            sample = self._cur_live
            self.live.append(sample)
            self._emit("live", sample)
            self._cur_live = {"ts": step, "b": {}}

    # ------------------------------------------------------------------ 버스에서 온 것
    def add_talk(self, kind: str, text: str = "", via: str = "", mood: str = "", **extra) -> dict:
        with self._lock:
            now = self.now()
            self._roll(now)
            rec = {"ts": round(now, 3), "kind": kind}
            if text:
                rec["text"] = text
            if via:
                rec["via"] = via
            if mood:
                rec["mood"] = mood
            rec.update({k: v for k, v in extra.items() if v not in (None, "")})
            if kind == "said":
                self._cur["c"]["cmd"] += 1
            self._number(rec)
            self.talk.append(rec)
            self._write("talk.jsonl", rec)
        self._emit("talk", rec)
        return rec

    def add_log(self, branch: str, kind: str, code: str, device: str = "", **extra) -> dict:
        with self._lock:
            now = self.now()
            self._roll(now)
            rec = {"ts": round(now, 3), "branch": branch, "kind": kind, "code": code}
            if device and device != "-":
                rec["device"] = device
            rec.update({k: v for k, v in extra.items() if v is not None})
            self._number(rec)
            self.log.append(rec)
            self._write("log.jsonl", rec)
        self._emit("log", rec)
        return rec

    def on_user_say(self, payload: dict) -> None:
        text = payload.get("text")
        if isinstance(text, str) and text.strip():
            via = VIA.get(payload.get("_from", ""), "other")
            if via == "app" and payload.get("client") == "phone":     # iPhone 앱: 말로 했으면 voice, 쳤으면 phone
                via = "voice" if payload.get("how") == "voice" else "phone"
            self.add_talk("said", " ".join(text.split())[:500], via=via)

    def on_exec_say(self, payload: dict) -> None:
        text = payload.get("text")
        if isinstance(text, str) and text.strip():
            mood = payload.get("mood") if payload.get("mood") in ("calm", "asking", "alert", "blocked") else ""
            self.add_talk("reply", text.strip()[:1200], mood=mood)

    def on_exec_intent(self, payload: dict) -> None:
        if payload.get("again"):
            return
        action, device = _w(payload.get("action"), 24), _w(payload.get("device"), 15)
        if not action or action == "none":
            return
        # 버튼 승인 뒤 다시 오는 remote_view 는 '요청'이 아니라 '열림'으로 따로 적음(같은 칩이 두 번 보이지 않게)
        if action == "remote_view" and payload.get("approved"):
            action = "remote_view_open"
        with self._lock:
            self._roll(self.now())
            self._cur["c"]["act"] += 1
        self.add_talk("action", action=action, device=device)
        self.add_log("exec", "action", action, device)

    def on_judge_stat(self, payload: dict) -> None:
        name = payload.get("device")
        if name not in self.devices:
            return
        bps = max(0, int(_f(payload.get("bps"))))
        with self._lock:
            self._roll(self.now())
            d = self._dev_acc(name)
            d["bmax"] = max(d["bmax"], bps)
            d["bsum"] += bps
            d["bn"] += 1
            live = self._cur_live["b"]
            live[name] = max(live.get(name, 0), bps)

    def on_audit_verdict(self, payload: dict) -> None:
        name, verdict = payload.get("device"), payload.get("verdict")
        if name not in self.devices or verdict not in VERDICT_RANK:
            return
        score, thr = _f(payload.get("score")), _f(payload.get("threshold"))
        auditor, latency = _w(payload.get("auditor"), 16) or "number", _f(payload.get("latency_ms"))
        with self._lock:
            now = self.now()
            self._roll(now)
            self._audit_seen = now
            if thr > 0:
                self._audit_thr[name] = thr
            d = self._dev_acc(name)
            d["s"] = score if d["s"] is None else max(d["s"], score)
            if VERDICT_RANK[verdict] >= VERDICT_RANK[d["v"]]:
                d["v"], d["u"] = verdict, auditor
            k = sum(1 for b in LAT_BINS if latency > b)
            self._cur["lat"][k] += 1
            aud = self._cur["aud"].setdefault(auditor, [0, 0])
            aud[0] += 1
            aud[1] += verdict != "normal"
            prev = self._last_verdict.get(name, "normal")
            self._last_verdict[name] = verdict
            changed = prev != verdict
            if changed and verdict != "normal":
                self._cur["c"]["flag"] += 1
        if changed:
            if verdict == "normal":
                code = "audit_normal"
            elif verdict == "review":
                code = "audit_review"
            else:
                code = "audit_high_risk" if self.devices[name].get("can_cut") else "audit_high_risk_no_relay"
            self.add_log("audit", "verdict", code, name, verdict=verdict, auditor=auditor,
                         score=round(score, 3), threshold=round(thr, 3) if thr else None)

    def on_audit_health(self, payload: dict) -> None:
        code = _w(payload.get("code"))
        with self._lock:
            self._audit_seen = self.now()
            changed = code != self._audit_health and bool(self._audit_health or code not in ("ok", ""))
            self._audit_health = code
        if changed:
            self.add_log("audit", "health", "audit_health", health=code)

    def on_exec_health(self, payload: dict) -> None:
        new = {"brain": _w(payload.get("brain") or payload.get("code"), 32), "home": _w(payload.get("home"), 32)}
        with self._lock:
            old = dict(self._exec)
            self._exec = new
        if old != new and (old["brain"] or new["brain"] not in EXEC_OK or new["home"] not in ("ok", "")):
            self.add_log("exec", "health", "exec_health", brain=new["brain"], home=new["home"])

    def on_judge_event(self, payload: dict) -> None:
        what, name = _w(payload.get("what")), _w(payload.get("device"), 15)
        if not what or what in STATUS_REPLIES:
            return
        with self._lock:
            self._roll(self.now())
            c = self._cur["c"]
            if is_cut(what):
                c["cut"] += 1
            elif what == "approval_requested":
                c["req"] += 1
            elif what in ("approved_by_button", "restored_by_button"):
                c["ok"] += 1
        if what not in QUIET_EVENTS:
            self.add_log("judge", "event", what, name)

    def on_judge_link(self, payload: dict) -> None:
        connected = bool(payload.get("connected"))
        with self._lock:
            changed = self._judge_ok is not None and self._judge_ok != connected
            self._judge_ok = connected
        if changed:
            self.add_log("judge", "link", "judge_online" if connected else "judge_offline")

    def on_hub_cmd(self, payload: dict) -> None:
        verb, code = _w(payload.get("verb"), 8), _w(payload.get("code"), 24)
        if verb not in ("cut", "req") or code == "duplicate":
            return
        by = payload.get("by") if payload.get("by") in ("exec", "audit") else "hub"
        self.add_log(by, "cmd", "cmd_" + verb, _w(payload.get("device"), 15), verb=verb,
                     ok=bool(payload.get("ok")), result=code, reason=_w(payload.get("reason"), 32))

    def on_hub_notice(self, payload: dict) -> None:
        code = _w(payload.get("code"))
        if code:
            self.add_log("hub", "notice", code)

    def on_snapshot(self, snap: dict) -> None:
        judge = snap.get("judge") if isinstance(snap.get("judge"), dict) else {}
        ok = bool(judge.get("connected")) and "judge_offline" not in (snap.get("warnings") or [])
        with self._lock:
            first = self._judge_ok is None
            changed = not first and self._judge_ok != ok
            self._judge_ok = ok
        if changed:
            self.add_log("judge", "link", "judge_online" if ok else "judge_offline")

    # ------------------------------------------------------------------ 시간
    def health_now(self) -> dict:
        now = self.now()
        with self._lock:
            return {
                "exec": self._exec["brain"] in EXEC_OK and self._exec["home"] in ("ok", ""),
                "audit": bool(self._audit_seen) and now - self._audit_seen <= self.audit_alive_sec
                         and self._audit_health not in ("collect_failed",),
                "judge": bool(self._judge_ok),
            }

    def tick(self) -> None:
        """몇 초마다 부릅니다: 분과 실시간 칸을 넘기고, 세 권력의 건강을 한 번 잽니다."""
        h = self.health_now()
        with self._lock:
            now = self.now()
            self._roll(now)
            for k, ok in h.items():
                self._cur["h"][k][0] += int(ok)
                self._cur["h"][k][1] += 1
            if now - self._last_prune > 3600:
                self._last_prune = now
                cutoff = now - self.keep
                for items in (self.talk, self.log, self.minutes):
                    drop = 0
                    while drop < len(items) and items[drop]["ts"] < cutoff:
                        drop += 1
                    del items[:drop]

    # ------------------------------------------------------------------ 꺼내기
    def talk_item(self, n: int) -> Optional[dict]:
        """번호로 대화 한 줄 (대답 목소리가 읽을 글을 찾을 때). 최근 것부터 찾습니다."""
        with self._lock:
            for rec in reversed(self.talk):
                if rec.get("n") == n:
                    return dict(rec)
        return None

    def history(self, before: Optional[float] = None, limit: int = 100, via: str = "", q: str = "") -> dict:
        limit = max(1, min(500, int(limit)))
        q = q.strip().lower()
        out: list[dict] = []
        with self._lock:
            for rec in reversed(self.talk):
                if before is not None and rec["ts"] >= before:
                    continue
                if via and rec.get("kind") == "said" and rec.get("via") != via:
                    continue
                if via and rec.get("kind") != "said":
                    continue
                if q and q not in rec.get("text", "").lower() and q not in rec.get("device", "").lower():
                    continue
                out.append(dict(rec))
                if len(out) > limit:
                    break
        return {"items": out[:limit], "more": len(out) > limit}

    def log_items(self, before: Optional[float] = None, limit: int = 200, branch: str = "", device: str = "",
                  important: bool = False) -> dict:
        limit = max(1, min(1000, int(limit)))
        out: list[dict] = []
        with self._lock:
            for rec in reversed(self.log):
                if before is not None and rec["ts"] >= before:
                    continue
                if branch and rec.get("branch") != branch:
                    continue
                if device and rec.get("device") != device:
                    continue
                if important and not is_important(rec):
                    continue
                out.append(dict(rec))
                if len(out) > limit:
                    break
        return {"items": out[:limit], "more": len(out) > limit}

    def live_samples(self, sec: int = 600) -> list[dict]:
        with self._lock:
            cutoff = self.now() - sec
            return [dict(s, b=dict(s["b"])) for s in self.live if s["ts"] >= cutoff]

    def _aligned(self, t: float, step: int) -> float:
        """막대 경계. 1시간 이상인 막대는 이 기기의 지역 시간 경계(자정, 정각)에 맞춥니다."""
        off = time.localtime(t).tm_gmtoff if step >= 3600 else 0
        return math.floor((t + off) / step) * step - off

    def stats(self, rng: str = "24h", device: str = "") -> dict:
        if rng not in RANGES:
            raise ValueError(rng)
        span, step = RANGES[rng]
        with self._lock:
            now = self.now()
            self._roll(now)
            end = self._aligned(now, step) + step
            start = end - span
            n = span // step
            mins = [m for m in self.minutes if start - span <= m["ts"] < end]
            if self._cur is not None:
                mins.append(self._finish(self._cur))
            log = [r for r in self.log if start <= r["ts"] < end]
            talk = [r for r in self.talk if start <= r["ts"] < end and r.get("kind") == "said"]
            thr = dict(self._audit_thr)
        names = [d for d in self.devices if not device or d == device]
        t = [start + i * step for i in range(n)]
        peak = {d: [None] * n for d in names}
        avg_s = {d: [0.0] * n for d in names}
        avg_n = {d: [0] * n for d in names}
        score = {d: [None] * n for d in names}
        counts = {k: [0] * n for k in COUNT_KEYS}
        hs = {k: [0.0] * n for k in ("exec", "audit", "judge")}
        hn = {k: [0] * n for k in ("exec", "audit", "judge")}
        lat = [0] * (len(LAT_BINS) + 1)
        aud: dict[str, list[int]] = {}
        prev = dict.fromkeys(COUNT_KEYS, 0)
        prev_seen = False                  # 이전 기간에 앱이 켜져 있던 분이 하나라도 있었나
        for m in mins:
            if m["ts"] < start:
                prev_seen = True
                for k, v in (m.get("c") or {}).items():
                    if k in prev:
                        prev[k] += v
                continue
            i = int((m["ts"] - start) // step)
            if not 0 <= i < n:
                continue
            for name in names:
                d = (m.get("d") or {}).get(name)
                if not d:
                    continue
                if "b" in d:
                    peak[name][i] = d["b"] if peak[name][i] is None else max(peak[name][i], d["b"])
                    avg_s[name][i] += d.get("a", 0)
                    avg_n[name][i] += 1
                if "s" in d:
                    score[name][i] = d["s"] if score[name][i] is None else max(score[name][i], d["s"])
            for k, v in (m.get("c") or {}).items():
                if k in counts:
                    counts[k][i] += v
            for k, v in (m.get("h") or {}).items():
                if k in hs:
                    hs[k][i] += v
                    hn[k][i] += 1
            for j, v in enumerate(m.get("l") or []):
                if j < len(lat):
                    lat[j] += v
            for who, (total, flagged) in (m.get("u") or {}).items():
                a = aud.setdefault(who, [0, 0])
                a[0] += total
                a[1] += flagged
        traffic = {d: {"peak": peak[d], "avg": [round(avg_s[d][i] / avg_n[d][i]) if avg_n[d][i] else None
                                                for i in range(n)]} for d in names}
        health = {k: [round(hs[k][i] / hn[k][i], 3) if hn[k][i] else None for i in range(n)] for k in hs}
        uptime = {}
        for k in hs:
            vals = [v for v in health[k] if v is not None]
            uptime[k] = round(100 * sum(vals) / len(vals), 1) if vals else None
        heat = [[0] * 24 for _ in range(7)]
        for r in talk:
            lt = time.localtime(r["ts"])
            heat[lt.tm_wday][lt.tm_hour] += 1
        cuts = [{"ts": r["ts"], "device": r.get("device", ""), "code": r["code"]}
                for r in log if r.get("kind") == "event" and is_cut(r.get("code", ""))
                and (not device or r.get("device") == device)]
        totals = {k: sum(v) for k, v in counts.items()}
        return {
            "range": rng, "step": step, "start": start, "end": end, "now": round(now, 3), "t": t,
            "simulation": self.simulation,
            "devices": [self.devices[d] for d in names],
            "traffic": traffic, "score": score, "audit_threshold": {d: thr.get(d) for d in names},
            "counts": counts, "totals": totals, "prev_totals": prev if prev_seen else None,
            "health": health, "uptime": uptime,
            "latency": {"bins": list(LAT_BINS), "counts": lat},
            "auditors": aud, "heat": heat, "cuts": cuts,
        }
