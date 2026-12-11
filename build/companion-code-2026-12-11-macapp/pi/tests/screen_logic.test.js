/* 화면의 계산 부분(logic.js) 시험. `node --test tests/screen_logic.test.js` 로 돌립니다.
 * pytest 도 Node 가 있으면 이 파일을 함께 돌립니다 (tests/test_screen.py). */
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const L = require(path.join(__dirname, "..", "companion", "screen", "static", "logic.js"));

function dev(name, kind, over) {
  return Object.assign({
    name: name, label: name, kind: kind, can_cut: kind === "camera" || kind === "fake_plug",
    judge_state: "normal", bps: 0, thresh_bps: 50000, verdict: "normal", auditor: "", score: 0,
    alert: "", last_event: "", ha_entity: "", ha_state: "", evidence_bps: 0
  }, over || {});
}

function state(over) {
  return Object.assign({
    v: 1, ts: 1800000000, mode: "calm", protection: "separation",
    judge: { connected: true, firmware: "0.3.0", guard: true, channel: 6, ap: "ok", hunting: false, signed: false },
    pending: null,
    devices: [dev("living", "camera", { label: "Living room camera" }), dev("door", "camera", { label: "Front door camera" }),
              dev("fakeplug", "fake_plug", { label: "Test plug" }),
              dev("desk_plug", "plug", { label: "Desk plug", ha_entity: "switch.desk_plug", ha_state: "off" }),
              dev("desk_lamp", "light", { label: "Desk lamp", ha_entity: "light.desk_lamp", ha_state: "on" })],
    powers: { exec: { state: "idle", action: "none", device: "", brain: "ok", home: "ok" },
              audit: { state: "normal", auditor: "", device: "", health: "ok" },
              judge: { state: "normal", device: "" } },
    say: { text: "", mood: "calm", ts: 0, source: "" },
    headline: { text: "", mood: "calm", source: "" },
    warnings: [], events: []
  }, over || {});
}

function withDevice(st, name, over) {
  st.devices = st.devices.map((d) => (d.name === name ? Object.assign({}, d, over) : d));
  return st;
}

test("calm home: nothing acted, no button line, devices in config order", () => {
  const st = state();
  const m = L.powersModel(st, {}, []);
  assert.deepEqual(m.words, { exec: "w_ready", audit: "w_watching", judge: "w_guarding" });
  assert.equal(m.solid, "");
  assert.equal(m.focus, null);
  assert.equal(m.cut, false);
  assert.equal(m.press, "");
  assert.equal(m.badge.tone, "safe");
  const cells = L.stripDevices(st, [], [], 4);
  assert.deepEqual(cells.map((c) => c.name), ["living", "door", "fakeplug", "desk_plug"]);
  assert.deepEqual(cells.map((c) => c.key), ["normal", "normal", "normal", "off"]);
  assert.equal(L.pressKind(st), "");
});

test("cut: only the judge is solid, the wire is cut, the button restores", () => {
  const st = withDevice(state({ mode: "blocked" }), "living",
    { judge_state: "cut", last_event: "cut_unapproved_upload", evidence_bps: 410000, bps: 0 });
  st.powers.judge = { state: "cut", device: "living" };
  const m = L.powersModel(st, {}, []);
  assert.equal(m.solid, "judge");
  assert.equal(m.words.judge, "w_cut");
  assert.equal(m.cut, true);
  assert.deepEqual(m.focus, { name: "living", label: "Living room camera", icon: "camera" });
  assert.equal(m.press, "restore");
  assert.deepEqual(m.badge, { tone: "block", key: "blocked", icon: "power-off" });
  const cells = L.stripDevices(st, [], [], 4);
  assert.equal(cells[0].tone, "block");
  assert.equal(cells[0].label, "Living room");           // 칸에서는 끝의 "camera" 를 뺀다
});

