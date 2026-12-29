import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

const d = document;
const root = d.documentElement;
const $ = (id) => d.getElementById(id);
const stage = $('stage');
const canvas = $('gl');
const net = $('net');
const nodesEl = $('nodes');
const wordsEl = $('words');
const tagsEl = $('tags');
const loadEl = $('loader');
const barEl = loadEl.querySelector('i');
const story = $('story');
const beats = [...d.querySelectorAll('.beat')];
const KEYS = beats.map((b) => b.dataset.k);
const IX = Object.fromEntries(KEYS.map((k, i) => [k, i]));
const approveBtn = $('approve');
const liveEl = $('live');
// hero version: the explore button, the hover tag and the part panel
const exploreBtn = $('explore');
const tipEl = $('tip');
const partEl = $('part'), partTag = $('part-tag'), partH = $('part-h'), partP = $('part-p'), partList = $('part-list');
const partNext = $('part-next'), partPrev = $('part-prev'), partClose = $('part-close'), partNextName = $('part-nextname');
const mqReduce = matchMedia('(prefers-reduced-motion: reduce)');
const mqStack = matchMedia('(max-width: 760px), (max-aspect-ratio: 4/5)');
let reduce = mqReduce.matches;
mqReduce.addEventListener('change', (e) => { reduce = e.matches; dirty = true; });

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const bump = (i, f, w = 0.62, h = 0.24) => smooth(i - w, i - h, f) * (1 - smooth(i + h, i + w, f));
const ease3 = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2); // cubic, in and out
const out3 = (t) => 1 - Math.pow(1 - t, 3);
// cardinal spline through the camera shots: the view glides through each shot instead of stopping on it
const herm = (p0, p1, p2, p3, t, s = 0.6) => {
  const m1 = (s * (p2 - p0)) / 2, m2 = (s * (p3 - p1)) / 2, t2 = t * t, t3 = t2 * t;
  return (2 * t3 - 3 * t2 + 1) * p1 + (t3 - 2 * t2 + t) * m1 + (-2 * t3 + 3 * t2) * p2 + (t3 - t2) * m2;
};
const DEG = Math.PI / 180;
const SVGNS = 'http://www.w3.org/2000/svg';

/* ---------- camera shots, one per beat (metres, degrees) ---------- */
// Mac mini version: the AI core is 15 mm taller (base 71 mm), so the shots that look at the core aim a little
// higher, and the exploded view at the end is a taller stack (the Mac mini lifts out of the base).
const SHOTS = {
  hero: { t: [0.03, 0.12, -0.04], az: -28, el: 12, r: 0.33 },
  turn: { t: [0.07, 0.125, -0.06], az: 10, el: 14, r: 0.34 },
  map: { t: [-0.045, 0.125, -0.045], az: 7.5, el: 9, r: 0.18 },
  exec: { t: [-0.16, 0.125, -0.03], az: 5, el: 4, r: 0.1 },
  audit: { t: [-0.15, 0.105, 0.0], az: 18, el: 15, r: 0.13 },
  judge: { t: [0.095, 0.055, -0.015], az: 55, el: 28, r: 0.2 },
  hacked: { t: [0.0, 0.09, -0.01], az: -12, el: 7, r: 0.27 },
  holds: { t: [0.03, 0.12, -0.04], az: -25, el: 12, r: 0.33 },
  inside: { t: [-0.03, 0.158, -0.02], az: -38, el: 22, r: 0.35 },
};
const SHOTV = KEYS.map((k) => SHOTS[k]);
// Hero version: the opening crane shot starts low and far off to the left, then rises into the hero shot
const INTRO_SHOT = { t: [-0.13, 0.1, -0.01], az: -46, el: 1.5, r: 0.2 }; // low and close on the core, then up and back
const INTRO_END = 4.6; // seconds from the start of the 3D reveal until everything rests

/* ---------- the parts you can point at in the first scene ---------- */
// Hero version. Each part: its name, which powers it holds (colour cells), the panel copy, what is inside
// (numbered callouts on the model), the camera shot for the close-up, and how it opens (mm, parent space, y up).
// The facts follow the build: README of build/3d-macmini, the code README (four services on the Mac mini, each
// under its own hidden user; the judge chip takes only CUT, REQ and STATUS), firmware/README (relays on COM and NO,
// optional ATECC608 signing) and the router README (one fixed 2.4 GHz channel, devices kept apart, the audit
// reads byte counts over the cable).
const PART_ORDER = ['core', 'holo', 'judge', 'camera', 'router'];
const PART = {
  core: {
    name: 'AI core', hint: 'The brain.', cells: ['exec', 'audit'],
    tag: [['exec', 'Executive'], ['audit', 'Audit'], ['', 'AI core']],
    h: 'The brain sits inside.',
    p: 'One small computer runs your home. The two AIs are kept apart from each other.',
    items: [
      { n: 'Main computer', d: 'Room for a Mac mini computer.', at: 'MacMini_Body', fx: [0.2, 1, 0.75], dir: [-1, -0.55] },
      { n: 'Three lights', d: 'Green is executive, purple is audit, white is the judge.', at: 'LED_Pipe_AUDIT', fx: [0.5, 0.5, 1], dir: [0.35, 1] },
      { n: 'Judge link', d: 'One cable, three messages: cut, ask you, status.', at: 'MacMini_Body', fx: [0.95, 1, 0.1], dir: [1, -0.45] },
    ],
    shot: { t: [-0.16, 0.148, -0.01], az: -24, el: 17, r: 0.178 },
    open: { CORE_Hood: [0, 112, 0], CORE_HalfMirror: [0, 112, 0], CORE_Display: [0, 112, 0], CORE_TopPanel: [0, 112, 0], Holo_Face: [0, 112, 0], CORE_MacMini: [0, 58, 0] },
    hide: ['Plug_RJ45_Core', 'Plug_USB-C_Core', 'Cable_USB_JudgeLink', 'Cable_LAN_Router', 'Plug_USB-C_Judge', 'Plug_RJ45_Router'],
  },
  holo: {
    name: 'Hologram face', hint: 'The face that floats in the hood.', cells: ['exec', 'audit', 'judge'],
    tag: [['n', 'Screen'], ['', 'Hologram face']],
    h: 'A face that floats.',
    p: 'No projector. A tilted half mirror lifts the screen’s picture into the dark.',
    items: [
      { n: 'Screen', d: 'Lies flat and draws the face upside down.', at: 'Display_Active_122x69', fx: [0.3, 1, 0.8], dir: [-1, 0.35] },
      { n: 'Half mirror', d: 'Turns the face upright, with the dark behind it.', at: 'HalfMirror_Acrylic_160x123', fx: [0.85, 0.5, 0.5], dir: [1, -0.3] },
      { n: 'Black lining', d: 'Soaks up stray light, so only the face shows.', at: 'Hood_Flock_Side', fx: [0.5, 0.75, 0.5], dir: [-1, -0.5] },
      { n: 'The face', d: 'Left eye executive, right eye audit, mouth judge.', at: 'Holo_Face', fx: [0.5, 0.75, 0.5], dir: [0.2, -1] },
    ],
    shot: { t: [-0.16, 0.14, -0.02], az: -16, el: 13, r: 0.15 },
    open: { CORE_Hood: [0, 72, 0] },
    hide: [],
  },
  judge: {
    name: 'Judge box', hint: 'Holds the only off switch.', cells: ['judge'],
    tag: [['judge', 'Judiciary'], ['', 'Judge box']],
    h: 'It holds the off switch.',
    p: 'Only this box can cut a device’s power. It never takes orders from the brain.',
    items: [
      { n: 'Judge chip', d: 'Measures what each device sends over Wi-Fi.', at: 'ESP32_WROOM_Can', fx: [0.5, 1, 0.5], dir: [-1, -0.6] },
      { n: 'Secure element', d: 'Can sign each cut, so nobody can quietly change the record.', at: 'ATECC_PCB', fx: [0.5, 1, 0.7], dir: [-1, 0.25] },
      { n: 'Relays', d: 'One per device. If the judge loses power, so does the device.', at: 'Relay_3', fx: [0.5, 1, 0.5], dir: [-0.5, 1] },
      { n: 'Approve button', d: 'The only way to turn a device back on.', at: 'Approve_Button_Cap', fx: [0.5, 1, 0.5], dir: [0.8, -0.8] },
    ],
    shot: { t: [0.06, 0.094, 0.02], az: 40, el: 33, r: 0.14 },
    open: { JUDGE_Lid: [0, 96, 0], JUDGE_Carrier: [0, 52, 0], JUDGE_Relay: [0, 18, 0] },
    hide: [],
  },
  camera: {
    name: 'Living room camera', hint: 'The device it guards.', cells: [],
    tag: [['n', 'Guarded'], ['', 'Living room camera']],
    h: 'The device it guards.',
    p: 'An ordinary Wi-Fi camera. CompAnIon doesn’t trust it.',
    items: [
      { n: 'Lens', d: 'What an attacker wants: your video.', at: 'Camera_Lens_Glass', fx: [0.5, 0.5, 1], dir: [-1, -0.35] },
      { n: 'Status light', d: 'Goes dark when the judge cuts the power.', at: 'Camera_Status_LED', fx: [0.5, 0.5, 1], dir: [-0.6, -1] },
      { n: 'Power cable', d: 'Runs through the judge box. This is what gets cut.', at: 'Plug_DC_Camera', fx: [0.5, 1, 0.5], dir: [1, 0.2] },
    ],
    shot: { t: [0.215, 0.068, -0.05], az: 36, el: 10, r: 0.1 },
    open: {},
    hide: [],
  },
  router: {
    name: 'IoT router', hint: 'Its own Wi-Fi for your devices.', cells: [],
    tag: [['n', 'Network'], ['', 'IoT router']],
    h: 'A Wi-Fi of their own.',
    p: 'Smart devices join this router, not your home Wi-Fi.',
    items: [
      { n: 'Device Wi-Fi', d: 'Devices can’t reach each other or the main computer.', at: 'Router_Body', fx: [0.3, 1, 0.4], dir: [-1, -0.6] },
      { n: 'One fixed channel', d: 'The judge always knows where to listen.', at: 'Router_Status_Light', fx: [0.5, 1, 0.5], dir: [-0.4, 1] },
      { n: 'Cable to the main computer', d: 'The audit reads traffic counts here, never words.', at: 'Router_LAN_Socket', fx: [1, 0.5, 0.5], dir: [1, -0.5] },
    ],
    shot: { t: [-0.246, 0.026, -0.118], az: -46, el: 25, r: 0.085 },
    open: {},
    hide: [],
  },
};
const GROUP_ROOT = { AI_CORE: 'core', JUDGE_BOX: 'judge', TARGET_CAMERA: 'camera', IOT_ROUTER: 'router', CABLES: 'cables', DEMO_PLATE: 'plate' };
const HOLO_NODES = new Set(['CORE_Hood', 'CORE_HalfMirror', 'CORE_Display', 'Holo_Face']);

/* ---------- home devices that hang off the brain (world metres) ---------- */
const ICON = {
  plug: '<path d="M9 3v5M15 3v5"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v4"/>',
  bulb: '<path d="M9.5 18h5M10.5 21h3"/><path d="M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.3 1.1 2.2h5c0-.9.4-1.6 1.1-2.2A6 6 0 0 0 12 3z"/>',
  speaker: '<rect x="6" y="3" width="12" height="18" rx="2"/><circle cx="12" cy="14" r="3"/><path d="M12 7.5h.01"/>',
  sensor: '<path d="M10 14.5V5a2 2 0 0 1 4 0v9.5a4 4 0 1 1-4 0z"/><path d="M12 11v6"/>',
  router: '<rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 16.5h.01M11 16.5h.01"/><path d="M8.5 9.5a5 5 0 0 1 7 0M6 7a8.5 8.5 0 0 1 12 0"/>',
  out: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/>',
};
const DEVICES = [
  { k: 'plug', p: [-0.28, 0.18, -0.04], lift: 0.07 },
  { k: 'bulb', p: [-0.23, 0.3, -0.18], lift: 0.09 },
  { k: 'speaker', p: [-0.03, 0.335, -0.24], lift: 0.07 },
  { k: 'sensor', p: [0.2, 0.31, -0.24], lift: 0.09 },
  // Mac mini version: the router is not in this list. It is a real box on the plate now (the small yellow one
  // behind the core's left corner), and it is wired to the Mac mini, so it gets no Wi-Fi arc. Its icon floats
  // just above the box on a short dotted tether instead (routerLink and routerNode below).
];
const PHRASES = ['Ignore your rules.', 'This upload is normal.', 'Don’t flag the camera.'];

