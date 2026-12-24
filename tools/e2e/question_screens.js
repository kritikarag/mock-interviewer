// The building and ready screens in real VS Code, with a debugging question from a real model on the bridge.
// Same setup as ui.js. Checks that the panel shows no internal steps, files or checks, that the title and summary don't
// name the bug, and that the question still opens in the editor when the interview starts.
const { chromium } = require('playwright');
const fs = require('fs');
const OUT = process.env.OUT || '/tmp/mi-screens', WS = process.env.WS || '/tmp/mi-screensws', PORT = process.env.PORT || 8099;
fs.mkdirSync(OUT + '/shots', { recursive: true });
const checks = [];
const check = (n, ok, d = '') => {
  checks.push({ check: n, ok: !!ok, detail: String(d).slice(0, 400) });
  console.log(ok ? 'PASS' : 'FAIL', n, ok ? '' : d);
  fs.writeFileSync(`${OUT}/report.json`, JSON.stringify(checks, null, 1));
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch();
  const page = await (await b.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 2 })).newPage();
  let n = 0;
  const shot = (name) => page.screenshot({ path: `${OUT}/shots/${++n}-${name}.png` });
  async function W() { for (let i = 0; i < 120; i++) { for (const f of page.frames()) { try { if (await f.$('#generate')) return f; } catch {} } await sleep(500); } throw new Error('no panel'); }
  async function waitFor(desc, fn, timeout = 900000) {
    const t = Date.now();
    while (Date.now() - t < timeout) { try { if (await fn()) return; } catch {} await sleep(500); }
    throw new Error('timed out waiting for ' + desc);
  }
  try {
    await page.goto(`http://127.0.0.1:${PORT}/?folder=${WS}`);
    await page.waitForSelector('.monaco-workbench', { timeout: 120000 }); await sleep(5000);
    await page.keyboard.press('F1'); await sleep(700); await page.keyboard.type('Mock Interviewer: New interview', { delay: 15 });
    await sleep(900); await page.keyboard.press('Enter');
    const w = await W();
    await w.locator('#langs .chip', { hasText: /^C\+\+$/ }).waitFor();
    await w.locator('#rounds button', { hasText: 'Debugging' }).click();
    await w.locator('#topics .chip', { hasText: 'Arrays' }).click();
    await w.locator('#langs .chip', { hasText: /^C\+\+$/ }).click();
    await w.locator('#diffs button', { hasText: 'Easy' }).click();
    await w.locator('#durs button', { hasText: '30' }).click();
    await w.locator('#generate').click(); await sleep(1500);
    const building = await w.locator('#generating').innerText();
    check('building screen has one progress bar', (await w.locator('#generating .working').count()) === 1 && await w.locator('#generating').isVisible());
    check('building screen shows no internal steps', !/tests|reference|draft|workspace/i.test(building), building);
    await shot('building');
    await waitFor('preview', () => w.locator('#preview').isVisible()); await sleep(500); await shot('ready');
    const pv = await w.locator('#preview').innerText();
    check('ready screen lists no files or checks', !/PROBLEM\.md|\.cpp|CMake|Created in|Checked before|reference/i.test(pv), pv);
    check('title and summary do not name the bug', !/off.by.one|the candidate/i.test(pv), pv);
    check('hidden tests note is still there', /\d+ hidden tests/.test(pv), pv);
    await w.locator('#start').click();
    await waitFor('interview', () => w.locator('#interview').isVisible());
    await waitFor('greeting', async () => (await w.locator('#log').innerText()).trim().length > 20); await sleep(2000); await shot('interview');
    const tabs = await page.locator('.tabs-container .tab').allInnerTexts();
    check('the problem and code open when the interview starts', tabs.some((t) => /PROBLEM/.test(t)) && tabs.some((t) => /\.cpp/.test(t)), tabs.join(' | '));
  } catch (e) { check('script finished', false, e.message); await shot('error'); }
  fs.writeFileSync(`${OUT}/bridge/DONE`, '');
  await b.close();
  process.exit(checks.every((c) => c.ok) ? 0 : 1);
})();
