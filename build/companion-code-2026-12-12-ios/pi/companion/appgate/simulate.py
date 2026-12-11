"""데모용: 지난 며칠을 흉내 낸 앱 기록을 만듭니다 (`python -m companion demo`).

보드도 카메라도 없이 앱의 기록, 로그, 그래프 화면을 보여 주려고 씁니다. 여기서 만든 숫자는 실험 결과가 아니고,
앱은 이 기록을 쓰는 동안 화면 위에 SIMULATION 이라고 찍습니다 (store.simulation).
같은 씨앗이면 언제나 같은 기록이 나옵니다.
"""

from __future__ import annotations

import math
import random
import time
from typing import Callable, Optional

from ..config import Config
from .recorder import device_rows
from .store import LAT_BINS, Store, VIA

USUAL_BPS = {"camera": 5_800, "fake_plug": 40, "plug": 40, "sensor": 40}
AUDIT_THRESHOLD = 0.62

# (명령, 대답, 행정이 한 일, 기기)
CHATS_EN = [
    ("Turn on the desk lamp", "The desk lamp is on.", "turn_on", "desk_lamp"),
    ("Turn off the desk lamp", "The desk lamp is off.", "turn_off", "desk_lamp"),
    ("Switch off the desk plug", "The desk plug is off.", "turn_off", "desk_plug"),
    ("Good night", "Good night. I turned off the desk lamp and the desk plug.", "run_routine", ""),
    ("Good morning", "Good morning. The desk lamp and the desk plug are on.", "run_routine", ""),
    ("Is everything okay at home?", "Everything looks normal. All cameras are on and nothing was cut today.", "status", ""),
    ("Show me the living room camera",
     "I asked the judge chip. Press the button on the judge box to open the living room camera.", "remote_view", "living"),
    ("What happened to the test plug?",
     "The judge chip cut the test plug because it sent a lot of data without approval. Press the button to bring it back.",
     "status", "fakeplug"),
    ("Turn the camera back on", "I cannot do that. Only the button on the judge box can bring a cut device back.", "", ""),
]


def _wave(minute_of_day: float) -> float:
    """하루의 흐름: 낮과 저녁에 카메라 앞 움직임이 많아 송신량이 조금 오릅니다."""
    return 0.85 + 0.25 * math.sin((minute_of_day - 9 * 60) / 1440 * 2 * math.pi) \
        + 0.12 * math.sin((minute_of_day - 19 * 60) / 1440 * 4 * math.pi)


