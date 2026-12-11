/* CompAnIon 화면: 그리는 부분.
 *
 * 서버가 /events 로 밀어 주는 상태를 받아 네 가지 화면(얼굴, 홈, 삼권 상태, 세부)을 그립니다.
 * 무엇을 그릴지는 logic.js 가 정하고, 이 파일은 그 결과를 화면에 옮기기만 합니다.
 *
 * 바깥에서 온 글(캐릭터의 말, 기기 이름)은 전부 textContent 로만 넣습니다. HTML 로 해석하지 않습니다.
 *
 * 주소 뒤에 붙일 수 있는 것 (그 창에만 적용):
 *   ?view=face|home|powers|details|auto   보여 줄 화면
 *   ?flip=none|vertical|horizontal        뒤집기
 *   ?lang=en|ko                           화면에 쓰는 말 (캐릭터의 말은 서버 설정을 따릅니다)
 *   ?once=1                               상태를 한 번만 읽어 그리고 멈춤 (화면 갈무리용)
 * 키보드: 1 얼굴, 2 홈, 3 삼권 상태, 4 세부, 0 자동, 좌우 화살표로 넘기기, Enter 로 글 입력
 */
(function () {
  "use strict";

  var L = window.CALogic;
  var SVGNS = "http://www.w3.org/2000/svg";
  var STALE_MS = 8000;            // 허브의 상태가 이만큼 안 오면 연결이 끊긴 것으로 본다 (평소 2초마다 옴)
  var MANUAL_MS = 45000;          // 손으로 고른 화면에 머무는 시간
  var IDLE_MS = 3000;

  function $(id) { return document.getElementById(id); }
  var stage = $("stage");

  var S = {
    cfg: { w: 0, h: 0, flip: "none", lang: "en", view: "auto", rotate_sec: 8, input: false, protection: "separation" },
    state: null, details: {}, health: {}, findings: [], viewsOpen: [],
    gotConfig: false, lastStateAt: -1e12, connected: false,
    mood: "calm", moodSince: 0, manual: null, manualUntil: 0, layoutW: 0
  };

  // ---- 주소에서 고른 값 ----
  var Q = (function () {
    var out = {};
    try {
      var p = new URLSearchParams(window.location.search);
      var view = p.get("view"), flip = p.get("flip"), lang = p.get("lang"), rotate = p.get("rotate");
      if (view === "auto" || L.VIEWS.indexOf(view) >= 0) out.view = view;
      if (flip === "none" || flip === "vertical" || flip === "horizontal") out.flip = flip;
      if (lang === "en" || lang === "ko") out.lang = lang;
      if (rotate !== null && isFinite(Number(rotate)) && Number(rotate) >= 0) out.rotate_sec = Number(rotate);
      out.once = p.get("once") === "1";
    } catch (e) { /* 아주 오래된 브라우저: 주소 값 없이 간다 */ }
    return out;
  })();

  function conf() {
    var c = S.cfg;
    return {
      w: c.w, h: c.h, input: !!c.input, protection: c.protection,
      flip: Q.flip || c.flip, lang: Q.lang || c.lang, view: Q.view || c.view,
      rotate_sec: Q.rotate_sec != null ? Q.rotate_sec : c.rotate_sec
    };
  }

  function T(key, vars) { return L.tr(conf().lang, key, vars); }

  // ---- 화면에 옮기는 작은 도구들 ----
  var memo = {};
  function changed(key, value) {
    var s = JSON.stringify(value);
    if (memo[key] === s) return false;
    memo[key] = s;
    return true;
  }
  function setText(el, text) {
    if (el.textContent !== text) el.textContent = text;
  }
  function setAttr(el, name, value) {
    if (el.getAttribute(name) !== value) el.setAttribute(name, value);
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function icon(name, size) {
    var s = document.createElementNS(SVGNS, "svg");
    s.setAttribute("class", "ic");
    s.setAttribute("width", size);
    s.setAttribute("height", size);
    s.setAttribute("viewBox", "0 0 24 24");
    s.setAttribute("aria-hidden", "true");
    var u = document.createElementNS(SVGNS, "use");
    u.setAttribute("href", "#i-" + name);
    s.appendChild(u);
    return s;
  }
  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }
  function badge(tone, label, iconName, size) {
    var b = el("span", "badge badge-" + tone);
    b.appendChild(icon(iconName, size || 16));
    b.appendChild(el("span", null, label));
    return b;
  }
  function fillPress(node, kind) {
    node.hidden = !kind;
    if (!kind) return;
    setText(node.querySelector("b"), T("press"));
    setText(node.querySelector("span > span"), T(kind === "allow" ? "press_allow" : "press_restore"));
  }

  // ---- 지금 그릴 상태 ----
  function current(now) {
    if (!S.state) {
      return { mode: "calm", devices: [], powers: {}, judge: {}, pending: null, protection: conf().protection,
               headline: { text: T("starting"), mood: "calm" }, placeholder: true };
    }
    if (!Q.once && now - S.lastStateAt > STALE_MS) {
      var st = {};
      for (var k in S.state) if (Object.prototype.hasOwnProperty.call(S.state, k)) st[k] = S.state[k];
      st.mode = st.mode === "blocked" ? "blocked" : "alert";
      st.headline = { text: T("hub_lost"), mood: st.mode };
      return st;
    }
    return S.state;
  }

  function headline(st) {
    var h = st.headline || st.say || {};
    var mood = ["calm", "asking", "alert", "blocked"].indexOf(h.mood) >= 0 ? h.mood : (st.mode || "calm");
    return { text: typeof h.text === "string" ? h.text : "", mood: mood };
  }

  // ---- 얼굴만 ----
  function renderFace(st, head) {
    setText($("face-text"), head.text);
    setAttr($("face-text"), "data-size", L.speechSize(head.text));
    fillPress($("face-press"), L.pressKind(st));
  }

  // ---- 홈 ----
  function renderHome(st, head) {
    var text = head.text || T("home_quiet");
    var p = $("home-text");
    setText(p, text);
    setAttr(p, "data-size", L.speechSize(text));
    fillPress($("home-press"), L.pressKind(st));

    var cells = L.stripDevices(st, S.findings, S.viewsOpen, 4);
    var lang = conf().lang;
    if (!changed("strip", [cells, lang])) return;
    var strip = $("home-strip");
    clear(strip);
    strip.style.setProperty("--cells", String(Math.max(1, cells.length)));
    cells.forEach(function (c) {
      var cell = el("div", "cell" + (c.tone === "block" ? " is-block" : ""));
      var name = el("div", "cell-name");
      name.appendChild(icon(c.icon, 20));
      name.appendChild(el("span", null, c.label));
      cell.appendChild(name);
      cell.appendChild(badge(c.tone, T(c.key), c.badgeIcon));
      strip.appendChild(cell);
    });
  }

  // ---- 삼권 상태 ----
  function place(node, box) {
    node.style.left = box.left + "px";
    node.style.top = box.top + "px";
    node.style.width = box.width + "px";
    node.style.height = box.height + "px";
  }

  function renderPowers(st, head) {
    var W = S.layoutW || 854;
    var m = L.powersModel(st, S.health, S.viewsOpen);
    var lang = conf().lang;
    var who = head.text || T("home_quiet");
    setText($("p-text"), who);
    setAttr($("p-text"), "data-size", who.length > 54 ? "s" : "l");
    if (!changed("powers", [m, W, lang])) return;

    var lay = L.powersLayout(W);
    ["exec", "audit", "judge"].forEach(function (k, i) {
      var node = $("p-" + k);
      place(node, lay.panels[i]);
      node.className = "br " + k + (m.solid === k ? " is-solid" : "") + (m.off[k] ? " is-off" : "");
      setText(node.querySelector(".br-name"), T(k));
      setText(node.querySelector(".br-word"), T(m.words[k]));
    });

    var b = $("p-badge");
    clear(b);
    b.className = "p-badge badge-" + m.badge.tone;
    b.appendChild(icon(m.badge.icon, 20));
    b.appendChild(el("span", null, T(m.badge.key)));

    var svg = $("p-wires");
    clear(svg);
    svg.setAttribute("width", W);
    svg.setAttribute("height", 480);
    svg.setAttribute("viewBox", "0 0 " + W + " 480");
    function path(cls, d) {
      var p = document.createElementNS(SVGNS, "path");
      p.setAttribute("class", cls);
      p.setAttribute("d", d);
      svg.appendChild(p);
    }
    ["exec", "audit", "judge"].forEach(function (k) {
      path(m.off[k] ? "w-dead" : "w-" + k, m.cut ? lay.live[k] : lay.whole[k]);
    });
    if (m.cut) {
      lay.dead.forEach(function (d) { path("w-dead", d); });
      path("w-cut", lay.slash);
    }

    var box = $("p-box");
    clear(box);
    place(box, { left: lay.box.left, top: lay.box.top, width: lay.box.size, height: lay.box.size });
    box.className = "p-box" + (m.cut ? " is-cut" : "");
    box.appendChild(icon(m.focus ? m.focus.icon : "home", 36));
    var label = $("p-box-label");
    label.style.right = "28px";
    label.style.top = (lay.box.top + lay.box.size + 6) + "px";
    label.style.maxWidth = "240px";
    setText(label, m.focus ? m.focus.label : T("all_devices"));

    var foot = $("p-foot");
    foot.hidden = !m.press;
    if (m.press) {
      setText(foot.querySelector("b"), T("press"));
      setText(foot.querySelector("span > span"), T(m.press === "allow" ? "press_allow" : "press_restore"));
    }
  }

  // ---- 세부 ----
  function clock(ts) {
    if (!ts) return "";
    var d = new Date(ts * 1000);
    function two(n) { return (n < 10 ? "0" : "") + n; }
    return two(d.getHours()) + ":" + two(d.getMinutes()) + ":" + two(d.getSeconds());
  }

  function renderDetails(st) {
    var lang = conf().lang;
    var m = L.detailsModel(st, S.details, S.health, lang);
    setText($("d-time"), clock(st.ts));
    if (!changed("details", [m, lang])) return;
    setText($("d-title"), m.title);
    setAttr($("d-back"), "aria-label", T("back"));
    ["exec", "audit", "judge"].forEach(function (k) {
      var col = $("d-" + k), part = m[k];
      setText(col.querySelector(".branch b"), T(k));
      setText(col.querySelector(".branch span"), T(k + "_sub"));
      var meter = col.querySelector(".meter");
      meter.hidden = !part.meter;
      if (part.meter) {
        meter.setAttribute("role", "img");
        meter.setAttribute("aria-label", part.meter.label);
        meter.querySelector("i").style.width = (part.meter.fill * 100).toFixed(1) + "%";
        var mark = meter.querySelector("s");
        mark.hidden = part.meter.mark == null;
        if (part.meter.mark != null) mark.style.left = (part.meter.mark * 100).toFixed(1) + "%";
      }
      var dl = col.querySelector("dl");
      clear(dl);
      part.rows.forEach(function (r) {
        dl.appendChild(el("dt", null, r[0]));
        dl.appendChild(el("dd", null, r[1]));
      });
    });
    var foot = $("d-foot");
    clear(foot);
    m.foot.forEach(function (r) {
      var s = el("span", null, r[0]);
      s.appendChild(el("b", null, r[1]));
      foot.appendChild(s);
    });
  }

  // ---- 전체 ----
  function fit() {
    var c = conf();
    var size = L.stageSize(c.w, c.h, window.innerWidth, window.innerHeight);
    if (size.w !== S.layoutW) {
      S.layoutW = size.w;
      stage.style.setProperty("--w", size.w + "px");
    }
    var flip = c.flip === "vertical" ? " scaleY(-1)" : (c.flip === "horizontal" ? " scaleX(-1)" : "");
    stage.style.transform = "translate(-50%, -50%) scale(" + size.scale.toFixed(4) + ")" + flip;
  }

  function render() {
    var now = performance.now();
    var c = conf();
    var st = current(now);
    var head = headline(st);
    if (head.mood !== S.mood) {
      S.mood = head.mood;
      S.moodSince = now;
    }
    if (S.manual && now > S.manualUntil) S.manual = null;
    var view = S.manual || L.pickView(c.view, c.rotate_sec, S.mood, S.moodSince, now);
    setAttr(stage, "data-view", view);
    setAttr(stage, "data-mood", S.mood);
    setAttr(document.documentElement, "lang", c.lang);
    renderFace(st, head);
    renderHome(st, head);
    renderPowers(st, head);
    renderDetails(st);
    $("sim-tag").hidden = !L.isStandIn(st);
    if (!S.ready) {
      S.ready = true;
      setAttr(stage, "data-ready", "1");
    }
  }

  function apply(part, data) {
    if (!data || typeof data !== "object") return;
    if (part === "config") {
      S.cfg = data;
      S.gotConfig = true;
      var input = $("say-text");
      input.placeholder = T("say_placeholder");
      setText($("say-send"), T("say_send"));
      fit();
    } else if (part === "state") {
      S.state = data;
      S.lastStateAt = performance.now();
    } else if (part === "detail") {
      if (typeof data.device === "string") S.details[data.device] = data;
    } else if (part === "health") {
      S.health = data;
    } else if (part === "findings") {
      S.findings = Array.isArray(data.findings) ? data.findings : [];
    } else if (part === "view") {
      S.viewsOpen = Array.isArray(data.open) ? data.open : [];
    }
  }

  // ---- 서버와의 연결 ----
  function listen() {
    var es = new EventSource("/events");
    ["config", "state", "detail", "health", "findings", "view"].forEach(function (part) {
      es.addEventListener(part, function (e) {
        var data = null;
        try { data = JSON.parse(e.data); } catch (err) { return; }
        apply(part, data);
        render();
      });
    });
    es.onopen = function () { S.connected = true; };
    es.onerror = function () { S.connected = false; };      // 브라우저가 알아서 다시 붙습니다
  }

  function loadOnce() {
    fetch("/api/state").then(function (r) { return r.json(); }).then(function (doc) {
      apply("config", doc.config);
      apply("health", doc.health);
      apply("findings", { findings: doc.findings });
      apply("view", { open: doc.views });
      for (var k in doc.details || {}) {
        if (Object.prototype.hasOwnProperty.call(doc.details, k)) apply("detail", doc.details[k]);
      }
      if (doc.state) apply("state", doc.state);
      render();
      setAttr(stage, "data-loaded", "1");
    }).catch(function () { render(); });
  }

  // ---- 손으로 화면 고르기, 글로 말 걸기 ----
  function order() {
    return conf().view === "face" ? ["face", "home", "powers", "details"] : ["home", "powers", "details"];
  }
  function choose(view) {
    S.manual = view;
    S.manualUntil = performance.now() + MANUAL_MS;
    render();
  }
  function step(delta) {
    var list = order();
    var i = list.indexOf(stage.getAttribute("data-view"));
    choose(list[(i + delta + list.length) % list.length]);
  }
  function openSay() {
    if (!conf().input) return;
    $("say").hidden = false;
    $("say-text").focus();
  }
  function closeSay() {
    $("say").hidden = true;
    $("say-text").blur();
  }

  function wire() {
    Array.prototype.forEach.call(document.querySelectorAll(".face-slot"), function (slot) {
      slot.appendChild($("t-face").content.cloneNode(true));
    });
    window.addEventListener("resize", function () { fit(); render(); });

    document.addEventListener("keydown", function (e) {
      if (e.target === $("say-text")) {
        if (e.key === "Escape") closeSay();
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "1") choose("face");
      else if (e.key === "2") choose("home");
      else if (e.key === "3") choose("powers");
      else if (e.key === "4") choose("details");
      else if (e.key === "0") { S.manual = null; render(); }
      else if (e.key === "ArrowRight") step(1);
      else if (e.key === "ArrowLeft") step(-1);
      else if (e.key === "Enter" || e.key === "/") { e.preventDefault(); openSay(); }
    });

    stage.addEventListener("click", function (e) {
      if (e.target.closest && (e.target.closest("#say") || e.target.closest("#d-back"))) return;
      step(1);
    });
    $("d-back").addEventListener("click", function () { choose("powers"); });

    $("say").addEventListener("submit", function (e) {
      e.preventDefault();
      var input = $("say-text"), button = $("say-send");
      var text = input.value.trim();
      if (!text) return;
      button.disabled = true;
      fetch("/say", { method: "POST", headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({ text: text }) })
        .then(function (r) {
          if (r.ok) { input.value = ""; closeSay(); }
        })
        .catch(function () { /* 서버가 잠깐 없을 때: 글을 그대로 두고 다시 보낼 수 있게 한다 */ })
        .then(function () { button.disabled = false; });
    });

    var idleTimer = null;
    function awake() {
      document.body.classList.remove("idle");
      if (idleTimer) clearTimeout(idleTimer);
      idleTimer = setTimeout(function () { document.body.classList.add("idle"); }, IDLE_MS);
    }
    document.addEventListener("mousemove", awake);
    awake();
  }

  wire();
  fit();
  render();
  if (Q.once) {
    loadOnce();
  } else {
    listen();
    setInterval(render, 500);       // 화면 번갈아 보여 주기와 연결 끊김 확인
  }
})();