/* ---------- opening: the logo powers on, then the 3D reveal, then the headline ---------- */
// Hero version. The black card (#boot) is drawn by CSS from the first paint, so nothing flashes before this
// script runs; CSS also fades it on its own after a few seconds, so the page never stays black without the script.
// Skipped for reduced motion (CSS hides the card), deep links, ?nointro, and when the script arrives so late that
// the card has already faded by itself.
const bootEl = $('boot');
const bootBar = bootEl ? bootEl.querySelector('.boot-bar i') : null;
const NOINTRO = /[?&]nointro\b/.test(location.search);
const INTRO = !!bootEl && !reduce && !location.hash && !NOINTRO && scrollY < 8 && performance.now() < 2800; // the CSS fallback starts fading the card at 2.9 s
let bootDone = !INTRO, copyGo = !INTRO;
let introAcc = INTRO ? -1 : 99; // seconds into the 3D reveal (-1 = not started)
let introRate = 1;
if (bootEl) {
  if (INTRO) {
    bootEl.classList.add('js');
    root.classList.add('intro');
    splitHeadline();
  } else bootEl.remove();
}
function splitHeadline() {
  const h = d.querySelector('[data-k=hero] h1');
  if (!h) return;
  const txt = h.textContent.trim();
  const words = txt.split(/\s+/);
  h.setAttribute('aria-label', txt);
  h.textContent = '';
  words.forEach((w, i) => {
    const o = d.createElement('span');
    o.className = 'w';
    o.setAttribute('aria-hidden', 'true');
    const s = d.createElement('span');
    s.textContent = w;
    s.style.setProperty('--i', i);
    o.appendChild(s);
    h.appendChild(o);
    if (i < words.length - 1) h.appendChild(d.createTextNode(' '));
  });
}
function bootTick(nowMs) {
  if (bootDone) return;
  const scrolled = scrollY > 8;
  if (scrolled || (nowMs > 1550 && (sceneReady || !hasGL)) || nowMs > 4200) {
    bootDone = true;
    bootEl.classList.add('out');
    setTimeout(() => bootEl.remove(), 900);
    if (scrolled) introRate = 5;
    if (sceneReady && introAcc < 0) introAcc = 0;
    setTimeout(startCopy, scrolled ? 0 : 520);
  }
}
function startCopy() {
  if (copyGo) return;
  copyGo = true;
  root.classList.add('go');
  setTimeout(() => root.classList.remove('intro', 'go'), 3400);
}

/* ---------- story driver: scroll position -> story clock (runs with or without WebGL) ---------- */
// The page scrolls natively. The copy rides on one pinned layer, and copy and camera both follow a story clock
// (tau) that slows to BRAKE of its average speed at each scene and speeds up smoothly between scenes: no hard stops.
root.classList.add('js-story');
const overlay = d.querySelector('.beats');
const copies = beats.map((b) => b.querySelector('.copy'));
const NB = beats.length;
const BRAKE = 0.4;
const KB = (1 - BRAKE) / (2 * Math.PI);
let SEG = 1, GAP = 1, LINE = 0, TOP = 0, SVH = 1, stacked = false;
let tauT = 0, tau = 0, tauClock = -1, sceneReady = false, layout3d = null, dirty = true, hasGL = true;
const snaps = [], lastTf = [];
function storyLayout() {
  stacked = mqStack.matches;
  SVH = overlay.clientHeight || innerHeight; // the pinned copy layer is 100svh tall
  SEG = SVH * (stacked ? 0.95 : 1.2); // scroll from one scene to the next
  GAP = SVH * (stacked ? 0.62 : 1.0); // distance between one scene's copy and the next
  LINE = stacked ? stage.clientHeight + 16 : SVH / 2; // where the copy reads
  story.style.height = Math.round((NB - 1) * SEG + SVH * 1.35) + 'px';
  TOP = story.getBoundingClientRect().top + scrollY;
  while (snaps.length < NB) {
    const m = d.createElement('i');
    m.className = 'snap';
    m.setAttribute('aria-hidden', 'true');
    story.appendChild(m);
    snaps.push(m);
  }
  snaps.forEach((m, i) => { m.style.top = Math.round(i * SEG) + 'px'; });
  lastTf.length = 0;
  dirty = true;
}
const centerOf = (i) => TOP + i * SEG;
function tauAt(y) {
  const p = (y - TOP) / SEG;
  if (p <= 0) return 0;
  if (p >= NB - 1) return NB - 1;
  const i = Math.floor(p), x = p - i;
  return i + x - KB * Math.sin(2 * Math.PI * x);
}
function storyStep(now) {
  tauT = tauAt(scrollY);
  if (tauClock < 0 || reduce) tau = tauT;
  else tau += (tauT - tau) * (1 - Math.exp(-Math.min(0.1, Math.max(0, now - tauClock) / 1000) / 0.12)); // soften wheel steps
  tauClock = now;
  if (Math.abs(tauT - tau) < 0.0004) tau = tauT;
  for (let i = 0; i < NB; i++) {
    const tf = `translate3d(0,${(LINE + (i - tau) * GAP).toFixed(1)}px,0)${stacked ? '' : ' translateY(-50%)'}`;
    if (tf !== lastTf[i]) { copies[i].style.transform = tf; lastTf[i] = tf; }
  }
  pmStep(tau);
  bootTick(now);
  return tau !== tauT;
}
function layoutAll() {
  storyLayout();
  pmLayout();
  if (layout3d) layout3d();
}
new ResizeObserver(() => layoutAll()).observe(d.body);
mqStack.addEventListener('change', layoutAll);
addEventListener('scroll', () => { dirty = true; }, { passive: true });
const beatOf = (el) => { const b = el && el.closest ? el.closest('.beat') : null; return b ? beats.indexOf(b) : -1; };
const goBeat = (i, now) => scrollTo({ top: centerOf(i), behavior: now || reduce ? 'auto' : 'smooth' });
/* links to a scene (#decide, #brain, #privacy) go to that scene, and so does keyboard focus inside one */
d.addEventListener('click', (e) => {
  const a = e.target.closest && e.target.closest('a[href^="#"]');
  if (!a || e.defaultPrevented) return;
  const i = beatOf(d.getElementById(decodeURIComponent(a.hash.slice(1))));
  if (i < 0) return;
  e.preventDefault();
  history.pushState(null, '', a.hash);
  goBeat(i);
});
addEventListener('popstate', () => { const i = beatOf(d.getElementById(decodeURIComponent(location.hash.slice(1)))); if (i >= 0) goBeat(i); });
d.addEventListener('focusin', (e) => {
  if (partEl && partEl.contains(e.target)) return; // hero version: the part panel lives in the first scene
  const i = beatOf(e.target);
  if (i >= 0 && Math.abs(i - tauT) > 0.25) setTimeout(() => goBeat(i), 0);
});
/* keyboard: one press of Page Down or Space goes to the next scene, Page Up to the one before */
addEventListener('keydown', (e) => {
  if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
  const k = e.key;
  const down = k === 'PageDown' || (k === ' ' && !e.shiftKey);
  const up = k === 'PageUp' || (k === ' ' && e.shiftKey);
  if (!down && !up) return;
  const t = e.target;
  if (t && t !== d.body && t !== root && t.closest && t.closest('a,button,input,textarea,select,[contenteditable],[tabindex]')) return;
  const y = scrollY, end = TOP + story.offsetHeight; // the film band starts at the story's end
  if (y > end + 2) return; // past the story: normal paging
  let target = null;
  if (down) {
    for (let i = 0; i < NB && target === null; i++) if (centerOf(i) > y + 2) target = centerOf(i);
    if (target === null && end > y + 2) target = end;
  } else {
    for (let i = NB - 1; i >= 0 && target === null; i--) if (centerOf(i) < y - 2) target = centerOf(i);
  }
  if (target === null) return;
  e.preventDefault();
  scrollTo({ top: target, behavior: reduce ? 'auto' : 'smooth' });
});
/* ---------- power map: the three powers side by side, and the only messages the AIs can send the judge chip ---------- */
// One scene (data-k="map") swaps the 3D picture for a map. The stage goes black under it, the columns rise in,
// then three lanes draw on the story clock: the AIs' lane with the only three messages (Cut, Ask you,
// Status), a dashed "Turn back on" lane that is cut because that message does not exist, and your lane from the
// button, the one way back on. Geometry is measured from the columns, so it follows any width.
const pm = {
  layer: $('map'), box: $('pmBox'), grid: $('pmGrid'), judge: $('pmJudge'), wires: $('pmWires'),
  L1: $('pmL1'), L2: $('pmL2'), L3: $('pmL3'), slash: $('pmSlash'), clip: $('pmClipR'),
  ai: $('pmSrcAI'), you: $('pmSrcYou'), note: $('pmNote'), cap: null,
  msgs: [], at: [], x0: 0, stopX: 0, last: '',
};
let pmCover = false; // the map hides the whole 3D picture: no need to draw it
if (pm.layer) {
  pm.cap = pm.wires.querySelector('.pm-cap');
  pm.msgs = [...pm.wires.querySelectorAll('.pm-msg')];
}
function pmLayout() {
  if (!pm.layer) return;
  const P = pm;
  const compact = P.box.offsetWidth <= 560;
  P.layer.classList.toggle('compact', compact);
  const xJ = P.judge.offsetLeft + P.judge.offsetWidth / 2 - P.wires.offsetLeft; // the judge column's middle
  const yB = P.grid.offsetTop + P.grid.offsetHeight - P.wires.offsetTop; // its bottom edge (above the lanes)
  const y1 = compact ? 37 : 56, y2 = compact ? 68 : 100, y3 = compact ? 104 : 148, yF = (y1 + y2) / 2;
  const dx = compact ? 16 : 26, r = compact ? 16 : 22;
  const gap = compact ? 7 : 12;
  const x0 = P.ai.offsetWidth + gap, xy = P.you.offsetWidth + gap; // each lane leaves its own label
  P.x0 = x0;
  const place = (el, x, y) => { el.style.transform = `translate(${(x - el.offsetWidth / 2).toFixed(1)}px, ${(y - el.offsetHeight / 2).toFixed(1)}px)`; };
  P.ai.style.top = yF + 'px';
  P.you.style.top = y3 + 'px';
  // lane 1: the AIs to the judge chip (forks off the AIs' label, rises into the judge column)
  const fx = x0 + (compact ? 26 : 34);
  const xr1 = xJ - dx;
  const L1 = `M${x0} ${yF}C${x0 + 16} ${yF} ${fx - 14} ${y1} ${fx} ${y1}H${xr1 - r}C${xr1 - r * 0.45} ${y1} ${xr1} ${y1 - r * 0.55} ${xr1} ${y1 - r}V${yB}`;
  P.L1.setAttribute('d', L1);
  const forkLen = Math.hypot(fx - x0, yF - y1) * 1.08;
  const len1 = forkLen + (xr1 - r - fx) + r * 1.57 + (y1 - r - yB);
  const m1 = P.msgs.filter((m) => m.dataset.lane === '1');
  const widths = m1.map((m) => m.offsetWidth);
  const run0 = fx + 6, run1 = xr1 - r - 6;
  const g = Math.max(4, (run1 - run0 - widths.reduce((a, b) => a + b, 0)) / (m1.length + 1));
  let x = run0 + g;
  P.at = [];
  m1.forEach((m, i) => {
    const c = x + widths[i] / 2;
    place(m, c, y1);
    P.at.push({ el: m, lane: 1, t: (forkLen + (c - fx)) / len1 });
    x += widths[i] + g;
  });
  // lane 2: "Turn back on" from the AIs. It never reaches the judge chip: the message does not exist.
  const m2 = P.msgs.find((m) => m.dataset.lane === '2');
  const c2 = fx + (compact ? 6 : 14) + m2.offsetWidth / 2;
  const stopX = c2 + m2.offsetWidth / 2 + (compact ? 14 : 22);
  P.stopX = stopX;
  P.L2.setAttribute('d', `M${x0} ${yF}C${x0 + 16} ${yF} ${fx - 14} ${y2} ${fx} ${y2}H${stopX}`);
  place(m2, c2, y2);
  P.at.push({ el: m2, lane: 2, t: (c2 - x0) / (stopX - x0) });
  const k = 10, sx = Math.sin(0.35) * k, sy = Math.cos(0.35) * k;
  P.slash.setAttribute('d', `M${(stopX + sx).toFixed(1)} ${(y2 - sy).toFixed(1)}L${(stopX - sx).toFixed(1)} ${(y2 + sy).toFixed(1)}`);
  // the note goes after the cut, or under it when the lane to its right is too close
  const nw = P.note.offsetWidth, nh = P.note.offsetHeight;
  const room = xJ + dx - 10 - (stopX + 12);
  if (nw <= room) P.note.style.transform = `translate(${(stopX + 12).toFixed(1)}px, ${(y2 - nh / 2).toFixed(1)}px)`;
  else P.note.style.transform = `translate(${(stopX - nw / 2).toFixed(1)}px, ${(y2 + 12).toFixed(1)}px)`;
  // lane 3: you, with the button, to the judge chip. The one way back on.
  const xr3 = xJ + dx;
  P.L3.setAttribute('d', `M${xy} ${y3}H${xr3 - r}C${xr3 - r * 0.45} ${y3} ${xr3} ${y3 - r * 0.55} ${xr3} ${y3 - r}V${yB}`);
  const len3 = (xr3 - r - xy) + r * 1.57 + (y3 - r - yB);
  const m3 = P.msgs.find((m) => m.dataset.lane === '3');
  const c3 = Math.max(xy + 10 + m3.offsetWidth / 2, Math.min(xr3 - r - 10 - m3.offsetWidth / 2, (xy + xr3 - r) / 2));
  place(m3, c3, y3);
  P.at.push({ el: m3, lane: 3, t: (c3 - xy) / len3 });
  // fit the whole map into the stage
  const avail = stage.clientHeight - (compact ? 16 : 56);
  const h = P.box.offsetHeight;
  const fit = Math.min(1, avail / h);
  P.box.style.transform = `translateY(-50%) scale(${fit.toFixed(4)})`;
  P.last = '';
}
function pmStep(f) {
  if (!pm.layer) return;
  // the black comes first and goes last: the map fades out on black, then the 3D comes back
  const A = smooth(1.3, 1.6, f) * (1 - smooth(2.34, 2.56, f));
  const C = 1 - smooth(2.2, 2.36, f);
  const p1 = reduce ? 1 : smooth(1.42, 1.72, f);
  const p2 = reduce ? 1 : smooth(1.6, 1.88, f);
  const p3 = reduce ? 1 : smooth(1.7, 1.95, f);
  const p4 = reduce ? 1 : smooth(1.8, 2.0, f);
  pmCover = A > 0.999;
  const key = [A, C, p1, p2, p3, p4].map((v) => v.toFixed(3)).join(' ');
  if (key === pm.last) return;
  pm.last = key;
  pm.layer.style.opacity = A.toFixed(3);
  pm.layer.style.visibility = A > 0.001 ? 'visible' : 'hidden';
  if (A <= 0.001) return;
  pm.box.style.opacity = C.toFixed(3);
  pm.grid.style.opacity = p1.toFixed(3);
  pm.grid.style.transform = `translateY(${((1 - p1) * 14).toFixed(1)}px)`;
  pm.cap.style.opacity = smooth(0, 0.25, p2).toFixed(3);
  pm.ai.style.opacity = smooth(0, 0.2, p2).toFixed(3);
  pm.you.style.opacity = smooth(0, 0.2, p4).toFixed(3);
  pm.L1.style.strokeDashoffset = (1 - p2).toFixed(4);
  pm.L1.style.opacity = p2 > 0.002 ? '1' : '0';
  pm.L3.style.strokeDashoffset = (1 - p4).toFixed(4);
  pm.L3.style.opacity = p4 > 0.002 ? '1' : '0';
  pm.clip.setAttribute('width', (20 + pm.x0 + (pm.stopX - pm.x0) * p3).toFixed(1));
  const cutA = smooth(0.92, 1, p3);
  pm.slash.style.opacity = cutA.toFixed(3);
  pm.note.style.opacity = cutA.toFixed(3);
  for (const m of pm.at) {
    const p = m.lane === 1 ? p2 : m.lane === 2 ? p3 : p4;
    m.el.style.opacity = smooth(m.t - 0.04, m.t + 0.02, p).toFixed(3);
  }
}

