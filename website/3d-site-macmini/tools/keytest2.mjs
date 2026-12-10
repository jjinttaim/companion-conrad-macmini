// Keyboard check: PageDown, PageUp and Space step one scene at a time; Space on the approve button presses it.
// usage: [PORT=8765] node keytest2.mjs [width] [height] [busy]
import puppeteer from 'puppeteer-core';
const [W = '1440', H = '900', busy = ''] = process.argv.slice(2);
const browser = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: true, args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--hide-scrollbars'] });
const page = await browser.newPage();
await page.setViewport({ width: +W, height: +H, deviceScaleFactor: 1 });
await page.goto(`http://127.0.0.1:${process.env.PORT || '8765'}/index.html`, { waitUntil: 'domcontentloaded' });
await page.waitForFunction(() => window.__cm && window.__cm.ready, { timeout: 120000 });
if (busy) await page.evaluate(() => { const f = () => { const t = performance.now(); while (performance.now() - t < 220) {} requestAnimationFrame(f); }; requestAnimationFrame(f); });
await page.mouse.click(+W - 30, +H - 30);
const seq = [];
for (const key of ['PageDown', 'PageDown', 'Space', 'PageDown', 'PageDown', 'PageDown', 'PageDown', 'PageDown', 'PageUp', 'PageUp', 'PageDown', 'PageDown']) {
  await page.keyboard.press(key === 'Space' ? ' ' : key);
  await new Promise((r) => setTimeout(r, busy ? 2200 : 1000));
  seq.push(await page.evaluate((key) => `${key}:${Math.round(scrollY)}/f${window.__cm.progress().toFixed(1)}`, key));
}
console.log(`${W}x${H}${busy ? ' busy' : ''}`, seq.join('  '));
// Space on the focused approve button must press it, not scroll
await page.evaluate(() => { const y = window.__cm.anchors()[6]; document.documentElement.style.scrollSnapType = 'none'; window.scrollTo({ top: y, behavior: 'instant' }); document.documentElement.style.scrollSnapType = ''; });
await new Promise((r) => setTimeout(r, 1500));
await page.focus('#approve');
const y0 = await page.evaluate(() => scrollY);
await page.keyboard.press(' ');
await new Promise((r) => setTimeout(r, 800));
console.log('space on button:', await page.evaluate((y0) => `moved ${Math.round(scrollY - y0)}px, live="${document.getElementById('live').textContent}"`, y0));
await browser.close();
