// Compare two GLB files mesh by mesh: vertex counts and the largest position difference.
// usage: node tools/glbdiff.mjs a.glb b.glb
// The scene builder does not always write the points of a few parts (screws, rounded bodies) in the same order,
// so two builds of the model can differ in bytes while every point is in the same place. This tells the two apart.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import crypto from 'crypto';
const [a, b] = process.argv.slice(2);
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const da = await io.read(a), db = await io.read(b);
const info = (doc) => {
  const m = new Map();
  for (const n of doc.getRoot().listNodes()) {
    const mesh = n.getMesh(); if (!mesh) continue;
    const prims = mesh.listPrimitives().map((p) => {
      const pos = p.getAttribute('POSITION'); const idx = p.getIndices();
      return { n: pos.getCount(), pos: Array.from(pos.getArray()), idx: idx ? Array.from(idx.getArray()) : [], hp: crypto.createHash('md5').update(Buffer.from(pos.getArray().buffer, pos.getArray().byteOffset, pos.getArray().byteLength)).digest('hex') };
    });
    m.set(n.getName(), { prims, t: n.getTranslation(), r: n.getRotation(), s: n.getScale() });
  }
  return m;
};
const A = info(da), B = info(db);
let same = 0, diff = 0;
for (const [name, x] of A) {
  const y = B.get(name);
  if (!y) { console.log('only in A:', name); continue; }
  let d = '';
  if (JSON.stringify([x.t, x.r, x.s]) !== JSON.stringify([y.t, y.r, y.s])) d += ' transform';
  x.prims.forEach((p, i) => {
    const q = y.prims[i];
    if (!q) { d += ` prim${i} missing`; return; }
    if (p.hp === q.hp && JSON.stringify(p.idx) === JSON.stringify(q.idx)) return;
    if (p.n !== q.n) { d += ` prim${i} verts ${p.n} vs ${q.n}`; return; }
    let mx = 0; for (let k = 0; k < p.pos.length; k++) mx = Math.max(mx, Math.abs(p.pos[k] - q.pos[k]));
    // same set of points in another order?
    const key = (arr) => { const s = []; for (let k = 0; k < arr.length; k += 3) s.push(arr.slice(k, k + 3).map((v) => v.toFixed(6)).join(',')); return s.sort().join(';'); };
    d += ` prim${i} same count, max diff ${mx.toExponential(2)}${key(p.pos) === key(q.pos) ? ' (same points, other order)' : ''}${JSON.stringify(p.idx) !== JSON.stringify(q.idx) ? ' idx differs' : ''}`;
  });
  if (d) { diff++; console.log(name + ':' + d); } else same++;
}
for (const name of B.keys()) if (!A.has(name)) console.log('only in B:', name);
console.log('nodes with mesh:', A.size, 'same:', same, 'different:', diff);