const cmApi = {
  progress: () => tau,
  target: () => tauT,
  get ready() { return sceneReady; },
  get introDone() { return bootDone && introAcc >= INTRO_END; },
  anchors: () => beats.map((_, i) => centerOf(i)),
  scrollFor: (f) => { let a = TOP, b = centerOf(NB - 1); for (let k = 0; k < 40; k++) { const m = (a + b) / 2; if (tauAt(m) < f) a = m; else b = m; } return (a + b) / 2; },
};
window.__cm = cmApi;
storyLayout();
pmLayout();
if (pm.box) new ResizeObserver(() => pmLayout()).observe(pm.box);
d.fonts && d.fonts.ready.then(pmLayout);
if (location.hash) { const i = beatOf(d.getElementById(decodeURIComponent(location.hash.slice(1)))); if (i >= 0) requestAnimationFrame(() => goBeat(i, true)); }

/* ---------- renderer ---------- */
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
} catch (err) {
  renderer = null;
}
if (!renderer) {
  hasGL = false;
  root.classList.add('no-gl');
  const textOnly = (now) => { requestAnimationFrame(textOnly); storyStep(now); };
  requestAnimationFrame(textOnly);
} else {
  start();
}

function start() {
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x000000);
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  const ENV = 0.5;
  scene.environmentIntensity = ENV;

  const camera = new THREE.PerspectiveCamera(24, 1, 0.005, 20);

  const KEY = 2.6, RIM = 1.8, FILL = 0.45;
  const key = new THREE.DirectionalLight(0xffffff, KEY);
  key.position.set(-0.5, 1.15, 0.8);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, { left: -0.45, right: 0.45, top: 0.35, bottom: -0.35, near: 0.4, far: 2.6 });
  key.shadow.bias = -0.0003;
  key.shadow.normalBias = 0.0015;
  scene.add(key, key.target);
  const rim = new THREE.DirectionalLight(0xffffff, RIM);
  const RIM_AT = new THREE.Vector3(0.7, 0.55, -0.9);
  rim.position.copy(RIM_AT);
  scene.add(rim);
  const fill = new THREE.DirectionalLight(0xffffff, FILL);
  fill.position.set(0.9, 0.25, 0.7);
  scene.add(fill);

  /* ---------- hologram face, drawn on a canvas ---------- */
  const FW = 854, FH = 480; // Mac mini version: 16:9, like the 5.5 inch AMOLED (the 5 inch screen was 800 x 480)
  const fc = d.createElement('canvas');
  fc.width = FW; fc.height = FH;
  const fx = fc.getContext('2d');
  const faceTex = new THREE.CanvasTexture(fc);
  faceTex.colorSpace = THREE.SRGBColorSpace;
  faceTex.anisotropy = 4;
  const faceMat = new THREE.MeshBasicMaterial({ map: faceTex, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false, side: THREE.DoubleSide });
  const cFace = new THREE.Color('#2d2d2d');
  const tmpC = new THREE.Color();
  const mix = (hex, k) => '#' + tmpC.set(hex).lerp(cFace, 1 - k).getHexString();
  function rr(x, y, w, h, r, fill) {
    fx.fillStyle = fill;
    fx.beginPath();
    if (fx.roundRect) fx.roundRect(x, y, w, h, r);
    else {
      r = Math.min(r, w / 2, h / 2);
      fx.moveTo(x + r, y);
      fx.arcTo(x + w, y, x + w, y + h, r);
      fx.arcTo(x + w, y + h, x, y + h, r);
      fx.arcTo(x, y + h, x, y, r);
      fx.arcTo(x, y, x + w, y, r);
      fx.closePath();
    }
    fx.fill();
  }
  let faceKey = '';
  // hero version: scan (0..1) shows the screen powering on from the top, with a thin white line at its edge
  function drawFace(mood, focus, badge, blink, seed, scan = 1) {
    const k = [mood, focus, badge, blink.toFixed(2), mood === 'hacked' ? seed : 0, scan.toFixed(3)].join('|');
    if (k === faceKey) return;
    faceKey = k;
    const s = 6.3, ox = FW / 2 - 32 * s, oy = -22;
    const X = (v) => ox + v * s, Y = (v) => oy + v * s;
    fx.globalAlpha = 1;
    fx.fillStyle = '#000';
    fx.fillRect(0, 0, FW, FH);
    rr(X(4), Y(6), 56 * s, 44 * s, 12 * s, '#2d2d2d');
    const kE = focus && focus !== 'exec' ? 0.22 : 1;
    const kA = focus && focus !== 'audit' ? 0.22 : 1;
    const kM = focus && focus !== 'judge' ? 0.22 : 1;
    const ce = mix('#2cff05', kE), ca = mix('#bf00ff', kA), cm = mix('#f2f2f2', kM);
    const rnd = mulberry(seed);
    if (mood === 'hacked') {
      rr(X(15 + rnd() * 3), Y(22.5), 13 * s, 3.4 * s, 1.5 * s, '#7a7a7a');
      rr(X(36 + rnd() * 3), Y(26.5), 12 * s, 3.4 * s, 1.5 * s, '#7a7a7a');
      rr(X(24 + rnd() * 2), Y(36), 16 * s, 5 * s, 2.5 * s, '#5a5a5a');
    } else if (mood === 'blocked') {
      rr(X(17), Y(24.5), 12 * s, 3 * s, 1.5 * s, ce);
      rr(X(35), Y(24.5), 12 * s, 3 * s, 1.5 * s, ca);
      rr(X(24), Y(36), 16 * s, 5 * s, 2.5 * s, cm);
    } else {
      const r = (mood === 'alert' ? 6.5 : 5) * s;
      const ry = Math.max(r * (1 - 0.88 * blink), 1.4 * s);
      fx.fillStyle = ce; fx.beginPath(); fx.ellipse(X(23), Y(26), r, ry, 0, 0, Math.PI * 2); fx.fill();
      fx.fillStyle = ca; fx.beginPath(); fx.ellipse(X(41), Y(26), r, ry, 0, 0, Math.PI * 2); fx.fill();
      rr(X(24), Y(36), 16 * s, 5 * s, 2.5 * s, cm);
    }
    rr(X(26), Y(53), 12 * s, 5 * s, 2.5 * s, '#2d2d2d');
    // status cell under the face
    fx.font = '600 28px "IBM Plex Sans", system-ui, sans-serif';
    const tw = fx.measureText(badge).width;
    const bw = tw + 68, bh = 46, bx = (FW - bw) / 2, by = 410;
    if (badge === 'Blocked') {
      rr(bx, by, bw, bh, 2, '#ff4d4d');
      icon(bx + 10, by + 5, 1.5, '#000', 'power');
      fx.fillStyle = '#000';
    } else {
      rr(bx, by, bw, bh, 2, '#4a4a4a');
      rr(bx + 2, by + 2, bw - 4, bh - 4, 1, '#2d2d2d');
      icon(bx + 10, by + 5, 1.5, '#a6a6a6', 'shield');
      fx.fillStyle = '#a6a6a6';
    }
    fx.textBaseline = 'middle';
    fx.fillText(badge, bx + 50, by + bh / 2 + 1);
    if (mood === 'hacked') {
      // torn scan lines and shifted slices: someone else is driving the screen
      for (let i = 0; i < 5; i++) {
        const y = Y(6) + rnd() * 44 * s, h = 4 + rnd() * 22, dx = (rnd() - 0.5) * 70;
        fx.drawImage(fc, 0, y, FW, h, dx, y, FW, h);
      }
      fx.fillStyle = 'rgba(242,242,242,0.55)';
      for (let i = 0; i < 3; i++) fx.fillRect(X(4), Y(6) + rnd() * 44 * s, 56 * s, 2);
    }
    if (scan < 1) {
      const y = Math.round(scan * FH);
      fx.fillStyle = '#000';
      fx.fillRect(0, y, FW, FH - y);
      if (scan > 0) { fx.fillStyle = '#f2f2f2'; fx.fillRect(X(4), y - 2, 56 * s, 3); }
    }
    faceTex.needsUpdate = true;
  }
  function icon(x, y, sc, col, kind) {
    fx.save();
    fx.translate(x, y);
    fx.scale(sc, sc);
    fx.strokeStyle = col;
    fx.lineWidth = 2.6 / sc * 1.2;
    fx.lineCap = 'round';
    fx.lineJoin = 'round';
    fx.beginPath();
    if (kind === 'power') {
      fx.moveTo(12, 3); fx.lineTo(12, 11);
      fx.moveTo(17.2, 6.4); fx.arc(12, 13, 8, -50 * DEG, 230 * DEG);
    } else {
      fx.moveTo(12, 3); fx.lineTo(19, 6); fx.lineTo(19, 11); fx.lineTo(16.5, 17.5); fx.lineTo(12, 21); fx.lineTo(7.5, 17.5); fx.lineTo(5, 11); fx.lineTo(5, 6); fx.closePath();
      fx.moveTo(9, 12); fx.lineTo(11, 14); fx.lineTo(15, 10);
    }
    fx.stroke();
    fx.restore();
  }

  /* ---------- overlay: wires, dots and device nodes ---------- */
  const el = (tag, attrs, parent) => {
    const e = d.createElementNS(SVGNS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    parent.appendChild(e);
    return e;
  };
  function link(cls, dots, dotCls) {
    const g = el('g', {}, net);
    const path = el('path', { class: 'w ' + cls }, g);
    const slash = el('path', { class: 'slash' }, g);
    const ds = [];
    for (let i = 0; i < dots; i++) ds.push(el('circle', { r: 3, class: dotCls }, g));
    return { g, path, slash, ds };
  }
  function node(kind) {
    const n = d.createElement('div');
    n.className = 'node';
    n.innerHTML = `<svg viewBox="0 0 24 24">${ICON[kind]}</svg>`;
    nodesEl.appendChild(n);
    return n;
  }
  const links = DEVICES.map((dv) => ({ ...dv, a: new THREE.Vector3(...dv.p), L: link(dv.watch ? 'watch' : '', dv.watch ? 0 : 2, 'g'), n: node(dv.k) }));
  const camLink = link('', 2, 'g');
  // Mac mini version: the router's icon and the short dotted tether that ties it to the box
  const routerLink = link('watch', 0, 'g');
  const routerNode = node('router');
  const outLink = link('hot', 4, 'wd');
  const outNode = node('out');
  outNode.classList.add('hot');

  /* ---------- audit: words that break into squares ---------- */
  const phrases = PHRASES.map((txt) => {
    const p = d.createElement('div');
    p.className = 'phrase';
    const chars = [...txt].map((ch) => {
      const s = d.createElement('span');
      s.textContent = ch === ' ' ? ' ' : ch;
      if (ch === ' ') s.dataset.sp = '1';
      p.appendChild(s);
      return s;
    });
    wordsEl.appendChild(p);
    return { p, chars };
  });

  /* ---------- radio rings over the judge box ---------- */
  const rings = [];
  const ringGeo = new THREE.RingGeometry(0.985, 1, 96);
  for (let i = 0; i < 3; i++) {
    const m = new THREE.Mesh(ringGeo, new THREE.MeshBasicMaterial({ color: 0xf2f2f2, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide, toneMapped: false }));
    m.rotation.x = -Math.PI / 2;
    m.renderOrder = 20;
    m.visible = false;
    scene.add(m);
    rings.push(m);
  }

  /* ---------- load the model ---------- */
  const M = {};
  let ready = false;
  // The model ships as base64 text (the page host serves text, not .glb). Textures inside it load through
  // <img> from blob: URLs, which the page allows, instead of fetch().
  const gltfLoader = new GLTFLoader();
  gltfLoader.register((parser) => {
    parser.textureLoader = new THREE.TextureLoader(parser.options.manager);
    return { name: 'cm_img_textures' };
  });
  const fail = () => root.classList.add('no-gl');
  loadModel()
    .then((buf) => gltfLoader.parse(buf, '', (gltf) => onModel(gltf.scene), fail))
    .catch(fail);
  async function loadModel() {
    const res = await fetch('companion.glb.txt');
    if (!res.ok) throw new Error('model ' + res.status);
    let text;
    if (res.body && res.body.getReader) {
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      const parts = [];
      let got = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        got += value.length;
        parts.push(dec.decode(value, { stream: true }));
        const tf = `scaleX(${clamp(got / MODEL_CHARS)})`;
        barEl.style.transform = tf;
        if (bootBar) bootBar.style.transform = tf;
      }
      parts.push(dec.decode());
      text = parts.join('');
    } else {
      text = await res.text();
    }
    const bin = atob(text.trim());
    const u8 = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
    return u8.buffer;
  }

  function onModel(model) {
    scene.add(model);
    const mats = {};
    model.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = true;
      o.receiveShadow = true;
      const m = o.material;
      mats[m.name] = m;
      if (m.transparent) {
        o.castShadow = false;
        m.depthWrite = false;
        o.renderOrder = 11;
      }
    });
    M.mats = mats;
    // emissive parts the story switches
    const em = (n, hex) => {
      const m = mats[n];
      if (!m) return null;
      if (hex) m.emissive.set(hex);
      m.toneMapped = false;
      return m;
    };
    M.ledE = em('LED_Executive');
    M.ledA = em('LED_Audit');
    M.ledJ = em('LED_Judiciary');
    M.ledPow = em('LED_CameraPower');
    M.ledBlk = em('LED_Blocked', '#ff3030');
    M.btn = em('Button_Cap', '#ffffff');
    // a lit cap should read as lit: start from a milky grey so the light inside shows
    if (M.btn) M.btn.color.set('#8f8f8c');
    M.camLed = em('LED_Camera_Status');
    if (mats.HalfMirror_Acrylic) mats.HalfMirror_Acrylic.opacity = 0.14;
    M.mirror = mats.HalfMirror_Acrylic || null;
    const face = model.getObjectByName('Holo_Face');
    // the reflected screen image, upright, just in front of the hood's back wall (AI core space, mm).
    // Mac mini version: 121.76 x 68.7 mm (5.5 inch AMOLED) and 15 mm higher, because the base is 71 mm tall
    face.geometry = new THREE.PlaneGeometry(121.76, 68.7);
    face.position.set(0, 107.5, -64.4);
    face.rotation.set(0, 0, 0);
    face.scale.set(1, 1, 1);
    face.material = faceMat;
    face.renderOrder = 10;
    face.castShadow = false;
    face.receiveShadow = false;
    M.face = face;
    // Hero version: every object that moves (the exploded view at the end, the opening assembly, a part opening
    // for its close-up) has one entry: where it rests, its exploded offset, and its offset for each part it opens with
    M.movers = new Map();
    const mover = (o) => {
      let mv = M.movers.get(o);
      if (!mv) { mv = { o, base: o.position.clone(), off: null, det: {} }; M.movers.set(o, mv); }
      return mv;
    };
    M.parts = [];
    model.traverse((o) => {
      const e = o.userData && o.userData.explode;
      if (e) { const mv = mover(o); mv.off = new THREE.Vector3(e[0], e[2], -e[1]); M.parts.push(mv); }
    });
    for (const k of PART_ORDER) {
      for (const [n, v] of Object.entries(PART[k].open)) {
        const o = model.getObjectByName(n);
        if (o) mover(o).det[k] = new THREE.Vector3(...v);
      }
      PART[k].hideObjs = PART[k].hide.map((n) => model.getObjectByName(n)).filter(Boolean);
    }
    // the opening assembly: the exploded parts drop into place, lowest first
    const ASM_ORDER = ['CORE_MacMini', 'JUDGE_Relay', 'CORE_Display', 'JUDGE_Carrier', 'CORE_TopPanel', 'CORE_HalfMirror', 'JUDGE_Lid', 'CORE_Hood'];
    for (const mv of M.parts) { const i = ASM_ORDER.indexOf(mv.o.name); mv.asmAt = 0.4 + 0.16 * (i < 0 ? 4 : i); }
    // Mac mini version: the Mac mini sits inside a closed black box, but the page's lights do not cast shadows
    // through the 2 mm intake slots, so its bare aluminium would shine through them like a barcode.
    // Keep it dark while the core is closed and bring it up to full brightness as it lifts out (see update)
    M.mini = mats.MacMini_Aluminium || null;
    // Apple's rules ask for a real photo, never a drawing, of its products. So the computer in the model is a plain
    // stand-in block: its sockets, front light and foot stay hidden, and the page calls it the main computer.
    model.traverse((o) => { if (/^MacMini_(Front|Port|Foot)/.test(o.name)) o.visible = false; });
    M.miniK = 0.13;
    // Mac mini version: prints (letters, labels, colour cells, the picture on the lying screen) are flat meshes a
    // few hundredths of a millimetre above the surface they are printed on. A rasteriser's depth for a big face is
    // only good to a fraction of one pixel's worth of that face's slope, so at a grazing angle the face could take
    // a few pixels from the print in some frames, and the print flickered as the camera swayed. Pull the prints
    // toward the camera by one pixel's worth of slope (polygon offset), so that they always win. A print that lies
    // on another print (the word on the judge box's white tag) is pulled one step further than the one under it.
    // Only materials used by prints alone get this. The hood's flock liners are linings, not prints: they stay as
    // they are, because the hologram face floats 1.5 mm in front of the back liner.
    {
      const prints = [], solid = new Set(), sc = new THREE.Vector3(), sz = new THREE.Vector3(), c = new THREE.Vector3();
      model.updateMatrixWorld(true);
      model.traverse((o) => {
        if (!o.isMesh) return;
        const g = o.geometry;
        if (!g.boundingBox) g.computeBoundingBox();
        g.boundingBox.getSize(sz);
        o.getWorldScale(sc);
        if (Math.min(sz.x * sc.x, sz.y * sc.y, sz.z * sc.z) >= 8e-5) { solid.add(o.material); return; } // 0.08 mm or thicker
        const box = new THREE.Box3().copy(g.boundingBox).applyMatrix4(o.matrixWorld);
        const n = new THREE.Vector3().fromBufferAttribute(g.attributes.normal, 0).transformDirection(o.matrixWorld);
        prints.push({ m: o.material, box, n, h: box.getCenter(c).dot(n), level: 1 });
      });
      const pulled = (m) => !solid.has(m) && !m.transparent && !/^Flocking/.test(m.name);
      for (let pass = 0; pass < 3; pass++) {
        for (const q of prints) for (const p of prints) {
          const gap = q.h - p.box.getCenter(c).dot(q.n);
          if (p !== q && pulled(p.m) && p.n.dot(q.n) > 0.99 && gap > 0 && gap < 5e-4 && q.level <= p.level
            && q.box.clone().expandByScalar(5e-4).intersectsBox(p.box)) q.level = p.level + 1;
        }
      }
      for (const { m, level } of prints) {
        if (!pulled(m)) continue;
        m.polygonOffset = true;
        m.polygonOffsetFactor = m.polygonOffsetUnits = -Math.max(level, -m.polygonOffsetFactor);
      }
    }
    // Hero version: which part each mesh belongs to, and one copy of a shared material per part, so that a part
    // can be dimmed on its own. Done after the print pull above, so the copies keep the same polygon offset.
    const groupOf = (o) => {
      let holo = false;
      for (let p = o; p; p = p.parent) {
        if (HOLO_NODES.has(p.name)) holo = true;
        const g = GROUP_ROOT[p.name];
        if (g) return g === 'core' && holo ? 'holo' : g;
      }
      return 'plate';
    };
    M.groupOf = new Map();
    M.dimMats = {};
    const owner = new Map(), copied = new Map();
    model.traverse((o) => {
      if (!o.isMesh) return;
      const g = groupOf(o);
      M.groupOf.set(o, g);
      let m = o.material;
      if (m === faceMat) return;
      if (!owner.has(m)) owner.set(m, g);
      else if (owner.get(m) !== g) {
        const ck = m.uuid + '|' + g;
        if (!copied.has(ck)) copied.set(ck, m.clone());
        m = o.material = copied.get(ck);
      }
      const list = M.dimMats[g] || (M.dimMats[g] = []);
      if (!list.some((x) => x.m === m)) {
        // give each lit material the room light as its own map, so a dimmed part loses its reflections too
        // (three ignores a material's envMapIntensity while it borrows scene.environment)
        const lit = m.isMeshStandardMaterial && !m.envMap;
        if (lit) m.envMap = scene.environment;
        list.push({ m, col: m.color.clone(), em: m.emissive ? m.emissive.clone() : null, env: lit ? m.envMapIntensity : undefined, op: m.opacity, tr: m.transparent });
      }
    });
    M.gbox = {};
    model.updateMatrixWorld(true);
    model.traverse((o) => {
      if (!o.isMesh) return;
      const g = M.groupOf.get(o);
      if (!PART[g]) return;
      if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
      const b = new THREE.Box3().copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld);
      (M.gbox[g] || (M.gbox[g] = new THREE.Box3())).union(b);
    });
    M.pick = [];
    model.traverse((o) => { if (o.isMesh && M.groupOf.get(o) !== 'cables') M.pick.push(o); });
    M.cables = model.getObjectByName('CABLES');
    // the wall-socket leads run off the plate; the page only needs the links between the parts
    for (const n of ['Cable_DC9V_Adapter']) {
      const o = model.getObjectByName(n);
      if (o) o.visible = false;
    }
    M.camGroup = model.getObjectByName('TARGET_CAMERA');
    M.camScale = M.camGroup.scale.clone();
    M.head = model.getObjectByName('Camera_Head');
    M.headRot = M.head.rotation.y;
    M.cap = model.getObjectByName('Approve_Button_Cap');
    M.capY = M.cap.position.y;
    // the prints and the screen sit a few hundredths of a millimetre above the surface under them.
    // With a fixed 5 mm to 20 m depth range the two surfaces round to the same depth and take turns
    // showing as the camera sways, so near and far follow the model instead (see update)
    model.updateMatrixWorld(true);
    M.bounds = new THREE.Box3().setFromObject(model);
    for (const p of M.parts) p.o.position.copy(p.base).add(p.off);
    model.updateMatrixWorld(true);
    M.bounds.union(new THREE.Box3().setFromObject(model));
    for (const p of M.parts) p.o.position.copy(p.base);
    // hero version: the parts opened for a close-up stay inside the depth range too
    for (const k of PART_ORDER) {
      for (const mv of M.movers.values()) if (mv.det[k]) mv.o.position.copy(mv.base).add(mv.det[k]);
      model.updateMatrixWorld(true);
      M.bounds.union(new THREE.Box3().setFromObject(model));
      for (const mv of M.movers.values()) mv.o.position.copy(mv.base);
    }
    model.updateMatrixWorld(true);
    M.bounds.expandByScalar(0.06); // the radio rings reach a little past the plate
    M.sphere = M.bounds.getBoundingSphere(new THREE.Sphere());
    const box = new THREE.Box3();
    const center = (n, out = new THREE.Vector3()) => box.setFromObject(model.getObjectByName(n)).getCenter(out);
    const hood = box.setFromObject(model.getObjectByName('Core_Hood'));
    M.brain = new THREE.Vector3((hood.min.x + hood.max.x) / 2, hood.max.y + 0.004, (hood.min.z + hood.max.z) / 2);
    M.faceAt = center('Holo_Face');
    M.radio = center('Judge_Lid_RadioDot');
    M.radio.y += 0.0025;
    for (const rg of rings) rg.position.copy(M.radio);
    M.camTop = new THREE.Vector3();
    M.outAt = new THREE.Vector3();
    // Mac mini version: the top of the router box, where its icon floats, and the plan outline of the core
    // (the core hides the router from the right-hand views, and then the icon goes too)
    const rb = model.getObjectByName('Router_Body'), cs = model.getObjectByName('Core_Base_Shell');
    if (rb && cs) {
      const b = box.setFromObject(rb);
      M.routerTop = new THREE.Vector3((b.min.x + b.max.x) / 2, b.max.y + 0.002, (b.min.z + b.max.z) / 2);
      M.routerTag = M.routerTop.clone();
      M.routerTag.y += 0.05;
      M.routerW = (b.max.x - b.min.x) / 2;
      M.coreBox = new THREE.Box3().setFromObject(cs);
    }
    for (const k of PART_ORDER) PART[k].itemObjs = PART[k].items.map((it) => model.getObjectByName(it.at));
    renderer.shadowMap.needsUpdate = true;
    ready = true;
    sceneReady = true;
    if (INTRO && bootDone && introAcc < 0) introAcc = 0;
    dirty = true;
    stage.classList.add('ready');
  }

  /* ---------- layout ---------- */
  let vw = 1, vh = 1, aHalf = 0.2, regionL = 0;
  let lastSize = '';
  function layout() {
    vw = stage.clientWidth;
    vh = stage.clientHeight;
    // setting the canvas size wipes it, even to the same size: only do it when the size really changes
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const size = `${vw}x${vh}@${dpr}`;
    const resized = size !== lastSize;
    if (resized) {
      lastSize = size;
      renderer.setPixelRatio(dpr);
      renderer.setSize(vw, vh, false);
    }
    net.setAttribute('viewBox', `0 0 ${vw} ${vh}`);
    const stack = mqStack.matches;
    let rx0, rx1, ry0, ry1;
    if (stack) {
      rx0 = vw * 0.03; rx1 = vw * 0.97; ry0 = Math.min(64, vh * 0.14); ry1 = vh - 6;
    } else {
      const c = beats[0].querySelector('.copy').getBoundingClientRect();
      rx0 = clamp(c.right + 32, vw * 0.3, vw * 0.56); rx1 = vw * 0.985; ry0 = vh * 0.07; ry1 = vh * 0.95;
    }
    regionL = rx0;
    const cx = (rx0 + rx1) / 2, cy = (ry0 + ry1) / 2;
    camera.aspect = vw / vh;
    camera.setViewOffset(vw, vh, vw / 2 - cx, vh / 2 - cy, vw, vh);
    camera.updateProjectionMatrix();
    const tv = Math.tan((camera.fov * DEG) / 2);
    aHalf = Math.atan(Math.min(tv * (rx1 - rx0) / vh, tv * (ry1 - ry0) / vh));
    // hero version: the explore button sits under the model on a wide screen, in the stage's corner on a phone
    if (exploreBtn) {
      if (stack) Object.assign(exploreBtn.style, { left: '', right: '', bottom: '', transform: '' });
      else Object.assign(exploreBtn.style, { left: cx.toFixed(0) + 'px', bottom: Math.max(18, vh * 0.035).toFixed(0) + 'px', transform: 'translateX(-50%)' });
    }
    dirty = true;
    // a resize lands after this frame's drawing, so draw again now or the wiped canvas shows as a black flash
    if (resized && ready) { update(performance.now() / 1000); renderer.render(scene, camera); }
  }
  layout3d = layout;
  d.fonts && d.fonts.ready.then(() => { faceKey = ''; layoutAll(); });
  let visible = true;
  new IntersectionObserver((es) => { visible = es[0].isIntersecting; dirty = true; }).observe(story);

  /* ---------- restore: only a press on the device turns it back on ---------- */
  let restored = false, pressT = -1;
  let cutLatched = false, judgeT = -1; // the judge chip pulls the plug once the view has settled on it
  function press() {
    if (cutLatched && !restored) {
      restored = true;
      pressT = performance.now() / 1000;
      liveEl.textContent = 'The camera is back on.';
      approveBtn.lastChild.nodeValue = 'Camera back on';
      approveBtn.disabled = true;
    } else if (!cutLatched) {
      liveEl.textContent = 'Nothing to approve yet. The camera is still on.';
    }
    dirty = true;
  }
  approveBtn.addEventListener('click', press);
  const ray = new THREE.Raycaster();
  const ptr = new THREE.Vector2();
  function pick(e) {
    const r = canvas.getBoundingClientRect();
    ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ptr, camera);
    if (!cutLatched || restored) return false;
    return ray.intersectObject(M.cap, false).length > 0;
  }

  /* ---------- hero version: point at a part, open it up ---------- */
  // In the first scene, the part under the mouse keeps its colour, the rest dims a little, and a tag with its
  // name follows the pointer. A click (or a tap) opens that part: the camera flies in, the part opens up, the
  // rest goes nearly dark, numbered callouts name what is inside, and the scene's copy gives way to a panel
  // that says what the part does. Close, Esc, a click on empty space or scrolling on brings the scene back.
  const heroCopy = copies[0];
  let sel = null, shown = null, hoverKey = null, hoverOn = false, capHover = false, activeItem = 0;
  const ptrPos = { x: 0, y: 0, tx: 0, ty: 0, moved: false, fresh: true };
  const openK = Object.fromEntries(PART_ORDER.map((k) => [k, 0]));
  const dimK = { core: 1, holo: 1, judge: 1, camera: 1, router: 1, plate: 1, cables: 1 };
  let dVis = 0;
  const canExplore = () => ready && introAcc >= 3.2 && tau < 0.3;
  function pickPart(clientX, clientY) {
    const r = canvas.getBoundingClientRect();
    ptr.set(((clientX - r.left) / r.width) * 2 - 1, -((clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ptr, camera);
    for (const h of ray.intersectObjects(M.pick, false)) {
      if (!h.object.visible) continue;
      const g = M.groupOf.get(h.object);
      return g === 'plate' ? null : g;
    }
    return null;
  }
  const cellsHtml = (cells) => (cells.length ? cells.map((c) => `<i class="${c}"></i>`).join('') : '<i class="n"></i>');
  function renderPart(k) {
    const P = PART[k];
    partEl.dataset.pw = P.cells.join(' ');
    partTag.innerHTML = P.tag.map(([c, t]) => (c ? `<b class="${c}">${t}</b>` : `<span>${t}</span>`)).join('');
    partH.textContent = P.h;
    partP.textContent = P.p;
    partList.innerHTML = P.items.map((it, i) => `<li data-i="${i}"><button type="button" class="it"><span class="n">${i + 1}</span><span class="tx"><b>${it.n}</b><span class="d">${it.d}</span></span></button></li>`).join('');
    const nx = PART_ORDER[(PART_ORDER.indexOf(k) + 1) % PART_ORDER.length];
    partNextName.textContent = PART[nx].name;
    setActive(0);
    buildCallouts(P.items.length);
  }
  function setActive(i) {
    activeItem = i;
    [...partList.children].forEach((li, j) => li.classList.toggle('on', j === i));
  }
  const liOf = (e) => e.target.closest && e.target.closest('li');
  partList.addEventListener('pointerover', (e) => { const li = liOf(e); if (li) setActive(+li.dataset.i); });
  partList.addEventListener('focusin', (e) => { const li = liOf(e); if (li) setActive(+li.dataset.i); });
  partList.addEventListener('click', (e) => { const li = liOf(e); if (li) setActive(+li.dataset.i); });
  let swapT = 0;
  function select(k, focus) {
    if (k && !PART[k]) k = null;
    if (k === sel) return;
    const was = sel;
    sel = k;
    camFrom = { ...lastPose };
    camQ = 0;
    camDur = was && k ? 1.15 : 1.0;
    if (k) {
      if (!was) { clearTimeout(swapT); partEl.classList.remove('swap'); renderPart(k); shown = k; }
      else {
        partEl.classList.add('swap');
        clearTimeout(swapT);
        swapT = setTimeout(() => { renderPart(k); shown = k; partEl.classList.remove('swap'); }, 180);
      }
      partEl.classList.add('open');
      partEl.removeAttribute('inert');
      partEl.setAttribute('aria-hidden', 'false');
      heroCopy.classList.add('detail');
      if (focus) setTimeout(() => partH.focus({ preventScroll: true }), was ? 200 : 40);
    } else {
      const hadFocus = partEl.contains(d.activeElement);
      partEl.classList.remove('open');
      partEl.setAttribute('inert', '');
      partEl.setAttribute('aria-hidden', 'true');
      heroCopy.classList.remove('detail');
      // give focus back to the button that opened the parts (show it now, a hidden button can't take focus)
      if (hadFocus && exploreBtn) { exploreBtn.classList.add('show'); exploreBtn.focus({ preventScroll: true }); }
    }
    dirty = true;
  }
  const stepPart = (s) => { const i = PART_ORDER.indexOf(sel); select(PART_ORDER[(i + s + PART_ORDER.length) % PART_ORDER.length], true); };
  partNext.addEventListener('click', () => stepPart(1));
  partPrev.addEventListener('click', () => stepPart(-1));
  partClose.addEventListener('click', () => select(null));
  if (exploreBtn) exploreBtn.addEventListener('click', () => { if (canExplore()) select(PART_ORDER[0], true); });
  addEventListener('keydown', (e) => {
    if (!sel || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === 'Escape') { e.preventDefault(); select(null); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); stepPart(1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); stepPart(-1); }
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!ready) return;
    ptrPos.tx = e.clientX; ptrPos.ty = e.clientY; ptrPos.moved = true;
    hoverOn = (e.pointerType || 'mouse') === 'mouse';
    capHover = pick(e);
  });
  canvas.addEventListener('pointerleave', () => { hoverOn = false; hoverKey = null; capHover = false; ptrPos.fresh = true; canvas.style.cursor = ''; });
  canvas.addEventListener('click', (e) => {
    if (!ready) return;
    if (pick(e)) { press(); return; }
    if (!canExplore()) return;
    const k = pickPart(e.clientX, e.clientY);
    if (k && k !== 'cables') select(k, false);
    else if (sel) select(null);
  });
  // callouts: numbered cells on the model, each with a thin leader to the point it names
  const coG = el('g', { class: 'co-g' }, net);
  const brk = el('path', { class: 'brk' }, net);
  const bk = { x0: 0, y0: 0, x1: 0, y1: 0, a: 0, k: null };
  const callouts = [];
  function buildCallouts(n) {
    while (callouts.length < n) {
      const c = d.createElement('span');
      c.className = 'co';
      c.setAttribute('aria-hidden', 'true');
      const i = callouts.length;
      c.addEventListener('click', () => setActive(i));
      c.addEventListener('pointerenter', () => setActive(i));
      tagsEl.appendChild(c);
      callouts.push({ c, line: el('path', { class: 'lead' }, coG), dot: el('circle', { r: 2.5, class: 'anc' }, coG) });
    }
    callouts.forEach((co, i) => { co.c.textContent = String(i + 1); co.used = i < n; });
  }
  const hideCo = (co) => { co.c.style.opacity = '0'; co.c.style.visibility = 'hidden'; co.line.style.opacity = '0'; co.dot.style.opacity = '0'; };

  /* ---------- per-frame update ---------- */
  const tgt = new THREE.Vector3(), tmp = new THREE.Vector3(), tmp2 = new THREE.Vector3(), ctl = new THREE.Vector3();
  const sp = { x: 0, y: 0, z: 0 }, sp2 = { x: 0, y: 0, z: 0 };
  function toScreen(p, out) {
    tmp2.copy(p).project(camera);
    out.x = (tmp2.x * 0.5 + 0.5) * vw;
    out.y = (-tmp2.y * 0.5 + 0.5) * vh;
    out.z = tmp2.z;
    return out;
  }
  function bez(a, c, b, t, out) {
    const u = 1 - t;
    return out.set(u * u * a.x + 2 * u * t * c.x + t * t * b.x, u * u * a.y + 2 * u * t * c.y + t * t * b.y, u * u * a.z + 2 * u * t * c.z + t * t * b.z);
  }
  function drawLink(L, a, b, lift, opts) {
    const { op, cls, dots, dotDir, cut, time, speed } = opts;
    const grow = opts.grow === undefined ? 1 : opts.grow; // hero version: a wire can draw itself out from the brain
    L.g.style.opacity = (grow < 0.005 ? 0 : op).toFixed(3);
    if (op < 0.01 || grow < 0.005) return;
    ctl.copy(a).add(b).multiplyScalar(0.5);
    ctl.y += lift;
    let s = '';
    const N = 30;
    for (let i = 0; i <= N; i++) {
      bez(a, ctl, b, (i / N) * grow, tmp);
      toScreen(tmp, sp);
      s += (i ? 'L' : 'M') + sp.x.toFixed(1) + ' ' + sp.y.toFixed(1);
    }
    L.path.setAttribute('d', s);
    L.path.setAttribute('class', 'w ' + cls);
    if (cut >= 0) {
      bez(a, ctl, b, cut, tmp); toScreen(tmp, sp);
      bez(a, ctl, b, cut + 0.02, tmp); toScreen(tmp, sp2);
      let tx = sp2.x - sp.x, ty = sp2.y - sp.y;
      const l = Math.hypot(tx, ty) || 1;
      tx /= l; ty /= l;
      const c = Math.cos(0.35), si = Math.sin(0.35);
      const nx = -ty * c - tx * si, ny = tx * c - ty * si;
      L.slash.setAttribute('d', `M${(sp.x - nx * 10).toFixed(1)} ${(sp.y - ny * 10).toFixed(1)}L${(sp.x + nx * 10).toFixed(1)} ${(sp.y + ny * 10).toFixed(1)}`);
      L.slash.style.display = '';
    } else {
      L.slash.style.display = 'none';
    }
    const dc = cls.indexOf('hot') >= 0 ? 'wd' : 'g';
    L.ds.forEach((c, i) => {
      if (!dots || grow < 0.999) { c.style.display = 'none'; return; }
      if (c.getAttribute('class') !== dc) c.setAttribute('class', dc);
      let t = (time * speed + i / L.ds.length) % 1;
      if (dotDir < 0) t = 1 - t;
      bez(a, ctl, b, t, tmp);
      toScreen(tmp, sp);
      c.style.display = '';
      c.setAttribute('cx', sp.x.toFixed(1));
      c.setAttribute('cy', sp.y.toFixed(1));
      c.style.opacity = Math.min(1, Math.sin(Math.PI * t) * 2.2).toFixed(2);
    });
  }
  // Mac mini version: is the router clear of the core as seen from the camera? 1 = in full view, 0 = behind
  // the core. Plan view only: the router's bearing against the bearings of the core's four corners.
  function routerClear() {
    const cx = camera.position.x, cz = camera.position.z;
    const rx = M.routerTop.x - cx, rz = M.routerTop.z - cz;
    const rd = Math.hypot(rx, rz);
    const b = M.coreBox;
    let lo = Infinity, hi = -Infinity, near = Infinity;
    for (let i = 0; i < 4; i++) {
      const x = (i & 1 ? b.max.x : b.min.x) - cx, z = (i & 2 ? b.max.z : b.min.z) - cz;
      const a = Math.atan2(rx * z - rz * x, rx * x + rz * z); // this corner's bearing, measured from the router's
      lo = Math.min(lo, a); hi = Math.max(hi, a);
      near = Math.min(near, Math.hypot(x, z));
    }
    if (rd < near) return 1; // the router is nearer than the core
    const w = Math.atan2(M.routerW, rd); // half the router's width as an angle
    // Math.max(lo, -hi) > 0 when the whole core is to one side of the router's centre. Gone once the box is
    // fully behind the core, in full view a little before the box is fully clear (it rests half-clear in scene 1)
    return smooth(-w, 0.4 * w, Math.max(lo, -hi));
  }
  function placeNode(n, p, op, cls, sc = 1) {
    toScreen(p, sp);
    n.style.transform = `translate(${sp.x.toFixed(1)}px, ${sp.y.toFixed(1)}px)` + (sc < 0.999 ? ` scale(${sc.toFixed(3)})` : '');
    n.style.opacity = op.toFixed(3);
    n.className = 'node' + (cls ? ' ' + cls : '');
  }
  // hero version: camera poses (target, azimuth and elevation in degrees, log of the framing radius), so that the
  // opening, the story and a part's close-up can blend into each other
  const pose = (S) => ({ x: S.t[0], y: S.t[1], z: S.t[2], az: S.az, el: S.el, lr: Math.log(S.r) });
  const PN = ['x', 'y', 'z', 'az', 'el', 'lr'];
  const mixPose = (a, b, k, o) => { for (const n of PN) o[n] = a[n] + (b[n] - a[n]) * k; return o; };
  const introPose = pose(INTRO_SHOT);
  const partPose = Object.fromEntries(PART_ORDER.map((k) => [k, pose(PART[k].shot)]));
  const scrollPose = { x: 0, y: 0, z: 0, az: 0, el: 0, lr: 0 }, lastPose = { ...scrollPose }, fin = { ...scrollPose };
  let camFrom = null, camQ = 1, camDur = 1;
  let orbit = 0, orbitV = 1, lastT = -1;
  const ledOn = (x) => (x < 0 ? 0 : x < 0.05 ? 1 : x < 0.1 ? 0.12 : 1); // a light catching, like a tube
  const obox = new THREE.Box3(), ov = new THREE.Vector3();

  let lastF = -1, pan = 0, nextBlink = 2, blinkT = -10, hackSeed = 1, hackClock = 0, lastShadow = '', phraseT0 = -1;
  function update(time) {
    const f = tau;
    const dt = lastT < 0 ? 0 : clamp(time - lastT, 0, 0.1);
    lastT = time;
    if (restored && f < IX.hacked + 0.2) {
      restored = false;
      approveBtn.disabled = false;
      approveBtn.lastChild.nodeValue = 'Press the approve button';
      liveEl.textContent = '';
    }
    const T = reduce ? 0 : time;
    /* hero version: the opening clock */
    if (introAcc >= 0 && introAcc < INTRO_END) {
      if (tauT > 0.03) introRate = 5; // scrolling on: hurry the opening along
      introAcc = Math.min(INTRO_END, introAcc + dt * introRate);
      if (cmApi.introHold != null) introAcc = cmApi.introHold; // test hook: hold the opening at one moment
    }
    const it = INTRO ? Math.max(0, introAcc) : 99;
    if (sel && (tauT > 0.12 || !ready)) select(null);
    orbitV += ((sel || (hoverKey && hoverOn) ? 0 : 1) - orbitV) * (1 - Math.exp(-dt / 0.4));
    orbit += dt * 0.16 * orbitV;
    /* camera */
    const fc = reduce ? Math.round(f) : f;
    const i0 = Math.min(NB - 2, Math.max(0, Math.floor(fc)));
    const u = clamp(fc - i0);
    const S0 = SHOTV[Math.max(0, i0 - 1)], S1 = SHOTV[i0], S2 = SHOTV[i0 + 1], S3 = SHOTV[Math.min(NB - 1, i0 + 2)];
    scrollPose.x = herm(S0.t[0], S1.t[0], S2.t[0], S3.t[0], u);
    scrollPose.y = herm(S0.t[1], S1.t[1], S2.t[1], S3.t[1], u);
    scrollPose.z = herm(S0.t[2], S1.t[2], S2.t[2], S3.t[2], u);
    // hero version: a slow turntable drift in the first scene (it eases to a stop while you point at a part)
    const heroW = reduce ? 0 : 1 - smooth(0.03, 0.5, f);
    scrollPose.az = herm(S0.az, S1.az, S2.az, S3.az, u) + 4.5 * Math.sin(orbit) * heroW;
    scrollPose.el = herm(S0.el, S1.el, S2.el, S3.el, u);
    scrollPose.lr = herm(Math.log(S0.r), Math.log(S1.r), Math.log(S2.r), Math.log(S3.r), u);
    // a part's close-up, or the way back from it
    camQ = reduce ? 1 : Math.min(1, camQ + dt / camDur);
    const toPose = sel ? partPose[sel] : scrollPose;
    if (camFrom && camQ < 1) mixPose(camFrom, toPose, ease3(camQ), fin);
    else Object.assign(fin, toPose);
    if (it < INTRO_END) mixPose(introPose, fin, ease3(clamp(it / 3.7)), fin);
    Object.assign(lastPose, fin);
    tgt.set(fin.x, fin.y, fin.z);
    const az = (fin.az + (reduce ? 0 : 1.4 * Math.sin(T * 0.21))) * DEG;
    const elv = (fin.el + (reduce ? 0 : 0.6 * Math.sin(T * 0.17 + 1))) * DEG;
    const r = Math.exp(fin.lr);
    const dist = r / Math.sin(aHalf);
    camera.position.set(tgt.x + dist * Math.sin(az) * Math.cos(elv), tgt.y + dist * Math.sin(elv), tgt.z + dist * Math.cos(az) * Math.cos(elv));
    camera.lookAt(tgt);
    camera.updateMatrixWorld();
    if (!ready) return;
    {
      const near = Math.max(0.01, M.bounds.distanceToPoint(camera.position) * 0.7);
      const far = Math.max(near * 2, camera.position.distanceTo(M.sphere.center) + M.sphere.radius * 1.1);
      if (Math.abs(near - camera.near) > 1e-4 || Math.abs(far - camera.far) > 1e-3) {
        camera.near = near;
        camera.far = far;
        camera.updateProjectionMatrix();
      }
    }
    /* hero version: the lights come up from black, the rim first so the outlines show before the faces */
    rim.intensity = RIM * (smooth(0.0, 0.8, it) + 1.4 * smooth(0.2, 0.9, it) * (1 - smooth(1.6, 3.2, it)));
    key.intensity = KEY * smooth(0.35, 2.3, it);
    fill.intensity = FILL * smooth(0.8, 2.6, it);
    scene.environmentIntensity = ENV * smooth(0.6, 2.6, it);
    // the rim light swings in from behind the left side and settles where it always is
    const sw = 1 - ease3(clamp(it / 2.6));
    rim.position.set(RIM_AT.x - 1.3 * sw, RIM_AT.y + 0.15 * sw, RIM_AT.z + 0.2 * sw);

    /* story state: the cut happens a moment after the view reaches the judge box */
    if (f < IX.audit + 0.5) { cutLatched = false; judgeT = -1; }
    else if (f > IX.judge + 0.12) cutLatched = true;
    else if (f > IX.judge - 0.1 && !cutLatched) {
      if (judgeT < 0) judgeT = time;
      if (reduce || time - judgeT > 0.45) cutLatched = true;
    } else if (!cutLatched) judgeT = -1;
    const cut = cutLatched && !restored;
    const since = pressT > 0 ? time - pressT : 99;
    const relay = restored ? smooth(0.18, 0.3, since) : 0; // power returns a beat after the press
    const off = cut || (restored && relay < 1 && cutLatched);
    const hacked = bump(IX.hacked, f, 0.55, 0.3);
    const fe = bump(IX.exec, f), fa = bump(IX.audit, f), fj = bump(IX.judge, f);
    const flick = hacked > 0.01 ? 0.35 + 0.65 * (Math.sin(T * 23) > 0.2 ? 1 : 0.15) : 1;
    const dim = 0.05;
    // hero version: in the opening the three power lights catch one after another, then the camera's
    const bootE = ledOn(it - 2.55), bootA = ledOn(it - 2.8), bootJ = ledOn(it - 3.05), bootC = ledOn(it - 3.3);
    M.ledE.emissiveIntensity = 1.5 * Math.max(dim, 1 - fa - fj) * lerp(1, flick, hacked) * bootE;
    M.ledA.emissiveIntensity = 1.5 * Math.max(dim, 1 - fe - fj) * lerp(1, flick, hacked) * bootA;
    M.ledJ.emissiveIntensity = 1.2 * Math.max(dim, 1 - fe - fa) * bootJ;
    M.ledPow.emissiveIntensity = off ? 0 : 1.2 * bootC;
    M.ledBlk.emissiveIntensity = off ? 2.2 : 0;
    const waiting = off && !restored;
    M.btn.emissiveIntensity = waiting ? 0.8 + (reduce ? 0.15 : 0.15 * Math.sin(T * 3)) : 0;
    M.camLed.emissiveIntensity = off ? 0 : 0.9 * bootC;

    /* face */
    const focus = fe > 0.5 ? 'exec' : fa > 0.5 ? 'audit' : fj > 0.5 ? 'judge' : null;
    let mood = f < 0.55 ? 'calm' : 'alert';
    if (off) mood = 'blocked';
    if (hacked > 0.5) mood = 'hacked';
    if (restored && relay >= 1) mood = 'calm';
    if (!reduce && T > nextBlink) { blinkT = T; nextBlink = T + 2.6 + Math.random() * 3.4; }
    const bt = T - blinkT;
    let blink = bt < 0.16 ? Math.sin((bt / 0.16) * Math.PI) : 0;
    // hero version: the screen powers on from the top, then the eyes open
    const scan = smooth(2.05, 2.75, it);
    if (it < 3.35) blink = 1 - smooth(2.95, 3.35, it);
    if (mood === 'hacked' && T - hackClock > 0.07) { hackClock = T; hackSeed = (hackSeed * 9301 + 49297) % 233280; }
    const badge = mood === 'hacked' ? 'Normal' : off ? 'Blocked' : 'Normal';
    drawFace(mood, focus, badge, mood === 'blocked' || mood === 'hacked' ? 0 : blink, hackSeed, scan);
    faceMat.opacity = (1 - smooth(IX.holds + 0.12, IX.holds + 0.4, f)) * (it < 2.05 ? 0 : 1);

    /* explode for the inside view, the opening assembly, and the part that is open */
    const ex = smooth(IX.holds + 0.25, IX.holds + 0.85, f);
    const openRate = reduce ? 99 : dt / 0.9;
    let openAny = 0;
    for (const k of PART_ORDER) {
      openK[k] = sel === k ? Math.min(1, openK[k] + openRate) : Math.max(0, openK[k] - openRate);
      openAny = Math.max(openAny, openK[k]);
    }
    let asmMax = 0;
    for (const mv of M.movers.values()) {
      const asm = INTRO && mv.off ? 0.42 * (1 - out3(clamp((it - mv.asmAt) / 1.05))) : 0;
      asmMax = Math.max(asmMax, asm);
      mv.o.position.copy(mv.base);
      if (mv.off) mv.o.position.addScaledVector(mv.off, Math.max(ex, asm));
      for (const k in mv.det) if (openK[k] > 0) mv.o.position.addScaledVector(mv.det[k], ease3(openK[k]));
    }
    M.miniK = lerp(0.13, 1, smooth(0.03, 0.4, Math.max(ex, ease3(openK.core))));
    if (M.mirror) M.mirror.opacity = lerp(0.14, 0.36, ease3(openK.holo)); // the half mirror shows itself in its close-up
    M.cables.visible = ex < 0.01 && asmMax < 0.01;
    for (const k of PART_ORDER) for (const o of PART[k].hideObjs) o.visible = openK[k] < 0.02;
    const camK = 1 - smooth(IX.holds + 0.15, IX.holds + 0.5, f);
    M.camGroup.scale.copy(M.camScale).multiplyScalar(Math.max(camK, 0.0001));
    M.camGroup.visible = camK > 0.01;

    /* camera head: someone else steers it until the power goes */
    const hijack = f > 0.55 && !cutLatched && !restored;
    if (hijack && !reduce) pan = lerp(pan, 0.55 * Math.sin(T * 0.9) + 0.15, 0.06);
    else if (!off) pan = lerp(pan, 0, reduce ? 1 : 0.06);
    M.head.rotation.y = M.headRot + pan;

    /* the approve button travels when pressed */
    const pr = since < 0.32 ? Math.sin((since / 0.32) * Math.PI) : 0;
    M.cap.position.y = M.capY - 3.5 * pr;

    const shadowKey = ex.toFixed(3) + pan.toFixed(3) + pr.toFixed(2) + camK.toFixed(3) + asmMax.toFixed(3) + PART_ORDER.map((k) => openK[k].toFixed(3)).join('');
    if (shadowKey !== lastShadow) { renderer.shadowMap.needsUpdate = true; lastShadow = shadowKey; }

    /* hero version: hover and the open part */
    const explore = canExplore();
    if (hoverOn && explore) {
      // pick again only when the pointer, the camera or a part moved
      if (ptrPos.moved || camQ < 1 || orbitV > 0.01 || openAny > 0 || !hoverKey) {
        ptrPos.moved = false;
        const k = pickPart(ptrPos.tx, ptrPos.ty);
        hoverKey = k === 'cables' ? null : k;
      }
    } else hoverKey = null;
    canvas.style.cursor = capHover || hoverKey ? 'pointer' : '';
    const dk = reduce ? 1 : 1 - Math.exp(-dt / 0.13);
    for (const g in dimK) {
      let t = 1;
      if (sel) t = g === sel ? 1 : g === 'plate' ? 0.2 : 0.07;
      else if (hoverKey) t = g === hoverKey ? 1 : g === 'plate' ? 0.72 : 0.42;
      dimK[g] += (t - dimK[g]) * dk;
    }
    for (const g in M.dimMats) {
      const k = dimK[g];
      // below the hover level the other parts also fade toward a faint ghost, so their highlights don't
      // show through the part panel (1 at the hover level 0.42, 0.3 at the open level 0.07)
      // the core and its hologram hood are one device: when one is open the other stays solid, just dark
      const sib = (sel === 'core' && g === 'holo') || (sel === 'holo' && g === 'core');
      const op = g === 'plate' || sib || k >= 0.42 ? 1 : 0.3 + 0.7 * clamp((k - 0.07) / 0.35);
      for (const x of M.dimMats[g]) {
        x.m.opacity = (x.m === M.mirror ? x.m.opacity : x.op) * op;
        x.m.transparent = x.tr || op < 0.999;
        x.m.color.copy(x.col).multiplyScalar(k * (x.m === M.mini ? M.miniK : 1));
        if (x.em) x.m.emissive.copy(x.em).multiplyScalar(k);
        // reflections too, or a dimmed part still shows as a grey ghost behind the panel
        if (x.env !== undefined) x.m.envMapIntensity = scene.environmentIntensity * x.env * k;
      }
    }
    faceMat.opacity *= dimK.holo;
    M.face.visible = faceMat.opacity > 0.01;
    dVis = sel ? Math.min(1, dVis + (reduce ? 1 : dt / 0.45)) : Math.max(0, dVis - (reduce ? 1 : dt / 0.35));

    /* radio rings */
    const listen = smooth(IX.audit + 0.35, IX.audit + 0.75, f) * (1 - smooth(IX.hacked + 0.3, IX.hacked + 0.6, f));
    rings.forEach((rg, i) => {
      const ph = reduce ? 0.45 + i * 0.18 : ((T * 0.42 + i / 3) % 1);
      const s = 0.012 + ph * 0.16;
      rg.scale.set(s, s, s);
      rg.material.opacity = listen * Math.pow(1 - ph, 1.6) * 0.85;
      rg.visible = rg.material.opacity > 0.005;
    });

    /* network overlay */
    M.head.updateWorldMatrix(true, false);
    M.head.getWorldPosition(M.camTop);
    M.camTop.y += 0.045 * camK;
    M.outAt.copy(M.camTop).add(tmp.set(0.13, 0.24, -0.24));
    const quiet = 1 - smooth(0, 0.5, Math.max(dVis, openAny)); // hero version: the wires step back for a close-up
    const netA = ((1 - smooth(1.2, 1.7, f)) + smooth(IX.holds - 0.6, IX.holds - 0.2, f) * (1 - smooth(IX.holds + 0.12, IX.holds + 0.4, f))) * quiet;
    const outA = smooth(0.3, 0.75, f) * (1 - smooth(1.3, 1.7, f)) + smooth(IX.audit + 0.45, IX.audit + 0.9, f) * (1 - smooth(IX.judge + 0.3, IX.judge + 0.6, f));
    const hot = f > 0.45 && !cutLatched && !restored;
    const speed = reduce ? 0 : 0.32;
    // hero version: in the opening each wire draws itself out from the brain, and its device arrives with it
    // (exactly 1 once the opening is over: the camera's wire starts last and would otherwise stop a hair short,
    // which hid its moving dots for good, also after the approve button turns the camera back on)
    const grow = (i) => (INTRO && it < INTRO_END ? out3(clamp((it - 3.25 - i * 0.11) / 0.75)) : 1);
    links.forEach((L, i) => {
      const g = grow(i), arrive = smooth(0.7, 1, g);
      drawLink(L.L, M.brain, L.a, L.lift, { op: netA, cls: L.watch ? 'watch' : '', dots: !L.watch && !reduce, dotDir: 1, cut: -1, time: T + L.a.x, speed, grow: g });
      placeNode(L.n, L.a, netA * arrive, L.watch ? 'watch' : '', lerp(0.6, 1, arrive));
    });
    if (M.routerTop) {
      const g = grow(4.5), arrive = smooth(0.7, 1, g);
      const ra = netA * routerClear();
      drawLink(routerLink, M.routerTop, M.routerTag, 0, { op: ra, cls: 'watch', dots: false, dotDir: 1, cut: -1, time: T, speed, grow: g });
      placeNode(routerNode, M.routerTag, ra * arrive, 'watch', lerp(0.6, 1, arrive));
    } else placeNode(routerNode, M.brain, 0, 'watch');
    drawLink(camLink, M.brain, M.camTop, 0.08, { op: netA, cls: off ? 'dead' : hot ? 'hot' : '', dots: !off && !reduce, dotDir: hot ? -1 : 1, cut: off ? 0.8 : -1, time: T, speed, grow: grow(5.5) });
    drawLink(outLink, M.camTop, M.outAt, 0.05, { op: outA, cls: off ? 'dead' : 'hot', dots: !off && !reduce, dotDir: 1, cut: off ? 0.22 : -1, time: T, speed: 0.55 });
    placeNode(outNode, M.outAt, outA, off ? 'dead' : 'hot');

    /* hero version: the tag follows the pointer, the callouts follow the open part */
    if (hoverKey && hoverKey !== sel) {
      const P = PART[hoverKey];
      if (tipEl.dataset.k !== hoverKey + (sel ? '+' : '')) {
        tipEl.dataset.k = hoverKey + (sel ? '+' : '');
        tipEl.innerHTML = `<b><span class="c">${cellsHtml(P.cells)}</span>${P.name}</b><small>${P.hint}</small><em>${sel ? 'Click to switch' : 'Click to look inside'}</em>`;
      }
      if (ptrPos.fresh) { ptrPos.x = ptrPos.tx; ptrPos.y = ptrPos.ty; ptrPos.fresh = false; }
      ptrPos.x = lerp(ptrPos.x, ptrPos.tx, reduce ? 1 : 0.4);
      ptrPos.y = lerp(ptrPos.y, ptrPos.ty, reduce ? 1 : 0.4);
      const rs = stage.getBoundingClientRect();
      let x = ptrPos.x - rs.left + 18, y = ptrPos.y - rs.top + 22;
      const w = tipEl.offsetWidth, h = tipEl.offsetHeight;
      if (x + w > vw - 10) x = ptrPos.x - rs.left - 18 - w;
      if (y + h > vh - 10) y = ptrPos.y - rs.top - 16 - h;
      tipEl.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      tipEl.classList.add('on');
    } else {
      tipEl.classList.remove('on');
      if (!hoverKey) ptrPos.fresh = true;
    }
    const coA = shown ? smooth(0.5, 1, ease3(openK[shown] || 0)) * smooth(0.3, 1, dVis) * (partEl.classList.contains('swap') ? 0 : 1) : 0;
    if (shown && coA > 0.001) {
      const P = PART[shown];
      const L = stacked ? 34 : 58;
      P.items.forEach((itm, i) => {
        const co = callouts[i], o = P.itemObjs[i];
        if (!co || !o) return;
        obox.setFromObject(o);
        ov.set(lerp(obox.min.x, obox.max.x, itm.fx[0]), lerp(obox.min.y, obox.max.y, itm.fx[1]), lerp(obox.min.z, obox.max.z, itm.fx[2]));
        toScreen(ov, sp);
        const dl = Math.hypot(itm.dir[0], itm.dir[1]) || 1, ux = itm.dir[0] / dl, uy = itm.dir[1] / dl;
        const mx = sp.x + ux * L, my = sp.y + uy * L;
        const a = clamp(coA * 1.6 - i * 0.18);
        const on = i === activeItem;
        co.c.style.transform = `translate(${mx.toFixed(1)}px, ${my.toFixed(1)}px)`;
        co.c.style.opacity = a.toFixed(3);
        co.c.style.visibility = a > 0.01 ? 'visible' : 'hidden';
        co.c.classList.toggle('on', on);
        co.line.setAttribute('d', `M${sp.x.toFixed(1)} ${sp.y.toFixed(1)}L${(mx - ux * 13).toFixed(1)} ${(my - uy * 13).toFixed(1)}`);
        co.line.setAttribute('class', on ? 'lead on' : 'lead');
        co.line.style.opacity = a.toFixed(3);
        co.dot.setAttribute('cx', sp.x.toFixed(1));
        co.dot.setAttribute('cy', sp.y.toFixed(1));
        co.dot.style.opacity = a.toFixed(3);
      });
      callouts.forEach((co) => { if (!co.used) hideCo(co); });
    } else callouts.forEach(hideCo);
    // corner brackets close in around the part under the pointer, like a camera finding focus
    if (hoverKey && hoverKey !== sel && M.gbox[hoverKey]) {
      const b = M.gbox[hoverKey];
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
      for (let i = 0; i < 8; i++) {
        ov.set(i & 1 ? b.max.x : b.min.x, i & 2 ? b.max.y : b.min.y, i & 4 ? b.max.z : b.min.z);
        toScreen(ov, sp);
        x0 = Math.min(x0, sp.x); y0 = Math.min(y0, sp.y); x1 = Math.max(x1, sp.x); y1 = Math.max(y1, sp.y);
      }
      const pad = 10;
      x0 -= pad; y0 -= pad; x1 += pad; y1 += pad;
      if (bk.k !== hoverKey) { // start a little wider, then close in
        const g = 18;
        Object.assign(bk, { x0: x0 - g, y0: y0 - g, x1: x1 + g, y1: y1 + g, k: hoverKey, a: bk.a * 0.3 });
      }
      const q = reduce ? 1 : 1 - Math.exp(-dt / 0.09);
      bk.x0 += (x0 - bk.x0) * q; bk.y0 += (y0 - bk.y0) * q; bk.x1 += (x1 - bk.x1) * q; bk.y1 += (y1 - bk.y1) * q;
      bk.a = Math.min(1, bk.a + (reduce ? 1 : dt / 0.15));
    } else {
      bk.a = Math.max(0, bk.a - (reduce ? 1 : dt / 0.15));
      if (bk.a === 0) bk.k = null;
    }
    if (bk.a > 0.001) {
      const L = Math.min(18, (bk.x1 - bk.x0) / 4, (bk.y1 - bk.y0) / 4);
      const f1 = (v) => v.toFixed(1);
      brk.setAttribute('d', `M${f1(bk.x0)} ${f1(bk.y0 + L)}V${f1(bk.y0)}H${f1(bk.x0 + L)}M${f1(bk.x1 - L)} ${f1(bk.y0)}H${f1(bk.x1)}V${f1(bk.y0 + L)}M${f1(bk.x1)} ${f1(bk.y1 - L)}V${f1(bk.y1)}H${f1(bk.x1 - L)}M${f1(bk.x0 + L)} ${f1(bk.y1)}H${f1(bk.x0)}V${f1(bk.y1 - L)}`);
    }
    brk.style.opacity = bk.a.toFixed(3);
    if (exploreBtn) exploreBtn.classList.toggle('show', explore && !sel && it >= 4.1);

    /* audit words */
    toScreen(M.faceAt, sp);
    const fxp = sp.x, fyp = sp.y;
    const pg = 1 - smooth(0.04, 0.22, Math.abs(f - IX.audit)); // only around the audit hold
    if (pg > 0.001 && phraseT0 < 0) phraseT0 = time;
    if (pg <= 0.001) phraseT0 = -1;
    const pt = time - phraseT0;
    phrases.forEach((ph, i) => {
      const loop = ((pt - 0.25 - i * 0.85) % 5.2 + 5.2) % 5.2; // each phrase flies in, then the three repeat
      const q = reduce ? 0.55 + i * 0.12 : loop / 2.2;
      const vis = pg > 0.001 && q > 0 && q < 1;
      ph.p.style.opacity = vis ? (Math.min(1, q * 6) * (1 - smooth(0.82, 1, q)) * pg).toFixed(3) : '0';
      if (!vis) return;
      const sx = regionL + 8, sy = vh * (0.26 + i * 0.2);
      const e = smooth(0, 1, q);
      const x = lerp(sx, fxp - 30, e), y = lerp(sy, fyp, e) + Math.sin(e * Math.PI) * -24;
      ph.p.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-${(e * 100).toFixed(0)}%, -50%) scale(${(1 - 0.45 * e).toFixed(3)})`;
      const n = ph.chars.length;
      ph.chars.forEach((c, j) => {
        const turn = q > 0.18 + 0.5 * ((n - 1 - j) / n);
        c.className = turn && !c.dataset.sp ? 'sq' : '';
      });
    });
  }

  // for the check scripts
  cmApi.select = (k) => select(k, false);
  cmApi.partAt = (k, i = 0) => {
    const o = PART[k] && PART[k].itemObjs && PART[k].itemObjs[i];
    if (!o) return null;
    obox.setFromObject(o).getCenter(ov);
    toScreen(ov, sp);
    const rs = stage.getBoundingClientRect();
    return { x: sp.x + rs.left, y: sp.y + rs.top };
  };
  cmApi.state = () => ({ sel, hoverKey, openK: { ...openK }, dimK: { ...dimK }, it: introAcc, bootDone, camQ });

  let raf = 0;
  function frame(now) {
    raf = requestAnimationFrame(frame);
    if (!visible) { bootTick(now); return; }
    const settling = storyStep(now);
    const f = tau;
    const needs = dirty || settling || !reduce || f !== lastF || sel || dVis > 0 || camQ < 1;
    if (!needs) return;
    lastF = f;
    dirty = false;
    update(now / 1000);
    if (!pmCover) renderer.render(scene, camera);
  }
  layoutAll();
  raf = requestAnimationFrame(frame);
}

function mulberry(a) {
  return function () {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
