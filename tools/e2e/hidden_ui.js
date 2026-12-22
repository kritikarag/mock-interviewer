// Hidden grading tests in the real extension in real VS Code (code-server), with a real model on the bridge.
// Setup as for ui.js: OUT, WS, code-server on 127.0.0.1:8099 with BRIDGE=$OUT/bridge, HOME=$OUT/home and
// bridge-lm installed. Generates a Python question, checks the hidden tests show on the preview and during the
// interview, puts a candidate's (flawed) solution in the file, ends the interview and checks the scorecard.
// FLAWED_FILE and FLAWED_PATH: the candidate code to write (a file holding it, and its path in the question folder).
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const OUT = process.env.OUT || '/tmp/mi-hidden', WS = process.env.WS || '/tmp/mi-hiddenws';
fs.mkdirSync(OUT + '/shots', { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const checks = [];
const check = (n, ok, d = '') => {
  checks.push({ check: n, ok: !!ok, detail: String(d).slice(0, 400) });
  console.log(new Date().toISOString().slice(11, 19), ok ? 'PASS' : 'FAIL', n, ok ? '' : d);
  fs.writeFileSync(`${OUT}/hidden-ui.json`, JSON.stringify(checks, null, 1));
};
// A headless browser has no speech: a silent stand-in keeps talk-back quiet.
const SILENT_SPEECH = () => {
  const synth = { speaking: false, pending: false, paused: false, getVoices: () => [], speak(u) { setTimeout(() => u.onend && u.onend({}), 10); },
                  cancel() {}, addEventListener() {}, removeEventListener() {}, pause() {}, resume() {} };
  Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
  window.SpeechSynthesisUtterance = function (text) { this.text = text; };
};

(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1400, height: 900 } });
  await ctx.addInitScript(SILENT_SPEECH);
  const page = await ctx.newPage();
  let n = 0;
  const shot = (name) => page.screenshot({ path: `${OUT}/shots/hidden-${String(++n).padStart(2, '0')}-${name}.png` });
  async function W() { for (let i = 0; i < 240; i++) { for (const f of page.frames()) { try { if (await f.$('#generate')) return f; } catch {} } await sleep(500); } throw new Error('no panel'); }
  async function waitFor(desc, fn, timeout = 900000) {
    const t = Date.now();
    while (Date.now() - t < timeout) { try { const v = await fn(); if (v) return v; } catch {} await sleep(1000); }
    throw new Error('timed out waiting for ' + desc);
  }
  const visible = async (sel) => (await W()).locator(sel).isVisible().catch(() => false);
  async function palette(cmd) { await page.keyboard.press('F1'); await sleep(700); await page.keyboard.type(cmd, { delay: 15 }); await sleep(900); await page.keyboard.press('Enter'); await sleep(1500); }
  try {
    await page.goto(`http://127.0.0.1:8099/?folder=${WS}`);
    await page.waitForSelector('.monaco-workbench', { timeout: 120000 }); await sleep(6000);
    await palette('Mock Interviewer: New interview');
    let w = await W(); await sleep(3000);
    await w.locator('#types button', { hasText: 'Algorithms' }).click();
    await w.locator('#topics .chip', { hasText: 'Arrays' }).click();
    await w.locator('#langs .chip', { hasText: /^Python$/ }).click();
    await w.locator('#diffs button', { hasText: 'Medium' }).click();
    await w.locator('#durs button', { hasText: '45' }).click();
    await w.locator('#generate').click(); await sleep(1500);
    const steps = await w.locator('#steps').innerText();
    check('building steps include "Check the hidden tests"', steps.includes('Check the hidden tests'), steps);
    await waitFor('hidden step running or done', async () => /•|✓/.test(await w.locator('#steps .step:nth-child(4) .dot').innerText()));
    await shot('generating');
    await waitFor('preview', () => visible('#preview')); await sleep(800); await shot('preview');
    const pv = await w.locator('#pvHidden').innerText().catch(() => '');
    check('preview shows how many hidden tests there are', (await visible('#pvHidden')) && /\d+ hidden tests/.test(pv), pv);
    const files = await w.locator('#pvFiles').innerText();
    check('hidden test files are not listed among the workspace files', !/hidden/i.test(files), files);
    await w.locator('#start').click();
    await waitFor('interview', () => visible('#interview'));
    await waitFor('greeting', async () => (await w.locator('#log').innerText()).trim().length > 20); await sleep(1500);
    const note = await w.locator('#hiddenNote').innerText().catch(() => '');
    check('interview shows "+ N hidden tests run when you finish"', (await visible('#hiddenNote')) && /hidden tests run when you finish/.test(note), note);
    await shot('interview');
    // The candidate writes their solution (straight into the file, as the editor would save it).
    const qdir = fs.readdirSync(path.join(WS, 'mock-interviews')).map((d) => path.join(WS, 'mock-interviews', d))
      .sort((a, c) => fs.statSync(c).mtimeMs - fs.statSync(a).mtimeMs)[0];
    check('no hidden test file in the question folder', !fs.readdirSync(qdir).some((f) => /hidden/i.test(f)), fs.readdirSync(qdir).join(', '));
    fs.writeFileSync(path.join(qdir, process.env.FLAWED_PATH), fs.readFileSync(process.env.FLAWED_FILE, 'utf8'));
    await sleep(2000);
    await w.locator('#tests').click();
    await waitFor('tests badge', async () => /\d+\/\d+/.test(await w.locator('#testsBadge').innerText()), 300000); await sleep(1500);
    await shot('tests-run');
    // End and grade.
    await w.locator('#endLink').click(); await sleep(1500);
    const confirm = page.locator('.monaco-dialog-box button, .dialog-buttons a, .monaco-button', { hasText: /End|Grade|Yes/ }).first();
    if (await confirm.isVisible().catch(() => false)) await confirm.click();
    await waitFor('hidden tests message', async () => (await w.locator('#log').innerText()).includes('hidden tests'), 120000);
    await shot('running-hidden');
    await waitFor('scorecard', () => visible('#score'), 900000); await sleep(1500);
    w = await W();
    const sc = await w.locator('#scHidden').innerText().catch(() => '');
    check('scorecard has a Hidden tests block with "N of M passed"', (await visible('#scHidden')) && /Hidden tests[\s\S]*\d+ of \d+ passed/.test(sc), sc);
    await shot('scorecard');
    const failed = w.locator('#scHidden details:has(pre)').first();
    if (await failed.count()) {
      await failed.locator('summary').click(); await sleep(600);
      const detail = await failed.locator('pre').innerText();
      check('a failed hidden test opens to show what went wrong', detail.trim().length > 10, detail);
      await shot('scorecard-detail');
    } else {
      check('a failed hidden test opens to show what went wrong', false, 'no failed test to open');
    }
    const reportDir = path.join(process.env.HOME_DIR || OUT + '/home', '.mock-interviewer', 'sessions');
    const md = fs.readdirSync(reportDir).filter((f) => f.endsWith('.md')).map((f) => fs.readFileSync(path.join(reportDir, f), 'utf8')).join('\n');
    check('the full report beside the editor has the hidden test results', /## Hidden tests: \d+ of \d+ passed/.test(md), md.slice(0, 300));
  } catch (e) {
    check('run finished without errors', false, e.stack || e);
    await shot('error').catch(() => {});
  }
  fs.writeFileSync(OUT + '/bridge/DONE', '');
  await b.close();
  const bad = checks.filter((c) => !c.ok);
  console.log(bad.length ? `${bad.length} FAILED` : `ALL ${checks.length} PASSED`);
  process.exit(bad.length ? 1 : 0);
})();