test("details of a cut device show the measurement taken before the cut", () => {
  const st = withDevice(state({ mode: "blocked" }), "living",
    { judge_state: "cut", last_event: "cut_unapproved_upload", evidence_bps: 410000, bps: 0, auditor: "number", score: 0.91 });
  st.powers.judge = { state: "cut", device: "living" };
  const details = { living: { device: "living", score: 0.91, threshold: 0.6, auditor: "number", ts: 5,
                              numbers: { tx_vs_usual: 71.5 } } };
  const m = L.detailsModel(st, details, {}, "en");
  assert.equal(m.device, "living");
  assert.equal(m.title, "Why Living room camera was blocked");
  assert.deepEqual(m.judge.rows[0], ["at the cut", "410 kB/s"]);
  assert.deepEqual(m.judge.rows[1], ["limit", "50 kB/s"]);
  assert.deepEqual(m.judge.rows[3], ["last event", "unapproved upload"]);
  assert.equal(m.judge.meter.fill, 1);
  assert.ok(Math.abs(m.judge.meter.mark - 50000 / 410000) < 1e-9);
  assert.deepEqual(m.audit.rows[0], ["anomaly", "0.91"]);
  assert.deepEqual(m.audit.rows[2], ["sent vs usual", "x71.50"]);
  assert.deepEqual(m.audit.rows[3], ["judged by", "number auditor"]);
  assert.deepEqual(m.audit.rows[4], ["reads text", "never"]);
  assert.deepEqual(m.exec.rows[4], ["can cut power", "no"]);
  assert.equal(m.exec.meter, null);
  assert.equal(m.exec.rows.length, m.audit.rows.length);       // 나란한 칸은 줄 수가 같다
  assert.equal(m.judge.rows.length, m.audit.rows.length);
});

test("asking: the judge asks, the executive requested, the button allows", () => {
  const st = state({ mode: "asking", pending: { device: "door", since: 1 } });
  st.powers.exec = { state: "acting", action: "remote_view", device: "door" };
  st.powers.judge = { state: "asking", device: "door" };
  const m = L.powersModel(st, {}, []);
  assert.equal(m.words.exec, "w_requested");
  assert.equal(m.words.judge, "w_asking");
  assert.equal(m.solid, "judge");
  assert.equal(m.press, "allow");
  assert.equal(m.cut, false);
  const cells = L.stripDevices(st, [], [], 4);
  assert.equal(cells.find((c) => c.name === "door").key, "waiting");
  // 승인 뒤 영상이 열리면
  st.pending = null;
  st.mode = "calm";
  st.powers.judge = { state: "approved", device: "door" };
  withDevice(st, "door", { judge_state: "approved" });
  assert.equal(L.powersModel(st, {}, ["door"]).words.exec, "w_viewing");
  assert.equal(L.stripDevices(st, [], ["door"], 4).find((c) => c.name === "door").key, "viewing");
  assert.equal(L.stripDevices(st, [], [], 4).find((c) => c.name === "door").key, "approved");
});

test("audit flags make the audit panel solid and name the device", () => {
  const st = withDevice(state({ mode: "alert" }), "desk_plug", { verdict: "high_risk", auditor: "llm_b" });
  st.powers.audit = { state: "high_risk", auditor: "llm_b", device: "desk_plug", health: "ok" };
  const m = L.powersModel(st, {}, []);
  assert.equal(m.solid, "audit");
  assert.equal(m.words.audit, "w_unsafe");
  assert.equal(m.focus.name, "desk_plug");
  assert.equal(m.focus.icon, "plug");
  assert.equal(L.stripDevices(st, [], [], 4).find((c) => c.name === "desk_plug").key, "check");
  st.powers.audit.state = "review";
  assert.equal(L.powersModel(st, {}, []).words.audit, "w_flagged");
  assert.deepEqual(L.detailsModel(st, {}, {}, "en").audit.rows[3], ["judged by", "cloud LLM"]);
});

