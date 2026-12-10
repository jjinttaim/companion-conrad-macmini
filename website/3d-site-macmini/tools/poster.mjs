// Still picture for the loading screen and for browsers without WebGL: the first scene with the page text hidden.
// usage: [PORT=8765] node poster.mjs <out.png>   (then convert to site/poster.jpg, 1600 x 1000, JPEG quality as in the README)
import puppeteer from 'puppeteer-core';
const b = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', headless: true, args: ['--no-sandbox', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--hide-scrollbars'] });
const p = await b.newPage();
await p.setViewport({ width: 1600, height: 1000, deviceScaleFactor: 1 });
await p.goto(`http://127.0.0.1:${process.env.PORT || '8765'}/index.html`, { waitUntil: 'domcontentloaded' });
await p.waitForFunction(() => window.__cm && window.__cm.ready, { timeout: 120000 });
await p.addStyleTag({ content: '.beats,.top,.loader{visibility:hidden!important}' });
await p.evaluate(() => window.scrollTo(0, 0));
await new Promise((r) => setTimeout(r, 2000));
await p.screenshot({ path: process.argv[2] || '/tmp/poster.png' });
await b.close();
