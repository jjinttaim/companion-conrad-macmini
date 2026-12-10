// Screenshot the 3D site at each story beat with headless Chrome (software WebGL).
// usage: [PORT=8765] node shot.mjs <outdir> <width> <height> [beats...|all] [--press]
import puppeteer from 'puppeteer-core';
import fs from 'fs';

const [outdir, W = '1440', H = '900', ...rest] = process.argv.slice(2);
const press = rest.includes('--press');
const wanted = rest.filter((a) => !a.startsWith('--'));
fs.mkdirSync(outdir, { recursive: true });
const browser = await puppeteer.launch({
  executablePath: '/usr/bin/google-chrome',
  headless: true,
  args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--enable-webgl', '--hide-scrollbars'],
});
const page = await browser.newPage();
const logs = [];
page.on('console', (m) => logs.push(m.type() + ': ' + m.text()));
page.on('pageerror', (e) => logs.push('pageerror: ' + e.message));
page.on('requestfailed', (r) => logs.push('requestfailed: ' + r.url() + ' ' + (r.failure() && r.failure().errorText)));
await page.setViewport({ width: +W, height: +H, deviceScaleFactor: 1 });
await page.goto(`http://127.0.0.1:${process.env.PORT || '8765'}/index.html`, { waitUntil: 'domcontentloaded', timeout: 60000 });
await page.waitForFunction(() => window.__cm && window.__cm.ready, { timeout: 120000 }).catch(() => logs.push('model not ready'));
await new Promise((r) => setTimeout(r, 1500));
await page.evaluate(() => { document.documentElement.style.scrollSnapType = 'none'; });
const anchors = await page.evaluate(() => window.__cm.anchors());

const keys = await page.evaluate(() => [...document.querySelectorAll('.beat')].map((b) => b.dataset.k));
const list = wanted.length && wanted[0] !== 'all' ? wanted : keys.map((k) => k);
for (const item of list) {
  // item may be a key or a fractional progress like 3.6
  let y;
  let name = item;
  if (/^[0-9.]+$/.test(item)) {
    const f = parseFloat(item);
    y = await page.evaluate((f) => window.__cm.scrollFor(f), f);
    name = 'f' + item;
  } else {
    y = anchors[keys.indexOf(item)];
  }
  await page.evaluate((y) => window.scrollTo(0, Math.max(0, y)), y);
  await new Promise((r) => setTimeout(r, 900));
  if (press && item === 'holds') {
    await page.click('#approve');
    await new Promise((r) => setTimeout(r, 1200));
    name += '-pressed';
  }
  const f = await page.evaluate(() => window.__cm.progress());
  await page.screenshot({ path: `${outdir}/${name}.png` });
  console.log(name, 'y=', Math.round(y), 'f=', f.toFixed(2));
}
console.log(logs.slice(0, 30).join('\n'));
await browser.close();
