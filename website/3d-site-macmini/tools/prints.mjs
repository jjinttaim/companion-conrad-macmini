// List the prints of the model as the page draws them: flat meshes (labels, letters, colour cells), what each one
// lies on, and whether the page pulls it toward the camera (polygon offset). A print that lies on another print
// must be pulled further than the one under it, or the two fight for the same pixels.
// Needs a debug build (tools/debug_build.sh) served on PORT.
// usage: PORT=8767 node tools/prints.mjs [out.json]
import puppeteer from 'puppeteer-core';
import fs from 'fs';
const [OUT] = process.argv.slice(2);
const browser = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: true, args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--hide-scrollbars'] });
const page = await browser.newPage();
page.on('pageerror', (e) => console.log('pageerror', e.message));
await page.setViewport({ width: 1440, height: 900, deviceScaleFactor: 1 });
await page.goto(`http://127.0.0.1:${process.env.PORT || '8767'}/index.html`, { waitUntil: 'domcontentloaded' });
await page.waitForFunction(() => window.__cm && window.__cm.ready && window.__dbg, { timeout: 120000 });
const res = await page.evaluate(() => {
  const { scene, THREE } = window.__dbg;
  scene.updateMatrixWorld(true);
  const out = [], v = new THREE.Vector3(), n = new THREE.Vector3(), nm = new THREE.Matrix3(), s = new THREE.Vector3();
  scene.traverse((o) => {
    if (!o.isMesh) return;
    const g = o.geometry, pos = g.attributes.position, nor = g.attributes.normal;
    if (!g.boundingBox) g.computeBoundingBox();
    const b = g.boundingBox; o.getWorldScale(s);
    const thinBox = Math.min((b.max.x - b.min.x) * s.x, (b.max.y - b.min.y) * s.y, (b.max.z - b.min.z) * s.z);
    // planar test that does not depend on the axes: all normals equal, and no extent along that normal
    let planar = !!nor, n0 = null;
    if (nor) {
      n0 = new THREE.Vector3().fromBufferAttribute(nor, 0).normalize();
      for (let i = 1; i < nor.count && planar; i++) { n.fromBufferAttribute(nor, i).normalize(); if (Math.abs(n.dot(n0)) < 0.999) planar = false; } // faces may be turned over: every material is two-sided
    }
    let thinN = Infinity, wn = null, d = 0, lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    if (planar) {
      nm.getNormalMatrix(o.matrixWorld); wn = n0.clone().applyMatrix3(nm).normalize();
      let a = Infinity, z = -Infinity;
      for (let i = 0; i < pos.count; i++) {
        v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld);
        const t = v.dot(wn); a = Math.min(a, t); z = Math.max(z, t);
        lo = [Math.min(lo[0], v.x), Math.min(lo[1], v.y), Math.min(lo[2], v.z)]; hi = [Math.max(hi[0], v.x), Math.max(hi[1], v.y), Math.max(hi[2], v.z)];
      }
      thinN = z - a; d = (a + z) / 2;
    }
    let vis = true; for (let p = o; p; p = p.parent) if (!p.visible) vis = false;
    const m = o.material;
    out.push({ name: o.name, mat: m.name, thinBox, planar, thinN, n: wn && wn.toArray(), d, lo, hi, vis, tris: (g.index ? g.index.count : pos.count) / 3,
      transparent: m.transparent, off: m.polygonOffset ? [m.polygonOffsetFactor, m.polygonOffsetUnits] : null, side: m.side, depthWrite: m.depthWrite });
  });
  return out;
});
await browser.close();
const flatBox = res.filter((r) => r.thinBox < 8e-5), flatN = res.filter((r) => r.planar && r.thinN < 8e-5);
const mm = (x) => (x * 1000).toFixed(3);
console.log(`meshes ${res.length}; flat by box (the page's rule) ${flatBox.length}; flat by normals ${flatN.length}`);
const missed = flatN.filter((r) => r.thinBox >= 8e-5);
console.log(`flat by normals but not by box (the page's rule misses these): ${missed.length}`);
for (const r of missed) console.log('   ', r.name, '|', r.mat, '| box', mm(r.thinBox), 'mm | normal', r.n.map((x) => x.toFixed(2)).join(','));
const odd = flatBox.filter((r) => !(r.planar && r.thinN < 8e-5));
console.log(`flat by box but not planar by normals: ${odd.length}`);
for (const r of odd) console.log('   ', r.name, '|', r.mat, '| planar', r.planar, '| thinN', r.thinN);
// what lies on what: same direction, footprints overlap, the upper one at most 0.5 mm above the lower one
const P = flatN;
for (const p of P) p.under = [];
for (const p of P) for (const q of P) {
  if (p === q) continue;
  const dot = p.n[0] * q.n[0] + p.n[1] * q.n[1] + p.n[2] * q.n[2];
  if (dot < 0.999) continue;
  const gap = p.d - q.d;
  if (!(gap > 1e-7 && gap <= 5e-4)) continue;
  let ov = true; for (let k = 0; k < 3; k++) if (p.lo[k] > q.hi[k] + 5e-4 || p.hi[k] < q.lo[k] - 5e-4) ov = false;
  if (ov) p.under.push({ name: q.name, gap });
}
const by = new Map(P.map((p) => [p.name + '|' + p.d, p]));
const lvl = (p, seen = new Set()) => { if (p.level) return p.level; if (seen.has(p)) return 1; seen.add(p); let l = 1; for (const u of p.under) { const q = P.find((x) => x.name === u.name); if (q) l = Math.max(l, 1 + lvl(q, seen)); } return (p.level = l); };
for (const p of P) lvl(p);
const solidMats = new Set(res.filter((r) => !(r.thinBox < 8e-5)).map((r) => r.mat));
console.log('\nprints (level = 1 on a solid, 2 on another print, ...):');
console.log('lvl  offset     gap under(µm)  material (shared with solids?)            name   [lies on]');
for (const p of [...P].sort((a, b) => a.name.localeCompare(b.name))) {
  const u = p.under.sort((a, b) => a.gap - b.gap);
  console.log(String(p.level).padStart(2), ' ', (p.off ? p.off.join(',') : 'none').padEnd(8), ' ', (u.length ? (u[0].gap * 1e6).toFixed(0) : '').padStart(6), '       ', (p.mat + (solidMats.has(p.mat) ? ' (shared)' : '') + (p.transparent ? ' (transparent)' : '')).padEnd(40), p.name, u.length ? '  [' + u.map((x) => x.name).join(', ') + ']' : '', p.vis ? '' : ' (hidden)');
}
const same = P.filter((p) => p.under.some((u) => { const q = P.find((x) => x.name === u.name); return q && JSON.stringify(q.off) === JSON.stringify(p.off) && !p.transparent && !q.transparent; }));
console.log(`\nprints that lie on another print with the same offset: ${same.length}`);
for (const p of same) console.log('   ', p.name, '(' + p.mat + ')', 'on', p.under.map((u) => u.name).join(', '));
if (OUT) fs.writeFileSync(OUT, JSON.stringify(res));
