// Flicker hunt: hold each scene, hide everything but the WebGL canvas, grab a run of frames.
// usage: [PORT=8765] node flick.mjs <outdir> [width] [height] [scenes, e.g. 0,1,2] [frames] [dpr]
import puppeteer from 'puppeteer-core';
import fs from 'fs';
const [out = '/tmp/flick', W = '1440', H = '900', scenes = '0,1,2,3,4,5,6,7', N = '16', dpr = '1'] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const b = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: 'new',
  args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const p = await b.newPage();
const errs = [];
p.on('pageerror', (e) => errs.push(String(e)));
p.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errs.push(m.type() + ': ' + m.text()); });
await p.setViewport({ width: +W, height: +H, deviceScaleFactor: +dpr });
await p.goto(`http://127.0.0.1:${process.env.PORT || '8765'}/` + (process.env.PAGE || 'index.html'), { waitUntil: 'load' });
await p.waitForFunction(() => window.__cm && window.__cm.ready, { timeout: 90000 });
await p.addStyleTag({ content: '.stage>svg,.stage>.layer,.beats,header.top{visibility:hidden!important}' });
await p.evaluate(() => { document.documentElement.style.scrollSnapType = 'none'; });
const clip = await p.evaluate(() => { const r = document.getElementById('gl').getBoundingClientRect(); return { x: r.x, y: Math.max(0, r.y), width: r.width, height: Math.min(r.height, innerHeight) }; });
for (const s of scenes.split(',').map(Number)) {
  await p.evaluate((i) => scrollTo(0, window.__cm.anchors()[i]), s);
  await new Promise((r) => setTimeout(r, 2500));
  const t0 = Date.now();
  for (let k = 0; k < +N; k++) {
    await p.screenshot({ path: `${out}/s${s}_${String(k).padStart(2, '0')}.png`, captureBeyondViewport: false });
  }
  console.log('scene', s, 'frames', N, 'ms', Date.now() - t0);
}
console.log('clip', clip, 'errors', errs);
await b.close();
