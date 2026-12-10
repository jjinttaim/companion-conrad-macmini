// Behaviour checks for the story clock: snapping, links, focus, wheel smoothing, no-WebGL, reduced motion.
// usage: [PORT=8765] [OUT=/tmp] node behave.mjs   (OUT is where the no-WebGL screenshot goes)
import puppeteer from 'puppeteer-core';
const W = 1440, H = 900;
const args = ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--hide-scrollbars'];
const browser = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: true, args });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function open(opts = {}) {
  const page = await browser.newPage();
  const errs = [];
  page.on('pageerror', (e) => errs.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });
  if (opts.reduce) await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);
  if (opts.noGL) await page.evaluateOnNewDocument(() => { const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (t, ...a) { return /webgl/i.test(t) ? null : g.call(this, t, ...a); }; });
  await page.setViewport({ width: opts.w || W, height: opts.h || H, deviceScaleFactor: 1 });
  await page.goto(`http://127.0.0.1:${process.env.PORT || '8765'}/index.html` + (opts.hash || ''), { waitUntil: 'domcontentloaded' });
  await page.waitForFunction((noGL) => window.__cm && (noGL || window.__cm.ready), { timeout: 120000 }, !!opts.noGL);
  await sleep(500);
  return { page, errs };
}
const jump = (page, y) => page.evaluate((y) => { const h = document.documentElement; h.style.scrollSnapType = 'none'; window.scrollTo({ top: y, behavior: 'instant' }); h.style.scrollSnapType = ''; }, y);

// 1. snapping near and between scenes
{
  const { page, errs } = await open();
  const an = await page.evaluate(() => window.__cm.anchors());
  const out = [];
  for (const [lab, y] of [['exec-30vh', an[2] - 270], ['exec+20vh', an[2] + 180], ['exec+40vh', an[2] + 360], ['mid exec/audit', (an[2] + an[3]) / 2]]) {
    await jump(page, y); await page.mouse.move(W / 2, H / 2); await page.mouse.wheel({ deltaY: 1 }); await sleep(1300);
    const r = await page.evaluate(() => ({ y: scrollY, f: window.__cm.progress() }));
    out.push(`${lab}: ${Math.round(y)} -> ${Math.round(r.y)} (f ${r.f.toFixed(2)})`);
  }
  console.log('snap |', out.join(' | '));
  // 2. wheel step smoothing: one 120px step, sample the clock
  await jump(page, an[2] + 300); await sleep(800);
  const f0 = await page.evaluate(() => window.__cm.progress());
  await page.mouse.wheel({ deltaY: 120 });
  const tr = [];
  for (let k = 0; k < 8; k++) { await sleep(60); tr.push((await page.evaluate(() => window.__cm.progress())).toFixed(3)); }
  console.log(`wheel step from f=${f0.toFixed(3)} target ${(await page.evaluate(() => window.__cm.target())).toFixed(3)}: ${tr.join(' ')}`);
  // 3. links into the story
  const lk = [];
  for (const sel of ['a.more[href="#decide"]', '.top nav a[href="#privacy"]', 'a.brand']) {
    await jump(page, sel === 'a.brand' ? an[5] : 0); await sleep(300);
    if (sel === 'a.brand') { await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' })); await sleep(200); await jump(page, an[5]); await sleep(300); }
    const vis = await page.$eval(sel, (a) => { const r = a.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; });
    if (!vis) { lk.push(`${sel}: not on screen`); continue; }
    await page.click(sel); await sleep(2600);
    lk.push(`${sel} -> y ${Math.round(await page.evaluate(() => scrollY))} f ${(await page.evaluate(() => window.__cm.progress())).toFixed(2)} hash ${await page.evaluate(() => location.hash)}`);
  }
  console.log('links |', lk.join(' | '));
  // 4. Tab to the approve button from the top
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' })); await sleep(400);
  await page.evaluate(() => document.querySelector('a.more').focus()); await sleep(200);
  let found = false;
  for (let k = 0; k < 6 && !found; k++) { await page.keyboard.press('Tab'); await sleep(150); found = await page.evaluate(() => document.activeElement && document.activeElement.id === 'approve'); }
  await sleep(2600);
  console.log(`tab to approve: focused=${found} f=${(await page.evaluate(() => window.__cm.progress())).toFixed(2)} button on screen=${await page.$eval('#approve', (b) => { const r = b.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; })}`);
  console.log('errors:', errs.length ? errs.slice(0, 4).join(' | ') : 'none');
  await page.close();
}
// 5. deep link
{
  const { page, errs } = await open({ hash: '#brain' });
  await sleep(1200);
  console.log(`deep link #brain: f=${(await page.evaluate(() => window.__cm.progress())).toFixed(2)} errors=${errs.length}`);
  await page.close();
}
// 6. no WebGL: copy still moves
{
  const { page, errs } = await open({ noGL: true });
  const an = await page.evaluate(() => window.__cm.anchors());
  await jump(page, an[3]); await sleep(900);
  const r = await page.evaluate(() => ({ f: window.__cm.progress(), cls: document.documentElement.className, top: Math.round(document.querySelectorAll('.beat')[3].querySelector('.copy').getBoundingClientRect().top) }));
  await page.screenshot({ path: (process.env.OUT || '/tmp') + '/nogl.png' });
  console.log(`no WebGL: class="${r.cls}" f=${r.f.toFixed(2)} audit copy top=${r.top} errors=${errs.length ? errs.join(' | ') : 'none'}`);
  await page.close();
}
// 7. reduced motion
{
  const { page, errs } = await open({ reduce: true });
  const an = await page.evaluate(() => window.__cm.anchors());
  await page.evaluate((y) => window.scrollTo({ top: y, behavior: 'instant' }), an[4] + 100); await sleep(700);
  const r = await page.evaluate(() => ({ snap: getComputedStyle(document.documentElement).scrollSnapType, f: window.__cm.progress(), t: window.__cm.target() }));
  console.log(`reduced motion: snap=${r.snap} f=${r.f.toFixed(3)} (target ${r.t.toFixed(3)}) errors=${errs.length ? errs.join(' | ') : 'none'}`);
  await page.close();
}
await browser.close();