test("a power that is off or offline is drawn dead, never solid", () => {
  const st = state({ protection: "single_ai" });
  st.powers.judge = { state: "offline", device: "" };
  const m = L.powersModel(st, {}, []);
  assert.equal(m.words.audit, "w_off");
  assert.equal(m.words.judge, "w_offline");
  assert.deepEqual(m.off, { exec: false, audit: true, judge: true });
  const h = state();
  h.powers.audit.health = "learning_baseline";
  assert.equal(L.powersModel(h, {}, []).words.audit, "w_learning");
  h.powers.audit.health = "collect_failed";
  assert.equal(L.powersModel(h, {}, []).words.audit, "w_stalled");
  h.powers.audit.health = "";
  assert.equal(L.powersModel(h, {}, []).words.audit, "w_off");
  assert.equal(L.powersModel(h, { audit: "practice_model" }, []).words.audit, "w_watching");
  h.judge.guard = false;
  assert.equal(L.powersModel(h, {}, []).words.judge, "w_recording");
  h.judge.hunting = true;
  assert.equal(L.powersModel(h, {}, []).words.judge, "w_searching");
});

test("strip shows trouble first but keeps config order, and never more than max", () => {
  const st = withDevice(state(), "desk_lamp", { alert: "alert_unapproved_upload" });
  const cells = L.stripDevices(st, [], [], 4);
  assert.equal(cells.length, 4);
  assert.deepEqual(cells.map((c) => c.name), ["living", "door", "fakeplug", "desk_lamp"]);   // 문제 있는 조명이 플러그를 밀어냄
  assert.equal(cells[3].key, "check");
  assert.equal(L.stripDevices(st, [], [], 2).length, 2);
  assert.deepEqual(L.stripDevices(state({ devices: [] }), [], [], 4), []);
});

test("setup findings become a caution badge with a plain label", () => {
  const st = state();
  const findings = [{ code: "camera_password_weak_too_short", severity: "high", device: "door" },
                    { code: "camera_password_not_checked", severity: "info", device: "living" },
                    { code: "open_telnet", severity: "high", device: "fakeplug" }];
  const cells = L.stripDevices(st, findings, [], 4);
  assert.equal(cells.find((c) => c.name === "door").key, "weak_password");
  assert.equal(cells.find((c) => c.name === "living").key, "normal");        // 알림(info)은 배지를 바꾸지 않는다
  assert.equal(cells.find((c) => c.name === "fakeplug").key, "open_port");
});

test("view choice: fixed, calm, rotating while blocked, once for alerts", () => {
  assert.equal(L.pickView("face", 8, "blocked", 0, 99999), "face");
  assert.equal(L.pickView("auto", 8, "calm", 0, 99999), "home");
  assert.equal(L.pickView("auto", 0, "blocked", 0, 99999), "home");
  assert.equal(L.pickView("auto", 8, "blocked", 0, 1000), "home");
  assert.equal(L.pickView("auto", 8, "blocked", 0, 9000), "powers");
  assert.equal(L.pickView("auto", 8, "blocked", 0, 17000), "home");
  assert.equal(L.pickView("auto", 8, "asking", 0, 25000), "powers");
  assert.equal(L.pickView("auto", 8, "alert", 0, 9000), "powers");
  assert.equal(L.pickView("auto", 8, "alert", 0, 17000), "home");
  assert.equal(L.pickView("auto", 8, "alert", 0, 25000), "home");            // 주의는 한 번만
  assert.equal(L.pickView("nonsense", 8, "calm", 0, 0), "home");
});

test("stage size follows the window and stays inside sane limits", () => {
  assert.deepEqual(L.stageSize(0, 0, 1920, 1080), { w: 853, h: 480, scale: 2.25 });
  assert.deepEqual(L.stageSize(0, 0, 800, 480), { w: 800, h: 480, scale: 1 });
  assert.equal(L.stageSize(800, 480, 1920, 1080).w, 800);
  assert.equal(L.stageSize(0, 0, 480, 800).w, 720);                           // 세로로 긴 창
  assert.equal(L.stageSize(0, 0, 3000, 480).w, 960);
  assert.equal(L.stageSize(0, 0, 0, 0).scale, 1);
});

