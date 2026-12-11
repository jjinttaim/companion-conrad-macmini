/* CompAnIon 화면: 계산만 하는 부분.
 *
 * 허브가 보낸 상태 한 장(state)을 받아 "무엇을 그릴지"를 정합니다. 화면에 손대는 코드는
 * app.js 에 있고, 이 파일은 순수한 계산이라 Node 로 따로 시험합니다 (tests/screen_logic.test.js).
 *
 * 디자인 원칙 (디자인 시스템):
 *   - 홈과 삼권 상태 화면에는 숫자를 쓰지 않는다. 숫자는 세부 화면에만.
 *   - 상태는 항상 아이콘 + 낱말. 빨강은 차단에만.
 *   - 꽉 찬 색은 "방금 행동한 권력" 하나에만.
 */
(function (root) {
  "use strict";

  var TEXT = {
    en: {
      normal: "Normal", check: "Check", blocked: "Blocked", waiting: "Waiting", approved: "Approved",
      on: "On", off: "Off", viewing: "Viewing",
      weak_password: "Weak password", reused_password: "Reused password", open_port: "Open port",
      no_relay: "No relay", check_setup: "Check setup",
      press: "Press the button", press_restore: " on the judge box to turn it back on",
      press_allow: " on the judge box to allow it",
      exec: "Executive", audit: "Audit", judge: "Judiciary",
      exec_sub: "Central AI", audit_sub: "Number Auditor", judge_sub: "Judge Chip",
      w_ready: "Ready", w_acting: "Acting", w_checking: "Checking", w_requested: "Requested",
      w_asking: "Asking", w_viewing: "Viewing", w_declined: "Declined",
      w_watching: "Watching", w_flagged: "Flagged", w_unsafe: "Unsafe", w_learning: "Learning",
      w_starting: "Starting", w_stalled: "Stalled", w_off: "Off",
      w_guarding: "Guarding", w_cut: "Cut", w_approved: "Approved", w_offline: "Offline",
      w_recording: "Recording", w_searching: "Searching",
      starting: "Starting up.", hub_lost: "I lost contact with the hub.", reconnecting: "Reconnecting",
      home_quiet: "Everything is quiet.", all_devices: "Home",
      t_blocked: "Why {dev} was blocked", t_waiting: "{dev} is waiting for the button",
      t_status: "{dev}: status details", t_none: "Status details",
      k_action: "last action", k_device: "on device", k_brain: "brain", k_home: "home link",
      k_power: "can cut power", k_anomaly: "anomaly", k_threshold: "threshold",
      k_usual: "sent vs usual", k_auditor: "judged by", k_text: "reads text",
      k_measured: "measured", k_measured_cut: "at the cut", k_limit: "limit", k_state: "state",
      k_event: "last event", k_trust: "trusts AI",
      v_no: "no", v_never: "never", v_none: "none", v_ok: "ok", v_unreachable: "unreachable",
      v_not_yet: "not yet", v_cannot: "cannot cut",
      a_number: "number auditor", a_llm_a: "on-device LLM", a_llm_b: "cloud LLM", a_rule: "fixed rules",
      f_radio: "radio", f_guard: "guard", f_firmware: "firmware", f_log: "log", f_restore: "restore",
      f_mode: "mode", v_channel: "2.4 GHz, channel {n}", v_on: "on", v_learning: "learning only",
      v_signed: "signed", v_unsigned: "unsigned", v_button: "device button only",
      say_placeholder: "Type to talk to CompAnIon", say_send: "Send", back: "Back to status"
    },
    ko: {
      normal: "정상", check: "확인", blocked: "차단", waiting: "승인 대기", approved: "승인됨",
      on: "켜짐", off: "꺼짐", viewing: "보는 중",
      weak_password: "약한 비밀번호", reused_password: "비밀번호 중복", open_port: "열린 포트",
      no_relay: "릴레이 없음", check_setup: "설정 확인",
      press: "버튼을 누르면", press_restore: " 다시 켜집니다 (판사 박스)",
      press_allow: " 허락됩니다 (판사 박스)",
      exec: "행정", audit: "감사", judge: "사법",
      exec_sub: "중심 AI", audit_sub: "숫자 감사관", judge_sub: "판사 칩",
      w_ready: "대기", w_acting: "실행", w_checking: "점검", w_requested: "요청함",
      w_asking: "확인 중", w_viewing: "보는 중", w_declined: "거절",
      w_watching: "감시", w_flagged: "의심", w_unsafe: "위험", w_learning: "학습",
      w_starting: "준비", w_stalled: "멈춤", w_off: "꺼짐",
      w_guarding: "지킴", w_cut: "차단", w_approved: "승인", w_offline: "끊김",
      w_recording: "기록만", w_searching: "찾는 중",
      starting: "켜지는 중이에요.", hub_lost: "허브와 연결이 끊겼어요.", reconnecting: "다시 연결 중",
      home_quiet: "집이 조용해요.", all_devices: "집",
      t_blocked: "{dev} 차단 이유", t_waiting: "{dev} 승인 대기 중",
      t_status: "{dev} 상태 세부", t_none: "상태 세부",
      k_action: "마지막 행동", k_device: "대상 기기", k_brain: "머리", k_home: "집 연결",
      k_power: "전원 차단 권한", k_anomaly: "이상 점수", k_threshold: "기준",
      k_usual: "평소 대비 송신", k_auditor: "판정한 감사", k_text: "글 읽기",
      k_measured: "측정 송신량", k_measured_cut: "차단 때 송신량", k_limit: "기준", k_state: "상태",
      k_event: "마지막 사건", k_trust: "AI 자료 신뢰",
      v_no: "없음", v_never: "안 함", v_none: "없음", v_ok: "정상", v_unreachable: "연결 안 됨",
      v_not_yet: "아직 없음", v_cannot: "차단 불가",
      a_number: "숫자 감사관", a_llm_a: "기기 안 LLM", a_llm_b: "클라우드 LLM", a_rule: "고정 규칙",
      f_radio: "전파", f_guard: "보호", f_firmware: "펌웨어", f_log: "기록", f_restore: "복구",
      f_mode: "방식", v_channel: "2.4 GHz, 채널 {n}", v_on: "켜짐", v_learning: "학습만",
      v_signed: "서명됨", v_unsigned: "서명 없음", v_button: "기기 버튼으로만",
      say_placeholder: "CompAnIon 에게 할 말을 적으세요", say_send: "보내기", back: "상태 화면으로"
    }
  };

  var KIND_ICON = { camera: "camera", plug: "plug", fake_plug: "plug", light: "bulb", sensor: "chip",
                    router: "radio-wave", unknown: "chip" };
  var VIEWS = ["face", "home", "powers", "details"];
  var SEVERE = { high: 1, medium: 1 };

  function tr(lang, key, vars) {
    var table = TEXT[lang] || TEXT.en;
    var s = Object.prototype.hasOwnProperty.call(table, key) ? table[key] : (TEXT.en[key] || key);
    if (vars) {
      for (var k in vars) {
        if (Object.prototype.hasOwnProperty.call(vars, k)) s = s.split("{" + k + "}").join(String(vars[k]));
      }
    }
    return s;
  }

  function words(code) {
    return String(code == null ? "" : code).replace(/_/g, " ").trim();
  }

  function devices(state) {
    return state && Array.isArray(state.devices) ? state.devices : [];
  }

  function findDevice(state, name) {
    var list = devices(state);
    for (var i = 0; i < list.length; i++) if (list[i].name === name) return list[i];
    return null;
  }

  function iconOf(dev) {
    return KIND_ICON[dev && dev.kind] || "chip";
  }

  /* 지금 화면이 이야기할 기기: 판사가 다룬 기기 > 감사가 본 기기 > 행정이 만진 기기 */
  function focusDevice(state) {
    if (!state) return "";
    var p = state.powers || {};
    var names = [p.judge && p.judge.device, state.pending && state.pending.device,
                 p.audit && p.audit.device, p.exec && p.exec.state === "acting" ? p.exec.device : ""];
    for (var i = 0; i < names.length; i++) if (names[i] && findDevice(state, names[i])) return names[i];
    var list = devices(state);
    for (var j = 0; j < list.length; j++) if (list[j].alert) return list[j].name;
    return "";
  }

  function findingLabel(code) {
    if (code.indexOf("camera_password_weak") === 0) return "weak_password";
    if (code === "camera_password_reused") return "reused_password";
    if (code === "open_telnet" || code === "open_ftp") return "open_port";
    if (code === "camera_without_relay") return "no_relay";
    return "check_setup";
  }

  /* 기기 하나의 배지: {tone: safe|warn|block, key: 낱말 키, icon} */
  function deviceBadge(dev, state, findings, viewsOpen) {
    if (dev.judge_state === "cut") return { tone: "block", key: "blocked", icon: "power-off" };
    if (state && state.pending && state.pending.device === dev.name) {
      return { tone: "warn", key: "waiting", icon: "approve-button" };
    }
    if (viewsOpen && viewsOpen.indexOf(dev.name) >= 0) return { tone: "warn", key: "viewing", icon: "camera" };
    if (dev.judge_state === "approved") return { tone: "warn", key: "approved", icon: "approve-button" };
    if (dev.alert || (dev.verdict && dev.verdict !== "normal")) return { tone: "warn", key: "check", icon: "alert" };
    var list = findings || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].device === dev.name && SEVERE[list[i].severity]) {
        return { tone: "warn", key: findingLabel(String(list[i].code || "")), icon: "alert" };
      }
    }
    if (dev.ha_state === "on") return { tone: "safe", key: "on", icon: "shield-check" };
    if (dev.ha_state === "off") return { tone: "safe", key: "off", icon: "shield-check" };
    return { tone: "safe", key: "normal", icon: "shield-check" };
  }

  var TONE_RANK = { block: 0, warn: 1, safe: 2 };

  /* 띠의 칸은 좁고 아이콘이 종류를 이미 말해 주므로, 긴 이름 끝의 "camera" 같은 낱말은 뺀다 */
  var KIND_WORD = { camera: /\s*(camera|cam|카메라)$/i, plug: /\s*(plug|플러그)$/i, fake_plug: /\s*(plug|플러그)$/i,
                    light: /\s*(light|lamp|조명|전구)$/i };
  function cellLabel(label, kind) {
    var text = String(label || "");
    var re = KIND_WORD[kind];
    if (!re || text.length <= 12) return text;
    var cut = text.replace(re, "");
    return cut.length >= 2 ? cut : text;
  }

  /* 홈 화면 아래 띠에 올릴 기기 (최대 max 개): 문제가 있는 것, 판사가 지키는 것, 나머지 순 */
  function stripDevices(state, findings, viewsOpen, max) {
    var list = devices(state).map(function (d, i) {
      var b = deviceBadge(d, state, findings, viewsOpen);
      return { name: d.name, label: cellLabel(d.label || d.name, d.kind), icon: iconOf(d), tone: b.tone, key: b.key,
               badgeIcon: b.icon, order: TONE_RANK[b.tone] * 100 + (d.can_cut ? 0 : 50) + i };
    });
    list.sort(function (a, b) { return a.order - b.order; });
    list = list.slice(0, max || 4);
    var shown = {};
    list.forEach(function (d) { shown[d.name] = true; });
    // 고른 기기들은 설정에 적힌 순서로 다시 놓는다 (자리가 자꾸 바뀌면 읽기 어렵다)
    return devices(state).filter(function (d) { return shown[d.name]; }).map(function (d) {
      for (var i = 0; i < list.length; i++) if (list[i].name === d.name) return list[i];
      return null;
    });
  }

  function execWord(state, viewsOpen) {
    var e = (state.powers || {}).exec || {};
    if (e.state !== "acting") return "w_ready";
    switch (e.action) {
      case "turn_on": case "turn_off": case "set_light": case "run_routine": return "w_acting";
      case "inspect": return "w_checking";
      case "restore_power": return "w_declined";
      case "remote_view":
        return viewsOpen && viewsOpen.indexOf(e.device) >= 0 ? "w_viewing" : "w_requested";
      default: return "w_ready";
    }
  }

  function auditWord(state, health) {
    var a = (state.powers || {}).audit || {};
    if (state.protection && state.protection !== "separation") return "w_off";
    if (a.state === "high_risk") return "w_unsafe";
    if (a.state === "review") return "w_flagged";
    var h = a.health || (health && health.audit) || "";
    if (h === "") return "w_off";
    if (h === "starting") return "w_starting";
    if (h === "learning_baseline") return "w_learning";
    if (h === "no_byte_counts" || h === "collect_failed") return "w_stalled";
    return "w_watching";
  }

  function judgeWord(state) {
    var j = (state.powers || {}).judge || {};
    var radio = state.judge || {};
    if (j.state === "offline") return "w_offline";
    if (j.state === "cut") return "w_cut";
    if (j.state === "asking") return "w_asking";
    if (j.state === "approved") return "w_approved";
    if (radio.hunting) return "w_searching";
    if (radio.guard === false) return "w_recording";
    return "w_guarding";
  }

  function modeBadge(mode) {
    if (mode === "blocked") return { tone: "block", key: "blocked", icon: "power-off" };
    if (mode === "asking") return { tone: "warn", key: "waiting", icon: "approve-button" };
    if (mode === "alert") return { tone: "warn", key: "check", icon: "alert" };
    return { tone: "safe", key: "normal", icon: "shield-check" };
  }

  /* 버튼 안내 줄: "restore" (끊긴 기기를 되돌림) | "allow" (승인 대기) | "" */
  function pressKind(state) {
    if (!state) return "";
    if (state.pending) return "allow";
    var list = devices(state);
    for (var i = 0; i < list.length; i++) if (list[i].judge_state === "cut") return "restore";
    return "";
  }

  /* 삼권 상태 화면에 그릴 것 */
  function powersModel(state, health, viewsOpen) {
    var p = state.powers || {};
    var words3 = { exec: execWord(state, viewsOpen), audit: auditWord(state, health), judge: judgeWord(state) };
    var j = (p.judge || {}).state, a = (p.audit || {}).state, e = (p.exec || {}).state;
    var solid = "";
    if (j === "cut" || j === "approved" || j === "asking") solid = "judge";
    else if (a === "review" || a === "high_risk") solid = "audit";
    else if (e === "acting") solid = "exec";
    var focusName = focusDevice(state);
    var dev = focusName ? findDevice(state, focusName) : null;
    return {
      words: words3,
      solid: solid,
      off: { exec: false, audit: words3.audit === "w_off" || words3.audit === "w_stalled",
             judge: words3.judge === "w_offline" },
      focus: dev ? { name: dev.name, label: dev.label || dev.name, icon: iconOf(dev) } : null,
      cut: !!(dev && dev.judge_state === "cut"),
      badge: modeBadge(state.mode),
      press: pressKind(state)
    };
  }

  function fmtRate(bps) {
    var n = Number(bps) || 0;
    if (n < 1000) return Math.round(n) + " B/s";
    if (n < 1e6) return (n / 1e3).toFixed(n < 1e4 ? 1 : 0) + " kB/s";
    return (n / 1e6).toFixed(1) + " MB/s";
  }

  function fmt2(x) {
    var n = Number(x);
    return isFinite(n) ? n.toFixed(2) : "0.00";
  }

  function clamp01(x) {
    var n = Number(x);
    if (!isFinite(n)) return 0;
    return Math.max(0, Math.min(1, n));
  }

  /* 세부 화면: 숫자는 전부 여기에 */
  function detailsModel(state, details, health, lang) {
    var name = focusDevice(state);
    var list = devices(state);
    if (!name) {
      // 일이 없을 때는 감사가 가장 최근에 본 기기, 없으면 첫 번째 기기
      var best = null;
      for (var k in details) {
        if (Object.prototype.hasOwnProperty.call(details, k) && findDevice(state, k)) {
          if (!best || (details[k].ts || 0) > (details[best].ts || 0)) best = k;
        }
      }
      name = best || (list.length ? list[0].name : "");
    }
    var dev = name ? findDevice(state, name) : null;
    var label = dev ? (dev.label || dev.name) : "";
    var det = (dev && details && details[dev.name]) || null;
    var p = state.powers || {};
    var radio = state.judge || {};
    var T = function (key, vars) { return tr(lang, key, vars); };

    var title = T("t_none");
    if (dev) {
      if (dev.judge_state === "cut") title = T("t_blocked", { dev: label });
      else if (state.pending && state.pending.device === dev.name) title = T("t_waiting", { dev: label });
      else title = T("t_status", { dev: label });
    }

    var ex = p.exec || {};
    var brain = ex.brain || (health && health.brain) || "";
    var homeLink = ex.home || (health && health.home) || "";
    var exDev = ex.device ? findDevice(state, ex.device) : null;
    var execRows = [
      [T("k_action"), ex.action && ex.action !== "none" ? words(ex.action) : T("v_none")],
      [T("k_device"), exDev ? (exDev.label || exDev.name) : T("v_none")],
      [T("k_brain"), brain === "" ? T("v_not_yet") : (brain === "ok" ? T("v_ok") : words(brain))],
      [T("k_home"), homeLink === "" ? T("v_not_yet")
        : (homeLink === "ok" ? T("v_ok") : (homeLink === "unreachable" ? T("v_unreachable") : words(homeLink)))],
      [T("k_power"), T("v_no")]
    ];

    var score = det ? det.score : (dev ? dev.score : 0);
    var threshold = det ? det.threshold : 0;
    var usual = det && det.numbers && det.numbers.tx_vs_usual != null ? det.numbers.tx_vs_usual : null;
    var auditor = (dev && dev.auditor) || (det && det.auditor) || "";
    var auditorName = auditor === "" ? T("v_not_yet")
      : (Object.prototype.hasOwnProperty.call(TEXT.en, "a_" + auditor) ? T("a_" + auditor) : words(auditor));
    var auditRows = [
      [T("k_anomaly"), det || auditor ? fmt2(score) : T("v_not_yet")],
      [T("k_threshold"), det ? fmt2(threshold) : T("v_not_yet")],
      [T("k_usual"), usual == null ? T("v_not_yet") : "x" + fmt2(usual)],
      [T("k_auditor"), auditorName],
      [T("k_text"), T("v_never")]
    ];

    // 끊긴 기기는 조용하므로, 끊기기 직전에 잰 값을 보여 준다 (왜 끊겼는지의 근거)
    var isCut = !!(dev && dev.judge_state === "cut");
    var bps = dev ? Number(isCut && dev.evidence_bps ? dev.evidence_bps : dev.bps) || 0 : 0;
    var limit = dev ? Number(dev.thresh_bps) || 0 : 0;
    var scale = Math.max(bps, limit * 2, 1);
    var event = dev && dev.last_event ? String(dev.last_event) : "";
    if (isCut && event.indexOf("cut_") === 0) event = event.slice(4);     // 상태 줄이 이미 cut 이라고 말한다
    var judgeRows = [
      [T(isCut && dev.evidence_bps ? "k_measured_cut" : "k_measured"), dev ? fmtRate(bps) : T("v_none")],
      [T("k_limit"), dev ? fmtRate(limit) : T("v_none")],
      [T("k_state"), dev ? (dev.can_cut ? words(dev.judge_state) : T("v_cannot")) : T("v_none")],
      [T("k_event"), event ? words(event) : T("v_none")],
      [T("k_trust"), T("v_no")]
    ];

    var foot = [
      [T("f_radio"), radio.channel ? T("v_channel", { n: radio.channel }) : T("v_not_yet")],
      [T("f_guard"), radio.guard === false ? T("v_learning") : (radio.connected ? T("v_on") : T("v_not_yet"))],
      [T("f_firmware"), radio.firmware ? String(radio.firmware) : T("v_not_yet")],
      [T("f_log"), radio.signed ? T("v_signed") : T("v_unsigned")],
      [T("f_restore"), T("v_button")]
    ];
    if (state.protection && state.protection !== "separation") {
      foot.unshift([T("f_mode"), words(state.protection)]);
    }

    return {
      device: dev ? dev.name : "",
      title: title,
      exec: { rows: execRows, meter: null },
      audit: { rows: auditRows,
               meter: det ? { fill: clamp01(score), mark: clamp01(threshold),
                              label: T("k_anomaly") + " " + fmt2(score) + ", " + T("k_threshold") + " " + fmt2(threshold) } : null },
      judge: { rows: judgeRows,
               meter: dev ? { fill: clamp01(bps / scale), mark: limit > 0 ? clamp01(limit / scale) : null,
                              label: T("k_measured") + " " + fmtRate(bps) + ", " + T("k_limit") + " " + fmtRate(limit) } : null },
      foot: foot
    };
  }

  /* 어느 화면을 보여 줄지. choice: 설정이나 주소에서 고른 값 (auto 이면 상황에 따라)
   *   평소: 홈
   *   차단, 승인 대기: 홈과 삼권 상태를 번갈아 (사람이 버튼을 누를 때까지 계속)
   *   주의: 홈, 삼권 상태를 한 번 보여 주고 홈에 머문다 (학습 모드처럼 오래가는 주의가 있어서) */
  function pickView(choice, rotateSec, mode, modeSinceMs, nowMs) {
    if (VIEWS.indexOf(choice) >= 0) return choice;
    if (mode === "calm" || !(rotateSec > 0)) return "home";
    var turn = Math.floor(Math.max(0, nowMs - modeSinceMs) / (rotateSec * 1000));
    if (mode === "alert") return turn === 1 ? "powers" : "home";
    return turn % 2 === 0 ? "home" : "powers";
  }

  /* 긴 말은 글자를 줄인다: l(기본) / m / s */
  function speechSize(text) {
    var n = String(text || "").length;
    if (n <= 110) return "l";
    if (n <= 200) return "m";
    return "s";
  }

  /* 창 크기에서 디자인 화면 크기를 정한다 (높이 480 기준, 가로는 비율에 따라 720~960) */
  function stageSize(cfgW, cfgH, winW, winH) {
    var H = 480, W;
    if (cfgW > 0 && cfgH > 0) W = Math.round(H * cfgW / cfgH);
    else W = Math.round(H * (winW > 0 && winH > 0 ? winW / winH : 16 / 9));
    W = Math.max(720, Math.min(960, W));
    var scale = winW > 0 && winH > 0 ? Math.min(winW / W, winH / H) : 1;
    return { w: W, h: H, scale: scale };
  }

  /* 삼권 상태 화면의 자리 계산. 디자인(800 폭)의 수치를 가로 폭 W 에 맞춰 늘립니다. */
  function powersLayout(W) {
    var left = 28, gap = 18, areaRight = W - 166;
    var pw = Math.floor((areaRight - left - 2 * gap) / 3);
    var xs = [left, left + pw + gap, left + 2 * (pw + gap)];
    var top = 84, ph = 200, bottom = top + ph;
    var lanes = { exec: 368, audit: 360, judge: 352 };
    var xb = W - 174;                 // 세 가닥이 나란히 달리다 끝나는 곳
    var box = { left: W - 100, top: 324, size: 72 };
    function strand(cx, lane, c1, c2, run) {
      return "M" + cx + " " + bottom + " C" + cx + " " + c1 + " " + (cx + c2) + " " + lane + " " + (cx + run) + " " + lane;
    }
    var cxs = xs.map(function (x) { return Math.round(x + pw / 2); });
    var head = {
      exec: strand(cxs[0], lanes.exec, 342, 24, 78),
      audit: strand(cxs[1], lanes.audit, 336, 22, 74),
      judge: strand(cxs[2], lanes.judge, 330, 20, Math.min(56, Math.max(24, xb - cxs[2] - 8)))
    };
    var out = { panels: xs.map(function (x) { return { left: x, top: top, width: pw, height: ph }; }),
                box: box, live: {}, whole: {}, dead: [], slash: "" };
    ["exec", "audit", "judge"].forEach(function (k) {
      var y = lanes[k];
      // 끊겼을 때: 살아 있는 쪽은 끝이 살짝 처지고, 죽은 쪽은 조금 위에서 다시 시작한다
      out.live[k] = head[k] + " L" + xb + " " + y + " Q" + (xb + 6) + " " + y + " " + (xb + 10) + " " + (y + 4);
      out.whole[k] = head[k] + " L" + box.left + " " + y;
      out.dead.push("M" + (xb + 30) + " " + (y - 3) + " Q" + (xb + 34) + " " + y + " " + (xb + 40) + " " + y +
                    " L" + box.left + " " + y);
    });
    out.slash = "M" + (xb + 15) + " 340 L" + (xb + 25) + " 382";
    return out;
  }

  /* 판사 칩 자리에 대역(PC 시뮬레이터나 파이썬 흉내)이 있는가. 펌웨어 이름의 꼬리표로 압니다.
     대역으로 돌린 화면을 진짜 보드의 화면으로 착각하지 않게, 화면 구석에 SIM 이라고 띄우는 데 씁니다. */
  function isStandIn(state) {
    var fw = state && state.judge && state.judge.firmware;
    return typeof fw === "string" && /sim|fake/i.test(fw);
  }

  var api = {
    isStandIn: isStandIn,
    TEXT: TEXT, VIEWS: VIEWS, tr: tr, words: words, focusDevice: focusDevice, deviceBadge: deviceBadge,
    stripDevices: stripDevices, powersModel: powersModel, detailsModel: detailsModel, modeBadge: modeBadge,
    pressKind: pressKind, pickView: pickView, speechSize: speechSize, stageSize: stageSize, cellLabel: cellLabel,
    powersLayout: powersLayout, fmtRate: fmtRate, iconOf: iconOf, findDevice: findDevice
  };
  root.CALogic = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