def seed(store: Store, days: int = 7, now: Optional[float] = None, rng: Optional[random.Random] = None) -> None:
    """store 에 지금부터 days 일 전까지의 흉내 기록을 채웁니다 (이미 있는 것 뒤에 덧붙이지 않고 새로 채움)."""
    rng = rng or random.Random(7)
    now = time.time() if now is None else now
    end = math.floor(now / 60) * 60
    start = end - days * 86400
    devs = [d for d in store.devices.values() if d["kind"] in USUAL_BPS and d["name"] != "desk_lamp"]
    can_cut = {d["name"]: d.get("can_cut") for d in devs}
    names = [d["name"] for d in devs]
    kinds = {d["name"]: d["kind"] for d in devs}
    talk: list[dict] = []
    log: list[dict] = []

    def at(day_ago: int, hh: int, mm: int) -> float:
        lt = time.localtime(end - day_ago * 86400)
        return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hh, mm, 0, 0, 0, -1))

    # 사건 대본: (시각, 기기, 무엇)
    incidents = []
    cam = next((n for n in names if kinds[n] == "camera"), None)
    cam2 = next((n for n in names if kinds[n] == "camera" and n != cam), cam)
    fake = next((n for n in names if kinds[n] == "fake_plug"), None)
    if fake and days >= 6:
        incidents.append((at(5, 14, 20), fake, "burst_cut"))
    if cam and days >= 4:
        incidents.append((at(3, 21, 5), cam, "view"))
    if cam2 and days >= 3:
        incidents.append((at(2, 3, 10), cam2, "review"))
    if fake and days >= 2:
        incidents.append((at(1, 16, 40), fake, "audit_cut"))
    if fake:
        incidents.append((end - 47 * 60, fake, "burst_cut"))
    outages = []
    if days >= 5:
        outages.append(("exec", at(4, 11, 0), at(4, 11, 22)))
    if days >= 7:
        outages.append(("judge", at(6, 9, 30), at(6, 9, 34)))

    def logrec(ts, branch, kind, code, device="", **extra):
        rec = {"ts": round(ts, 3), "branch": branch, "kind": kind, "code": code}
        if device:
            rec["device"] = device
        rec.update(extra)
        log.append(rec)

    def chat(ts, i, via):
        text, reply, action, device = CHATS_EN[i]
        talk.append({"ts": round(ts, 3), "kind": "said", "text": text, "via": via})
        talk.append({"ts": round(ts + rng.uniform(1.5, 4.0), 3), "kind": "reply", "text": reply,
                     "mood": "asking" if action == "remote_view" else "calm"})
        if action:
            talk.append({"ts": round(ts + rng.uniform(0.8, 1.4), 3), "kind": "action", "action": action, "device": device})
            logrec(ts + 1.0, "exec", "action", action, device)
        return action

    # 하루의 대화: 아침과 저녁에 몰림
    for day in range(days, -1, -1):
        for hh, mm, i in ((7, 10, 4), (7, 40, 5), (18, 30, 0), (20, 15, 1), (22, 50, 3)):
            ts = at(day, hh, mm) + rng.uniform(-900, 900)
            if start < ts < now - 120 and rng.random() < 0.85:
                chat(ts, i, rng.choice(("screen", "screen", "app", "app", "terminal")))
        if rng.random() < 0.5:
            ts = at(day, rng.randint(12, 17), rng.randint(0, 59))
            if start < ts < now - 120:
                chat(ts, rng.choice((2, 5)), "app")

    minute_events: dict[int, list[tuple[str, str]]] = {}     # 분 → [(기기, 효과)]
    for ts, dev, what in incidents:
        m0 = int(ts // 60 * 60)
        if what == "burst_cut":
            for k in range(2):
                minute_events.setdefault(m0 + 60 * k, []).append((dev, "burst"))
            logrec(m0 + 7, "judge", "event", "cut_unapproved_upload", dev)
            logrec(m0 + 150, "judge", "event", "restored_by_button", dev)
            if dev in names:
                talk.append({"ts": m0 + 9.0, "kind": "reply", "mood": "blocked",
                             "text": "Test plug started sending a lot of data without approval, so I cut its power. "
                                     "If that was you, press the button."})
        elif what == "view":
            chat(m0 - 30, 6, "app")
            logrec(m0 - 28, "exec", "cmd", "cmd_req", dev, verb="req", ok=True, result="sent", reason="remote_view")
            logrec(m0 - 27, "judge", "event", "approval_requested", dev)
            logrec(m0 + 8, "judge", "event", "approved_by_button", dev)
            for k in range(4):
                minute_events.setdefault(m0 + 60 * k, []).append((dev, "view"))
            logrec(m0 + 300, "judge", "event", "approval_expired", dev)
        elif what == "review":
            for k in range(8):
                minute_events.setdefault(m0 + 60 * k, []).append((dev, "review"))
            logrec(m0 + 20, "audit", "verdict", "audit_review", dev, verdict="review", auditor="llm_a",
                   score=0.71, threshold=AUDIT_THRESHOLD)
            logrec(m0 + 500, "audit", "verdict", "audit_normal", dev, verdict="normal", auditor="number",
                   score=0.18, threshold=AUDIT_THRESHOLD)
        elif what == "audit_cut":
            for k in range(3):
                minute_events.setdefault(m0 + 60 * k, []).append((dev, "slow"))
            logrec(m0 + 50, "audit", "verdict", "audit_high_risk" if can_cut.get(dev) else "audit_high_risk_no_relay",
                   dev, verdict="high_risk", auditor="number", score=0.93, threshold=AUDIT_THRESHOLD)
            logrec(m0 + 51, "audit", "cmd", "cmd_cut", dev, verb="cut", ok=True, result="sent", reason="audit_high_risk")
            logrec(m0 + 52, "judge", "event", "cut_by_pi_request", dev)
            logrec(m0 + 600, "judge", "event", "restored_by_button", dev)
            chat(m0 + 400, 7, "app")
            logrec(m0 + 640, "audit", "verdict", "audit_normal", dev, verdict="normal", auditor="number",
                   score=0.12, threshold=AUDIT_THRESHOLD)
    for who, a, b in outages:
        if who == "exec":
            logrec(a, "exec", "health", "exec_health", brain="cloud_timeout", home="ok")
            logrec(b, "exec", "health", "exec_health", brain="ok", home="ok")
        else:
            logrec(a, "judge", "link", "judge_offline")
            logrec(b, "judge", "link", "judge_online")
    talk.append({"ts": round(end - 46 * 60 + 30, 3), "kind": "said", "text": CHATS_EN[8][0], "via": "app"})
    talk.append({"ts": round(end - 46 * 60 + 33, 3), "kind": "reply", "text": CHATS_EN[8][1], "mood": "calm"})

    cut_until: dict[str, float] = {}
    for ts, dev, what in incidents:
        if what in ("burst_cut", "audit_cut"):
            cut_until[dev] = 0
    minutes: list[dict] = []
    for m in range(int(start), int(end), 60):
        lt = time.localtime(m)
        mod = lt.tm_hour * 60 + lt.tm_min
        rec: dict = {"ts": m, "d": {}}
        counts: dict[str, int] = {}
        lat = [0] * (len(LAT_BINS) + 1)
        aud: dict[str, list[int]] = {}
        effects = dict(minute_events.get(m, []))
        for name in names:
            base = USUAL_BPS[kinds[name]] * (_wave(mod) if kinds[name] == "camera" else 1.0)
            avg = base * rng.uniform(0.9, 1.1)
            peak = avg * rng.uniform(1.15, 1.6)
            score = max(0.02, rng.gauss(0.14, 0.05))
            verdict, auditor = "normal", "number"
            eff = effects.get(name)
            if eff == "burst":
                peak, avg = rng.uniform(55_000, 80_000), rng.uniform(9_000, 15_000)
                score = rng.uniform(0.75, 0.9)
                verdict = "high_risk"
            elif eff == "view":
                peak, avg = rng.uniform(180_000, 240_000), rng.uniform(120_000, 160_000)
            elif eff == "review":
                peak, avg = base * 2.6, base * 2.1
                score, verdict, auditor = rng.uniform(0.64, 0.74), "review", "llm_a"
            elif eff == "slow":
                peak, avg = rng.uniform(3_000, 4_500), rng.uniform(2_000, 3_000)
                score, verdict = rng.uniform(0.85, 0.95), "high_risk"
            rec["d"][name] = {"b": int(peak), "a": int(avg), "s": round(min(score, 0.99), 4), "v": verdict, "u": auditor}
            a = aud.setdefault(auditor, [0, 0])
            a[0] += 1
            a[1] += verdict != "normal"
            ms = rng.uniform(1.5, 6.0) if auditor == "number" else rng.uniform(380, 1600)
            lat[sum(1 for b in LAT_BINS if ms > b)] += 1
        for r in log:
            if m <= r["ts"] < m + 60:
                code = r["code"]
                if r["kind"] == "event" and code.startswith("cut_"):
                    counts["cut"] = counts.get("cut", 0) + 1
                elif code == "approval_requested":
                    counts["req"] = counts.get("req", 0) + 1
                elif code in ("approved_by_button", "restored_by_button"):
                    counts["ok"] = counts.get("ok", 0) + 1
                elif r["kind"] == "verdict" and r.get("verdict") != "normal":
                    counts["flag"] = counts.get("flag", 0) + 1
        for t_ in talk:
            if m <= t_["ts"] < m + 60:
                if t_["kind"] == "said":
                    counts["cmd"] = counts.get("cmd", 0) + 1
                elif t_["kind"] == "action":
                    counts["act"] = counts.get("act", 0) + 1
        if counts:
            rec["c"] = counts
        health = {"exec": 1.0, "audit": 1.0, "judge": 1.0}
        for who, a, b in outages:
            if a <= m < b:
                health[who] = 0.0
        rec["h"] = health
        rec["l"] = lat
        rec["u"] = aud
        minutes.append(rec)

    with store._lock:
        talk.sort(key=lambda r: r["ts"])
        log.sort(key=lambda r: r["ts"])
        store.talk = [store._number(r) for r in talk]
        store.log = [store._number(r) for r in log]
        store.minutes = minutes
        for name in names:
            store._audit_thr[name] = AUDIT_THRESHOLD
        store.simulation = True


def simulated_store(cfg: Config, days: int = 7, now: Callable[[], float] = time.time) -> Store:
    """데모에서 쓰는 기록: 파일에 쓰지 않고 기억 속에만 있습니다."""
    store = Store(None, device_rows(cfg), keep_days=max(days + 1, 2), now=now,
                  audit_alive_sec=max(180.0, 3 * float(cfg.audit.poll_interval_sec)), simulation=True)
    if days > 0:
        seed(store, days=days, now=now())
    return store


__all__ = ["seed", "simulated_store", "VIA"]
