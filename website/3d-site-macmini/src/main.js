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
const loadEl = $('loader');
const barEl = loadEl.querySelector('i');
const story = $('story');
const beats = [...d.querySelectorAll('.beat')];
const KEYS = beats.map((b) => b.dataset.k);
const IX = Object.fromEntries(KEYS.map((k, i) => [k, i]));
const approveBtn = $('approve');
const liveEl = $('live');
const mqReduce = matchMedia('(prefers-reduced-motion: reduce)');
const mqStack = matchMedia('(max-width: 760px), (max-aspect-ratio: 4/5)');
let reduce = mqReduce.matches;
mqReduce.addEventListener('change', (e) => { reduce = e.matches; dirty = true; });

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
const bump = (i, f, w = 0.62, h = 0.24) => smooth(i - w, i - h, f) * (1 - smooth(i + h, i + w, f));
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
  exec: { t: [-0.16, 0.125, -0.03], az: 5, el: 4, r: 0.1 },
  audit: { t: [-0.15, 0.105, 0.0], az: 18, el: 15, r: 0.13 },
  judge: { t: [0.095, 0.055, -0.015], az: 55, el: 28, r: 0.2 },
  hacked: { t: [0.0, 0.09, -0.01], az: -12, el: 7, r: 0.27 },
  holds: { t: [0.03, 0.12, -0.04], az: -25, el: 12, r: 0.33 },
  inside: { t: [-0.03, 0.158, -0.02], az: -38, el: 22, r: 0.35 },
};
const SHOTV = KEYS.map((k) => SHOTS[k]);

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
let tauT = 0, tau = 0, tauClock = -1, sceneReady = false, layout3d = null, dirty = true;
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
  return tau !== tauT;
}
function layoutAll() {
  storyLayout();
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
window.__cm = {
  progress: () => tau,
  target: () => tauT,
  get ready() { return sceneReady; },
  anchors: () => beats.map((_, i) => centerOf(i)),
  scrollFor: (f) => { let a = TOP, b = centerOf(NB - 1); for (let k = 0; k < 40; k++) { const m = (a + b) / 2; if (tauAt(m) < f) a = m; else b = m; } return (a + b) / 2; },
};
storyLayout();
if (location.hash) { const i = beatOf(d.getElementById(decodeURIComponent(location.hash.slice(1)))); if (i >= 0) requestAnimationFrame(() => goBeat(i, true)); }

/* ---------- renderer ---------- */
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
} catch (err) {
  renderer = null;
}
if (!renderer) {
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
  scene.environmentIntensity = 0.5;

  const camera = new THREE.PerspectiveCamera(24, 1, 0.005, 20);

  const key = new THREE.DirectionalLight(0xffffff, 2.6);
  key.position.set(-0.5, 1.15, 0.8);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, { left: -0.45, right: 0.45, top: 0.35, bottom: -0.35, near: 0.4, far: 2.6 });
  key.shadow.bias = -0.0003;
  key.shadow.normalBias = 0.0015;
  scene.add(key, key.target);
  const rim = new THREE.DirectionalLight(0xffffff, 1.8);
  rim.position.set(0.7, 0.55, -0.9);
  scene.add(rim);
  const fill = new THREE.DirectionalLight(0xffffff, 0.45);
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
  function drawFace(mood, focus, badge, blink, seed) {
    const k = [mood, focus, badge, blink.toFixed(2), mood === 'hacked' ? seed : 0].join('|');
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
      s.textContent = ch === ' ' ? ' ' : ch;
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
        barEl.style.transform = `scaleX(${clamp(got / MODEL_CHARS)})`;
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
    M.parts = [];
    model.traverse((o) => {
      const e = o.userData && o.userData.explode;
      if (e) M.parts.push({ o, base: o.position.clone(), off: new THREE.Vector3(e[0], e[2], -e[1]) });
    });
    // Mac mini version: the Mac mini sits inside a closed black box, but the page's lights do not cast shadows
    // through the 2 mm intake slots, so its bare aluminium would shine through them like a barcode.
    // Keep it dark while the core is closed and bring it up to full brightness as it lifts out (see update)
    M.mini = mats.MacMini_Aluminium || null;
    M.miniCol = M.mini ? M.mini.color.clone() : null;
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
    renderer.shadowMap.needsUpdate = true;
    ready = true;
    sceneReady = true;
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
  canvas.addEventListener('pointermove', (e) => {
    if (!ready) return;
    const hit = pick(e);
    canvas.style.cursor = hit ? 'pointer' : '';
  });
  canvas.addEventListener('click', (e) => { if (ready && pick(e)) press(); });
  function pick(e) {
    const r = canvas.getBoundingClientRect();
    ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ptr, camera);
    if (!cutLatched || restored) return false;
    return ray.intersectObject(M.cap, false).length > 0;
  }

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
    L.g.style.opacity = op.toFixed(3);
    if (op < 0.01) return;
    ctl.copy(a).add(b).multiplyScalar(0.5);
    ctl.y += lift;
    let s = '';
    const N = 30;
    for (let i = 0; i <= N; i++) {
      bez(a, ctl, b, i / N, tmp);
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
      if (!dots) { c.style.display = 'none'; return; }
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
  function placeNode(n, p, op, cls) {
    toScreen(p, sp);
    n.style.transform = `translate(${sp.x.toFixed(1)}px, ${sp.y.toFixed(1)}px)`;
    n.style.opacity = op.toFixed(3);
    n.className = 'node' + (cls ? ' ' + cls : '');
  }

  let lastF = -1, pan = 0, nextBlink = 2, blinkT = -10, hackSeed = 1, hackClock = 0, lastShadow = '', phraseT0 = -1;
  function update(time) {
    const f = tau;
    if (restored && f < IX.hacked + 0.2) {
      restored = false;
      approveBtn.disabled = false;
      approveBtn.lastChild.nodeValue = 'Press the approve button';
      liveEl.textContent = '';
    }
    const T = reduce ? 0 : time;
    /* camera */
    const fc = reduce ? Math.round(f) : f;
    const i0 = Math.min(NB - 2, Math.max(0, Math.floor(fc)));
    const u = clamp(fc - i0);
    const S0 = SHOTV[Math.max(0, i0 - 1)], S1 = SHOTV[i0], S2 = SHOTV[i0 + 1], S3 = SHOTV[Math.min(NB - 1, i0 + 2)];
    tgt.set(herm(S0.t[0], S1.t[0], S2.t[0], S3.t[0], u), herm(S0.t[1], S1.t[1], S2.t[1], S3.t[1], u), herm(S0.t[2], S1.t[2], S2.t[2], S3.t[2], u));
    const az = (herm(S0.az, S1.az, S2.az, S3.az, u) + (reduce ? 0 : 1.4 * Math.sin(T * 0.21))) * DEG;
    const elv = (herm(S0.el, S1.el, S2.el, S3.el, u) + (reduce ? 0 : 0.6 * Math.sin(T * 0.17 + 1))) * DEG;
    const r = Math.exp(herm(Math.log(S0.r), Math.log(S1.r), Math.log(S2.r), Math.log(S3.r), u));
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
    M.ledE.emissiveIntensity = 1.5 * Math.max(dim, 1 - fa - fj) * lerp(1, flick, hacked);
    M.ledA.emissiveIntensity = 1.5 * Math.max(dim, 1 - fe - fj) * lerp(1, flick, hacked);
    M.ledJ.emissiveIntensity = 1.2 * Math.max(dim, 1 - fe - fa);
    M.ledPow.emissiveIntensity = off ? 0 : 1.2;
    M.ledBlk.emissiveIntensity = off ? 2.2 : 0;
    const waiting = off && !restored;
    M.btn.emissiveIntensity = waiting ? 0.8 + (reduce ? 0.15 : 0.15 * Math.sin(T * 3)) : 0;
    M.camLed.emissiveIntensity = off ? 0 : 0.9;

    /* face */
    const focus = fe > 0.5 ? 'exec' : fa > 0.5 ? 'audit' : fj > 0.5 ? 'judge' : null;
    let mood = f < 0.55 ? 'calm' : 'alert';
    if (off) mood = 'blocked';
    if (hacked > 0.5) mood = 'hacked';
    if (restored && relay >= 1) mood = 'calm';
    if (!reduce && T > nextBlink) { blinkT = T; nextBlink = T + 2.6 + Math.random() * 3.4; }
    const bt = T - blinkT;
    const blink = bt < 0.16 ? Math.sin((bt / 0.16) * Math.PI) : 0;
    if (mood === 'hacked' && T - hackClock > 0.07) { hackClock = T; hackSeed = (hackSeed * 9301 + 49297) % 233280; }
    const badge = mood === 'hacked' ? 'Normal' : off ? 'Blocked' : 'Normal';
    drawFace(mood, focus, badge, mood === 'blocked' || mood === 'hacked' ? 0 : blink, hackSeed);
    faceMat.opacity = 1 - smooth(IX.holds + 0.12, IX.holds + 0.4, f);
    M.face.visible = faceMat.opacity > 0.01;

    /* explode for the inside view */
    const ex = smooth(IX.holds + 0.25, IX.holds + 0.85, f);
    for (const p of M.parts) p.o.position.copy(p.base).addScaledVector(p.off, ex);
    if (M.mini) M.mini.color.copy(M.miniCol).multiplyScalar(lerp(0.13, 1, smooth(0.03, 0.4, ex)));
    M.cables.visible = ex < 0.01;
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

    const shadowKey = ex.toFixed(3) + pan.toFixed(3) + pr.toFixed(2) + camK.toFixed(3);
    if (shadowKey !== lastShadow) { renderer.shadowMap.needsUpdate = true; lastShadow = shadowKey; }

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
    const netA = (1 - smooth(1.2, 1.7, f)) + smooth(IX.holds - 0.6, IX.holds - 0.2, f) * (1 - smooth(IX.holds + 0.12, IX.holds + 0.4, f));
    const outA = smooth(0.3, 0.75, f) * (1 - smooth(1.3, 1.7, f)) + smooth(IX.audit + 0.45, IX.audit + 0.9, f) * (1 - smooth(IX.judge + 0.3, IX.judge + 0.6, f));
    const hot = f > 0.45 && !cutLatched && !restored;
    const speed = reduce ? 0 : 0.32;
    for (const L of links) {
      drawLink(L.L, M.brain, L.a, L.lift, { op: netA, cls: L.watch ? 'watch' : '', dots: !L.watch && !reduce, dotDir: 1, cut: -1, time: T + L.a.x, speed });
      placeNode(L.n, L.a, netA, L.watch ? 'watch' : '');
    }
    if (M.routerTop) {
      const ra = netA * routerClear();
      drawLink(routerLink, M.routerTop, M.routerTag, 0, { op: ra, cls: 'watch', dots: false, dotDir: 1, cut: -1, time: T, speed });
      placeNode(routerNode, M.routerTag, ra, 'watch');
    } else placeNode(routerNode, M.brain, 0, 'watch');
    drawLink(camLink, M.brain, M.camTop, 0.08, { op: netA, cls: off ? 'dead' : hot ? 'hot' : '', dots: !off && !reduce, dotDir: hot ? -1 : 1, cut: off ? 0.8 : -1, time: T, speed });
    drawLink(outLink, M.camTop, M.outAt, 0.05, { op: outA, cls: off ? 'dead' : 'hot', dots: !off && !reduce, dotDir: 1, cut: off ? 0.22 : -1, time: T, speed: 0.55 });
    placeNode(outNode, M.outAt, outA, off ? 'dead' : 'hot');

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

  let raf = 0;
  function frame(now) {
    raf = requestAnimationFrame(frame);
    if (!visible) return;
    const settling = storyStep(now);
    const f = tau;
    const needs = dirty || settling || !reduce || f !== lastF;
    if (!needs) return;
    lastF = f;
    dirty = false;
    update(now / 1000);
    renderer.render(scene, camera);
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
