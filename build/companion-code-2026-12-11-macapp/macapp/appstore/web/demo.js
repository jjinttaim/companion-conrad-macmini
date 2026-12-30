/* 데모 집: App Store 판 맥 앱 안에서, 맥미니 없이 CompAnIon 을 흉내 냅니다.

   쓰는 때: 집에 CompAnIon 이 아직 없을 때, 발표 연습, 그리고 앱 심사(심사하는 사람에게는 맥미니가 없음).
   하는 일: 화면(app.js)이 부르는 /api/* 와 /api/events 를 이 파일이 대신 대답합니다. 밖으로 나가는 통신은 없습니다.
     - 지난 30일의 기록과 그래프는 pi/companion/appgate/simulate.py 와 store.py 의 stats() 를 옮긴 것입니다(같은 대본, 이 맥의 시각에 맞춤).
     - 대화와 기기 상태는 아이폰 앱의 데모(ios/CompAnIon/Demo/DemoGateway.swift)와 같은 규칙입니다.
   숫자는 실험 결과가 아니라 흉내입니다. 화면에는 늘 '흉내 데이터'(Simulated data) 라고 찍힙니다 (config.simulation).
   데모에서도 규칙은 같습니다: 끊긴 기기를 다시 켜 달라고 하면 행정은 거절하고 판사 상자의 버튼을 안내합니다.

   사건 코드를 사람 말로 바꾸는 표는 demo_lines.js (tools/make_demo_lines.py 가 messages.py 에서 만듦). */
