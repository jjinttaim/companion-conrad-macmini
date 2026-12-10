// Mac mini version: where is the router's icon in each scene, how visible is it, and does it sit on another icon?
// usage: [PORT=8765] node routericon.mjs [width] [height]
import puppeteer from 'puppeteer-core';
const [W = '1440', H = '900'] = process.argv.slice(2);
const browser = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: true, args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--hide-scrollbars'] });
const page = await browser.newPage();
const errs = [];
page.on('pageerror', (e) => errs.push(e.message));
await page.setViewport({ width: +W, height: +H, deviceScaleFactor: 1 });
await page.goto(`http://127.0.0.1:${process.env.PORT || '8765'}/index.html`, { waitUntil: 'domcontentloaded' });
await page.waitForFunction(() => window.__cm && window.__cm.ready, { timeout: 120000 });
await page.evaluate(() => { document.documentElement.style.scrollSnapType = 'none'; });
const keys = await page.evaluate(() => [...document.querySelectorAll('.beat')].map((b) => b.dataset.k));
const rows = [];
for (const f of [0, 0.25, 0.5, 0.75, 1, 2, 3, 4, 5, 5.5, 6, 6.2, 7]) {
  const y = await page.evaluate((f) => window.__cm.scrollFor(f), f);
  await page.evaluate((y) => window.scrollTo(0, Math.max(0, y)), y);
  await new Promise((r) => setTimeout(r, 900));
  rows.push(await page.evaluate((f) => {
    const nodes = [...document.querySelectorAll('.node')];
    const box = (n) => { const r = n.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2, r: r.width / 2, op: +n.style.opacity }; };
    const isRouter = (n) => n.innerHTML.includes('M8.5 9.5a5 5');
    const rt = nodes.find(isRouter);
    const b = box(rt);
    let hit = '';
    for (const n of nodes) {
      if (n === rt) continue;
      const o = box(n);
      if (o.op > 0.05 && b.op > 0.05 && Math.hypot(o.x - b.x, o.y - b.y) < o.r + b.r + 4) hit += ' overlaps another icon';
    }
    return `f ${f.toFixed(2)} (tau ${window.__cm.progress().toFixed(2)}): router icon opacity ${b.op.toFixed(2)} at ${Math.round(b.x)},${Math.round(b.y)}${hit}`;
  }, f));
}
console.log(`${W}x${H} scenes ${keys.join(' ')}`);
console.log(rows.join('\n'));
console.log('errors:', errs.length ? errs.join(' | ') : 'none');
await browser.close();