test("powers layout keeps panels left of the device box for every width", () => {
  for (const W of [720, 800, 853, 854, 960]) {
    const lay = L.powersLayout(W);
    assert.equal(lay.panels.length, 3);
    const last = lay.panels[2];
    assert.ok(last.left + last.width <= lay.box.left - 40, "panels clear the box at " + W);
    assert.ok(lay.box.left + lay.box.size <= W - 28 + 1, "box inside the stage at " + W);
    for (const k of ["exec", "audit", "judge"]) {
      assert.match(lay.live[k], /^M\d+ 284 C/);
      assert.ok(lay.whole[k].endsWith("L" + lay.box.left + " " + { exec: 368, audit: 360, judge: 352 }[k]));
    }
    assert.equal(lay.dead.length, 3);
  }
});

test("texts: both languages have every key, numbers stay out of status words", () => {
  const en = Object.keys(L.TEXT.en).sort();
  const ko = Object.keys(L.TEXT.ko).sort();
  assert.deepEqual(ko, en);
  for (const lang of ["en", "ko"]) {
    for (const [key, value] of Object.entries(L.TEXT[lang])) {
      if (key.startsWith("w_") || ["normal", "check", "blocked", "waiting", "approved", "on", "off"].includes(key)) {
        assert.ok(!/\d/.test(value), lang + "." + key + " has a digit");
        assert.ok(!value.includes("·"), lang + "." + key + " has a middle dot");
      }
    }
  }
  assert.equal(L.tr("ko", "blocked"), "차단");
  assert.equal(L.tr("xx", "blocked"), "Blocked");
  assert.equal(L.tr("en", "t_blocked", { dev: "Door" }), "Why Door was blocked");
  assert.equal(L.tr("en", "no_such_key"), "no_such_key");
});

test("small helpers", () => {
  assert.equal(L.fmtRate(999), "999 B/s");
  assert.equal(L.fmtRate(5800), "5.8 kB/s");
  assert.equal(L.fmtRate(50000), "50 kB/s");
  assert.equal(L.fmtRate(2400000), "2.4 MB/s");
  assert.equal(L.fmtRate("junk"), "0 B/s");
  assert.equal(L.speechSize("short"), "l");
  assert.equal(L.speechSize("x".repeat(150)), "m");
  assert.equal(L.speechSize("x".repeat(300)), "s");
  assert.equal(L.cellLabel("Living room camera", "camera"), "Living room");
  assert.equal(L.cellLabel("Camera", "camera"), "Camera");
  assert.equal(L.cellLabel("Desk lamp", "light"), "Desk lamp");
  assert.equal(L.cellLabel("거실 창가 쪽 벽면 카메라", "camera"), "거실 창가 쪽 벽면");
  assert.equal(L.words("approved_by_button"), "approved by button");
  assert.equal(L.focusDevice(null), "");
  assert.equal(L.focusDevice(state()), "");
});

test("missing or odd state never throws", () => {
  const bare = { mode: "calm", devices: [], powers: {}, judge: {} };
  assert.doesNotThrow(() => L.powersModel(bare, {}, []));
  assert.doesNotThrow(() => L.detailsModel(bare, {}, {}, "en"));
  assert.equal(L.detailsModel(bare, {}, {}, "en").title, "Status details");
  const odd = state();
  odd.devices[0].kind = "toaster";
  odd.powers.exec = { state: "acting", action: "mystery", device: "nobody" };
  assert.equal(L.powersModel(odd, {}, []).words.exec, "w_ready");
  assert.equal(L.stripDevices(odd, null, null, 4)[0].icon, "chip");
});

test("a stand-in judge is recognised by its firmware tag", () => {
  assert.equal(L.isStandIn(state()), false);
  assert.equal(L.isStandIn(state({ judge: { connected: true, firmware: "0.3.0-sim" } })), true);
  assert.equal(L.isStandIn(state({ judge: { connected: true, firmware: "fake-0.3" } })), true);
  assert.equal(L.isStandIn(state({ judge: { connected: false, firmware: "" } })), false);
  assert.equal(L.isStandIn(null), false);
});