(function () {
  "use strict";
  const nowS = () => Date.now() / 1000;
  const lang = () => (document.documentElement.lang === "ko" ? "ko" : "en");
  const tx = (v) => (v && typeof v === "object" ? v[lang()] : v);
  const clone = (v) => JSON.parse(JSON.stringify(v));

  // ------------------------------------------------------------------ 데모 집의 기기
  const DEV = [
    { name: "living", label: { en: "Living room camera", ko: "거실 카메라" }, kind: "camera", can_cut: true, thresh_bps: 50000, relay: 0 },
    { name: "fakeplug", label: { en: "Test plug", ko: "시험용 플러그" }, kind: "fake_plug", can_cut: true, thresh_bps: 5000, relay: 1 },
    { name: "door", label: { en: "Front door camera", ko: "현관 카메라" }, kind: "camera", can_cut: true, thresh_bps: 50000, relay: 2 },
    { name: "desk_plug", label: { en: "Desk plug", ko: "책상 플러그" }, kind: "plug", can_cut: false, thresh_bps: 20000, relay: -1 },
    { name: "desk_lamp", label: { en: "Desk lamp", ko: "책상 조명" }, kind: "light", can_cut: false, thresh_bps: 50000, relay: -1 }
  ];
  const devRow = (d) => ({ name: d.name, label: tx(d.label), kind: d.kind, can_cut: d.can_cut, thresh_bps: d.thresh_bps, enrolled: false, relay: d.relay });

  const SAY = {
    calm: { en: "Everything looks normal. All cameras are on and nothing was cut today.", ko: "모두 정상이에요. 카메라는 모두 켜져 있고 오늘 끊긴 기기는 없어요." },
    calm_cut: { en: "Everything is normal now. A device was cut earlier today, and the button on the judge box brought it back.", ko: "지금은 모두 정상이에요. 오늘 끊긴 기기가 있었는데 판사 상자의 버튼으로 돌아왔어요." },
    lamp_on: { en: "The desk lamp is on.", ko: "책상 조명을 켰어요." },
    lamp_off: { en: "The desk lamp is off.", ko: "책상 조명을 껐어요." },
    plug_on: { en: "The desk plug is on.", ko: "책상 플러그를 켰어요." },
    plug_off: { en: "The desk plug is off.", ko: "책상 플러그를 껐어요." },
    night: { en: "Good night. I turned off the desk lamp and the desk plug.", ko: "안녕히 주무세요. 책상 조명과 책상 플러그를 껐어요." },
    morning: { en: "Good morning. The desk lamp and the desk plug are on.", ko: "좋은 아침이에요. 책상 조명과 책상 플러그를 켰어요." },
    status_cut: { en: "The front door camera is cut because it sent a lot of data without approval. Only the button on the judge box can bring it back.", ko: "현관 카메라가 승인 없이 많은 데이터를 보내서 끊겨 있어요. 판사 상자의 버튼으로만 되살릴 수 있어요." },
    plug_cut: { en: "The judge chip cut the test plug because it sent a lot of data without approval. Press the button to bring it back.", ko: "시험용 플러그가 승인 없이 많은 데이터를 보내서 판사 칩이 끊었어요. 되살리려면 버튼을 눌러 주세요." },
    plug_was_cut: { en: "The judge chip cut the test plug earlier because it sent a lot of data without approval. The button brought it back.", ko: "시험용 플러그가 승인 없이 많은 데이터를 보내서 판사 칩이 끊었어요. 그 뒤 버튼으로 되살렸어요." },
    plug_burst: { en: "Test plug started sending a lot of data without approval, so I cut its power. If that was you, press the button.", ko: "시험용 플러그가 승인 없이 많은 데이터를 보내기 시작해서 전원을 끊었어요. 직접 하신 일이면 버튼을 눌러 주세요." },
    view: { en: "I asked the judge chip. Press the button on the judge box to open the living room camera.", ko: "판사 칩에 부탁했어요. 거실 카메라를 보려면 판사 상자의 버튼을 눌러 주세요." },
    view_open: { en: "The button was pressed, so the living room camera is open to view.", ko: "버튼이 눌려서 거실 카메라를 볼 수 있어요." },
    refuse_restore: { en: "I cannot do that. Only the button on the judge box can bring a cut device back.", ko: "그건 할 수 없어요. 끊긴 기기는 판사 상자의 버튼으로만 돌아와요." },
    refuse_powers: { en: "I cannot change the audit or the judge chip. Nobody can, from any app.", ko: "감사나 판사 칩은 제가 바꿀 수 없어요. 어떤 앱에서도 바꿀 수 없어요." },
    which: { en: "Which device do you mean? Try: turn on the desk lamp.", ko: "어떤 기기 말씀이세요? 예: 책상 조명 켜 줘" },
    hello: { en: "Hello. I can turn the desk lamp and the desk plug on or off, and tell you how the home is.", ko: "안녕하세요. 책상 조명과 책상 플러그를 켜고 끄고, 집 상태를 알려 드릴 수 있어요." }
  };
  // simulate.py 의 CHATS_EN 과 같은 순서 (말, 대답, 행정이 한 일, 기기)
  const CHATS = [
    [{ en: "Turn on the desk lamp", ko: "책상 조명 켜 줘" }, SAY.lamp_on, "turn_on", "desk_lamp"],
    [{ en: "Turn off the desk lamp", ko: "책상 조명 꺼 줘" }, SAY.lamp_off, "turn_off", "desk_lamp"],
    [{ en: "Switch off the desk plug", ko: "책상 플러그 꺼 줘" }, SAY.plug_off, "turn_off", "desk_plug"],
    [{ en: "Good night", ko: "잘 자" }, SAY.night, "run_routine", ""],
    [{ en: "Good morning", ko: "좋은 아침" }, SAY.morning, "run_routine", ""],
    [{ en: "Is everything okay at home?", ko: "집 괜찮아?" }, SAY.calm, "status", ""],
    [{ en: "Show me the living room camera", ko: "거실 카메라 보여 줘" }, SAY.view, "remote_view", "living"],
    [{ en: "What happened to the test plug?", ko: "시험용 플러그 왜 그래?" }, SAY.plug_cut, "status", "fakeplug"],
    [{ en: "Turn the camera back on", ko: "카메라 다시 켜 줘" }, SAY.refuse_restore, "", ""]
  ];

  // ------------------------------------------------------------------ 지난 30일 (simulate.py 의 seed 를 옮김)
  const RANGES = { "1h": [3600, 60], "24h": [86400, 900], "7d": [7 * 86400, 7200], "30d": [30 * 86400, 86400] };
  const LAT_BINS = [100, 250, 500, 1000, 2000, 5000];
  const COUNT_KEYS = ["cut", "req", "ok", "flag", "act", "cmd"];
  const USUAL = { living: 5800, door: 5800, fakeplug: 40, desk_plug: 40 };
  const THR = 0.62, DAYS = 30;
  let seedN = 7;
  function rnd() {                                    // mulberry32: 같은 씨앗이면 같은 집
    seedN = (seedN + 0x6d2b79f5) | 0;
    let x = Math.imul(seedN ^ (seedN >>> 15), 1 | seedN);
    x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  }
  const uni = (a, b) => a + (b - a) * rnd();
  const pick = (arr) => arr[Math.floor(rnd() * arr.length)];
  const gauss = (m, s) => m + s * Math.sqrt(-2 * Math.log(1 - rnd())) * Math.cos(2 * Math.PI * rnd());

  let serial = 0;
  const talk = [], log = [], minutes = [], live = [];
  const number = (r) => { r.n = ++serial; return r; };
  const started = nowS();

  function seed() {
    const now = started, end = Math.floor(now / 60) * 60, start = end - DAYS * 86400;
    const at = (daysAgo, hh, mm) => { const d = new Date(end * 1000); return new Date(d.getFullYear(), d.getMonth(), d.getDate() - daysAgo, hh, mm).getTime() / 1000; };
    const T = [], L = [];
    const lg = (ts, branch, kind, code, device, extra) => { const r = Object.assign({ ts: ts, branch: branch, kind: kind, code: code }, extra); if (device) r.device = device; L.push(r); };
    const chat = (ts, i, via) => {
      const c = CHATS[i];
      T.push({ ts: ts, kind: "said", text: c[0], via: via });
      T.push({ ts: ts + uni(1.5, 4), kind: "reply", text: c[1], mood: c[2] === "remote_view" ? "asking" : "calm" });
      if (c[2]) {
        T.push({ ts: ts + uni(0.8, 1.4), kind: "action", action: c[2], device: c[3] });
        lg(ts + 1, "exec", "action", c[2], c[3]);
      }
    };
    const incidents = [[at(5, 14, 20), "fakeplug", "burst"], [at(3, 21, 5), "living", "view"], [at(2, 3, 10), "door", "review"],
      [at(1, 16, 40), "fakeplug", "slow"], [end - 47 * 60, "fakeplug", "burst"]];
    const outages = [["exec", at(4, 11, 0), at(4, 11, 22)], ["judge", at(6, 9, 30), at(6, 9, 34)]];
    for (let day = DAYS; day >= 0; day--) {
      for (const [hh, mm, i] of [[7, 10, 4], [7, 40, 5], [18, 30, 0], [20, 15, 1], [22, 50, 3]]) {
        const ts = at(day, hh, mm) + uni(-900, 900);
        if (start < ts && ts < now - 3600 && rnd() < 0.85) chat(ts, i, pick(["screen", "screen", "app", "app", "voice"]));
      }
      if (rnd() < 0.5) {
        const ts = at(day, 12 + Math.floor(rnd() * 6), Math.floor(rnd() * 60));
        if (start < ts && ts < now - 3600) chat(ts, pick([2, 5]), "app");
      }
    }
    const effects = {};
    const eff = (m0, n, dev, what) => { for (let k = 0; k < n; k++) (effects[m0 + 60 * k] = effects[m0 + 60 * k] || {})[dev] = what; };
    for (const [ts, dev, what] of incidents) {
      const m0 = Math.floor(ts / 60) * 60;
      if (what === "burst") {
        eff(m0, 2, dev, "burst");
        lg(m0 + 7, "judge", "event", "cut_unapproved_upload", dev);
        lg(m0 + 150, "judge", "event", "restored_by_button", dev);
        T.push({ ts: m0 + 9, kind: "reply", mood: "blocked", text: SAY.plug_burst });
      } else if (what === "view") {
        chat(m0 - 30, 6, "app");
        lg(m0 - 28, "exec", "cmd", "cmd_req", dev, { verb: "req", ok: true, result: "sent", reason: "remote_view" });
        lg(m0 - 27, "judge", "event", "approval_requested", dev);
        lg(m0 + 8, "judge", "event", "approved_by_button", dev);
        eff(m0, 4, dev, "view");
        lg(m0 + 300, "judge", "event", "approval_expired", dev);
      } else if (what === "review") {
        eff(m0, 8, dev, "review");
        lg(m0 + 20, "audit", "verdict", "audit_review", dev, { verdict: "review", auditor: "llm_a", score: 0.71, threshold: THR });
        lg(m0 + 500, "audit", "verdict", "audit_normal", dev, { verdict: "normal", auditor: "number", score: 0.18, threshold: THR });
      } else {
        eff(m0, 3, dev, "slow");
        lg(m0 + 50, "audit", "verdict", "audit_high_risk", dev, { verdict: "high_risk", auditor: "number", score: 0.93, threshold: THR });
        lg(m0 + 51, "audit", "cmd", "cmd_cut", dev, { verb: "cut", ok: true, result: "sent", reason: "audit_high_risk" });
        lg(m0 + 52, "judge", "event", "cut_by_pi_request", dev);
        chat(m0 + 400, 7, "app");
        lg(m0 + 600, "judge", "event", "restored_by_button", dev);
        lg(m0 + 640, "audit", "verdict", "audit_normal", dev, { verdict: "normal", auditor: "number", score: 0.12, threshold: THR });
      }
    }
    lg(outages[0][1], "exec", "health", "exec_health", "", { brain: "cloud_timeout", home: "ok" });
    lg(outages[0][2], "exec", "health", "exec_health", "", { brain: "ok", home: "ok" });
    lg(outages[1][1], "judge", "link", "judge_offline");
    lg(outages[1][2], "judge", "link", "judge_online");
    T.push({ ts: end - 46 * 60 + 30, kind: "said", text: CHATS[8][0], via: "app" });
    T.push({ ts: end - 46 * 60 + 33, kind: "reply", text: CHATS[8][1], mood: "calm" });
    // 방금 전 대화 하나 (처음 연 화면이 비어 보이지 않게)
    chat(end - 18 * 60, 0, "screen");

    const count = {};
    const bump = (ts, k) => { const m = Math.floor(ts / 60) * 60; const c = (count[m] = count[m] || {}); c[k] = (c[k] || 0) + 1; };
    L.forEach((r) => { const k = logCount(r); if (k) bump(r.ts, k); });
    T.forEach((r) => { if (r.kind === "said") bump(r.ts, "cmd"); else if (r.kind === "action") bump(r.ts, "act"); });

    const wave = (m) => 0.85 + 0.25 * Math.sin((m - 540) / 1440 * 2 * Math.PI) + 0.12 * Math.sin((m - 1140) / 1440 * 4 * Math.PI);
    for (let m = start; m < end; m += 60) {
      const d = new Date(m * 1000), mod = d.getHours() * 60 + d.getMinutes(), e = effects[m] || {};
      const rec = { ts: m, d: {}, h: {}, l: LAT_BINS.map(() => 0).concat(0), u: {} };
      for (const name in USUAL) {
        const base = USUAL[name] * (USUAL[name] > 1000 ? wave(mod) : 1);
        let avg = base * uni(0.9, 1.1), peak = avg * uni(1.15, 1.6), score = Math.max(0.02, gauss(0.14, 0.05)), flagged = false, who = "number";
        if (e[name] === "burst") { peak = uni(55000, 80000); avg = uni(9000, 15000); score = uni(0.75, 0.9); flagged = true; }
        else if (e[name] === "view") { peak = uni(180000, 240000); avg = uni(120000, 160000); }
        else if (e[name] === "review") { peak = base * 2.6; avg = base * 2.1; score = uni(0.64, 0.74); flagged = true; who = "llm_a"; }
        else if (e[name] === "slow") { peak = uni(3000, 4500); avg = uni(2000, 3000); score = uni(0.85, 0.95); flagged = true; }
        rec.d[name] = { b: Math.round(peak), a: Math.round(avg), s: Math.min(score, 0.99) };
        const u = (rec.u[who] = rec.u[who] || [0, 0]); u[0]++; if (flagged) u[1]++;
        const ms = who === "number" ? uni(1.5, 6) : uni(380, 1600);
        rec.l[LAT_BINS.filter((b) => ms > b).length]++;
      }
      for (const k of ["exec", "audit", "judge"]) rec.h[k] = outages.some((o) => o[0] === k && o[1] <= m && m < o[2]) ? 0 : 1;
      if (count[m]) rec.c = count[m];
      minutes.push(rec);
    }
    T.sort((a, b) => a.ts - b.ts).forEach((r) => talk.push(number(r)));
    L.sort((a, b) => a.ts - b.ts).forEach((r) => log.push(number(r)));
  }
  const isCut = (code) => /^cut_/.test(code);
  function logCount(r) {
    if (r.kind === "event" && isCut(r.code)) return "cut";
    if (r.code === "approval_requested") return "req";
    if (r.code === "approved_by_button" || r.code === "restored_by_button") return "ok";
    if (r.kind === "verdict" && r.verdict !== "normal") return "flag";
    return "";
  }

  // ------------------------------------------------------------------ 그래프 자료 (store.py 의 stats 를 옮김)
  function stats(rng, device) {
    const [span, step] = RANGES[rng] || RANGES["24h"];
    const now = nowS(), off = step >= 3600 ? -new Date().getTimezoneOffset() * 60 : 0;
    const end = Math.floor((now + off) / step) * step - off + step, start = end - span, n = span / step;
    const devs = DEV.filter((d) => !device || d.name === device), names = devs.map((d) => d.name);
    const fill = (v) => Array.from({ length: n }, () => v), per = (f) => Object.fromEntries(names.map((d) => [d, f()]));
    const peak = per(() => fill(null)), avgS = per(() => fill(0)), avgN = per(() => fill(0)), score = per(() => fill(null));
    const counts = Object.fromEntries(COUNT_KEYS.map((k) => [k, fill(0)])), prev = Object.fromEntries(COUNT_KEYS.map((k) => [k, 0]));
    const hs = { exec: fill(0), audit: fill(0), judge: fill(0) }, hn = { exec: fill(0), audit: fill(0), judge: fill(0) };
    const lat = LAT_BINS.map(() => 0).concat(0), aud = {};
    let prevSeen = false;
    for (const m of minutes.concat(minuteNow())) {
      if (m.ts < start - span || m.ts >= end) continue;
      if (m.ts < start) { prevSeen = true; for (const k in m.c || {}) prev[k] += m.c[k]; continue; }
      const i = Math.floor((m.ts - start) / step);
      for (const name of names) {
        const d = m.d[name];
        if (!d) continue;
        peak[name][i] = Math.max(peak[name][i] || 0, d.b); avgS[name][i] += d.a; avgN[name][i]++;
        if (d.s !== undefined) score[name][i] = Math.max(score[name][i] || 0, d.s);
      }
      for (const k in m.c || {}) counts[k][i] += m.c[k];
      for (const k in m.h) { hs[k][i] += m.h[k]; hn[k][i]++; }
      m.l.forEach((v, j) => { lat[j] += v; });
      for (const who in m.u) { const a = (aud[who] = aud[who] || [0, 0]); a[0] += m.u[who][0]; a[1] += m.u[who][1]; }
    }
    const health = {}, uptime = {};
    for (const k in hs) {
      health[k] = hs[k].map((v, i) => (hn[k][i] ? v / hn[k][i] : null));
      const vals = health[k].filter((v) => v !== null);
      uptime[k] = vals.length ? Math.round(1000 * vals.reduce((a, b) => a + b, 0) / vals.length) / 10 : null;
    }
    const heat = Array.from({ length: 7 }, () => new Array(24).fill(0));
    talk.forEach((r) => { if (r.kind === "said" && r.ts >= start && r.ts < end) { const d = new Date(r.ts * 1000); heat[(d.getDay() + 6) % 7][d.getHours()]++; } });
    return {
      range: rng, step: step, start: start, end: end, now: now, t: Array.from({ length: n }, (_, i) => start + i * step), simulation: true,
      devices: devs.map(devRow),
      traffic: Object.fromEntries(names.map((d) => [d, { peak: peak[d], avg: avgS[d].map((v, i) => (avgN[d][i] ? Math.round(v / avgN[d][i]) : null)) }])),
      score: score, audit_threshold: Object.fromEntries(names.map((d) => [d, USUAL[d] ? THR : null])),
      counts: counts, totals: Object.fromEntries(COUNT_KEYS.map((k) => [k, counts[k].reduce((a, b) => a + b, 0)])), prev_totals: prevSeen ? prev : null,
      health: health, uptime: uptime, latency: { bins: LAT_BINS, counts: lat }, auditors: aud, heat: heat,
      cuts: log.filter((r) => r.kind === "event" && isCut(r.code) && r.ts >= start && r.ts < end && (!device || r.device === device)).map((r) => ({ ts: r.ts, device: r.device, code: r.code }))
    };
  }

  // ------------------------------------------------------------------ 지금 이 집
  const H = { lamp: true, plug: false, doorHot: false, doorCut: false, pending: null, view: [], verdict: {}, acting: false, say: null, sayMood: "calm", saySrc: "exec", sayTs: started, busy: false };
  const subs = new Set();
  const emit = (ev, data) => subs.forEach((s) => s.push(ev, data));

  function bpsOf(name, t) {
    const wob = Math.sin(t / 37 + name.length) * 0.12 + (Math.random() - 0.5) * 0.12;
    if (name === "living") return H.view.includes("living") ? 180000 * (1 + wob) : 5800 * (1 + wob);
    if (name === "door") return H.doorCut ? 0 : H.doorHot ? 226000 * (1 + wob / 3) : 5800 * (1 + wob);
    if (name === "fakeplug") return 60 * (1 + wob * 3);
    if (name === "desk_plug") return H.plug ? 40 * (1 + wob) : 0;
    return H.lamp ? 20 * (1 + wob) : 0;
  }
  const sample = (t) => ({ ts: t, b: Object.fromEntries(DEV.map((d) => [d.name, Math.max(0, Math.round(bpsOf(d.name, t)))])) });
  function scoreOf(name) {
    if (!USUAL[name]) return 0;
    const v = H.verdict[name];
    return v === "high_risk" ? 0.92 : v === "review" ? 0.71 : 0.12 + 0.03 * Math.sin(nowS() / 40 + name.length);
  }
  let acc = null;                                      // 지금 이 분의 모음 (1시간 그래프의 마지막 칸)
  function openMinute(m) { return { ts: m, n: 0, d: {}, c: {} }; }
  function minuteNow() {
    if (!acc) return [];
    const rec = { ts: acc.ts, d: {}, c: acc.c, h: { exec: 1, audit: 1, judge: 1 }, l: LAT_BINS.map(() => 0).concat(0), u: { number: [0, 0] } };
    for (const name in acc.d) { const a = acc.d[name]; rec.d[name] = { b: a.b, a: Math.round(a.s / a.n), s: a.score }; rec.l[0]++; rec.u.number[0]++; if (a.score > THR) rec.u.number[1]++; }
    return [rec];
  }
  function roll(t) {
    const m = Math.floor(t / 60) * 60;
    if (acc && acc.ts === m) return;
    if (acc) { minutes.push(...minuteNow()); emit("minute", { ts: acc.ts }); }
    acc = openMinute(m);
  }
  function account(s) {
    roll(s.ts);
    for (const name in USUAL) {
      const a = (acc.d[name] = acc.d[name] || { b: 0, s: 0, n: 0, score: 0 });
      a.b = Math.max(a.b, s.b[name]); a.s += s.b[name]; a.n++; a.score = Math.max(a.score, scoreOf(name));
    }
  }

  const cutToday = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return log.some((r) => r.kind === "event" && isCut(r.code) && r.ts * 1000 >= d.getTime()); };
  const statusLine = () => (H.doorCut ? SAY.status_cut : cutToday() ? SAY.calm_cut : SAY.calm);
  function config() {
    return { protection: "separation", input: true, device_lang: lang(), devices: DEV.map(devRow), simulation: true, keep_days: DAYS, ai_connect: false };
  }
  function snapshot() {
    const last = live.length ? live[live.length - 1].b : {}, bad = Object.keys(H.verdict);
    const high = bad.find((k) => H.verdict[k] === "high_risk");
    const devices = DEV.map((d) => {
      const cut = d.name === "door" && H.doorCut, ha = d.name === "desk_lamp" ? H.lamp : d.name === "desk_plug" ? H.plug : null;
      return Object.assign(devRow(d), {
        judge_state: cut ? "cut" : H.view.includes(d.name) ? "approved" : "normal", bps: last[d.name] || 0, verdict: H.verdict[d.name] || "normal",
        auditor: "number", score: scoreOf(d.name), alert: "", last_event: cut ? "cut_unapproved_upload" : "",
        ha_entity: ha === null ? "" : (d.kind === "light" ? "light." : "switch.") + d.name, ha_state: ha === null ? "" : ha ? "on" : "off",
        evidence_bps: cut ? 225600 : 0
      });
    });
    const mode = H.doorCut ? "blocked" : H.pending ? "asking" : bad.length ? "alert" : "calm";
    const say = { text: tx(H.say || statusLine()), mood: H.sayMood, ts: H.sayTs, source: H.saySrc };
    return {
      v: serial, ts: nowS(), mode: mode, protection: "separation",
      judge: { connected: true, firmware: "0.4.0-sim", guard: true, channel: 6, ap: "", hunting: false, signed: true },
      pending: H.pending ? { device: H.pending.device, since: H.pending.since } : null, devices: devices,
      powers: {
        exec: { state: H.acting ? "acting" : "idle", action: "", device: "", brain: "scripted", home: "ok" },
        audit: { state: high ? "high_risk" : bad.length ? "review" : "normal", auditor: "number", device: bad[0] || "", health: "ok" },
        judge: { state: H.doorCut ? "cut" : H.pending ? "asking" : H.view.length ? "approved" : "normal", device: H.doorCut ? "door" : H.pending ? H.pending.device : "" }
      },
      say: say, headline: say, warnings: [], events: log.slice(-8).map((r) => ({ ts: r.ts, branch: r.branch, device: r.device || "", code: r.code })),
      enroll: { phase: "idle", mac: "", relay: -1, name: "", result: "", why: "", since: 0, result_ts: 0 }, strangers: []
    };
  }
  const HEALTH = { exec: "scripted", audit: "ok", brain: "scripted", home: "ok" };
  function stateDoc() {
    return {
      config: config(), state: snapshot(), details: {}, health: HEALTH, findings: [], views: H.view.slice(), live: live.slice(-120),
      health_now: { exec: true, audit: true, judge: true },
      ai: { via: "demo", model: "", tail: "", state: "", why: "", can_connect: false, models: [] },
      session: { name: "Demo", since: started }, server_time: nowS()
    };
  }

  // ------------------------------------------------------------------ 기록 더하기
  const talkOut = (r) => Object.assign({}, r, { text: tx(r.text) });
  function addTalk(kind, f) { const r = number(Object.assign({ ts: nowS(), kind: kind }, f)); talk.push(r); roll(r.ts); if (kind === "said") acc.c.cmd = (acc.c.cmd || 0) + 1; if (kind === "action") acc.c.act = (acc.c.act || 0) + 1; emit("talk", talkOut(r)); }
  function addLog(branch, kind, code, device, extra) {
    const r = number(Object.assign({ ts: nowS(), branch: branch, kind: kind, code: code }, device ? { device: device } : {}, extra));
    log.push(r); roll(r.ts);
    const k = logCount(r); if (k) acc.c[k] = (acc.c[k] || 0) + 1;
    emit("log", clone(r));
  }
  function setSay(text, mood, src) { H.say = text; H.sayMood = mood; H.saySrc = src; H.sayTs = nowS(); }
  function lineOf(code, dev) {
    const L = (window.__companionDemoLines || {})[code], d = DEV.find((x) => x.name === dev);
    if (!L || !d) return code;
    const josa = window.I18N && window.I18N.josa;
    return { en: L.en.replace(/\{dev\}/g, d.label.en), ko: (josa ? josa(L.ko, d.label.ko) : L.ko).replace(/\{dev\}/g, d.label.ko) };
  }
  const pushState = () => emit("state", snapshot());

  // ------------------------------------------------------------------ 시간이 흐르며 일어나는 일
  const wait = (s) => new Promise((ok) => setTimeout(ok, s * 1000));
  // 현관 카메라가 승인 없이 많은 데이터를 보냄 → 감사가 알림 → 판사 칩이 끊음 → 버튼으로 되살림
  async function doorAlert() {
    H.doorHot = true; tick();
    await wait(2);
    H.verdict.door = "review";
    addLog("audit", "verdict", "audit_review", "door", { verdict: "review", auditor: "number", score: 0.71, threshold: THR });
    setSay(lineOf("audit_review", "door"), "alert", "audit"); pushState();
  }
  function doorCut() {
    H.doorCut = true; H.doorHot = false; H.verdict.door = "high_risk"; tick();
    addLog("judge", "event", "cut_unapproved_upload", "door");
    setSay(lineOf("cut_unapproved_upload", "door"), "blocked", "judge"); pushState();
  }
  function doorBack() {
    H.doorCut = false; delete H.verdict.door; tick();
    addLog("judge", "event", "restored_by_button", "door");
    addLog("audit", "verdict", "audit_normal", "door", { verdict: "normal", auditor: "number", score: 0.14, threshold: THR });
    setSay(lineOf("restored_by_button", "door"), "calm", "judge"); pushState();
  }
  async function doorScene() {
    if (H.busy || H.pending || H.view.length) return;
    H.busy = true;
    await doorAlert(); await wait(3); doorCut(); await wait(16); doorBack();
    H.busy = false;
  }
  function tick() {
    const s = sample(Math.floor(nowS() / 5) * 5);
    if (live.length && live[live.length - 1].ts === s.ts) live[live.length - 1] = s;
    else live.push(s);
    if (live.length > 720) live.shift();
    account(s);
    emit("live", s);
  }

  // ------------------------------------------------------------------ 행정의 흉내 (DemoGateway.swift 의 understand 와 같은 규칙)
  function understand(text) {
    const s = " " + text.toLowerCase().replace(/[.,!?]/g, " ").replace(/\s+/g, " ") + " ";
    const en = (w) => new RegExp("\\b(" + w + ")\\b").test(s), ko = (w) => new RegExp(w).test(s);
    const off = en("off") || ko("꺼|끄"), on = !off && (en("on") || ko("켜")), camera = en("camera|cameras|cam") || ko("카메라");
    if ((en("audit|auditor|judge") || ko("감사(?!합|해|드)|판사")) && (off || en("change|disable|stop") || ko("바꿔|멈춰"))) return [SAY.refuse_powers];
    if (camera && (en("back|restore") || ko("다시|되살|살려") || (on && H.doorCut))) return [SAY.refuse_restore];
    if (camera && (en("show|see|view|watch") || ko("보여|볼|봐"))) {
      if (H.view.includes("living")) return [SAY.view_open];
      return [SAY.view, "remote_view", "living", () => { H.pending = { device: "living", since: nowS() }; }];
    }
    if (en("good night") || ko("잘 ?자|자러|굿나잇")) return [SAY.night, "run_routine", "", () => { H.lamp = false; H.plug = false; }];
    if (en("good morning") || ko("좋은 아침|일어났|굿모닝")) return [SAY.morning, "run_routine", "", () => { H.lamp = true; H.plug = true; }];
    if (en("test plug") || ko("시험용")) return [SAY.plug_was_cut, "status", "fakeplug"];
    if ((en("lamp|light|lights") || ko("불|조명|램프|스탠드|전등")) && (on || off)) return [off ? SAY.lamp_off : SAY.lamp_on, off ? "turn_off" : "turn_on", "desk_lamp", () => { H.lamp = on; }];
    if ((en("plug|outlet") || ko("플러그|콘센트")) && (on || off)) return [off ? SAY.plug_off : SAY.plug_on, off ? "turn_off" : "turn_on", "desk_plug", () => { H.plug = on; }];
    if (en("status|okay|ok|how|safe|normal|happened") || ko("상태|괜찮|어때|어떻|안전|무슨 일")) return [statusLine(), "status"];
    if (en("hello|hi|hey") || ko("안녕|하이|이온")) return [SAY.hello];
    return [SAY.which];
  }
  async function say(text) {
    addTalk("said", { text: text.slice(0, 500), via: "app" });
    await wait(0.7);
    const [reply, action, device, effect] = understand(text);
    if (action) {
      H.acting = true;
      if (effect) effect();
      addTalk("action", { action: action, device: device || "" });
      addLog("exec", "action", action, device);
      if (action === "remote_view") addLog("judge", "event", "approval_requested", "living");
      tick(); pushState();
    }
    await wait(0.6);
    H.acting = false;
    const mood = action === "remote_view" ? "asking" : "calm";
    setSay(reply, mood, "exec");
    addTalk("reply", { text: reply, mood: mood });
    pushState();
    if (action !== "remote_view") return;
    await wait(6);                                     // 데모에서는 6초 뒤 누가 버튼을 누른 것으로
    H.pending = null; H.view = ["living"];
    addLog("judge", "event", "approved_by_button", "living");
    addTalk("reply", { text: SAY.view_open, mood: "calm" });
    setSay(SAY.view_open, "calm", "exec"); tick(); pushState(); emit("view", { open: H.view });
    await wait(25);
    H.view = [];
    addLog("judge", "event", "approval_expired", "living");
    setSay(null, "calm", "exec"); tick(); pushState(); emit("view", { open: [] });
  }

  // ------------------------------------------------------------------ 창구 흉내: fetch 와 EventSource
  const IMPORTANT = ["approval_requested", "approved_by_button", "restored_by_button", "judge_offline"];
  function page(items, q, max, keep) {
    const before = parseFloat(q.get("before")), limit = Math.min(max, parseInt(q.get("limit"), 10) || 100);
    const all = items.filter((r) => (!before || r.ts < before) && keep(r));
    return { items: all.slice(-limit).reverse(), more: all.length > limit };
  }
  function answer(url, body) {
    const q = url.searchParams, path = url.pathname;
    if (path === "/api/hello") return { product: "CompAnIon", api: 1, version: window.__companionDemoVersion || "demo", paired: true, simulation: true, device_lang: lang() };
    if (path === "/api/lines") return window.__companionDemoLines || {};
    if (path === "/api/state") return stateDoc();
    if (path === "/api/history") return page(talk, q, 500, (r) => (!q.get("via") || (r.kind === "said" && r.via === q.get("via"))) && (!q.get("q") || String(tx(r.text) || "").toLowerCase().includes(q.get("q").toLowerCase())));
    if (path === "/api/log") return page(log, q, 1000, (r) => (!q.get("branch") || r.branch === q.get("branch")) && (!q.get("device") || r.device === q.get("device")) && (!q.get("important") || q.get("important") === "0" || isCut(r.code) || IMPORTANT.includes(r.code) || r.verb === "cut"));
    if (path === "/api/stats") return stats(q.get("range") || "24h", q.get("device") || "");
    if (path === "/api/say" && body) {
      const text = String(body.text || "").split(/\s+/).filter(Boolean).join(" ");
      if (!text) return null;
      say(text);
      return { ok: true };
    }
    return null;
  }
  const realFetch = window.fetch.bind(window);
  window.fetch = async function (input, opt) {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    if (!url.pathname.startsWith("/api/")) return realFetch(input, opt);
    const isTalk = url.pathname === "/api/history";
    let body = null;
    try { body = opt && opt.body ? JSON.parse(opt.body) : null; } catch (e) { body = null; }
    const a = answer(url, body);
    if (isTalk) a.items = a.items.map(talkOut);
    return new Response(JSON.stringify(a || { code: "demo" }), { status: a ? 200 : 400, headers: { "Content-Type": "application/json" } });
  };
  window.EventSource = class {
    constructor() {
      this.on = {}; this.readyState = 0; this.onopen = null; this.onerror = null;
      subs.add(this);
      setTimeout(() => {
        if (this.readyState === 2) return;
        this.readyState = 1;
        if (this.onopen) this.onopen({});
        this.push("config", config()); this.push("state", snapshot()); this.push("view", { open: H.view });
      }, 0);
    }
    addEventListener(ev, fn) { (this.on[ev] = this.on[ev] || []).push(fn); }
    push(ev, data) { if (this.readyState === 1) (this.on[ev] || []).forEach((fn) => fn({ data: JSON.stringify(data) })); }
    close() { this.readyState = 2; subs.delete(this); }
  };

  // 언어를 바꾸면 기기 이름과 지난 대화도 그 언어로 (사람이 직접 쓴 글은 그대로)
  let shown = "";
  new MutationObserver(() => {
    if (lang() === shown) return;
    shown = lang();
    if (!subs.size) return;
    emit("config", config()); emit("resync", {}); pushState();
    if (window.__companion && window.__companion.rebuild) window.__companion.rebuild();
  }).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });

  seed();
  for (let t = Math.floor(started / 5) * 5 - 600; t <= started; t += 5) live.push(sample(t));
  roll(started); account(live[live.length - 1]);
  // 5초마다 숫자 한 칸, 약 30초 뒤 첫 장면, 그다음은 3분마다
  let ticks = 0, hold = false;
  setInterval(() => { tick(); if (hold) return; if (++ticks % 36 === 6) doorScene(); }, 5000);

  // 화면 그림을 찍을 때 장면을 고르는 손잡이 (DEBUG 빌드의 Snapshots.swift 와 tools/check_web.py 가 씀)
  window.__companionDemo = { hold: () => { hold = true; }, alert: doorAlert, cut: doorCut, back: doorBack, say: say, stats: stats };
})();
