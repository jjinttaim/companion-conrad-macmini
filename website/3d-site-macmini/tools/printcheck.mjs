// Do the prints hold their place against the surface under them?
// A print (label, letters, colour cell) is a flat mesh a few hundredths of a millimetre above a surface. Where the
// depth values of the two come out too close, the surface shows through the print in patches that change as the
// camera sways: flicker. For every scene this draws the model from many poses of the idle sway into a picture that
// holds, for each pixel, which mesh won the depth test there (no lighting, no smoothing), in four ways:
//   page    as the page draws it (prints pulled toward the camera by the page's polygon offset)
//   before  with that offset switched off (the page before the fix, and the first 3D site)
//   pulled  every print pulled hard (offset -3 for each layer of print)   } two independent pictures of where
//   lifted  every print moved 0.25 mm off its surface for each layer      } a print should be seen
// A pixel counts as lost by a print when both "pulled" and "lifted" show the print there and the page shows the
// surface under it (or a print under it). Taking both keeps their own side effects out: a hard pull paints a print
// over parts that stand in front of it, and a lift shifts its outline by a fraction of a pixel.
// A print is a flat mesh (thinner than 0.08 mm) whose material is used by flat meshes only: the page's own rule.
// A flat mesh that shares its material with solid parts is a face of a part, not a print (the camera's front).
// It also lists where the page shows a print although the pictures without any offset show a part that is not
// the print's own surface (the price of the offset: a fringe of about one pixel at the foot of a part that stands
// on a print).
// Needs a debug build (tools/debug_build.sh) served on PORT.
// usage: PORT=8767 [DPR=1] [DUMP=<dir>] node tools/printcheck.mjs [poses per scene, default 30] [width] [height] [scenes, e.g. 0,6,7]
// BASES=1 also lists what each print was found to lie on. DUMP=<dir> also writes, for the worst pose of a scene where 4 or more pixels are lost, the page's picture and the lost pixels.
import puppeteer from 'puppeteer-core';
import fs from 'fs';
const sharp = process.env.DUMP ? (await import('sharp')).default : null; // DUMP writes pictures with sharp (it comes with @gltf-transform/cli)
if (process.env.DUMP) fs.mkdirSync(process.env.DUMP, { recursive: true });
const [N = '30', W = '1440', H = '900', SC = '0,1,2,3,4,5,6,7'] = process.argv.slice(2);
const browser = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: true, args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--hide-scrollbars'] });
const page = await browser.newPage();
page.on('pageerror', (e) => console.log('pageerror', e.message));
await page.setViewport({ width: +W, height: +H, deviceScaleFactor: +(process.env.DPR || 1) });
await page.goto(`http://127.0.0.1:${process.env.PORT || '8767'}/index.html`, { waitUntil: 'domcontentloaded' });
await page.waitForFunction(() => window.__cm && window.__cm.ready && window.__dbg, { timeout: 120000 });
await page.evaluate(() => { document.documentElement.style.scrollSnapType = 'none'; });
const keys = await page.evaluate(() => [...document.querySelectorAll('.beat')].map((b) => b.dataset.k));
// which meshes are prints: decided once, with every part at rest (a later scene shrinks the parts it hides)
await page.evaluate(() => {
  const { scene, THREE } = window.__dbg, s = new THREE.Vector3(), sz = new THREE.Vector3(), flat = new Map(), solid = new Set();
  scene.updateMatrixWorld(true);
  scene.traverse((o) => {
    if (!o.isMesh) return;
    if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
    o.geometry.boundingBox.getSize(sz); o.getWorldScale(s);
    const ext = [sz.x * s.x, sz.y * s.y, sz.z * s.z], k = ext.indexOf(Math.min(...ext));
    if (ext[k] < 8e-5) flat.set(o.uuid, k); else solid.add(o.material);
  });
  window.__pc = { flat, solid };
});
const sum = { now: 0, before: 0, posesNow: 0, posesBefore: 0, poses: 0 };
for (const f of SC.split(',').map(Number)) {
  const y = await page.evaluate((f) => window.__cm.scrollFor(f), f);
  await page.evaluate((y) => window.scrollTo(0, Math.max(0, y)), y);
  await new Promise((r) => setTimeout(r, 2500));
  const res = await page.evaluate((N, DUMP) => {
    const { scene, camera, renderer, THREE, M, tgt } = window.__dbg;
    const gl = renderer.getContext();
    const W = gl.drawingBufferWidth, H = gl.drawingBufferHeight;
    const rt = new THREE.WebGLRenderTarget(W, H, { depthBuffer: true, samples: 0, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
    scene.updateMatrixWorld(true);
    // what is drawn: opaque meshes, and see-through ones only if they leave depth behind (none do on this page)
    const meshes = [], hidden = [], warn = [];
    scene.traverse((o) => {
      if (o.isLine || o.isPoints || o.isSprite) { hidden.push(o); return; }
      if (!o.isMesh) return;
      const m = o.material;
      if (m.transparent && !m.depthWrite) { hidden.push(o); return; }
      if (m.alphaTest > 0) warn.push('alpha test on ' + o.name);
      meshes.push(o);
    });
    const c = new THREE.Vector3();
    const info = meshes.map((o, i) => {
      const g = o.geometry, m = o.material;
      if (!g.boundingBox) g.computeBoundingBox();
      const flat = window.__pc.flat.has(o.uuid), k = flat ? window.__pc.flat.get(o.uuid) : 0;
      const axis = new THREE.Vector3(+(k === 0), +(k === 1), +(k === 2)).transformDirection(o.matrixWorld);
      const box = new THREE.Box3().copy(g.boundingBox).applyMatrix4(o.matrixWorld);
      const idm = new THREE.MeshBasicMaterial({ side: m.side, toneMapped: false, fog: false, depthTest: m.depthTest, depthWrite: m.depthWrite, transparent: m.transparent, colorWrite: !m.transparent });
      idm.color.setRGB(((i + 1) & 255) / 255, ((i + 1) >> 8) / 255, 1, THREE.LinearSRGBColorSpace);
      return { o, m, idm, flat, axis, box, h: box.getCenter(c).dot(axis), sign: 0, level: 1, pos: o.position.clone(),
        pageOff: m.polygonOffset ? [m.polygonOffsetFactor, m.polygonOffsetUnits] : null };
    });
    for (const d of info) d.print = d.flat && !window.__pc.solid.has(d.m) && !d.m.transparent && !/^Flocking/.test(d.m.name);
    const prints = info.filter((d) => d.print);
    const faces = info.filter((d) => d.flat && !d.print).map((d) => d.o.name + ' (' + d.m.name + ')');
    const buf = () => new Uint8Array(W * H * 4);
    const bg = scene.background, col = new THREE.Color(), al = renderer.getClearAlpha();
    renderer.getClearColor(col);
    const idPass = (out, off, lift) => {
      for (const d of info) {
        const o = off(d);
        d.idm.polygonOffset = !!o; d.idm.polygonOffsetFactor = o ? o[0] : 0; d.idm.polygonOffsetUnits = o ? o[1] : 0;
        d.o.material = d.idm;
        if (d.print) {
          d.o.position.copy(d.pos);
          const l = lift ? lift(d) : 0;
          if (l) d.o.position.add(c.copy(d.axis).multiplyScalar(l).applyMatrix3(new THREE.Matrix3().setFromMatrix4(d.o.parent.matrixWorld).invert()));
          d.o.updateMatrixWorld(true);
        }
      }
      for (const o of hidden) { o.__v = o.visible; o.visible = false; }
      scene.background = null; renderer.setClearColor(0x000000, 0);
      renderer.setRenderTarget(rt); renderer.clear(); renderer.render(scene, camera);
      renderer.readRenderTargetPixels(rt, 0, 0, W, H, out);
      renderer.setRenderTarget(null); scene.background = bg; renderer.setClearColor(col, al);
      for (const o of hidden) o.visible = o.__v;
      for (const d of info) { d.o.material = d.m; if (d.print) { d.o.position.copy(d.pos); d.o.updateMatrixWorld(true); } }
    };
    const id = (b, i) => b[i] | (b[i + 1] << 8);
    // which way is "off the surface" for each print: the way in which it stays in view when moved 0.25 mm
    const A = buf(), B = buf(), C = buf(), D = buf();
    idPass(A, () => null, () => 2.5e-4); idPass(B, () => null, () => -2.5e-4);
    // ... and what it lies on: whatever comes into view in its place when it is moved 0.25 mm the other way
    const base = info.map(() => new Set());
    {
      const up = new Map(), dn = new Map(), under = new Map();
      for (let i = 0; i < W * H * 4; i += 4) {
        const a = id(A, i), b = id(B, i); up.set(a, (up.get(a) || 0) + 1); dn.set(b, (dn.get(b) || 0) + 1);
        if (a !== b) { under.set(a * 4096 + b, (under.get(a * 4096 + b) || 0) + 1); under.set(b * 4096 + a, (under.get(b * 4096 + a) || 0) + 1); }
      }
      info.forEach((d, i) => {
        if (!d.print) return;
        const u = up.get(i + 1) || 0, v = dn.get(i + 1) || 0; d.sign = u > v ? 1 : v > u ? -1 : 0; d.seen = Math.max(u, v);
        d.bases = [];
        for (const [key, n] of under) if (Math.floor(key / 4096) === i + 1) d.bases.push([key % 4096, n]);
        // the surface under the print: the part that fills most of its place, and any other that fills a tenth (8 pixels or more)
        const all = d.bases.reduce((t, r) => t + r[1], 0), top = Math.max(0, ...d.bases.map((r) => r[1]));
        for (const [x, n] of d.bases) if (n === top || (n >= 8 && n >= 0.1 * all)) base[i].add(x);
      });
    }
    // layers: a print lies on another one when the two are parallel, overlap, and it is up to 0.5 mm further off the surface
    for (let pass = 0; pass < 3; pass++) for (const q of prints) for (const p of prints) {
      if (p === q || !q.sign || Math.abs(p.axis.dot(q.axis)) < 0.99) continue;
      const gap = (q.h - p.box.getCenter(c).dot(q.axis)) * q.sign;
      if (gap > 1e-7 && gap < 5e-4 && q.level <= p.level && q.box.clone().expandByScalar(5e-4).intersectsBox(p.box)) q.level = p.level + 1;
    }
    const rel = camera.position.clone().sub(tgt), dist = rel.length();
    const el0 = Math.asin(rel.y / dist), az0 = Math.atan2(rel.x, rel.z), DEG = Math.PI / 180;
    const pose = (k) => {
      const T = k * 1.37;
      const az = az0 + 1.4 * Math.sin(T * 0.21) * DEG, el = el0 + 0.6 * Math.sin(T * 0.17 + 1) * DEG;
      camera.position.set(tgt.x + dist * Math.sin(az) * Math.cos(el), tgt.y + dist * Math.sin(el), tgt.z + dist * Math.cos(az) * Math.cos(el));
      camera.lookAt(tgt); camera.updateMatrixWorld();
      const near = Math.max(0.01, M.bounds.distanceToPoint(camera.position) * 0.7);
      const far = Math.max(near * 2, camera.position.distanceTo(M.sphere.center) + M.sphere.radius * 1.1);
      camera.near = near; camera.far = far; camera.updateProjectionMatrix();
    };
    const isPrint = new Uint8Array(info.length + 2); info.forEach((d, i) => { if (d.print) isPrint[i + 1] = 1; });
    const under = (p, x) => isPrint[x] || base[p - 1].has(x); // x is the surface under print p, or another print
    const per = new Map(), bleed = new Map(), tot = { now: [], before: [], seen: [], other: [] };
    let worst = null;
    for (let k = 0; k < N; k++) {
      pose(k);
      idPass(A, (d) => d.pageOff);                                             // page
      idPass(B, () => null);                                                   // before
      idPass(C, (d) => (d.print ? [-3 * d.level, -3 * d.level] : null));       // pulled
      idPass(D, () => null, (d) => d.sign * d.level * 2.5e-4);                 // lifted
      let now = 0, before = 0, seen = 0, other = 0; const lostPx = [];
      const pn = new Map(), pb = new Map(), bl = new Map();
      for (let i = 0; i < W * H * 4; i += 4) {
        const a = id(A, i), b = id(B, i), g1 = id(C, i), g2 = id(D, i);
        if (g1 === g2 && isPrint[g1]) {
          seen++;
          if (a !== g1) { if (under(g1, a)) { now++; pn.set(g1 * 4096 + a, (pn.get(g1 * 4096 + a) || 0) + 1); lostPx.push(i >> 2); } else other++; }
          if (b !== g1 && under(g1, b)) { before++; pb.set(g1, (pb.get(g1) || 0) + 1); }
        } else if (isPrint[a] && b === g2 && b !== a && !under(a, b)) bl.set(a * 4096 + b, (bl.get(a * 4096 + b) || 0) + 1);
      }
      tot.now.push(now); tot.before.push(before); tot.seen.push(seen); tot.other.push(other);
      const add = (map, key, n, which) => { let r = map.get(key); if (!r) map.set(key, (r = { now: [], before: [] })); r[which].push(n); };
      for (const [key, n] of pn) add(per, key, n, 'now');
      for (const [key, n] of pb) add(per, 'b' + key, n, 'before');
      for (const [key, n] of bl) { let r = bleed.get(key); if (!r) bleed.set(key, (r = [])); r.push(n); }
      if (DUMP && now >= 4 && (!worst || now > worst.n)) {
        // the page's own picture of this pose, cropped around the lost pixels
        renderer.render(scene, camera);
        const full = buf(); gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, full);
        let x0 = W, x1 = 0, y0 = H, y1 = 0;
        for (const j of lostPx) { const x = j % W, yy = (j / W) | 0; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, yy); y1 = Math.max(y1, yy); }
        const cx0 = Math.max(0, x0 - 30), cx1 = Math.min(W - 1, x1 + 30), cy0 = Math.max(0, y0 - 24), cy1 = Math.min(H - 1, y1 + 24);
        const cw = cx1 - cx0 + 1, ch = cy1 - cy0 + 1;
        if (cw * ch < 300000) {
          const lost = new Set(lostPx), a = [], b = [];
          for (let yy = cy1; yy >= cy0; yy--) for (let x = cx0; x <= cx1; x++) { const j = yy * W + x, i = j * 4; a.push(full[i], full[i + 1], full[i + 2]); if (lost.has(j)) b.push(255, 0, 255); else b.push(full[i] >> 1, full[i + 1] >> 1, full[i + 2] >> 1); }
          worst = { n: now, k, w: cw, h: ch, a, b };
        }
      }
    }
    rt.dispose(); for (const d of info) d.idm.dispose();
    const name = (i) => (i ? info[i - 1].o.name : '(background)');
    const rows = [...per].filter(([key]) => typeof key === 'number').map(([key, r]) => ({ print: name(Math.floor(key / 4096)), under: name(key % 4096), poses: r.now.filter((x) => x >= 4).length, max: Math.max(...r.now) })).sort((a, b) => b.max - a.max);
    const rowsB = [...per].filter(([key]) => typeof key === 'string').map(([key, r]) => ({ print: name(+key.slice(1)), poses: r.before.filter((x) => x >= 4).length, max: Math.max(...r.before) })).sort((a, b) => b.max - a.max);
    const bleeds = [...bleed].map(([key, r]) => ({ print: name(Math.floor(key / 4096)), over: name(key % 4096), poses: r.length, max: Math.max(...r) })).sort((a, b) => b.max - a.max);
    const bases = prints.filter((d) => d.seen > 0).map((d) => d.o.name + ' on ' + d.bases.sort((a, b) => b[1] - a[1]).map(([x, n]) => (base[info.indexOf(d)].has(x) ? '' : '(not: ') + (x ? info[x - 1].o.name : 'background') + ' ' + n + (base[info.indexOf(d)].has(x) ? '' : ')')).join(', '));
    return { warn, faces, bases, prints: prints.length, inView: prints.filter((d) => d.seen > 0).length, stacked: prints.filter((d) => d.level > 1).map((d) => d.o.name + ' (layer ' + d.level + ')'),
      depthBits: gl.getParameter(gl.DEPTH_BITS), tot, rows, rowsB, bleeds, worst };
  }, +N, !!process.env.DUMP);
  const t = res.tot, n4 = (v) => v.filter((x) => x >= 4).length;
  sum.now += Math.max(...t.now); sum.before += Math.max(...t.before); sum.posesNow += n4(t.now); sum.posesBefore += n4(t.before); sum.poses += t.now.length;
  console.log(`scene ${f} ${keys[f]}: ${res.inView} of ${res.prints} prints in view, about ${Math.round(t.seen.reduce((a, b) => a + b, 0) / t.seen.length)} print pixels` + (res.warn.length ? '  WARNING ' + res.warn.join('; ') : ''));
  console.log(`   before (no offset): prints lose 4 or more pixels in ${n4(t.before)}/${N} poses, at most ${Math.max(...t.before)} px in one pose`);
  for (const r of res.rowsB.slice(0, 6)) if (r.max >= 4) console.log(`        ${r.print.padEnd(26)} ${String(r.poses).padStart(3)}/${N} poses, at most ${r.max} px`);
  console.log(`   page:               prints lose 4 or more pixels in ${n4(t.now)}/${N} poses, at most ${Math.max(...t.now)} px in one pose`);
  for (const r of res.rows.slice(0, 8)) console.log(`        ${r.print.padEnd(26)} to ${r.under.padEnd(24)} ${String(r.poses).padStart(3)}/${N} poses with 4 or more, at most ${r.max} px`);
  const bsum = res.bleeds.reduce((a, r) => a + r.max, 0);
  console.log(`   page shows a print over a part that is not its own surface: ${res.bleeds.length} pairs, at most ${bsum} px together`);
  for (const r of res.bleeds.slice(0, 6)) console.log(`        ${r.print.padEnd(26)} over ${r.over.padEnd(24)} ${String(r.poses).padStart(3)}/${N} poses, at most ${r.max} px`);
  if (f === +SC.split(',')[0]) console.log('   prints on prints:', res.stacked.join(', ') || 'none', '\n   flat but not a print (material shared with solid parts, see-through, or a lining):', res.faces.join(', '));
  if (process.env.BASES) for (const b of res.bases) console.log('        ' + b);
  if (res.worst) {
    const d = res.worst, z = 3, mk = (px) => sharp(Buffer.from(px), { raw: { width: d.w, height: d.h, channels: 3 } }).resize(d.w * z, d.h * z, { kernel: 'nearest' }).png().toBuffer();
    const [pa, pb] = [await mk(d.a), await mk(d.b)];
    await sharp({ create: { width: d.w * z * 2 + 8, height: d.h * z, channels: 3, background: '#5a5a5a' } }).composite([{ input: pa, left: 0, top: 0 }, { input: pb, left: d.w * z + 8, top: 0 }]).png().toFile(`${process.env.DUMP}/scene${f}_worst.png`);
    console.log(`   wrote scene${f}_worst.png (pose ${d.k}, ${d.n} px lost; left = the page, right = the lost pixels in magenta)`);
  }
}
console.log(`all scenes: poses where prints lose 4 or more pixels: before ${sum.posesBefore}/${sum.poses}, page ${sum.posesNow}/${sum.poses}; worst pose of each scene added up: before ${sum.before} px, page ${sum.now} px`);
await browser.close();
