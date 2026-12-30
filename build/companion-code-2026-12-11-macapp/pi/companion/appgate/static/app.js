/* CompAnIon 맥 앱 화면.
   이 화면이 하는 일은 둘뿐입니다: 보기, 그리고 행정 AI 에게 글 보내기 (POST /api/say).
   감사 설정, 판사 칩 명령, 되살리기 버튼은 이 화면에도 서버에도 없습니다.
   글자는 모두 textContent 로 넣습니다 (기기 이름이나 대화가 태그로 해석되지 않게). */
(function () {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const $ = (sel, root) => (root || document).querySelector(sel);

  // ------------------------------------------------------------------ 작은 도구
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const k in attrs || {}) {
      const v = attrs[k];
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k === "dataset") Object.assign(el.dataset, v);
      else if (k === "style") el.style.cssText = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (v === true) el.setAttribute(k, "");
      else el.setAttribute(k, v);
    }
    for (const kid of kids.flat()) {
      if (kid === undefined || kid === null || kid === false) continue;
      el.appendChild(typeof kid === "string" || typeof kid === "number" ? document.createTextNode(String(kid)) : kid);
    }
    return el;
  }
  function sv(tag, attrs, parent) {
    const el = document.createElementNS(NS, tag);
    for (const k in attrs || {}) if (attrs[k] !== undefined && attrs[k] !== null) el.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(el);
    return el;
  }

  // SVG 글이 maxW 를 넘으면 끝을 줄이고 "…" 를 붙인다. 전체 글은 title 로 남긴다
  function fitText(el, maxW, full) {
    el.dataset.full = full;
    el.textContent = full;
    let ttl = el.querySelector("title");
    if (!(maxW > 0) || el.getComputedTextLength() === 0 || el.getComputedTextLength() <= maxW) { if (ttl) ttl.remove(); return; }
    let lo = 0, hi = full.length;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      el.textContent = full.slice(0, mid).trimEnd() + "…";
      if (el.getComputedTextLength() <= maxW) lo = mid; else hi = mid - 1;
    }
    el.textContent = full.slice(0, lo).trimEnd() + "…";
    ttl = document.createElementNS("http://www.w3.org/2000/svg", "title");
    ttl.textContent = full;
    el.appendChild(ttl);
  }

  function icon(name, cls) {
    const s = document.createElementNS(NS, "svg");
    s.setAttribute("class", "ic" + (cls ? " " + cls : ""));
    s.setAttribute("aria-hidden", "true");
    const u = document.createElementNS(NS, "use");
    u.setAttribute("href", "#i-" + name);
    s.appendChild(u);
    return s;
  }
  function faceInto(slot) {
    if (!slot || slot.firstChild) return;
    slot.appendChild(document.getElementById("t-face").content.cloneNode(true));
  }
  // 대화의 이름 옆 작은 얼굴. 대답의 기분(calm, asking, alert, blocked)을 그대로 보여 줌
  function miniFace(mood) {
    const slot = h("span", { class: "face-slot mini-face", dataset: { mood: mood || "calm" } });
    faceInto(slot);
    return slot;
  }
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  // 데모 집: App Store 판 맥 앱 안에서 허브 없이 도는 화면 (macapp/appstore/web/demo.js 가 서버를 흉내 냄)
  const DEMO = !!window.__companionDemo;
  const SERVER_LABEL = DEMO ? "demo" : location.host;

  // ------------------------------------------------------------------ 설정 (이 맥의 브라우저 저장소에만)
  const PREF_KEY = "companion.app.prefs.v1";
  const DEFAULTS = { lang: (navigator.language || "en").toLowerCase().startsWith("ko") ? "ko" : "en", name: "", size: "m",
    motion: "system", clock: "24", start: "overview", side: "open", done: false, aiConsent: false };
  let P = Object.assign({}, DEFAULTS);
  try { Object.assign(P, JSON.parse(localStorage.getItem(PREF_KEY) || "{}")); } catch (e) { /* 처음 */ }
  function savePrefs() { try { localStorage.setItem(PREF_KEY, JSON.stringify(P)); } catch (e) { /* 저장소 없음 */ } }
  const mq = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  function applyPrefs() {
    const root = document.documentElement;
    root.lang = P.lang;
    root.dataset.size = P.size;
    root.dataset.motion = P.motion === "system" ? (mq && mq.matches ? "reduced" : "full") : P.motion;
    const app = $("#app");
    if (app) app.classList.toggle("collapsed", P.side === "closed");
  }
  if (mq && mq.addEventListener) mq.addEventListener("change", applyPrefs);
  const reduced = () => document.documentElement.dataset.motion === "reduced";

  // ------------------------------------------------------------------ 글자
  let LINES = {};
  function t(key, vars) {
    const tbl = window.I18N[P.lang] || window.I18N.en;
    let s = key in tbl ? tbl[key] : (key in window.I18N.en ? window.I18N.en[key] : key);
    if (typeof s !== "string") return s;
    if (vars) {
      if (P.lang === "ko" && vars.dev !== undefined) s = window.I18N.josa(s, String(vars.dev));
      s = s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] !== undefined ? String(vars[k]) : m));
    }
    return s;
  }
  function tOr(key, fallback) { const tbl = window.I18N[P.lang] || window.I18N.en; return key in tbl ? tbl[key] : (key in window.I18N.en ? window.I18N.en[key] : fallback); }
  function normCode(code) {
    for (const p of ["ap_moved", "device_on_foreign_ap", "following_ch"]) if (code.startsWith(p)) return p === "following_ch" ? "ap_moved" : p;
    if (code.startsWith("cut_") && !LINES[code]) return "cut_by_pi_request";
    if (code.startsWith("would_cut_")) return "would_cut_unapproved_upload";
    if (code.startsWith("alert_")) return "alert_unapproved_upload";
    return code;
  }
  function devices() { return (S.config && S.config.devices) || (S.state && S.state.devices) || []; }
  function devInfo(name) { return devices().find((d) => d.name === name) || null; }
  function devLabel(name) { const d = devInfo(name); return d ? d.label : (name || ""); }
  function lineFor(rec) {
    const code = rec.code || "";
    const label = rec.device ? devLabel(rec.device) : "";
    const n = normCode(code);
    const L = LINES[n];
    if (L) {
      const tpl = P.lang === "ko" ? L.ko : L.en;
      const dev = label || (P.lang === "ko" ? "기기" : "A device");
      return fillTpl(tpl, dev);
    }
    const key = "c_" + code;
    const vars = { dev: label || (P.lang === "ko" ? "기기" : "the device"), code: code,
      health: rec.health ? tOr("health_" + rec.health, rec.health) : "",
      brain: rec.brain ? tOr("brain_" + rec.brain, rec.brain) : "",
      why: rec.why ? aiWhy(rec.why) : "",
      via: rec.via ? tOr("pr_ai_via_" + rec.via, rec.via) : "", model: rec.model || "" };
    const tbl = window.I18N[P.lang] || window.I18N.en;
    if (key in tbl || key in window.I18N.en) return t(key, vars);
    return code.replace(/_/g, " ");
  }
  function fillTpl(tpl, dev) {
    let s = tpl;
    if (P.lang === "ko") s = window.I18N.josa(s, dev);
    return s.replace(/\{dev\}/g, dev);
  }
  function moodOf(code) { const L = LINES[normCode(code || "")]; return L ? L.mood : ""; }

  // ------------------------------------------------------------------ 숫자와 시간
  const locale = () => (P.lang === "ko" ? "ko-KR" : "en-US");
  function fmtNum(v, d) { return new Intl.NumberFormat(locale(), { maximumFractionDigits: d || 0, minimumFractionDigits: d || 0 }).format(v); }
  function fmtBps(v) {
    if (v === null || v === undefined) return "-";
    if (v < 1000) return fmtNum(v) + " " + t("b_per_s");
    if (v < 1e6) return fmtNum(v / 1000, v < 10000 ? 1 : 0) + " " + t("kb_per_s");
    return fmtNum(v / 1e6, 1) + " " + t("mb_per_s");
  }
  function fmtBpsShort(v) {
    if (v < 1000) return String(Math.round(v));
    if (v < 1e6) return (v / 1000).toFixed(v < 10000 && v % 1000 ? 1 : 0).replace(/\.0$/, "") + "k";
    return (v / 1e6).toFixed(1).replace(/\.0$/, "") + "M";
  }
  function fmtTime(ts, sec) {
    return new Intl.DateTimeFormat(locale(), { hour: "2-digit", minute: "2-digit", second: sec ? "2-digit" : undefined, hour12: P.clock === "12" }).format(new Date(ts * 1000));
  }
  function fmtDay(ts) {
    const d = new Date(ts * 1000), now = new Date();
    const k = (x) => x.getFullYear() * 10000 + x.getMonth() * 100 + x.getDate();
    const y = new Date(now); y.setDate(now.getDate() - 1);
    if (k(d) === k(now)) return t("today");
    if (k(d) === k(y)) return t("yesterday");
    return new Intl.DateTimeFormat(locale(), { weekday: "short", month: "short", day: "numeric" }).format(d);
  }
  function fmtDateTime(ts) {
    return new Intl.DateTimeFormat(locale(), { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: P.clock === "12" }).format(new Date(ts * 1000));
  }
  function dayKey(ts) { const d = new Date(ts * 1000); return d.getFullYear() + "-" + d.getMonth() + "-" + d.getDate(); }
  function ago(ts) {
    const s = Math.max(0, Date.now() / 1000 - ts);
    if (s < 10) return t("just_now");
    if (s < 60) return t("ago_s", { n: Math.floor(s) });
    if (s < 3600) return t("ago_m", { n: Math.floor(s / 60) });
    if (s < 86400) return t("ago_h", { n: Math.floor(s / 3600) });
    return t("ago_d", { n: Math.floor(s / 86400) });
  }

  // ------------------------------------------------------------------ 서버
  async function api(path, body) {
    const opt = { credentials: "same-origin", headers: {} };
    if (body !== undefined) {
      opt.method = "POST";
      opt.headers["Content-Type"] = "application/json";
      opt.headers["X-Companion-App"] = "1";
      opt.body = JSON.stringify(body);
    }
    try {
      const r = await fetch(path, opt);
      let data = null;
      try { data = await r.json(); } catch (e) { data = null; }
      return { ok: r.ok, status: r.status, data: data || {} };
    } catch (e) {
      return { ok: false, status: 0, data: { code: "network" } };
    }
  }

  // ------------------------------------------------------------------ 상태
  const S = {
    hello: null, config: null, state: null, details: {}, health: {}, findings: [], views: [], live: [],
    healthNow: { exec: false, audit: false, judge: false }, session: null, connected: false, page: "",
    unseenLog: 0, waiting: null, recent: [], talk: [], talkLoaded: false, ai: null
  };

  // ------------------------------------------------------------------ 말풍선 없는 툴팁, 알림
  let tipTimer = 0;
  document.addEventListener("pointerover", (e) => {
    const el = e.target.closest && e.target.closest("[data-tip],[data-tip-text]");
    const tip = $("#tip");
    if (!el) { tip.hidden = true; return; }
    clearTimeout(tipTimer);
    tipTimer = setTimeout(() => {
      tip.textContent = el.dataset.tipText || t(el.dataset.tip);
      tip.hidden = false;
      const r = el.getBoundingClientRect();
      const w = tip.offsetWidth;
      tip.style.left = clamp(r.left + r.width / 2 - w / 2, 8, window.innerWidth - w - 8) + "px";
      tip.style.top = (r.bottom + 8 + tip.offsetHeight > window.innerHeight ? r.top - tip.offsetHeight - 8 : r.bottom + 8) + "px";
    }, 280);
  });
  document.addEventListener("pointerout", (e) => {
    if (e.target.closest && e.target.closest("[data-tip],[data-tip-text]")) { clearTimeout(tipTimer); $("#tip").hidden = true; }
  });
  let toastTimer = 0;
  function toast(text, bad) {
    const el = $("#toast");
    el.replaceChildren(icon(bad ? "alert" : "check"), h("span", { text }));
    el.className = "toast" + (bad ? " bad" : "");
    el.hidden = false;
    el.style.animation = "none"; el.offsetWidth; el.style.animation = "";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 3200);
  }
  function confirmBox(text, yes, danger) {
    return new Promise((resolve) => {
      const back = h("div", { class: "dialog-back" });
      const close = (v) => { back.remove(); resolve(v); };
      back.appendChild(h("div", { class: "dialog", role: "dialog", "aria-modal": "true" },
        h("p", { text }),
        h("div", { class: "acts" },
          h("button", { class: "btn", type: "button", text: t("cancel"), onclick: () => close(false) }),
          h("button", { class: "btn " + (danger ? "danger solid" : "primary"), type: "button", text: yes, onclick: () => close(true) }))));
      back.addEventListener("click", (e) => { if (e.target === back) close(false); });
      document.body.appendChild(back);
      back.querySelector(".btn.primary, .btn.danger").focus();
    });
  }

  // 처음 말하기 전의 동의 창. 글은 맥미니의 CompAnIon 으로 가고, 그곳의 행정이 연결된 클라우드 AI 로 보낼 수 있음을 알립니다.
  // 허락하기 전에는 아무 글도 보내지 않고, 환경설정 > AI 에서 언제든 거둘 수 있습니다.
  function consentBox() {
    return new Promise((resolve) => {
      const via = (S.ai && S.ai.via) || "";
      const ai = AI_NAME[via] || (via === "anthropic" ? "Anthropic" : t("consent_ai_unknown"));
      const back = h("div", { class: "dialog-back" });
      const close = (v) => { back.remove(); document.removeEventListener("keydown", esc); resolve(v); };
      const esc = (e) => { if (e.key === "Escape") close(false); };
      const point = (ic, cls, text) => h("li", {}, h("span", { class: "who " + cls }, icon(ic)), h("span", { text }));
      back.appendChild(h("div", { class: "dialog consent", role: "dialog", "aria-modal": "true", "aria-label": t("consent_t") },
        h("h3", { text: t("consent_t") }),
        h("ul", {}, point("laptop", "none", t("consent_1")), point("exec", "exec", t("consent_2", { ai: ai })), point("prefs", "judge", t("consent_3"))),
        DEMO ? h("p", { class: "muted", text: t("consent_demo") }) : null,
        h("div", { class: "acts" },
          h("button", { class: "btn", type: "button", id: "consent-later", text: t("consent_later"), onclick: () => close(false) }),
          h("button", { class: "btn primary", type: "button", id: "consent-allow", text: t("consent_allow"), onclick: () => close(true) }))));
      document.addEventListener("keydown", esc);
      document.body.appendChild(back);
      back.querySelector("#consent-allow").focus();
    });
  }

  // 눈이 마우스를 따라갑니다 (홀로그램의 얼굴과 같은 캐릭터)
  let lookRaf = 0, lookX = 0, lookY = 0;
  document.addEventListener("pointermove", (e) => {
    lookX = e.clientX; lookY = e.clientY;
    if (lookRaf || reduced()) return;
    lookRaf = requestAnimationFrame(() => {
      lookRaf = 0;
      document.querySelectorAll(".face-slot").forEach((slot) => {
        const r = slot.getBoundingClientRect();
        if (!r.width) return;
        const dx = lookX - (r.left + r.width / 2), dy = lookY - (r.top + r.height / 2);
        const d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 400) * 3.2;
        const g = slot.querySelector(".f-look");
        if (g) g.style.transform = `translate(${(dx / d) * k}px, ${(dy / d) * k * 0.7}px)`;
      });
    });
  });

  // ------------------------------------------------------------------ 글자 채우기 (data-t)
  function fillStatic() {
    document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t); });
    document.querySelectorAll("[data-tip]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.tip)));
    document.querySelectorAll(".face-slot").forEach(faceInto);
  }

  // ------------------------------------------------------------------ 상태를 사람 말로
  const POWER_ICON = { exec: "exec", audit: "audit", judge: "judge", hub: "hub" };
  function stateBadge(power, st) {
    const map = {
      exec: { idle: ["exec", "check"], acting: ["exec fill", "exec"] },
      audit: { normal: ["audit", "check"], review: ["audit fill", "audit"], high_risk: ["audit fill", "alert"] },
      judge: { normal: ["judge", "shield"], cut: ["block", "cut"], asking: ["judge fill", "button"], approved: ["judge fill", "check"], offline: ["ghost", "x"] }
    };
    const [cls, ic] = (map[power] && map[power][st]) || ["neutral", "info"];
    return h("span", { class: "badge " + cls }, icon(ic), h("span", { text: tOr("st_" + power + "_" + st, st) }));
  }
  function judgeBadge(js) {
    const map = { normal: ["judge", "check"], approved: ["judge fill", "check"], cut: ["block", "cut"], offline: ["ghost", "x"] };
    const [cls, ic] = map[js] || ["neutral", "info"];
    return h("span", { class: "badge " + cls }, icon(ic), h("span", { text: tOr("js_" + js, js) }));
  }
  function verdictBadge(v, score) {
    const map = { normal: ["audit", "check"], review: ["audit fill", "audit"], high_risk: ["audit fill", "alert"] };
    const [cls, ic] = map[v] || ["neutral", "info"];
    const b = h("span", { class: "badge " + cls }, icon(ic), h("span", { text: tOr("vd_" + v, v) }));
    return b;
  }
  function srcTag(kind) { return h("span", { class: "tag", "data-tip": "src_" + kind + "_tip", text: t("src_" + kind) }); }
  function whoCell(branch) {
    const cls = branch === "exec" || branch === "audit" || branch === "judge" ? branch : "hub";
    return h("span", { class: "who " + cls }, icon(POWER_ICON[branch] || "hub"), h("span", { text: tOr(branch, branch) }));
  }
  function branchClass(rec) {
    if (rec.kind === "event" && /^cut_/.test(rec.code || "") && rec.code !== "cut_not_possible_no_relay") return "block";
    return rec.branch === "exec" || rec.branch === "audit" || rec.branch === "judge" ? rec.branch : "none";
  }
  function isCutRec(rec) { return rec.kind === "event" && /^cut_/.test(rec.code || "") && rec.code !== "cut_not_possible_no_relay"; }
  function kindIcon(kind) { return { camera: "camera", plug: "plug", light: "light", sensor: "sensor", fake_plug: "fake_plug" }[kind] || "plug"; }
  function viaIcon(via) { return { screen: "screen", app: "laptop", terminal: "terminal", voice: "mic" }[via] || "person"; }
  function brainOk(b) { return b === "ok" || b === "scripted"; }

  function headlineNow() {
    const st = S.state;
    if (!st) return { text: "", src: "" };
    const mode = st.mode;
    const devs = st.devices || [];
    if (mode === "blocked") {
      const cut = devs.filter((d) => d.judge_state === "cut");
      const d = cut[cut.length - 1];
      return { text: lineFor({ code: d && /^cut_/.test(d.last_event) ? d.last_event : "cut_by_pi_request", device: d && d.name }), src: "block" };
    }
    if (mode === "asking" && st.pending) return { text: lineFor({ code: "approval_requested", device: st.pending.device }), src: "judge" };
    if (mode === "alert") {
      const al = devs.find((d) => d.alert);
      if (al) return { text: lineFor({ code: al.alert, device: al.name }), src: "judge" };
      const jd = devs.filter((d) => d.verdict !== "normal").sort((a, b) => (a.verdict === "high_risk" ? -1 : 1))[0];
      if (jd) return { text: lineFor({ code: jd.verdict === "high_risk" ? (jd.can_cut ? "audit_high_risk" : "audit_high_risk_no_relay") : "audit_review", device: jd.name }), src: "audit" };
      const w = (st.warnings || [])[0];
      if (w) return { text: lineFor({ code: (st.warnings || []).includes("judge_offline") ? "judge_offline" : w }), src: "hub" };
    }
    if (st.headline && st.headline.text) return { text: st.headline.text, src: "exec" };
    return { text: t("nothing_to_report"), src: "" };
  }

  // ------------------------------------------------------------------ 권력 회로 (개요의 큰 그림)
  const Circuit = {
    el: null, svg: null, paths: {}, nodes: {}, devY: {}, built: "",
    W: 1000, H: 420,
    build(el) {
      this.el = el;
      if (!el) return;
      const names = devices().map((d) => d.name).join(",");
      if (this.built === names + P.lang && this.svg) return;
      this.built = names + P.lang;
      // 글꼴이 늦게 오면 글 폭이 달라지므로, 다 온 뒤에 한 번 다시 그린다
      if (!this.fontWait && document.fonts && document.fonts.status !== "loaded") {
        this.fontWait = true;
        document.fonts.ready.then(() => { this.built = ""; if (this.el && this.el.isConnected) { this.build(this.el); this.update(); } });
      }
      el.replaceChildren();
      const devs = devices();
      const top = 18, dh = 46, minGap = 8;
      this.H = Math.max(420, top + devs.length * (dh + minGap) - minGap + 16);
      const svg = sv("svg", { viewBox: `0 0 ${this.W} ${this.H}`, role: "img", "aria-label": t("circuit_title") });
      el.appendChild(svg);
      this.svg = svg; this.paths = {}; this.nodes = {};
      // 글 폭은 그려 보고 잰다 (브라우저와 글꼴마다 다르다). 안 보이는 상태면 글자 수로 어림한다
      const measure = (text, cls, size) => {
        const g = sv("g", { class: cls }, svg);
        const tx = sv("text", { x: 0, y: -100 }, g); tx.textContent = text;
        const w = tx.getComputedTextLength();
        g.remove();
        return w > 0 ? w : text.length * size * 0.6;
      };
      const PADL = 46, PADR = 14;
      const youTitle = t("you"), youSub = P.lang === "ko" ? "홀로그램, 앱, 터미널" : "Hologram, app, terminal";
      const youW = Math.ceil(Math.max(170, PADL + PADR + Math.max(measure(youTitle, "node you", 15), measure(youSub, "node you sub", 13))));
      // 칸 사이 간격은 그 사이에 들어갈 글의 폭에 맞춘다. 모자라면 그림 전체 폭(W)을 늘린다
      const sayLabel = P.lang === "ko" ? "글, 말" : "Text, voice";
      const midLabel = Math.max(measure(P.lang === "ko" ? "차단 부탁" : "Cut request", "cable-label", 12.5), measure(P.lang === "ko" ? "숫자" : "Numbers", "cable-label", 12.5));
      const exX = Math.max(300, Math.ceil(12 + youW + measure(sayLabel, "cable-label", 12.5) + 36));
      const juX = Math.max(exX + 204 + 84, Math.ceil(exX + 204 + midLabel + 28));
      const DW = 176;
      const buSub = P.lang === "ko" ? "되살리기는 여기서만" : "Only way back";
      const buW = Math.ceil(Math.max(140, PADL + PADR + Math.max(measure(t("button"), "node button", 15), measure(buSub, "node button sub", 13), measure(t("st_judge_asking"), "node button sub", 13))));
      this.W = Math.max(1000, juX + 182 + 64 + DW + 1);
      svg.setAttribute("viewBox", `0 0 ${this.W} ${this.H}`);
      const N = {
        you: { x: 12, y: 36, w: youW, h: 64 },
        exec: { x: exX, y: 32, w: 204, h: 72 },
        audit: { x: exX, y: 248, w: 204, h: 72 },
        judge: { x: juX, y: 218, w: 182, h: 76 },
        button: { x: Math.round(juX + 91 - buW / 2), y: 348, w: buW, h: 52 }
      };
      this.N = N;
      const bot = this.H - 16;
      const gap = devs.length > 1 ? (bot - top - dh * devs.length) / (devs.length - 1) : 0;
      devs.forEach((d, i) => { this.devY[d.name] = top + i * (dh + gap); });
      const DX = this.W - DW - 1;
      const gC = sv("g", {}, svg), gL = sv("g", {}, svg), gN = sv("g", {}, svg);
      this.gPulse = sv("g", {}, svg);
      const cable = (id, dstr, cls, label, lx, ly, anchor) => {
        const p = sv("path", { d: dstr, class: "cable " + cls, id: "cb-" + id }, gC);
        this.paths[id] = p;
        if (label) { const tx = sv("text", { x: lx, y: ly, class: "cable-label", "text-anchor": anchor || "middle" }, gL); tx.textContent = label; }
        return p;
      };
      const ex = N.exec, au = N.audit, ju = N.judge, bu = N.button, yo = N.you;
      cable("you-exec", `M${yo.x + yo.w},${yo.y + 32} C${yo.x + yo.w + 50},${yo.y + 32} ${ex.x - 50},${ex.y + 36} ${ex.x},${ex.y + 36}`, "exec",
        sayLabel, (yo.x + yo.w + ex.x) / 2, yo.y + 22);
      cable("exec-audit", `M${ex.x + 70},${ex.y + ex.h} C${ex.x + 70},${ex.y + ex.h + 60} ${au.x + 70},${au.y - 60} ${au.x + 70},${au.y}`, "exec",
        P.lang === "ko" ? "할 일의 코드만" : "Action codes only", ex.x + 82, (ex.y + ex.h + au.y) / 2 + 4, "start");
      cable("judge-audit", `M${ju.x},${ju.y + 22} C${ju.x - 36},${ju.y + 22} ${au.x + au.w + 36},${au.y + 22} ${au.x + au.w},${au.y + 22}`, "judge",
        P.lang === "ko" ? "숫자" : "Numbers", (ju.x + au.x + au.w) / 2, Math.min(ju.y, au.y) + 8);
      cable("audit-judge", `M${au.x + au.w},${au.y + 50} C${au.x + au.w + 36},${au.y + 50} ${ju.x - 36},${ju.y + 54} ${ju.x},${ju.y + 54}`, "audit",
        P.lang === "ko" ? "차단 부탁" : "Cut request", (ju.x + au.x + au.w) / 2, au.y + au.h + 4);
      cable("button-judge", `M${bu.x + bu.w / 2},${bu.y} L${bu.x + bu.w / 2},${ju.y + ju.h}`, "judge", "", 0, 0);
      devs.forEach((d) => {
        const y = this.devY[d.name];
        cable("exec-" + d.name, `M${ex.x + ex.w},${ex.y + 36} C${ex.x + ex.w + 170},${ex.y + 36} ${DX - 70},${y + 14} ${DX},${y + 14}`, "exec", "", 0, 0);
        cable("judge-" + d.name, `M${ju.x + ju.w},${ju.y + 38} C${ju.x + ju.w + 40},${ju.y + 38} ${DX - 46},${y + 32} ${DX},${y + 32}`, "judge", "", 0, 0);
      });
      const lab = sv("text", { x: ex.x + ex.w + 14, y: ex.y + 24, class: "cable-label", "text-anchor": "start" }, gL);
      lab.textContent = "Home Assistant";
      const lab2 = sv("text", { x: ju.x + ju.w / 2, y: ju.y - 10, class: "cable-label", "text-anchor": "middle" }, gL);
      lab2.textContent = P.lang === "ko" ? "전원 릴레이로 기기에" : "Power relays to devices";
      // 노드: 제목과 아래 줄이 칸을 넘으면 끝을 줄여 "…" 로
      const node = (id, box, cls, ic, title, sub, icon) => {
        const g = sv("g", { class: "node " + cls, id: "nd-" + id }, gN);
        sv("rect", { class: "box", x: box.x, y: box.y, width: box.w, height: box.h }, g);
        const isz = icon || 22, tx0 = box.x + (icon ? 36 : PADL);
        const icn = sv("svg", { x: box.x + (icon ? 10 : 13), y: box.y + box.h / 2 - isz / 2, width: isz, height: isz, viewBox: "0 0 24 24", class: "nic" }, g);
        sv("use", { href: "#i-" + ic }, icn);
        const tt = sv("text", { x: tx0, y: box.y + box.h / 2 - (sub !== null ? 4 : -5) }, g); tt.textContent = title;
        const maxW = box.x + box.w - PADR + 4 - tx0;
        fitText(tt, maxW, title);
        let st = null;
        if (sub !== null) { st = sv("text", { x: tx0, y: box.y + box.h / 2 + 15, class: "sub" }, g); st.textContent = sub || ""; fitText(st, maxW, sub || ""); }
        this.nodes[id] = { g, sub: st, box, maxW };
        return g;
      };
      node("you", yo, "you", "person", youTitle, youSub);
      node("exec", ex, "exec", "exec", t("exec"), "");
      node("audit", au, "audit", "audit", t("audit"), "");
      node("judge", ju, "judge", "judge", t("judge"), "");
      node("button", bu, "button", "button", t("button"), buSub);
      devs.forEach((d) => node("dev-" + d.name, { x: DX, y: this.devY[d.name], w: DW, h: dh }, "dev", kindIcon(d.kind), d.label, "", 18));
      // 이 앱은 행정에만 이어져 있다는 표시
      const ln = sv("g", { class: "lock-note" }, gL);
      const li = sv("svg", { x: yo.x, y: yo.y + yo.h + 11, width: 14, height: 14, viewBox: "0 0 24 24", class: "nic" }, ln);
      li.style.stroke = "currentColor"; li.style.fill = "none"; li.style.color = "var(--muted)";
      sv("use", { href: "#i-lock" }, li);
      const lt = sv("text", { x: yo.x + 20, y: yo.y + yo.h + 23, class: "lock-note" }, ln);
      lt.textContent = P.lang === "ko" ? "이 앱은 행정에만 연결" : "This app reaches the executive only";
      this.update();
    },
    update() {
      if (!this.svg || !S.state) return;
      const st = S.state, pw = st.powers || {};
      const setNode = (id, cls, sub) => {
        const n = this.nodes[id]; if (!n) return;
        const base = n.g.getAttribute("class").split(" ").slice(0, 2).join(" ");
        n.g.setAttribute("class", base + (cls ? " " + cls : ""));
        if (n.sub && sub !== undefined && n.sub.dataset.full !== sub) { n.sub.textContent = sub; fitText(n.sub, n.maxW, sub); }
      };
      const ex = pw.exec || {}, au = pw.audit || {}, ju = pw.judge || {};
      setNode("exec", ex.state === "acting" ? "acting" : "", tOr("st_exec_" + ex.state, ex.state) + (ex.state === "acting" && ex.action ? ": " + tOr("act_" + ex.action, ex.action) : ""));
      setNode("audit", au.state && au.state !== "normal" ? "acting" : "", tOr("st_audit_" + au.state, au.state || ""));
      setNode("judge", ju.state === "offline" ? "off" : (ju.state === "cut" || ju.state === "asking" || ju.state === "approved") ? "acting" : "", tOr("st_judge_" + ju.state, ju.state || ""));
      setNode("button", st.pending ? "wait" : "", st.pending ? t("st_judge_asking") : (P.lang === "ko" ? "되살리기는 여기서만" : "Only way back"));
      for (const d of st.devices || []) {
        const cls = d.judge_state === "cut" ? "cut" : d.judge_state === "approved" ? "approved" : d.verdict !== "normal" ? "flag" : "";
        const sub = d.judge_state === "cut" ? t("js_cut") : d.judge_state === "approved" ? t("js_approved") : fmtBps(d.bps);
        setNode("dev-" + d.name, cls, sub);
        const jp = this.paths["judge-" + d.name];
        if (jp) {
          let c = "cable judge";
          if (d.judge_state === "cut") c = "cable cut";
          else if (st.pending && st.pending.device === d.name) c = "cable wait";
          else if (!d.can_cut) c = "cable judge";
          jp.setAttribute("class", c);
          if (!d.can_cut && d.judge_state !== "cut") jp.style.strokeDasharray = "1 4"; else jp.style.strokeDasharray = "";
        }
        const ep = this.paths["exec-" + d.name];
        if (ep) ep.setAttribute("class", "cable exec" + (ex.state === "acting" && ex.device === d.name ? " hot" : ""));
      }
      const bp = this.paths["button-judge"];
      if (bp) bp.setAttribute("class", "cable " + (st.pending ? "wait" : "judge"));
    },
    pulse(id, cls, reverse, delay) {
      const p = this.paths[id];
      if (!p || !this.svg || document.hidden) return;
      const run = () => {
        if (reduced()) {
          p.classList.add("hot");
          setTimeout(() => p.classList.remove("hot"), 500);
          return;
        }
        const len = p.getTotalLength();
        const dot = sv("circle", { r: 4, class: "pulse " + cls }, this.gPulse);
        const dur = clamp(len * 2.2, 500, 1300);
        const t0 = performance.now();
        p.classList.add("hot");
        const step = (now) => {
          const k = clamp((now - t0) / dur, 0, 1);
          const e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
          const pt = p.getPointAtLength((reverse ? 1 - e : e) * len);
          dot.setAttribute("cx", pt.x); dot.setAttribute("cy", pt.y);
          if (k < 1) requestAnimationFrame(step);
          else {
            dot.remove(); p.classList.remove("hot");
            this.ring(pt.x, pt.y, cls);
          }
        };
        requestAnimationFrame(step);
      };
      if (delay) setTimeout(run, delay); else run();
    },
    ring(x, y, cls) {
      if (reduced()) return;
      const r = sv("circle", { cx: x, cy: y, r: 10, class: "ring " + cls }, this.gPulse);
      r.style.transformOrigin = `${x}px ${y}px`;
      setTimeout(() => r.remove(), 750);
    }
  };

  // 사건이 오면 회로에 빛 점을 흘립니다 (실제로 오간 메시지만)
  function circuitTalk(rec) {
    if (S.page !== "overview") return;
    if (rec.kind === "said") Circuit.pulse("you-exec", "exec", false);
    else if (rec.kind === "reply") Circuit.pulse("you-exec", "exec", true);
    else if (rec.kind === "action") {
      Circuit.pulse("exec-audit", "exec", false);
      const targets = rec.device ? [rec.device] : devices().filter((d) => !d.can_cut).map((d) => d.name);
      targets.forEach((n, i) => Circuit.pulse("exec-" + n, "exec", false, 120 * i));
    }
  }
  function circuitLog(rec) {
    if (S.page !== "overview") return;
    if (rec.kind === "cmd" && rec.verb === "cut" && rec.branch === "audit") Circuit.pulse("audit-judge", "audit", false);
    else if (rec.kind === "cmd" && rec.branch === "exec") Circuit.pulse("exec-audit", "exec", false);
    else if (isCutRec(rec) && rec.device) Circuit.pulse("judge-" + rec.device, "block", false, 300);
    else if (rec.code === "approved_by_button" || rec.code === "restored_by_button") {
      Circuit.pulse("button-judge", "judge", true);
      if (rec.device) Circuit.pulse("judge-" + rec.device, "judge", false, 700);
    } else if (rec.kind === "verdict") {
      const n = Circuit.nodes.audit; if (n) Circuit.ring(n.box.x + n.box.w / 2, n.box.y + n.box.h / 2, "audit");
    }
  }
  let liveTick = 0;
  function circuitLive(sample) {
    if (S.page !== "overview") return;
    liveTick++;
    const names = Object.keys(sample.b || {}).filter((n) => sample.b[n] > 0);
    names.slice(0, 3).forEach((n, i) => Circuit.pulse("judge-" + ((liveTick + i) % 2 ? n : names[(i + 1) % names.length] || n), "judge", true, i * 180));
    if (names.length) Circuit.pulse("judge-audit", "judge", false, 900);
  }

  // ------------------------------------------------------------------ 페이지: 개요
  const Overview = {
    build(el) {
      el.replaceChildren(
        h("div", { class: "ov-top" },
          h("div", { class: "ov-circuit" },
            bandHead(t("circuit_title"), "none", "circuit_info"),
            h("div", { class: "circuit", id: "circuit" }),
            h("div", { class: "circuit-legend" },
              h("span", {}, h("i", { class: "exec" }), t("exec")),
              h("span", {}, h("i", { class: "audit" }), t("audit")),
              h("span", {}, h("i", { class: "judge" }), t("judge")),
              h("span", {}, h("i", { class: "block" }), t("js_cut")))),
          h("div", { class: "ov-now" },
            bandHead(t("now_title"), "none", "now_info"),
            h("div", { class: "now-face" }, h("div", { class: "face-slot", id: "now-face" }), h("div", {}, h("div", { class: "now-mode", id: "now-mode" }), h("div", { class: "muted", id: "now-prot" }))),
            h("div", { class: "now-say", id: "now-say" }),
            h("dl", { class: "kv", id: "now-kv" }))),
        h("section", { class: "band" }, bandHead(t("powers_title"), "none"), h("div", { class: "powers", id: "ov-powers" })),
        h("section", { class: "band" }, bandHead(t("devices_title"), "judge", "devices_info"), h("div", { id: "ov-devices" })),
        h("section", { class: "band", id: "ov-enroll-band" }, bandHead(t("en_title"), "judge", "en_info"), h("div", { class: "enroll", id: "ov-enroll" })),
        h("section", { class: "band" }, bandHead(t("recent_title"), "none", null, h("a", { class: "link", href: "#/log" }, t("see_all"), icon("chevron"))), h("ul", { class: "events", id: "ov-events" })));
      faceInto($("#now-face"));
      Circuit.built = "";
    },
    enter() {
      Circuit.build($("#circuit"));
      this.render();
      this.loadRecent();
    },
    async loadRecent() {
      const r = await api("/api/log?important=1&limit=6");
      if (r.ok) { S.recent = r.data.items || []; this.renderRecent(); }
    },
    render() {
      if (!S.state) return;
      const st = S.state;
      Circuit.update();
      $("#now-face").dataset.mood = st.mode;
      $("#now-mode").textContent = t("mode_" + st.mode);
      $("#now-prot").textContent = tOr("prot_" + st.protection, st.protection);
      const hl = headlineNow();
      const say = $("#now-say");
      if (say.dataset.text !== hl.text) {
        say.dataset.text = hl.text;
        say.className = "now-say " + hl.src;
        typeText(say, hl.text);
      }
      const pw = st.powers || {}, j = st.judge || {};
      const kv = $("#now-kv");
      kv.replaceChildren(...[
        h("dt", { text: t("exec") }), h("dd", {}, h("span", { text: tOr("brain_" + (pw.exec || {}).brain, (pw.exec || {}).brain || "-") })),
        h("dt", { text: t("audit") }), h("dd", {}, h("span", { text: S.healthNow.audit ? t("health_ok") : ((pw.audit || {}).health === "starting" ? t("health_starting") : t("health_down")) })),
        h("dt", { text: t("judge") }), h("dd", {}, h("span", { text: j.connected ? (j.guard === false ? t("prot_learn") : t("st_judge_normal")) : t("st_judge_offline") }), j.firmware ? h("span", { class: "tag", text: "fw " + j.firmware }) : null),
        st.pending ? h("dt", { text: t("st_judge_asking") }) : null,
        st.pending ? h("dd", {}, h("b", { text: devLabel(st.pending.device) }), h("span", { class: "muted", text: t("since", { t: fmtTime(st.pending.since) }) })) : null].filter(Boolean));
      this.renderPowers();
      this.renderDevices();
      this.renderEnroll();
    },
    // 새 기기 (판사 버튼 등록). 이 앱은 단계를 보여 주기만 하고, 넣고 빼는 것은 판사 상자의 버튼으로만 합니다.
    renderEnroll() {
      const box = $("#ov-enroll");
      if (!box) return;
      const st = S.state, e = st.enroll || { phase: "idle" }, strangers = st.strangers || [];
      const port = (r) => (r >= 0 ? t("en_port", { n: r + 1 }) : t("en_watch_only"));
      const dev = e.name ? devLabel(e.name) : "";
      const key = JSON.stringify([e, strangers, P.lang]);
      if (box.dataset.key === key) return;
      box.dataset.key = key;
      const steps = ["scan", "probe", "confirm", "saved"];
      const at = e.phase === "idle" ? (e.result === "saved" ? 3 : -1) : Math.max(0, steps.indexOf(e.phase));
      const rows = [];
      let text = "", cls = "";
      if (e.phase === "remove_confirm") {
        text = t("en_now_remove", { dev }); cls = "asking";
      } else if (e.phase !== "idle") {
        rows.push(h("ol", { class: "enroll-steps" }, steps.map((k, i) => h("li", { class: i < at ? "done" : i === at ? "now" : "" }, h("i", { text: String(i + 1) }), t("en_s_" + k)))));
        if (e.phase === "scan") text = e.mac ? t("en_now_found", { mac: e.mac }) : t("en_now_scan");
        else if (e.phase === "probe") text = t("en_now_probe", { mac: e.mac, n: e.relay + 1 });
        else { text = e.relay >= 0 ? t("en_now_confirm", { mac: e.mac, port: port(e.relay) }) : t("en_now_confirm_watch", { mac: e.mac }); cls = "asking"; }
      } else if (e.result) {
        const why = e.why ? tOr("en_why_" + e.why, e.why) : "";
        if (e.result === "saved") {
          rows.push(h("ol", { class: "enroll-steps" }, steps.map((k, i) => h("li", { class: i < 3 ? "done" : "now" }, h("i", { text: String(i + 1) }), t("en_s_" + k)))));
          text = t("en_res_saved", { dev, port: port(e.relay) }); cls = "ok";
        } else if (e.result === "removed") { text = t("en_res_removed", { dev }); cls = "ok"; }
        else if (e.result === "cancelled") text = t("en_res_cancelled");
        else if (e.result === "aborted") text = t("en_res_aborted");
        else if (e.result === "remove_failed" || e.result === "remove_refused") { text = t("en_res_remove_failed", { why }); cls = "warn"; }
        else { text = t("en_res_failed", { why }); cls = "warn"; }
      }
      if (text) rows.push(h("p", { class: "enroll-now " + cls, text }));
      if (e.mac && e.phase !== "idle") rows.push(h("dl", { class: "kv" }, h("dt", { text: "MAC" }), h("dd", {}, h("code", { text: e.mac })),
        e.phase !== "scan" ? h("dt", { text: t("en_where") }) : null, e.phase !== "scan" ? h("dd", { text: port(e.relay) }) : null));
      if (strangers.length && e.phase === "idle") rows.push(h("p", { class: "enroll-strangers" }, t("en_strangers", { n: strangers.length }), " ",
        ...strangers.slice(0, 4).map((m) => h("code", { text: m }))));
      if (e.phase === "idle") rows.push(h("p", { class: "muted enroll-hint", text: t("en_hint") }));
      box.replaceChildren(...rows);
      $("#ov-enroll-band").classList.toggle("enroll-live", e.phase !== "idle");
    },
    renderPowers() {
      const st = S.state, pw = st.powers || {}, j = st.judge || {};
      const ex = pw.exec || {}, au = pw.audit || {}, ju = pw.judge || {};
      const col = (power, fill, badge, role, rows) => h("div", { class: "power " + power + (fill ? " fill " + fill : "") },
        h("div", { class: "power-h" }, icon(POWER_ICON[power]), h("b", { text: t(power) }), badge),
        h("p", { text: role }),
        h("dl", { class: "kv" }, rows.flatMap(([k, v]) => [h("dt", { text: k }), h("dd", {}, v)])));
      const lastAct = S.talk.slice().reverse().find((r) => r.kind === "action");
      $("#ov-powers").replaceChildren(
        col("exec", ex.state === "acting" ? "exec" : "", stateBadge("exec", ex.state), t("exec_role"), [
          [P.lang === "ko" ? "머리" : "Brain", tOr("brain_" + ex.brain, ex.brain || "-")],
          [P.lang === "ko" ? "집 연결" : "Home", tOr("home_" + ex.home, ex.home || "-")],
          [P.lang === "ko" ? "마지막 일" : "Last action", lastAct ? [h("span", { text: actText(lastAct) }), h("span", { class: "muted", text: ago(lastAct.ts) })] : t("none")]]),
        col("audit", au.state && au.state !== "normal" ? "audit" : "", stateBadge("audit", au.state || "normal"), t("audit_role"), [
          [t("f_auditor"), au.auditor ? tOr("auditor_" + au.auditor, au.auditor) : t("auditor_number")],
          [t("f_device"), au.device ? devLabel(au.device) : t("none")],
          [P.lang === "ko" ? "상태" : "Health", S.healthNow.audit ? t("health_ok") : (au.health === "starting" ? t("health_starting") : t("health_down"))]]),
        col("judge", ju.state === "cut" ? "block" : (ju.state === "asking" || ju.state === "approved") ? "judge" : "", stateBadge("judge", ju.state || "normal"), t("judge_role"), [
          [P.lang === "ko" ? "펌웨어" : "Firmware", j.firmware || "-"],
          [P.lang === "ko" ? "와이파이 채널" : "Wi-Fi channel", j.channel ? String(j.channel) : "-"],
          [P.lang === "ko" ? "기록 서명" : "Signed log", j.signed ? t("yes") : t("no")]]));
    },
    renderDevices() {
      const st = S.state;
      const live = S.live.slice(-120);
      const wrap = $("#ov-devices");
      let tbl = wrap.querySelector("table");
      if (!tbl || tbl.dataset.n !== String(st.devices.length) || tbl.dataset.lang !== P.lang) {
        tbl = h("table", { class: "tbl", dataset: { n: st.devices.length, lang: P.lang } },
          h("thead", {}, h("tr", {},
            h("th", { text: t("col_device") }),
            h("th", {}, t("col_traffic"), " ", srcTag("measured")),
            h("th", { class: "num", text: t("col_now") }),
            h("th", {}, t("col_verdict"), " ", srcTag("judged")),
            h("th", { text: t("col_judge") }),
            h("th", {}, t("col_home"), " ", srcTag("reported")))),
          h("tbody"));
        wrap.replaceChildren(tbl);
        for (const d of st.devices) {
          tbl.tBodies[0].appendChild(h("tr", { dataset: { dev: d.name } },
            h("td", {}, h("div", { class: "dev-name" }, icon(kindIcon(d.kind)), h("div", {}, h("b", { text: d.label }), h("small", { text: tOr("kind_" + d.kind, d.kind) + ", " + (d.can_cut ? t("can_cut") : t("cannot_cut")) })))),
            h("td", { class: "c-spark" }),
            h("td", { class: "num c-now" }),
            h("td", { class: "c-verdict" }),
            h("td", { class: "c-judge" }),
            h("td", { class: "c-home dim" })));
        }
      }
      for (const d of st.devices) {
        const tr = tbl.querySelector(`tr[data-dev="${CSS.escape(d.name)}"]`);
        if (!tr) continue;
        const vals = live.map((s) => (s.b && s.b[d.name] !== undefined ? s.b[d.name] : null));
        const hot = d.bps > d.thresh_bps;
        Charts.spark(tr.querySelector(".c-spark"), vals, d.thresh_bps, hot ? "hot" : "");
        const pct = d.thresh_bps ? clamp((d.bps / d.thresh_bps) * 100, 0, 100) : 0;
        tr.querySelector(".c-now").replaceChildren(h("div", { class: "bps", text: fmtBps(d.bps) }),
          h("div", { class: "meter", "data-tip-text": t("cut_line", { v: fmtBps(d.thresh_bps) }), style: "margin-left:auto" }, h("i", { class: hot ? "hot" : "", style: `width:${pct}%` })));
        const det = S.details[d.name];
        tr.querySelector(".c-verdict").replaceChildren(...[verdictBadge(d.verdict), det || d.score ? h("span", { class: "muted", style: "margin-left:8px", text: Number(det ? det.score : d.score).toFixed(2) }) : null].filter(Boolean));
        tr.querySelector(".c-judge").replaceChildren(judgeBadge(S.state.judge && !S.state.judge.connected ? "offline" : d.judge_state));
        tr.querySelector(".c-home").textContent = d.ha_state ? tOr(d.ha_state, d.ha_state) : "-";
      }
    },
    renderRecent(newOne) {
      const ul = $("#ov-events");
      if (!ul) return;
      ul.replaceChildren();
      if (!S.recent.length) { ul.appendChild(h("li", { class: "muted", style: "display:block", text: t("log_empty") })); return; }
      S.recent.slice(0, 6).forEach((r, i) => {
        const cls = branchClass(r);
        ul.appendChild(h("li", { class: i === 0 && newOne ? "new" : "" },
          h("time", { text: fmtTime(r.ts), "data-tip-text": fmtDateTime(r.ts) }),
          whoCell(r.branch),
          h("span", { class: "ev-text " + cls }, lineFor(r), h("span", { class: "tag", text: ago(r.ts) }))));
      });
    }
  };
  function actText(r) {
    const what = tOr("act_" + r.action, r.action || "");
    return r.device ? t("did_dev", { what, dev: devLabel(r.device) }) : what;
  }
  // 행정이 기기에 한 일을 대화 안에서 한눈에: 기기 그림, 이름, 켜짐/꺼짐. 켤 때는 그림 칸이 초록으로 차오름
  const DEV_POWER = { turn_on: "on", set_light: "on", turn_off: "off" };
  function devCard(r, animate) {
    const d = r.device ? devInfo(r.device) : null;
    if (!d) return null;
    const power = DEV_POWER[r.action] || "";
    const state = power === "on" ? h("span", { class: "badge exec fill" }, icon("power"), h("span", { text: t("on") }))
      : power === "off" ? h("span", { class: "badge ghost" }, icon("power"), h("span", { text: t("off") }))
      : h("span", { class: "badge exec" }, icon("exec"), h("span", { text: tOr("act_" + r.action, r.action || "") }));
    const what = tOr("kind_" + d.kind, d.kind || "");
    return h("div", { class: "dev-card" + (power ? " " + power : "") + (animate ? " in" : ""),
                      role: "img", "aria-label": d.label + ", " + state.textContent },
      h("span", { class: "dev-ico" }, icon(kindIcon(d.kind))),
      h("span", { class: "dev-txt" }, h("b", { text: d.label }), h("small", { text: what })),
      state);
  }
  function typeText(el, text) {
    el.replaceChildren();
    if (reduced() || !text) { el.textContent = text; return; }
    el.classList.add("typing");
    let i = 0;
    const step = Math.max(1, Math.round(text.length / 40));
    const tick = () => {
      if (el.dataset.text !== text) return;
      i = Math.min(text.length, i + step);
      el.textContent = text.slice(0, i);
      if (i < text.length) setTimeout(tick, 18);
      else el.classList.remove("typing");
    };
    tick();
  }
  function bandHead(title, sq, info, right) {
    return h("h2", { class: "band-h" }, h("i", { class: "sq " + (sq || "none") }), h("span", { text: title }),
      info ? h("span", { class: "info", "data-tip": info, tabindex: 0 }, icon("info")) : null,
      right ? h("span", { class: "right" }, right) : null);
  }

  // ------------------------------------------------------------------ 페이지: 대화
  const Talk = {
    build(el) {
      el.classList.add("full");
      const ta = h("textarea", { id: "talk-in", rows: 1, maxlength: 500, placeholder: t("talk_place"), "aria-label": t("talk_place") });
      ta.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); this.send(); }
      });
      ta.addEventListener("input", () => { ta.style.height = "auto"; ta.style.height = Math.min(160, ta.scrollHeight + 2) + "px"; });
      const sugs = h("div", { class: "sugs" }, h("span", { text: t("talk_try") }),
        ["sug_1", "sug_2", "sug_3", "sug_4"].map((k) => h("button", { class: "sug", type: "button", text: t(k), onclick: () => { ta.value = t(k); ta.focus(); } })));
      el.replaceChildren(h("div", { class: "talk" },
        h("div", { class: "talk-log", id: "talk-log", "aria-live": "polite" }),
        h("div", { class: "composer" },
          sugs,
          h("div", { class: "compose-row" }, ta, h("button", { class: "btn exec lg", id: "talk-send", type: "button", onclick: () => this.send() }, icon("send"), h("span", { text: t("talk_send") }))),
          h("div", { class: "compose-foot" }, h("span", {}, icon("lock"), t("talk_rule")), h("span", { text: t("talk_hint") })))));
    },
    async enter() {
      if (!S.talkLoaded) {
        const r = await api("/api/history?limit=80");
        if (r.ok) { S.talk = (r.data.items || []).slice().reverse(); S.talkLoaded = true; }
      }
      this.render();
      const off = S.config && S.config.input === false;
      $("#talk-in").disabled = off; $("#talk-send").disabled = off;
      if (off) $("#talk-in").placeholder = t("talk_off");
      setTimeout(() => $("#talk-in") && $("#talk-in").focus(), 50);
    },
    turnEl(r, animate) {
      const cls = "turn " + r.kind + (r.mood ? " " + r.mood : "") + (animate ? " in" : "");
      const time = h("time", { text: fmtTime(r.ts), "data-tip-text": fmtDateTime(r.ts) });
      if (r.kind === "said") {
        return h("div", { class: cls }, time,
          h("span", { class: "who none" }, icon(viaIcon(r.via)), h("span", { text: r.via === "app" ? (P.name || t("you")) : tOr("via_" + r.via, t("you")) })),
          h("div", { class: "text", text: r.text }));
      }
      if (r.kind === "reply") {
        return h("div", { class: cls }, time,
          h("span", { class: "who exec ion" }, miniFace(r.mood), h("span", { text: t("companion") })),
          h("div", { class: "text", text: r.text }));
      }
      const card = devCard(r, animate);
      if (card) return h("div", { class: cls + " has-card" }, time, h("span"), card);
      return h("div", { class: cls }, time, h("span"), h("div", { class: "text" }, icon("exec"), h("span", { text: actText(r) })));
    },
    render() {
      const log = $("#talk-log");
      if (!log) return;
      log.replaceChildren();
      if (!S.talk.length) {
        const slot = h("div", { class: "face-slot", dataset: { mood: "calm" } }); faceInto(slot);
        log.appendChild(h("div", { class: "empty" }, slot, h("span", { text: t("talk_empty") })));
        return;
      }
      let last = "";
      for (const r of S.talk.slice(-200)) {
        const dk = dayKey(r.ts);
        if (dk !== last) { log.appendChild(h("div", { class: "turn day", text: fmtDay(r.ts) })); last = dk; }
        log.appendChild(this.turnEl(r, false));
      }
      if (S.waiting) log.appendChild(this.waitingEl());
      log.scrollTop = log.scrollHeight;
    },
    waitingEl() {
      return h("div", { class: "turn waiting in", id: "talk-wait" }, h("time", { text: fmtTime(Date.now() / 1000) }),
        h("span", { class: "who exec ion" }, miniFace("asking"), h("span", { text: t("companion") })),
        h("div", { class: "text" }, h("span", { class: "dots" }, h("i"), h("i"), h("i")), t("talk_waiting")));
    },
    add(r) {
      const log = $("#talk-log");
      if (!log || S.page !== "talk") return;
      const near = log.scrollHeight - log.scrollTop - log.clientHeight < 120;
      if (log.querySelector(".empty")) log.replaceChildren();
      const w = $("#talk-wait"); if (w) w.remove();
      const prev = S.talk[S.talk.length - 2];
      if (!prev || dayKey(prev.ts) !== dayKey(r.ts)) log.appendChild(h("div", { class: "turn day", text: fmtDay(r.ts) }));
      log.appendChild(this.turnEl(r, true));
      if (S.waiting) log.appendChild(this.waitingEl());
      if (near) log.scrollTo({ top: log.scrollHeight, behavior: reduced() ? "auto" : "smooth" });
    },
    async send() {
      const ta = $("#talk-in");
      const text = ta.value.trim();
      if (!text) { toast(t("err_empty"), true); return; }
      if (!P.aiConsent) {                       // 처음 말하기 전에 한 번: 글이 어디로 가는지 알리고 허락을 받음
        if (!(await consentBox())) return;
        P.aiConsent = true; savePrefs();
      }
      const btn = $("#talk-send");
      btn.disabled = true;
      const mine = Date.now();
      S.waiting = mine;
      setFaceMood();
      const r = await api("/api/say", { text });
      btn.disabled = false;
      if (!r.ok) {
        if (S.waiting === mine) S.waiting = null;
        const w = $("#talk-wait"); if (w) w.remove();
        setFaceMood();
        toast(tOr("err_" + (r.data.code || "generic"), t("err_generic")), true);
        if (r.status === 401) showSetup(3);
        return;
      }
      ta.value = ""; ta.style.height = "";
      setTimeout(() => { if (S.waiting === mine) { S.waiting = null; const w = $("#talk-wait"); if (w) w.remove(); setFaceMood(); } }, 20000);
    }
  };

  // ------------------------------------------------------------------ 페이지: 명령 기록
  const History = {
    items: [], more: false, via: "", q: "",
    build(el) {
      const seg = h("div", { class: "seg", role: "group" },
        ["", "screen", "app", "terminal", "voice"].map((v) => h("button", { type: "button", class: v === this.via ? "on" : "", dataset: { via: v }, onclick: (e) => {
          this.via = v; seg.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.via === v)); this.render();
        } }, v ? icon(viaIcon(v)) : null, h("span", { text: t("via_" + (v || "all")) }))));
      const q = h("input", { class: "input", type: "search", placeholder: t("hist_search"), "aria-label": t("hist_search") });
      let qt = 0;
      q.addEventListener("input", () => { clearTimeout(qt); qt = setTimeout(() => { this.q = q.value.trim().toLowerCase(); this.render(); }, 150); });
      el.replaceChildren(h("div", { class: "filters" }, seg, h("span", { class: "grow" }), h("label", { class: "search" }, icon("search"), q)),
        h("div", { id: "hist-list" }), h("div", { class: "more", id: "hist-more" }));
    },
    async enter() { this.items = []; await this.load(); },
    async load() {
      const before = this.items.length ? this.items[this.items.length - 1].ts : "";
      const r = await api("/api/history?limit=300" + (before ? "&before=" + before : ""));
      if (!r.ok) return;
      this.items = this.items.concat(r.data.items || []);
      this.more = !!r.data.more;
      this.render();
    },
    groups() {
      const asc = this.items.slice().reverse();
      const out = [];
      let cur = null;
      for (const r of asc) {
        if (r.kind === "said") { cur = { said: r, replies: [], acts: [], ts: r.ts }; out.push(cur); }
        else if (cur && r.ts - (cur.replies.length ? cur.replies[cur.replies.length - 1].ts : cur.ts) < 180) (r.kind === "reply" ? cur.replies : cur.acts).push(r);
        else { const g = { said: null, replies: r.kind === "reply" ? [r] : [], acts: r.kind === "action" ? [r] : [], ts: r.ts }; out.push(g); cur = null; }
      }
      return out.reverse();
    },
    render() {
      const list = $("#hist-list");
      if (!list) return;
      list.replaceChildren();
      let gs = this.groups();
      if (this.via) gs = gs.filter((g) => g.said && g.said.via === this.via);
      if (this.q) gs = gs.filter((g) => [g.said && g.said.text, ...g.replies.map((r) => r.text)].some((s) => s && s.toLowerCase().includes(this.q)));
      if (!gs.length) {
        list.appendChild(h("div", { class: "empty", text: this.items.length ? t("hist_none_found") : t("hist_empty") }));
      }
      let last = "";
      gs.forEach((g, i) => {
        const dk = dayKey(g.ts);
        if (dk !== last) { list.appendChild(h("div", { class: "hist-day", text: fmtDay(g.ts) })); last = dk; }
        const body = h("div", { class: "body" });
        if (g.said) body.appendChild(h("div", { class: "said" }, mark(g.said.text, this.q)));
        for (const a of g.acts) {
          const d = a.device ? devInfo(a.device) : null;
          body.appendChild(h("div", { class: "acts" }, h("span", { class: "badge exec" }, icon(d ? kindIcon(d.kind) : "exec"), h("span", { text: actText(a) }))));
        }
        for (const r of g.replies) body.appendChild(h("div", { class: "rep" + (r.mood === "blocked" ? " blocked" : "") }, mark(r.text, this.q)));
        const who = g.said ? h("span", { class: "who none" }, icon(viaIcon(g.said.via)), h("span", { text: tOr("via_" + g.said.via, g.said.via || "") }))
          : h("span", { class: "who exec ion" }, miniFace(g.replies.length ? g.replies[0].mood : "calm"), h("span", { text: t("companion") }));
        list.appendChild(h("div", { class: "hist" + (i < 30 && !reduced() ? " in" : ""), style: i < 30 ? `animation-delay:${i * 18}ms` : "" },
          h("time", { text: fmtTime(g.ts), "data-tip-text": fmtDateTime(g.ts) }), who, body));
      });
      const more = $("#hist-more");
      more.replaceChildren(this.more ? h("button", { class: "btn", type: "button", onclick: () => this.load() }, icon("down"), t("load_more")) : null);
    },
    add(r) { if (S.page === "history") { this.items.unshift(r); this.render(); } }
  };
  function mark(text, q) {
    if (!q || !text) return text || "";
    const i = text.toLowerCase().indexOf(q);
    if (i < 0) return text;
    return h("span", {}, text.slice(0, i), h("mark", { text: text.slice(i, i + q.length) }), text.slice(i + q.length));
  }

  // ------------------------------------------------------------------ 페이지: 사건 로그
  const Log = {
    items: [], more: false, branch: "", device: "", important: false, sel: null,
    build(el) {
      const seg = h("div", { class: "seg", role: "group" },
        ["", "judge", "audit", "exec", "hub"].map((b) => h("button", { type: "button", class: b === this.branch ? "on" : "", dataset: { b }, onclick: () => {
          this.branch = b; seg.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x.dataset.b === b)); this.reload();
        } }, b ? icon(POWER_ICON[b]) : null, h("span", { text: b ? t(b) : t("log_all") }))));
      const dev = h("select", { class: "select", "aria-label": t("f_device") }, h("option", { value: "", text: t("log_device") }), devices().map((d) => h("option", { value: d.name, text: d.label })));
      dev.addEventListener("change", () => { this.device = dev.value; this.reload(); });
      const imp = h("input", { type: "checkbox" });
      imp.checked = this.important;
      imp.addEventListener("change", () => { this.important = imp.checked; this.reload(); });
      el.replaceChildren(
        h("div", { class: "filters" }, seg, dev, h("label", { class: "toggle" }, imp, h("span", { text: t("log_important") }))),
        h("div", { class: "log-wrap" },
          h("div", { class: "log-list" }, h("table", { class: "tbl click" },
            h("thead", {}, h("tr", {}, h("th", { text: t("col_time"), style: "width:96px" }), h("th", { text: t("col_power_short"), style: "width:130px" }), h("th", { text: t("col_event") }), h("th", { text: t("col_device"), style: "width:160px" }))),
            h("tbody", { id: "log-body" })), h("div", { class: "more", id: "log-more" })),
          h("aside", { class: "log-detail", id: "log-detail" })));
      this.renderDetail();
    },
    async enter() { S.unseenLog = 0; updateNav(); await this.reload(); },
    async reload() { this.items = []; await this.load(); },
    async load() {
      const before = this.items.length ? this.items[this.items.length - 1].ts : "";
      const qs = new URLSearchParams({ limit: "150" });
      if (before) qs.set("before", before);
      if (this.branch) qs.set("branch", this.branch);
      if (this.device) qs.set("device", this.device);
      if (this.important) qs.set("important", "1");
      const r = await api("/api/log?" + qs);
      if (!r.ok) return;
      this.items = this.items.concat(r.data.items || []);
      this.more = !!r.data.more;
      this.render();
    },
    rowEl(r, animate) {
      const tr = h("tr", { class: (animate ? "row-in" : "") + (this.sel === r.n ? " sel" : ""), tabindex: 0, dataset: { n: r.n } },
        h("td", {}, h("time", { text: fmtTime(r.ts, true), "data-tip-text": fmtDateTime(r.ts) })),
        h("td", {}, whoCell(r.branch)),
        h("td", { class: "ev" + (isCutRec(r) ? " cut" : "") }, lineFor(r)),
        h("td", { class: "dim", text: r.device ? devLabel(r.device) : "" }));
      const pick = () => { this.sel = r.n; document.querySelectorAll("#log-body tr").forEach((x) => x.classList.toggle("sel", x.dataset.n === String(r.n))); this.renderDetail(r); };
      tr.addEventListener("click", pick);
      tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
      return tr;
    },
    render() {
      const body = $("#log-body");
      if (!body) return;
      body.replaceChildren();
      if (!this.items.length) body.appendChild(h("tr", {}, h("td", { colspan: 4, class: "dim", text: t("log_empty"), style: "padding:28px 0" })));
      let last = "";
      for (const r of this.items) {
        const dk = dayKey(r.ts);
        if (dk !== last) { body.appendChild(h("tr", {}, h("td", { colspan: 4, class: "dim", style: "padding:16px 0 6px;font-weight:600;font-size:.86rem;border-bottom:0", text: fmtDay(r.ts) }))); last = dk; }
        body.appendChild(this.rowEl(r, false));
      }
      $("#log-more").replaceChildren(this.more ? h("button", { class: "btn", type: "button", onclick: () => this.load() }, icon("down"), t("load_more")) : null);
    },
    renderDetail(r) {
      const box = $("#log-detail");
      if (!box) return;
      if (!r) { box.replaceChildren(h("h3", { text: t("log_detail") }), h("p", { class: "muted", text: t("log_select") }), h("p", { class: "note", text: t("evidence_note") })); return; }
      const rows = [[t("f_time"), fmtDateTime(r.ts)], [t("f_branch"), tOr(r.branch, r.branch)]];
      if (r.device) rows.push([t("f_device"), devLabel(r.device)]);
      if (r.verdict) rows.push([t("f_verdict"), tOr("vd_" + r.verdict, r.verdict)]);
      if (r.score !== undefined) rows.push([t("f_score"), Number(r.score).toFixed(2)]);
      if (r.threshold) rows.push([t("f_threshold"), Number(r.threshold).toFixed(2)]);
      if (r.auditor) rows.push([t("f_auditor"), tOr("auditor_" + r.auditor, r.auditor)]);
      if (r.ok !== undefined) rows.push([t("f_ok"), r.ok ? t("yes") : t("no")]);
      if (r.result) rows.push([t("f_result"), r.result]);
      if (r.reason) rows.push([t("f_reason"), r.reason.replace(/_/g, " ")]);
      rows.push([t("f_code"), r.code]);
      box.replaceChildren(h("h3", { text: t("log_detail") }),
        h("p", { class: "ev-big " + branchClass(r), text: lineFor(r) }),
        h("dl", { class: "kv" }, rows.flatMap(([k, v]) => [h("dt", { text: k }), h("dd", { class: k === t("f_code") ? "mono" : "", text: v })])),
        h("p", { class: "note", text: t("evidence_note") }));
      box.style.animation = "none"; box.offsetWidth; box.style.animation = "fade-in 200ms both";
    },
    add(r) {
      if (S.page !== "log") return;
      if ((this.branch && r.branch !== this.branch) || (this.device && r.device !== this.device)) return;
      if (this.important && !isImportant(r)) return;
      this.items.unshift(r);
      const body = $("#log-body");
      if (body && body.firstChild) {
        const first = body.firstChild;
        const row = this.rowEl(r, true);
        if (first.querySelector("td[colspan]") && first.textContent === fmtDay(r.ts)) first.after(row); else this.render();
      }
    }
  };
  const IMPORTANT = ["approval_requested", "approved_by_button", "restored_by_button", "judge_offline", "relay_fault_still_transmitting",
    "judge_pubkey_changed", "judge_log_signature_problem", "audit_review", "audit_high_risk", "audit_high_risk_no_relay", "enrolled_by_button", "removed_by_button"];
  function isImportant(r) { return isCutRec(r) || IMPORTANT.includes(r.code) || r.kind === "notice" || (r.kind === "cmd" && r.verb === "cut"); }

  // ------------------------------------------------------------------ 페이지: 통계
  const Stats = {
    range: "24h", device: "", tableView: false, data: null, timer: 0,
    build(el) {
      const seg = h("div", { class: "seg", role: "group" }, ["1h", "24h", "7d", "30d"].map((r) => h("button", { type: "button", class: r === this.range ? "on" : "", dataset: { r }, onclick: () => {
        this.range = r; seg.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x.dataset.r === r)); this.load();
      } }, t("rng_" + r))));
      const dev = h("select", { class: "select", "aria-label": t("f_device") }, h("option", { value: "", text: t("all_devices") }), devices().map((d) => h("option", { value: d.name, text: d.label })));
      dev.addEventListener("change", () => { this.device = dev.value; this.load(); });
      const view = h("div", { class: "seg", role: "group" },
        h("button", { type: "button", class: this.tableView ? "" : "on", dataset: { v: "c" }, onclick: () => setView(false) }, icon("stats"), t("chart_view")),
        h("button", { type: "button", class: this.tableView ? "on" : "", dataset: { v: "t" }, onclick: () => setView(true) }, icon("table"), t("table_view")));
      const setView = (on) => { this.tableView = on; view.querySelectorAll("button").forEach((b) => b.classList.toggle("on", (b.dataset.v === "t") === on)); this.render(); };
      el.replaceChildren(h("div", { class: "filters" }, seg, dev, h("span", { class: "grow" }), view), h("div", { id: "stats-body" }));
    },
    enter() { this.load(); },
    async load() {
      const qs = new URLSearchParams({ range: this.range });
      if (this.device) qs.set("device", this.device);
      const r = await api("/api/stats?" + qs);
      if (!r.ok) return;
      this.data = r.data;
      this.render();
    },
    onMinute() {
      if (S.page !== "stats" || this.range !== "1h") return;
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.load(), 800);
    },
    xTicks() {
      const rng = this.range;
      return (ts) => {
        const d = new Date(ts * 1000);
        if (rng === "1h") return d.getMinutes() % 10 === 0;
        if (rng === "24h") return d.getMinutes() === 0 && d.getHours() % 3 === 0;
        if (rng === "7d") return d.getHours() === 0;
        return d.getDate() % 5 === 1 && d.getDate() < 30;
      };
    },
    xFmt() {
      const rng = this.range;
      return (ts) => {
        const d = new Date(ts * 1000);
        if (rng === "1h" || rng === "24h") return new Intl.DateTimeFormat(locale(), { hour: "2-digit", minute: "2-digit", hour12: P.clock === "12" }).format(d);
        if (rng === "7d") return new Intl.DateTimeFormat(locale(), { weekday: "short", day: "numeric" }).format(d);
        return new Intl.DateTimeFormat(locale(), { month: "numeric", day: "numeric" }).format(d);
      };
    },
    tipTitle() {
      const step = this.data.step;
      return (ts) => {
        if (step >= 86400) return fmtDay(ts);
        const a = new Intl.DateTimeFormat(locale(), { weekday: step >= 3600 ? "short" : undefined, hour: "2-digit", minute: "2-digit", hour12: P.clock === "12" });
        const b = new Intl.DateTimeFormat(locale(), { hour: "2-digit", minute: "2-digit", hour12: P.clock === "12" });
        return a.format(new Date(ts * 1000)) + (P.lang === "ko" ? " ~ " : " to ") + b.format(new Date((ts + step) * 1000));
      };
    },
    render() {
      const D = this.data, body = $("#stats-body");
      if (!D || !body) return;
      body.replaceChildren();
      Charts.hideTip();
      if (D.simulation) body.appendChild(h("p", { class: "muted", style: "margin:12px 0 0;display:flex;gap:8px;align-items:center" }, h("span", { class: "sim-stamp", text: t("simulation") }), t("simulation_note")));
      // 숫자 칸
      const tot = D.totals, prev = D.prev_totals;
      const kpi = (key, cls, val, prv, sub, unit) => {
        const delta = prv === null || prv === undefined ? null : val - prv;
        const dtext = delta === null ? "" : delta === 0 ? t("kpi_same") : t("kpi_vs", { d: (delta > 0 ? "+" : "") + fmtNum(delta) });
        const v = h("b", { class: "k-num", text: "0" });
        countUp(v, val, unit === "%" ? 1 : 0);
        return h("div", { class: "kpi" }, h("div", { class: "k-label" }, h("i", { class: cls }), h("span", { text: t(key) })),
          h("div", { class: "k-value" }, v, unit ? h("small", { text: unit }) : null),
          dtext ? h("div", { class: "k-delta" }, h("span", { text: dtext })) : null,
          sub ? h("div", { class: "k-sub" }, ...String(sub).split(/\s{2,}/).map((x) => h("span", { text: x }))) : null);
      };
      const up = D.uptime;
      const ups = [up.exec, up.audit, up.judge].filter((v) => v !== null);
      const upAvg = ups.length ? Math.min(...ups) : 0;
      const pct = (v) => (v === null ? "-" : fmtNum(v, 1) + "%");
      body.appendChild(h("div", { class: "kpis" },
        kpi("kpi_cut", "block", tot.cut, prev ? prev.cut : null),
        kpi("kpi_req", "judge", tot.req, prev ? prev.req : null),
        kpi("kpi_flag", "audit", tot.flag, prev ? prev.flag : null),
        kpi("kpi_cmd", "exec", tot.cmd, prev ? prev.cmd : null),
        kpi("kpi_up", "none", upAvg, null, t("up_of", { e: pct(up.exec), a: pct(up.audit), j: pct(up.judge) }), "%")));
      const xT = this.xTicks(), xF = this.xFmt(), tt = this.tipTitle();
      const slotLabel = (ts) => (D.step >= 86400 ? fmtDay(ts) : new Intl.DateTimeFormat(locale(), { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: P.clock === "12" }).format(new Date(ts * 1000)));
      const tableOf = (head, rowsFn) => { const w = h("div", { class: "table-wrap" }); const rows = D.t.map((ts, i) => [slotLabel(ts), ...rowsFn(i)]).reverse(); Charts.table(w, [t("tbl_slot"), ...head], rows); return w; };

      // 송신량 (기기마다 작은 그래프)
      const sT = h("section", { class: "band" }, bandHead(t("s_traffic"), "judge", "s_traffic_info", srcTag("measured")),
        h("div", { class: "legend" }, h("span", {}, h("i", { class: "line" }), t("peak")), h("span", {}, h("i", { class: "dash" }), P.lang === "ko" ? "차단선" : "Cut line"), h("span", {}, h("i", { class: "block" }), t("cut_mark"))));
      body.appendChild(sT);
      if (this.tableView) {
        sT.appendChild(tableOf(D.devices.map((d) => d.label), (i) => D.devices.map((d) => { const v = D.traffic[d.name].peak[i]; return v === null ? "-" : fmtBps(v); })));
      } else {
        const mult = h("div", { class: "multiples" });
        sT.appendChild(mult);
        const after = [];
        for (const d of D.devices) {
          const box = h("div", { class: "chart-box" });
          const peak = D.traffic[d.name].peak;
          const max = Math.max(0, ...peak.filter((v) => v !== null));
          mult.appendChild(h("div", { class: "multiple" }, h("h4", {}, icon(kindIcon(d.kind)), h("span", { text: d.label }), h("small", { text: t("peak") + " " + fmtBps(max) })), box));
          after.push(() => Charts.line(box, {
            t: D.t, height: 150, series: [{ name: t("peak"), values: peak, cls: "judge", area: true }],
            ref: { value: d.thresh_bps, label: (d.can_cut ? t("cut_line", { v: fmtBps(d.thresh_bps) }) : t("alert_line", { v: fmtBps(d.thresh_bps) })), name: d.can_cut ? (P.lang === "ko" ? "차단선" : "Cut line") : (P.lang === "ko" ? "경고선" : "Alert line") },
            markers: D.cuts.filter((c) => c.device === d.name).map((c) => ({ t: c.ts, label: t("cut_mark") + ": " + lineFor(c) })),
            yFmt: fmtBpsShort, tipFmt: fmtBps, xFmt: xF, xTicks: xT, tipTitle: tt, empty: t("no_data"), label: t("s_traffic") + ": " + d.label
          }));
        }
        requestAnimationFrame(() => after.forEach((f) => f()));
      }

      // 감사 점수
      const scored = D.devices.filter((d) => D.score[d.name].some((v) => v !== null));
      const sS = h("section", { class: "band" }, bandHead(t("s_score"), "audit", "s_score_info", srcTag("judged")),
        h("div", { class: "legend" }, h("span", {}, h("i", { class: "line audit" }), P.lang === "ko" ? "최고 점수" : "Highest score"), h("span", {}, h("i", { class: "dash" }), P.lang === "ko" ? "경고선" : "Flag line")));
      body.appendChild(sS);
      if (!scored.length) sS.appendChild(h("p", { class: "muted", text: t("no_data") }));
      else if (this.tableView) sS.appendChild(tableOf(scored.map((d) => d.label), (i) => scored.map((d) => { const v = D.score[d.name][i]; return v === null ? "-" : v.toFixed(2); })));
      else {
        const mult = h("div", { class: "multiples" });
        sS.appendChild(mult);
        const after = [];
        for (const d of scored) {
          const box = h("div");
          const thr = D.audit_threshold[d.name];
          mult.appendChild(h("div", { class: "multiple" }, h("h4", {}, icon(kindIcon(d.kind)), h("span", { text: d.label })), box));
          after.push(() => Charts.line(box, {
            t: D.t, height: 130, yFixed: 1, series: [{ name: t("f_score"), values: D.score[d.name], cls: "audit" }],
            ref: thr ? { value: thr, label: t("audit_line", { v: thr.toFixed(2) }), name: P.lang === "ko" ? "경고선" : "Flag line" } : null,
            yFmt: (v) => v.toFixed(2), xFmt: xF, xTicks: xT, tipTitle: tt, empty: t("no_data")
          }));
        }
        requestAnimationFrame(() => after.forEach((f) => f()));
      }

      // 보호 사건, 행정 활동
      const g2 = h("div", { class: "grid2" });
      body.appendChild(g2);
      const sE = h("section", { class: "band" }, bandHead(t("s_events"), "block", "s_events_info", srcTag("recorded")),
        h("div", { class: "legend" }, h("span", {}, h("i", { class: "block" }), t("kpi_cut")), h("span", {}, h("i", { class: "audit" }), t("kpi_flag")), h("span", {}, h("i", { class: "judge" }), t("kpi_req"))));
      const sX = h("section", { class: "band" }, bandHead(t("s_exec"), "exec", "s_exec_info", srcTag("recorded")),
        h("div", { class: "legend" }, h("span", {}, h("i", { class: "exec" }), t("acts")), h("span", {}, h("i", { style: "background:var(--muted)" }), t("cmds"))));
      g2.append(sE, sX);
      if (this.tableView) {
        sE.appendChild(tableOf([t("kpi_cut"), t("kpi_flag"), t("kpi_req")], (i) => [D.counts.cut[i], D.counts.flag[i], D.counts.req[i]]));
        sX.appendChild(tableOf([t("acts"), t("cmds")], (i) => [D.counts.act[i], D.counts.cmd[i]]));
      } else {
        const b1 = h("div"), b2 = h("div");
        sE.appendChild(b1); sX.appendChild(b2);
        requestAnimationFrame(() => {
          Charts.columns(b1, { t: D.t, height: 170, xFmt: xF, xTicks: xT, tipTitle: tt, stacks: [
            { name: t("kpi_cut"), cls: "block", values: D.counts.cut }, { name: t("kpi_flag"), cls: "audit", values: D.counts.flag }, { name: t("kpi_req"), cls: "judge", values: D.counts.req }] });
          Charts.columns(b2, { t: D.t, height: 170, xFmt: xF, xTicks: xT, tipTitle: tt, stacks: [
            { name: t("acts"), cls: "exec", values: D.counts.act }, { name: t("cmds"), cls: "muted", values: D.counts.cmd }] });
        });
      }

      // 명령 시각, 판정한 감사관
      const g3 = h("div", { class: "grid2" });
      body.appendChild(g3);
      const sH = h("section", { class: "band" }, bandHead(t("s_heat"), "exec", "s_heat_info", srcTag("recorded")));
      const heatBox = h("div");
      sH.appendChild(heatBox);
      const wd = t("wd");
      if (this.tableView) {
        const w = h("div", { class: "table-wrap" });
        Charts.table(w, ["", ...Array.from({ length: 24 }, (_, i) => String(i))], D.heat.map((row, r) => [wd[r], ...row.map(String)]));
        sH.replaceChild(w, heatBox);
      } else {
        Charts.heat(heatBox, { values: D.heat, rowLabels: wd, colLabel: (c) => (P.clock === "12" ? ((c % 12) || 12) + (c < 12 ? "a" : "p") : String(c).padStart(2, "0")), unit: t("cmds"), lowLabel: t("low"), highLabel: t("high") });
      }
      const sW = h("section", { class: "band" }, bandHead(t("s_who"), "audit", "s_who_info", srcTag("judged")));
      const audBox = h("div");
      sW.appendChild(audBox);
      const auds = Object.entries(D.auditors).sort((a, b) => b[1][0] - a[1][0]);
      if (!auds.length) audBox.appendChild(h("p", { class: "muted", text: t("no_data") }));
      else Charts.hbars(audBox, { cls: "audit", items: auds.map(([who, [n, f]]) => ({ label: tOr("auditor_" + who, who), value: n, valueText: fmtNum(n), note: t("flagged", { n: fmtNum(f) }) + "  (" + (n ? fmtNum((100 * f) / n, 1) : 0) + "%)" })) });
      g3.append(sH, sW);

      // 건강, 감사 응답 시간
      const g4 = h("div", { class: "grid2" });
      body.appendChild(g4);
      const sHe = h("section", { class: "band" }, bandHead(t("s_health"), "none", "s_health_info", srcTag("recorded")));
      const heBox = h("div");
      sHe.appendChild(heBox);
      if (this.tableView) {
        sHe.replaceChild(tableOf([t("exec"), t("audit"), t("judge")], (i) => ["exec", "audit", "judge"].map((k) => (D.health[k][i] === null ? "-" : Math.round(D.health[k][i] * 100) + "%"))), heBox);
      } else {
        Charts.strips(heBox, { t: D.t, unknown: t("no_data"), tipTitle: tt, rows: ["exec", "audit", "judge"].map((k) => ({ name: t(k), cls: k, values: D.health[k], pct: pct(up[k]) })) });
        sHe.appendChild(h("div", { class: "st-legend" },
          h("span", {}, h("i", { class: "ok" }), P.lang === "ko" ? "정상" : "Working"),
          h("span", {}, h("i", { class: "part" }), P.lang === "ko" ? "일부 멈춤" : "Partly down"),
          h("span", {}, h("i", { class: "down" }), P.lang === "ko" ? "멈춤" : "Down"),
          h("span", {}, h("i", { class: "none" }), P.lang === "ko" ? "모름 (앱 꺼짐)" : "Unknown, app off")));
      }
      const sL = h("section", { class: "band" }, bandHead(t("s_latency"), "audit", "s_latency_info", srcTag("recorded")));
      const latBox = h("div");
      sL.appendChild(latBox);
      const bins = D.latency.bins, lc = D.latency.counts;
      const fmtMs = (v) => (v >= 1000 ? fmtNum(v / 1000, v % 1000 ? 1 : 0) + " " + t("s") : fmtNum(v) + " " + t("ms"));
      const latItems = lc.map((n, i) => ({ label: i < bins.length ? "≤ " + fmtMs(bins[i]) : t("lat_over", { v: fmtMs(bins[bins.length - 1]) }), value: n, valueText: fmtNum(n) }));
      if (!lc.some((v) => v)) latBox.appendChild(h("p", { class: "muted", text: t("no_data") }));
      else Charts.hbars(latBox, { cls: "audit", items: latItems });
      g4.append(sHe, sL);
    }
  };
  function countUp(el, to, digits) {
    const fmt = (v) => fmtNum(v, digits);
    if (reduced() || !to) { el.textContent = fmt(to || 0); return; }
    const t0 = performance.now(), dur = 700;
    const step = (now) => {
      const k = clamp((now - t0) / dur, 0, 1), e = 1 - Math.pow(1 - k, 3);
      el.textContent = fmt(digits ? to * e : Math.round(to * e));
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // ------------------------------------------------------------------ AI 연결 (OpenRouter, ChatGPT 로그인)
  // 앱은 로그인 주소를 받아 브라우저로 열 뿐입니다. 키와 토큰은 행정이 받아 갖고, 이 앱에는 오지 않습니다.
  const AIC = { wait: null, msg: null, code: "", modelBusy: null };     // wait: { via, mode, state, until }, msg: { text, bad }
  const AI_VIAS = ["openrouter", "chatgpt"];
  const AI_NAME = { openrouter: "OpenRouter", chatgpt: "ChatGPT" };
  function aiWhy(code) { return tOr("ai_why_" + code, tOr("ai_why_error", code)); }
  function openOutside(url, win) {
    if (nativeShell()) { window.webkit.messageHandlers.companion.postMessage("__open__" + url); return; }
    if (win) { try { win.opener = null; win.location.href = url; return; } catch (e) { /* 아래로 */ } }
    window.open(url, "_blank", "noopener");
  }
  async function aiConnect(via) {
    // 브라우저는 누른 그 순간에 연 창만 허락하므로 빈 창을 먼저 엽니다 (맥 앱은 기본 브라우저로 엶)
    const win = nativeShell() ? null : window.open("", "_blank");
    const r = await api("/api/ai/connect", { via: via });
    if (!r.ok) {
      if (win) win.close();
      AIC.wait = null; AIC.msg = { text: t("pr_ai_failed", { why: aiWhy(r.data.code) }), bad: true };
      renderAI(); return;
    }
    AIC.wait = { via: r.data.via || via, mode: r.data.mode, state: r.data.state, until: Date.now() + (r.data.expires_in || 600) * 1000 };
    AIC.msg = null; AIC.code = "";
    openOutside(r.data.url, win);
    renderAI();
  }
  async function aiSendCode(code) {
    if (!AIC.wait || !code) return;
    const r = await api("/api/ai/code", { code: code, state: AIC.wait.state });
    if (!r.ok) {
      if (r.data.code === "expired") AIC.wait = null;
      AIC.msg = { text: t("pr_ai_failed", { why: aiWhy(r.data.code) }), bad: true };
    } else {
      AIC.wait = Object.assign({}, AIC.wait, { mode: "sent" }); AIC.msg = null;
    }
    renderAI();
  }
  // 모델 고르기: 행정이 알린 목록에서만. 바꾸는 일은 행정이 하고, 결과는 SSE "ai" 로 옵니다
  async function aiModel(id) {
    AIC.modelBusy = id; AIC.msg = { text: t("pr_ai_model_changing"), bad: false };
    renderAI();
    const r = await api("/api/ai/model", { model: id });
    if (!r.ok) { AIC.modelBusy = null; AIC.msg = { text: t("pr_ai_model_failed", { why: aiWhy(r.data.code) }), bad: true }; renderAI(); }
  }
  function modelName(a, id) {
    const m = (a.models || []).find((x) => x.id === id);
    return m && m.name ? m.name : id;
  }
  async function aiForget() {
    if (!(await confirmBox(t("pr_ai_forget_confirm"), t("pr_ai_forget_yes"), true))) return;
    const r = await api("/api/ai/forget", {});
    AIC.wait = null;
    AIC.msg = r.ok ? null : { text: t("pr_ai_failed", { why: aiWhy(r.data.code) }), bad: true };
    renderAI();
  }
  // 행정이 알린 결과 (SSE "ai")
  function onAI(d) {
    const was = S.ai || {};
    S.ai = d;
    if (d.state === "model_set" || (AIC.modelBusy && d.state === "failed")) {
      const ok = d.state === "model_set";
      AIC.msg = ok ? { text: t("pr_ai_model_set", { model: modelName(d, d.model) }), bad: false }
        : { text: t("pr_ai_model_failed", { why: aiWhy(d.why) }), bad: true };
      if (ok && AIC.modelBusy) toast(AIC.msg.text);
      AIC.modelBusy = null;
      renderAI(); return;
    }
    if (d.state && (AIC.wait || d.state !== was.state || d.tail !== was.tail)) {
      const okKey = d.via === "chatgpt" ? "pr_ai_ok_chatgpt" : "pr_ai_ok";
      const done = { connected: [okKey, false], connected_unsaved: ["pr_ai_ok_unsaved", false], forgotten: ["pr_ai_forgotten", false] }[d.state];
      if (done) { AIC.msg = { text: t(done[0]), bad: false }; if (AIC.wait || d.state === "forgotten") toast(t(done[0])); AIC.wait = null; }
      else if (d.state === "failed" && was.state !== undefined) { AIC.msg = { text: t("pr_ai_failed", { why: aiWhy(d.why) }), bad: true }; AIC.wait = null; }
    }
    renderAI();
  }
  function renderAI() {
    const box = $("#pref-ai");
    if (!box || S.page !== "prefs") return;
    const old = box.querySelector(".pref-body");
    const fresh = aiBody();
    if (old) old.replaceWith(fresh); else box.appendChild(fresh);
  }
  // 내 말을 AI 에 보내기: 끄면 보기만 됩니다 (다음에 말할 때 다시 물음)
  function consentRow() {
    const set = (v) => { P.aiConsent = v; savePrefs(); toast(t("saved")); renderAI(); };
    return h("div", { class: "ai-consent" },
      h("div", { class: "pref-row" }, h("span", { class: "lbl", text: t("pr_ai_consent") }),
        h("div", { class: "seg", role: "group", "aria-label": t("pr_ai_consent") },
          [[true, "on"], [false, "off"]].map(([v, k]) => h("button", { type: "button", class: P.aiConsent === v ? "on" : "", onclick: () => set(v) }, t(k))))),
      h("p", { class: "muted ai-note", text: t("pr_ai_consent_info") }));
  }
  function aiBody() {
    const a = S.ai || {};
    if (DEMO) {
      return h("div", { class: "pref-body" },
        h("dl", { class: "kv" }, h("dt", { text: t("pr_ai_now") }), h("dd", {}, h("i", { class: "ai-dot" }), t("pr_ai_via_demo"))),
        h("p", { class: "muted ai-note", text: t("pr_ai_demo") }), consentRow());
    }
    const via = a.via || "";
    const on = via === "openrouter" || via === "chatgpt" || via === "anthropic";
    const linked = AI_VIAS.indexOf(via) >= 0;          // 앱에서 연결한 것 (끊기 단추를 보임)
    const name = via ? t("pr_ai_via_" + via) : t("pr_ai_via_unknown");
    const kv = [h("dt", { text: t("pr_ai_now") }), h("dd", {}, h("i", { class: "ai-dot" + (on ? " on" : "") }), name)];
    const ready = !!a.can_connect;
    const models = a.models || [];
    if (on && a.model && linked && models.length > 1) {
      // 앱에서 연결한 AI 는 모델을 고를 수 있음 (행정이 알린 목록, 이름은 OpenAI·OpenRouter 가 붙인 것)
      const sel = h("select", { class: "select ai-model", "aria-label": t("pr_ai_model"), disabled: !ready || !!AIC.modelBusy,
        onchange: () => aiModel(sel.value) },
        models.map((m) => h("option", { value: m.id, text: m.name || m.id, selected: m.id === (AIC.modelBusy || a.model) })));
      kv.push(h("dt", { text: t("pr_ai_model") }), h("dd", {}, sel));
    } else if (on && a.model) kv.push(h("dt", { text: t("pr_ai_model") }), h("dd", { class: "mono", text: modelName(a, a.model) }));
    if (on && a.tail) kv.push(h("dt", { text: t("pr_ai_key") }), h("dd", { class: "mono", text: a.tail }));
    const waiting = AIC.wait && Date.now() < AIC.wait.until;
    const rows = [h("dl", { class: "kv" }, kv)];
    if (waiting && (AIC.wait.mode === "code" || AIC.wait.mode === "paste")) {
      // OpenRouter 는 화면에 코드를, ChatGPT 는 열리지 않는 127.0.0.1 페이지의 주소를 붙여 넣습니다
      const paste = AIC.wait.mode === "paste";
      const input = h("input", { class: "input mono ai-code", value: AIC.code, placeholder: t(paste ? "pr_ai_url_place" : "pr_ai_code_place"), maxlength: paste ? 8192 : 512, autocomplete: "off", spellcheck: "false" });
      input.addEventListener("input", () => { AIC.code = input.value.trim(); });
      input.addEventListener("keydown", (e) => { if (e.key === "Enter") aiSendCode(AIC.code); });
      rows.push(h("p", { class: "muted ai-note", text: t(paste ? "pr_ai_url_hint" : "pr_ai_code_hint") }),
        h("div", { class: "pref-row" }, input,
          h("button", { class: "btn exec", type: "button", onclick: () => aiSendCode(AIC.code) }, t("pr_ai_code_send")),
          h("button", { class: "btn", type: "button", onclick: () => { AIC.wait = null; renderAI(); } }, t("cancel"))));
    } else if (waiting) {
      rows.push(h("div", { class: "pref-row ai-wait" }, h("span", { class: "dots", "aria-hidden": "true" }, h("i"), h("i"), h("i")),
        h("span", { text: t(AIC.wait.mode === "sent" ? "pr_ai_checking" : "pr_ai_waiting", { via: AI_NAME[AIC.wait.via] || "OpenRouter" }) }),
        h("button", { class: "btn", type: "button", onclick: () => { AIC.wait = null; renderAI(); } }, t("cancel"))));
    } else {
      // 연결은 한 번에 하나. 지금 쓰는 쪽은 "다시 연결", 다른 쪽은 그쪽으로 바꿈
      rows.push(h("div", { class: "pref-row" },
        AI_VIAS.map((v) => h("button", { class: "btn" + (linked ? "" : " exec"), type: "button", disabled: !ready, onclick: () => aiConnect(v) },
          icon("link"), t(via === v ? "pr_ai_reconnect_" + v : "pr_ai_connect_" + v))),
        linked ? h("button", { class: "btn danger", type: "button", disabled: !ready, onclick: aiForget }, icon("x"), t("pr_ai_forget")) : null));
      if (!ready) rows.push(h("p", { class: "muted ai-note", text: t(S.config && S.config.ai_connect === false ? "pr_ai_off" : "pr_ai_not_ready") }));
    }
    rows.push(consentRow());
    if (AIC.msg) rows.push(h("p", { class: "ai-msg" + (AIC.msg.bad ? " bad" : ""), role: "status", text: AIC.msg.text }));
    if (linked && models.length > 1) rows.push(h("p", { class: "muted ai-note", text: t("pr_ai_model_hint") }));
    rows.push(h("p", { class: "muted ai-note", text: t(via === "openrouter" ? "pr_ai_credit" : via === "chatgpt" ? "pr_ai_plan" : "pr_ai_choose") }));
    return h("div", { class: "pref-body" }, rows);
  }

  // ------------------------------------------------------------------ 페이지: 환경설정
  const Prefs = {
    build(el) { this.el = el; },
    enter() { this.render(); },
    render() {
      const el = this.el;
      const set = (k, v, rebuild) => { P[k] = v; savePrefs(); applyPrefs(); toast(t("saved")); if (rebuild) rebuildAll(); else this.render(); };
      const segOf = (key, opts, rebuild) => h("div", { class: "seg", role: "group" }, opts.map(([v, label]) => h("button", { type: "button", class: P[key] === v ? "on" : "", onclick: () => set(key, v, rebuild) }, label)));
      const name = h("input", { class: "input", value: P.name, placeholder: t("pr_name_place"), maxlength: 40, style: "width:260px" });
      name.addEventListener("change", () => set("name", name.value.trim(), false));
      const start = h("select", { class: "select" }, ["overview", "talk", "history", "log", "stats"].map((p) => h("option", { value: p, text: t("p_" + p), selected: P.start === p })));
      start.addEventListener("change", () => set("start", start.value, false));
      const sess = S.session || {};
      el.replaceChildren(h("div", { class: "prefs" },
        h("div", { class: "pref" }, h("div", {}, h("h3", { text: t("pr_language") }), h("p", { text: t("pr_language_info") })),
          h("div", { class: "pref-body" }, h("div", { class: "choices" },
            langChoice("en", () => set("lang", "en", true)), langChoice("ko", () => set("lang", "ko", true))))),
        h("div", { class: "pref", id: "pref-ai" }, h("div", {}, h("h3", { text: t("pr_ai") }), h("p", { text: t("pr_ai_info") })), aiBody()),
        h("div", { class: "pref" }, h("div", {}, h("h3", { text: t("pr_you") }), h("p", { text: t("pr_name_info") })),
          h("div", { class: "pref-body" }, h("div", { class: "pref-row" }, h("span", { class: "lbl", text: t("pr_name") }), name),
            h("div", { class: "pref-row" }, h("span", { class: "lbl", text: t("pr_start") }), start))),
        h("div", { class: "pref" }, h("div", {}, h("h3", { text: t("pr_display") })),
          h("div", { class: "pref-body" },
            h("div", { class: "pref-row" }, h("span", { class: "lbl", text: t("pr_size") }), segOf("size", [["s", t("size_s")], ["m", t("size_m")], ["l", t("size_l")]], true)),
            h("div", { class: "pref-row" }, h("span", { class: "lbl", text: t("pr_motion") }), segOf("motion", [["full", t("motion_full")], ["reduced", t("motion_reduced")], ["system", t("motion_system")]])),
            h("div", { class: "pref-row" }, h("span", { class: "lbl", text: t("pr_clock") }), segOf("clock", [["24", t("clock_24")], ["12", t("clock_12")]], true)))),
        h("div", { class: "pref" }, h("div", {}, h("h3", { text: t("pr_connection") })),
          h("div", { class: "pref-body" },
            h("dl", { class: "kv" },
              h("dt", { text: t("pr_server") }), h("dd", { class: "mono", text: SERVER_LABEL }),
              h("dt", { text: t("pr_paired_since") }), h("dd", { text: sess.since ? fmtDateTime(sess.since) : "-" }),
              h("dt", { text: t("pr_version") }), h("dd", { class: "mono", text: (S.hello && S.hello.version) || "-" })),
            h("div", { class: "pref-row" },
              nativeShell() ? h("button", { class: "btn", type: "button", onclick: () => window.webkit.messageHandlers.companion.postMessage("__connect__") }, icon("link"), t(DEMO ? "pr_leave_demo" : "pr_change_server")) : null,
              h("button", { class: "btn", type: "button", onclick: () => { P.done = false; savePrefs(); showSetup(0); } }, icon("history"), t("pr_setup_again")),
              DEMO ? null : h("button", { class: "btn danger", type: "button", onclick: async () => {
                if (!(await confirmBox(t("pr_unpair_confirm"), t("pr_unpair_yes"), true))) return;
                await api("/api/unpair", {});
                if (ES) ES.close();
                showSetup(3);
              } }, icon("x"), t("pr_unpair"))))),
        // 맥 앱 안에서만: 이 맥에서 앱을 지우기. 확인은 앱이 맥의 확인 창으로 한 번 더 묻습니다
        // App Store 판은 스스로 지우지 않고(macOS 가 지움), 대신 개인정보 처리방침을 엽니다
        storeShell() ? h("div", { class: "pref" }, h("div", {}, h("h3", { text: t("pr_privacy") }), h("p", { text: t("pr_privacy_info") })),
          h("div", { class: "pref-body" }, h("div", { class: "pref-row" },
            h("button", { class: "btn", type: "button", onclick: () => window.webkit.messageHandlers.companion.postMessage("__privacy__") }, icon("lock"), t("pr_privacy_open")))))
        : nativeShell() ? h("div", { class: "pref" }, h("div", {}, h("h3", { text: t("pr_this_mac") }), h("p", { text: t("pr_remove_info") })),
          h("div", { class: "pref-body" }, h("div", { class: "pref-row" },
            h("button", { class: "btn danger", type: "button", onclick: () => window.webkit.messageHandlers.companion.postMessage("__uninstall__") },
              icon("x"), t("pr_remove"))))) : null));
    }
  };
  // 맥 앱(CompAnIonMac) 안에서 열렸는가. 그러면 주소 바꾸기를 앱에 맡길 수 있습니다
  function nativeShell() {
    return /CompAnIonMac\//.test(navigator.userAgent) && !!(window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.companion);
  }
  // Mac App Store 에서 받은 앱인가 (macapp/appstore). 샌드박스 안이라 스스로 지우는 단추가 없습니다
  function storeShell() { return nativeShell() && /AppStore/.test(navigator.userAgent); }
  function langChoice(code, onclick) {
    const label = { en: ["English", "Hello. I keep your home safe."], ko: ["한국어", "안녕하세요. 집을 지켜 드릴게요."] }[code];
    return h("button", { type: "button", class: "choice" + (P.lang === code ? " on" : ""), lang: code, onclick }, h("b", { text: label[0] }), h("span", { text: label[1] }));
  }

  // ------------------------------------------------------------------ 페이지: 권한
  const Rights = {
    build(el) {
      const li = (cls, ic, key) => h("li", {}, icon(ic), h("span", { text: t(key) }));
      el.replaceChildren(
        h("div", { class: "rights" },
          h("div", { class: "can" }, h("h3", {}, icon("check"), t("r_can")), h("ul", {}, li("can", "check", "r_can_1"), li("can", "check", "r_can_2"), li("can", "check", "r_can_3"), li("can", "check", "r_can_4"))),
          h("div", { class: "cannot" }, h("h3", {}, icon("x"), t("r_cannot")), h("ul", {}, li("", "x", "r_cannot_1"), li("", "x", "r_cannot_2"), li("", "x", "r_cannot_3"), li("", "x", "r_cannot_4")))),
        h("section", { class: "band prose" }, h("h3", { text: t("r_why") }), h("p", { text: t("r_why_body") })),
        h("section", { class: "band prose" }, h("h3", { text: t("r_how") }), h("p", { text: t("r_how_body") }),
          h("code", { class: "cmd", text: "PUBLISH[\"app\"]   = (\"user.say\",)\nSUBSCRIBE[\"app\"] = (\"state.*\", \"exec.say\", \"audit.verdict\", \"judge.event\", ...)" })));
    },
    enter() {}
  };

  // ------------------------------------------------------------------ 길 찾기
  const PAGES = { overview: Overview, talk: Talk, history: History, log: Log, stats: Stats, prefs: Prefs, rights: Rights };
  const built = {};
  function route() {
    let p = location.hash.replace(/^#\/?/, "");
    if (!PAGES[p]) p = PAGES[P.start] ? P.start : "overview";
    const el = document.getElementById("pg-" + p);
    if (!built[p]) { PAGES[p].build(el); built[p] = true; }
    document.querySelectorAll(".page").forEach((x) => x.classList.toggle("on", x === el));
    document.querySelectorAll(".nav a").forEach((a) => { const on = a.dataset.page === p; a.classList.toggle("on", on); if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
    S.page = p;
    $("#page-title").textContent = t("p_" + p);
    $("#page-sub").textContent = t("sub_" + p);
    document.title = "CompAnIon  " + t("p_" + p);
    Charts.hideTip();
    $("#pages").scrollTop = 0;
    PAGES[p].enter();
  }
  window.addEventListener("hashchange", () => { if (!$("#app").hidden) route(); });
  function rebuildAll() {
    for (const k in built) delete built[k];
    Circuit.built = "";
    fillStatic();
    route();
    updateChrome();
  }

  // ------------------------------------------------------------------ 위쪽 띠, 아래 상태 막대, 메뉴 표시
  function setFaceMood() {
    const mood = S.state ? S.state.mode : "calm";
    document.querySelectorAll(".brand-face, #now-face").forEach((f) => { f.dataset.mood = S.waiting && mood === "calm" ? "asking" : mood; });
  }
  function updateNav() {
    const st = S.state;
    const flag = $("#flag-overview");
    flag.hidden = !st || (st.mode !== "blocked" && st.mode !== "asking");
    flag.className = "nav-flag" + (st && st.mode === "asking" ? " asking" : "");
    const c = $("#count-log");
    c.hidden = !S.unseenLog;
    c.textContent = S.unseenLog > 99 ? "99+" : String(S.unseenLog);
  }
  function updateBanner() {
    const b = $("#banner"), st = S.state;
    let cls = "", text = "", ic = "", btn = null;
    if (!S.connected && S.lostAt && Date.now() - S.lostAt > 3000) { cls = "offline"; text = t("offline_banner"); ic = "link"; }
    else if (st && st.mode === "blocked") {
      const cut = (st.devices || []).filter((d) => d.judge_state === "cut");
      cls = "blocked"; ic = "cut"; text = t("cut_banner", { dev: cut.map((d) => d.label).join(", ") });
      btn = h("a", { class: "btn", href: "#/log" }, t("p_log"));
    } else if (st && st.pending) { cls = "asking"; ic = "button"; text = t("pending_banner", { dev: devLabel(st.pending.device) }); }
    if (!cls) { b.hidden = true; b.dataset.k = ""; return; }
    const k = cls + text;
    if (b.dataset.k === k) return;
    b.dataset.k = k;
    b.className = "banner " + cls;
    b.replaceChildren(...[icon(ic), h("span", { text }), btn].filter(Boolean));
    b.hidden = false;
  }
  function updateStatus() {
    const hn = S.healthNow, st = S.state || {};
    const item = (id, cls, ic, label, ok) => {
      const el = $("#" + id);
      el.className = "sb-item " + cls + (ok ? "" : " bad");
      el.replaceChildren(icon(ic), h("span", { text: label }), h("b", { text: ok ? t("sb_ok") : t("sb_down") }));
    };
    const link = $("#sb-link");
    link.className = "sb-item";
    link.replaceChildren(h("i", { class: "sb-live" + (S.connected ? "" : " off") }), h("b", { text: S.connected ? t("sb_connected") : t("sb_reconnecting") }), h("span", { class: "mono", text: SERVER_LABEL }));
    const execOk = S.health.brain ? brainOk(S.health.brain) && (S.health.home || "ok") === "ok" : hn.exec;
    item("sb-exec", "exec", "exec", t("exec"), execOk);
    item("sb-audit", "audit", "audit", t("audit"), hn.audit);
    item("sb-judge", "judge", "judge", t("judge"), st.judge ? !!st.judge.connected : hn.judge);
    nativeStatus(execOk, hn.audit, st.judge ? !!st.judge.connected : hn.judge, st);
    $("#sb-version").textContent = "v" + ((S.hello && S.hello.version) || "");
    $("#sim-stamp").hidden = !(S.config && S.config.simulation);
    const mc = $("#mode-cell");
    if (st.mode) {
      const map = { calm: "badge exec", asking: "badge judge fill", alert: "badge audit fill", blocked: "badge block" };
      const ic = { calm: "shield", asking: "button", alert: "alert", blocked: "cut" }[st.mode];
      mc.className = map[st.mode] || "badge neutral";
      mc.replaceChildren(icon(ic), h("span", { text: t("mode_" + st.mode) }));
    }
  }
  function updateChrome() { setFaceMood(); updateNav(); updateBanner(); updateStatus(); }
  // 맥 앱의 메뉴 막대(상단바)에 같은 상태를 알립니다 (바뀌었을 때만). 앱은 이 줄과 그림을 보여 주기만 합니다
  // rows: 줄마다 색(행정 초록, 감사 보라, 판사 흰색, 끊김 빨강)과 켜짐. map: 삼권과 기기를 잇는 작은 구조도 (PNG)
  let lastNative = "";
  const MAP_W = 268, MAP_H = 100;
  function powerMap(live, ok, devs) {
    const c = document.createElement("canvas");
    c.width = MAP_W * 2; c.height = MAP_H * 2;
    const g = c.getContext("2d");
    g.scale(2, 2);
    const css = getComputedStyle(document.documentElement);
    const col = (v, f) => (css.getPropertyValue(v).trim() || f);
    const ink = col("--ink", "#f2f2f2"), muted = col("--muted", "#a6a6a6"), line = col("--line", "#4a4a4a");
    const powers = [["exec", col("--exec", "#2cff05"), [], ok[0]], ["audit", col("--audit", "#bf00ff"), [3, 3], ok[1]],
      ["judge", ink, [], ok[2]]];
    // 기기 칸: 오른쪽에 5개씩, 가운데 맞춤 (12개까지)
    const shown = devs.slice(0, 12), per = 5, cell = 10, gap = 6;
    const rowsN = Math.max(1, Math.ceil(shown.length / per));
    const gx = 188, gy = (MAP_H - (rowsN * cell + (rowsN - 1) * gap)) / 2;
    const inX = gx - 10, inY = MAP_H / 2;
    g.font = "500 12px \"IBM Plex Sans\", \"IBM Plex Sans KR\", sans-serif";
    g.textBaseline = "middle";
    powers.forEach(([key, color, dash, on], i) => {
      const y = 18 + i * 32, lit = live && on;
      // 네모: 켜졌으면 채움, 멈췄거나 끊겼으면 테두리만
      if (lit) { g.fillStyle = color; g.fillRect(6, y - 5, 10, 10); }
      else { g.strokeStyle = muted; g.lineWidth = 1; g.strokeRect(6.5, y - 4.5, 9, 9); }
      g.fillStyle = lit ? ink : muted;
      g.fillText(t(key), 24, y + 0.5);
      // 부드럽게 휘는 선 (직각 대신 케이블처럼)
      const x0 = 24 + g.measureText(t(key)).width + 8;
      g.beginPath(); g.setLineDash(lit ? dash : [2, 3]);
      g.moveTo(x0, y);
      g.bezierCurveTo(x0 + 50, y, inX - 50, inY, inX, inY);
      g.strokeStyle = lit ? color : line; g.lineWidth = key === "audit" ? 1.5 : 2; g.globalAlpha = lit ? 0.9 : 1;
      g.stroke(); g.globalAlpha = 1; g.setLineDash([]);
    });
    // 기기: 정상은 밝은 회색, 끊김은 빨강 (빗금 하나)
    g.strokeStyle = line; g.lineWidth = 1;
    g.beginPath(); g.moveTo(inX, inY); g.lineTo(gx - 3, inY); g.stroke();
    if (!shown.length) { g.strokeStyle = muted; g.strokeRect(gx + 0.5, inY - 4.5, 9, 9); }
    g.font = "400 11px \"IBM Plex Sans\", \"IBM Plex Sans KR\", sans-serif";
    g.fillStyle = muted; g.textBaseline = "alphabetic";
    g.fillText(t("devices"), gx, Math.min(gy, inY - 5) - 7);
    shown.forEach((d, i) => {
      const x = gx + (i % per) * (cell + gap), y = gy + Math.floor(i / per) * (cell + gap);
      g.fillStyle = !live ? line : d.cut ? col("--block", "#ff4d4d") : muted;
      g.fillRect(x, y, cell, cell);
      if (live && d.cut) { g.strokeStyle = "#000"; g.lineWidth = 1.5; g.beginPath(); g.moveTo(x + 2, y + cell - 2); g.lineTo(x + cell - 2, y + 2); g.stroke(); }
    });
    return c.toDataURL("image/png");
  }
  function nativeStatus(execOk, auditOk, judgeOk, st) {
    if (!nativeShell()) return;
    const live = !!S.connected;
    const devs = ((st && st.devices) || []).map((d) => ({ name: devLabel(d.name), cut: d.judge_state === "cut" }));
    const cut = devs.filter((d) => d.cut).map((d) => d.name);
    const word = (ok) => (ok ? t("sb_ok") : t("sb_down"));
    const head = live ? (st && st.mode ? t("mode_" + st.mode) : t("sb_connected")) : t("sb_reconnecting");
    const lines = [head, t("exec") + ": " + word(execOk), t("audit") + ": " + word(auditOk), t("judge") + ": " + word(judgeOk)]
      .concat(cut.slice(0, 6).map((name) => t("nb_cut", { dev: name })));
    const modeColor = { calm: "exec", asking: "judge", alert: "audit", blocked: "block" }[(st && st.mode) || ""] || "";
    const rows = [{ t: head, c: live ? modeColor : "", on: live },
      { t: lines[1], c: "exec", on: live && !!execOk }, { t: lines[2], c: "audit", on: live && !!auditOk },
      { t: lines[3], c: "judge", on: live && !!judgeOk }].concat(cut.slice(0, 6).map((name) => ({ t: t("nb_cut", { dev: name }), c: "block", on: true })));
    const msg = { kind: "status", live: live, exec: !!execOk, audit: !!auditOk, judge: !!judgeOk, cut: cut.length, lines: lines, rows: rows };
    const key = JSON.stringify([msg, devs]);
    if (key === lastNative) return;
    lastNative = key;
    try { msg.map = powerMap(live, [execOk, auditOk, judgeOk], devs); msg.map_w = MAP_W; msg.map_h = MAP_H; } catch (e) { /* 그림 없이 */ }
    try { window.webkit.messageHandlers.companion.postMessage(msg); } catch (e) { /* 앱이 아님 */ }
  }
  setInterval(() => {
    if ($("#app").hidden) return;
    $("#sb-time").textContent = fmtTime(Date.now() / 1000, true);
    if (!S.connected) updateBanner();
  }, 1000);

  // ------------------------------------------------------------------ 실시간 줄 (SSE)
  let ES = null;
  async function loadState() {
    const r = await api("/api/state");
    if (r.status === 401) return false;
    if (!r.ok) return null;
    const d = r.data;
    S.config = d.config; S.state = d.state; S.details = d.details || {}; S.health = d.health || {};
    S.findings = d.findings || []; S.views = d.views || []; S.live = d.live || []; S.healthNow = d.health_now || S.healthNow;
    S.session = d.session;
    if (d.ai) S.ai = d.ai;
    return true;
  }
  function openEvents() {
    if (ES) ES.close();
    ES = new EventSource("/api/events");
    const on = (ev, fn) => ES.addEventListener(ev, (e) => { let d = {}; try { d = JSON.parse(e.data); } catch (x) { return; } fn(d); });
    ES.onopen = () => { S.connected = true; S.lostAt = 0; updateChrome(); };
    ES.onerror = async () => {
      if (S.connected) S.lostAt = Date.now();
      S.connected = false;
      updateStatus();
      const r = await api("/api/hello");
      if (r.ok && !r.data.paired) { ES.close(); showSetup(3); }
    };
    on("config", (d) => { S.config = d; });
    on("state", (d) => {
      const old = S.state;
      S.state = d;
      updateChrome();
      if (S.page === "overview") Overview.render();
      if (old && old.devices && d.devices && old.devices.length !== d.devices.length) Circuit.built = "";
    });
    on("detail", (d) => { S.details[d.device] = d; });
    on("health", (d) => { S.health = d; updateStatus(); });
    on("ai", onAI);
    on("findings", (d) => { S.findings = d.findings || []; });
    on("view", (d) => { S.views = d.open || []; });
    on("resync", () => { S.details = {}; S.talkLoaded = false; });
    on("talk", (r) => {
      S.talk.push(r);
      if (S.talk.length > 400) S.talk.splice(0, S.talk.length - 400);
      if (r.kind === "reply" && S.waiting) { S.waiting = null; setFaceMood(); }
      circuitTalk(r);
      Talk.add(r);
      History.add(r);
    });
    on("log", (r) => {
      circuitLog(r);
      if (isImportant(r)) {
        S.recent.unshift(r); S.recent = S.recent.slice(0, 20);
        if (S.page === "overview") Overview.renderRecent(true);
        if (S.page !== "log") { S.unseenLog++; updateNav(); }
      }
      Log.add(r);
    });
    on("live", (s) => {
      S.live.push(s);
      if (S.live.length > 200) S.live.splice(0, S.live.length - 200);
      circuitLive(s);
      if (S.page === "overview" && S.state) Overview.renderDevices();
    });
    on("minute", () => Stats.onMinute());
  }
  setInterval(async () => {
    if ($("#app").hidden) return;
    const r = await api("/api/state");
    if (r.ok) { S.healthNow = r.data.health_now || S.healthNow; S.session = r.data.session; updateStatus(); }
  }, 20000);

  async function startApp() {
    $("#setup").hidden = true;
    const ok = await loadState();
    if (ok === false) { showSetup(3); return; }
    $("#app").hidden = false;
    applyPrefs();
    fillStatic();
    updateChrome();
    route();
    openEvents();
  }

  // ------------------------------------------------------------------ 처음 설정
  const STEPS = ["lang", "you", "display", "pair", "rights"];
  let stepNow = 0, stepDir = 1;
  function showSetup(step) {
    $("#app").hidden = true;
    $("#setup").hidden = false;
    faceInto($("#setup-face"));
    stepNow = step || 0; stepDir = 1;
    const art = $(".setup-art");
    if (!art.querySelector(".setup-title")) $("#setup-face").after(h("div", { class: "setup-title" }, h("b", { text: "CompAnIon" }), h("span", { "data-t": "brand_sub" })));
    fillStatic();
    renderSetup();
  }
  function renderSetup() {
    const steps = t("su_steps");
    $("#setup-steps").replaceChildren(...steps.map((s, i) => h("li", { class: i === stepNow ? "on" : i < stepNow ? "done" : "" },
      h("i", {}, i < stepNow ? icon("check", "sm") : String(i + 1)), h("span", { text: s }))));
    const face = $("#setup-face");
    face.dataset.mood = STEPS[stepNow] === "pair" ? "asking" : "calm";
    const body = $("#setup-body");
    const pane = h("div", { class: "setup-pane" + (stepDir < 0 ? " back" : "") });
    const go = (d) => { stepDir = d; stepNow = clamp(stepNow + d, 0, STEPS.length - 1); renderSetup(); };
    const acts = (nextBtn, canBack) => h("div", { class: "acts" },
      canBack ? h("button", { class: "btn lg", type: "button", onclick: () => go(-1) }, t("back")) : null,
      h("span", { class: "grow" }), nextBtn);
    const nextBtn = (label) => h("button", { class: "btn primary lg", type: "button", onclick: () => go(1) }, label || t("next"), icon("chevron"));
    const which = STEPS[stepNow];
    if (which === "lang") {
      pane.append(h("h2", { text: t("su_lang_t") }), h("p", { text: t("su_lang_b") }),
        h("div", { class: "choices lang-choices" },
          langChoice("en", () => { P.lang = "en"; savePrefs(); applyPrefs(); fillStatic(); renderSetup(); }),
          langChoice("ko", () => { P.lang = "ko"; savePrefs(); applyPrefs(); fillStatic(); renderSetup(); })),
        acts(nextBtn(), false));
    } else if (which === "you") {
      const name = h("input", { class: "input", value: P.name, placeholder: t("pr_name_place"), maxlength: 40, style: "width:320px;height:44px;font-size:1.14rem" });
      const hello = h("p", { class: "muted", style: "margin:14px 0 0;font-size:1.07rem", text: P.name ? t("su_hello", { name: P.name }) : t("su_hello_anon") });
      name.addEventListener("input", () => { P.name = name.value.trim(); savePrefs(); hello.textContent = P.name ? t("su_hello", { name: P.name }) : t("su_hello_anon"); });
      name.addEventListener("keydown", (e) => { if (e.key === "Enter") go(1); });
      pane.append(h("h2", { text: t("su_you_t") }), h("p", { text: t("su_you_b") }), h("div", { class: "field" }, h("label", { text: t("pr_name") }), name), hello, acts(nextBtn(), true));
      setTimeout(() => name.focus(), 60);
    } else if (which === "display") {
      const segOf = (key, opts) => h("div", { class: "seg", role: "group" }, opts.map(([v, label]) => h("button", { type: "button", class: P[key] === v ? "on" : "", onclick: () => { P[key] = v; savePrefs(); applyPrefs(); renderSetup(); } }, label)));
      pane.append(h("h2", { text: t("su_disp_t") }), h("p", { text: t("su_disp_b") }),
        h("div", { class: "pref-body" },
          h("div", { class: "pref-row" }, h("span", { class: "lbl", text: t("pr_size") }), segOf("size", [["s", t("size_s")], ["m", t("size_m")], ["l", t("size_l")]])),
          h("div", { class: "pref-row" }, h("span", { class: "lbl", text: t("pr_motion") }), segOf("motion", [["full", t("motion_full")], ["reduced", t("motion_reduced")], ["system", t("motion_system")]])),
          h("div", { class: "pref-row" }, h("span", { class: "lbl", text: t("pr_clock") }), segOf("clock", [["24", t("clock_24") + "  " + fmtSample("24")], ["12", t("clock_12") + "  " + fmtSample("12")]]))),
        acts(nextBtn(), true));
    } else if (which === "pair") {
      pane.append(h("h2", { text: t("su_pair_t") }));
      const msg = h("div", { class: "pair-msg" });
      if (S.hello && S.hello.paired) {
        pane.append(h("p", { text: t(DEMO ? "su_pair_demo" : "su_pair_already") }), DEMO ? "" : h("div", { class: "pair-msg ok" }, icon("check"), t("su_pair_ok")), acts(nextBtn(), true));
      } else {
        const input = h("input", { class: "input code-input", placeholder: "XXXX-XXXX-XXXX", maxlength: 14, autocomplete: "off", autocapitalize: "characters", spellcheck: "false", "aria-label": t("su_pair_code") });
        input.addEventListener("input", () => {
          const raw = input.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 12);
          input.value = raw.match(/.{1,4}/g) ? raw.match(/.{1,4}/g).join("-") : "";
        });
        const btn = h("button", { class: "btn primary lg", type: "button" }, icon("link"), t("su_pair_go"));
        const tryPair = async () => {
          btn.disabled = true;
          const r = await api("/api/pair", { code: input.value, name: "Mac app" });
          btn.disabled = false;
          if (r.ok) {
            msg.className = "pair-msg ok"; msg.replaceChildren(icon("check"), h("span", { text: t("su_pair_ok") }));
            S.hello = Object.assign({}, S.hello, { paired: true });
            $("#setup-face").dataset.mood = "calm";
            setTimeout(() => go(1), reduced() ? 0 : 650);
          } else {
            msg.className = "pair-msg bad";
            const text = r.status === 429 ? t("su_pair_many", { n: r.data.retry_after || 60 }) : r.status === 0 ? t("su_pair_server") : t("su_pair_wrong");
            msg.replaceChildren(icon("alert"), h("span", { text }));
            $("#setup-face").dataset.mood = "alert";
            input.select();
          }
        };
        btn.addEventListener("click", tryPair);
        input.addEventListener("keydown", (e) => { if (e.key === "Enter") tryPair(); });
        pane.append(h("p", { text: t("su_pair_b") }),
          h("code", { class: "cmd", style: "margin:-14px 0 24px", text: "sudo bash /opt/companion/deploy/macos/companionctl.sh app-code" }),
          h("div", { class: "field" }, h("label", { text: t("su_pair_code") }), h("div", { class: "pref-row" }, input, btn)), msg,
          acts(null, true));
        setTimeout(() => input.focus(), 60);
      }
    } else {
      pane.append(h("h2", { text: t("su_rights_t") }), h("p", { text: t("su_rights_b") }),
        h("div", { class: "rule-big" },
          h("div", { class: "can" }, h("h3", {}, icon("check"), t("r_can")), h("ul", {}, h("li", { text: t("r_can_1") }), h("li", { text: t("r_can_2") }))),
          h("div", { class: "cannot" }, h("h3", {}, icon("x"), t("r_cannot")), h("ul", {}, h("li", { text: t("r_cannot_2") }), h("li", { text: t("r_cannot_3") })))),
        acts(h("button", { class: "btn exec lg", type: "button", onclick: () => { P.done = true; savePrefs(); startApp(); } }, t("start"), icon("chevron")), true));
    }
    body.replaceChildren(pane);
  }
  function fmtSample(c) {
    return new Intl.DateTimeFormat(locale(), { hour: "2-digit", minute: "2-digit", hour12: c === "12" }).format(new Date(2026, 0, 1, 21, 30));
  }

  // ------------------------------------------------------------------ 시작
  $("#side-toggle").addEventListener("click", () => { P.side = P.side === "closed" ? "open" : "closed"; savePrefs(); applyPrefs(); setTimeout(() => { if (S.page === "stats") Stats.render(); }, 300); });
  let resizeT = 0;
  window.addEventListener("resize", () => { clearTimeout(resizeT); resizeT = setTimeout(() => { if (S.page === "stats") Stats.render(); }, 200); });

  async function boot() {
    applyPrefs();
    fillStatic();
    const [hello, lines] = await Promise.all([api("/api/hello"), api("/api/lines")]);
    S.hello = hello.ok ? hello.data : { paired: false };
    LINES = lines.ok ? lines.data : {};
    if (!P.done) showSetup(0);
    else if (!S.hello.paired) showSetup(3);
    else await startApp();
    const b = $("#boot");
    b.classList.add("gone");
    setTimeout(() => b.remove(), 400);
  }
  window.__companion = { S, P, t, rebuild: rebuildAll };
  boot();
})();
