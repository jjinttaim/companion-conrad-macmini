// Approve-button check: the round cap must survive the text change, and the button must reset when you scroll back up.
// usage: [PORT=8765] node press.mjs
import puppeteer from 'puppeteer-core';
const b = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: 'new',
  args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const p = await b.newPage();
const errs = [];
p.on('pageerror', (e) => errs.push(String(e)));
p.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });
await p.setViewport({ width: 1440, height: 900 });
await p.goto(`http://127.0.0.1:${process.env.PORT || '8765'}/index.html`, { waitUntil: 'load' });
await p.waitForFunction(() => window.__cm && window.__cm.ready, { timeout: 60000 });
const state = () => p.evaluate(() => {
  const btn = document.getElementById('approve');
  return { text: btn.textContent, cap: !!btn.querySelector('.cap'), disabled: btn.disabled, live: document.getElementById('live').textContent, tau: +window.__cm.progress().toFixed(2) };
});
const idx = await p.evaluate(() => [...document.querySelectorAll('.copy')].findIndex((c) => c.contains(document.getElementById('approve'))));
await p.evaluate(() => { document.documentElement.style.scrollSnapType = 'none'; });
await p.evaluate((i) => scrollTo(0, window.__cm.anchors()[i]), idx);
await new Promise((r) => setTimeout(r, 2500));
console.log('scene', idx, 'before press', await state());
await p.click('#approve');
await new Promise((r) => setTimeout(r, 600));
console.log('after press ', await state());
await p.evaluate(() => scrollTo(0, 0));
await new Promise((r) => setTimeout(r, 2500));
console.log('back at top ', await state());
await p.evaluate((i) => scrollTo(0, window.__cm.anchors()[i]), idx);
await new Promise((r) => setTimeout(r, 2500));
console.log('return      ', await state());
console.log('errors', errs);
await b.close();
