// Drives the real extension in real VS Code (code-server 4.150 = VS Code 1.150) in Chromium.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const OUT = process.env.OUT || '/tmp/mi-ui', SHOTS = OUT + '/shots', HOME = OUT + '/home', WS = process.env.WS || '/tmp/mi-uiws';
fs.mkdirSync(SHOTS, { recursive: true });
const checks = []; let shotN = 0;
const log = (...a) => { console.log(new Date().toISOString().slice(11, 19), ...a); };
function check(name, ok, detail = '') { checks.push({ check: name, ok: !!ok, detail: String(detail).slice(0, 300) }); log(ok ? 'PASS' : 'FAIL', name, ok ? '' : detail); fs.writeFileSync(OUT + '/report.json', JSON.stringify(checks, null, 1)); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  const shot = async (name) => { await page.screenshot({ path: `${SHOTS}/${String(++shotN).padStart(2, '0')}-${name}.png` }); };
  async function W(timeout = 60000) {
    const t = Date.now();
    while (Date.now() - t < timeout) {
      for (const f of page.frames()) { try { if (await f.$('#generate')) return f; } catch {} }
      await sleep(500);
    }
    throw new Error('panel webview not found');
  }
  const visible = async (sel) => { const w = await W(); return w.locator(sel).isVisible().catch(() => false); };
  async function waitFor(desc, fn, timeout = 900000) {
    const t = Date.now();
    while (Date.now() - t < timeout) { try { const v = await fn(); if (v) return v; } catch {} await sleep(1000); }
    throw new Error('timed out waiting for ' + desc);
  }
  async function palette(cmd) {
    await page.keyboard.press('F1'); await sleep(700);
    await page.keyboard.type(cmd, { delay: 15 }); await sleep(900);
    await page.keyboard.press('Enter'); await sleep(1500);
  }
  const logText = async () => (await W()).locator('#log').innerText();
  const tabs = async () => page.locator('.tabs-container .tab').allInnerTexts();
  const statusText = async () => page.locator('.statusbar').innerText();
  async function openWs() {
    await page.goto(`http://127.0.0.1:8099/?folder=${WS}`);
    await page.waitForSelector('.monaco-workbench', { timeout: 120000 }); await sleep(6000);
  }
  try {
    await openWs(); await shot('workbench');
    await palette('Mock Interviewer: New interview');
    const w = await W(); await sleep(3000); await shot('setup');
    check('New interview command opens the panel on the setup screen', await w.locator('#setup').isVisible());
    const langs = await w.locator('#langs .chip').evaluateAll((els) => els.map((e) => ({ name: e.innerText.trim(), disabled: e.disabled, title: e.title })));
    check('language list shows installed languages (and greys out missing ones)', langs.length >= 7 && langs.find((l) => l.name === 'Python' && !l.disabled), JSON.stringify(langs));
    fs.writeFileSync(OUT + '/langs.json', JSON.stringify(langs, null, 1));
    await w.locator('#fields button', { hasText: 'Software engineering' }).click();
    await w.locator('#rounds button', { hasText: 'Algorithms' }).click();
    await w.locator('#topics .chip', { hasText: 'Arrays' }).click();
    await w.locator('#topics .chip', { hasText: 'Hash maps' }).click().catch(() => {});
    await w.locator('#custom').fill('sliding window').catch(() => {});
    await w.locator('#langs .chip', { hasText: /^Python$/ }).click();
    await w.locator('#diffs button', { hasText: 'Easy' }).click();
    await w.locator('#durs button', { hasText: '30' }).click();
    await w.locator('#styles button', { hasText: 'Friendly' }).click();
    await shot('setup-filled');
    check('setup choices can be selected', (await w.locator('#langs .chip.sel').innerText()).trim() === 'Python');
    await w.locator('#generate').click(); await sleep(1500); await shot('generating');
    check('Generate shows one progress bar and no internal steps', (await visible('#generating .working')) && !/tests|reference|draft/i.test(await w.locator('#generating').innerText()));
    await waitFor('preview', () => visible('#preview')); await sleep(800); await shot('preview');
    const title1 = await w.locator('#pvTitle').innerText();
    check('question preview shows title, summary and tags, and no file list', title1 && (await w.locator('#pvSummary').innerText()) && !/PROBLEM\.md|Created in your workspace|Checked before/.test(await w.locator('#preview').innerText()), title1);
    await w.locator('#regen').click(); await sleep(1500);
    await waitFor('regenerated preview', async () => (await visible('#preview')) && (await w.locator('#pvTitle').innerText()) !== title1);
    const title2 = await w.locator('#pvTitle').innerText(); await shot('preview-regenerated');
    check('"Different question" makes a new question', title2 !== title1, `${title1} -> ${title2}`);
    await w.locator('#back').click(); await sleep(500);
    check('Back returns to setup with choices kept', (await visible('#setup')) && (await w.locator('#langs .chip.sel').innerText()).trim() === 'Python');
    await w.locator('#generate').click();
    await waitFor('preview 3', () => visible('#preview')); await sleep(800);
    await w.locator('#start').click();
    await waitFor('interview screen', () => visible('#interview'));
    await waitFor('greeting', async () => (await logText()).trim().length > 20); await sleep(1500); await shot('interview-start');
    check('Start opens the interview with a greeting', (await logText()).length > 20, (await logText()).slice(0, 200));
    const t1 = await tabs();
    check('challenge files open in the editor (PROBLEM.md + code file)', t1.some((x) => x.includes('PROBLEM.md')) && t1.length >= 2, JSON.stringify(t1));
    check('stage bar and goal are shown', (await w.locator('#stages').innerText()).length > 0 && (await w.locator('#goal').innerText()).length > 0);
    check('status bar shows the interview clock', /Mock|:\d\d/.test(await statusText()), (await statusText()).slice(0, 200));
    // chat
    let before = (await logText()).length;
    await w.locator('#composer').fill('Can the input string be empty, and what should I return then?');
    await w.locator('#send').click();
    await waitFor('reply', async () => (await logText()).length > before + 70); await sleep(1500); await shot('chat');
    check('sending a message gets an interviewer reply', true);
    // think aloud
    await w.locator('.mode[data-mode="think"]').click();
    await w.locator('#composer').fill('Thinking aloud: two pointers, move the left one when a character repeats.');
    await w.locator('#send').click(); await sleep(2000); await shot('think-aloud');
    check('"Think aloud" notes are accepted (shown in the log)', (await logText()).includes('two pointers'));
    await w.locator('.mode[data-mode="say"]').click();
    // tests on stub
    await w.locator('#tests').click();
    await waitFor('tests badge', async () => /\d+\/\d+|✗|✓/.test(await w.locator('#testsBadge').innerText()), 300000); await sleep(1000); await shot('tests-stub');
    check('Run tests (button) runs the tests and shows a failing count', !/green/.test(await w.locator('#testsBadge').getAttribute('class')), await w.locator('#testsBadge').innerText());
    // hint
    before = (await logText()).length;
    await w.locator('#hint').click();
    await waitFor('hint', async () => (await logText()).length > before + 30); await sleep(4000); await shot('hint');
    check('Hint button gives a hint and counts it', /1/.test(await w.locator('#hintBadge').innerText()), await w.locator('#hintBadge').innerText());
    // next stage
    const st1 = await w.locator('#goal').innerText();
    await w.locator('#next').click(); await sleep(4000); await shot('next-stage');
    check('"Done: go to next stage" moves to the next stage', (await w.locator('#goal').innerText()) !== st1, st1);
    // pause via keyboard shortcut from the editor
    await page.locator('.monaco-editor').first().click().catch(() => {});
    await page.keyboard.press('Control+Alt+KeyP'); await sleep(3000); await shot('paused-shortcut');
    check('Ctrl+Alt+P pauses: pause screen shows', await visible('#pause'));
    check('while paused, challenge files are closed', !(await tabs()).some((t) => t.includes('PROBLEM.md')), JSON.stringify(await tabs()));
    await sleep(4000);
    await w.locator('#resume').click(); await sleep(3000); await shot('resumed');
    check('Resume hides the pause screen and reopens files', !(await visible('#pause')) && (await tabs()).some((t) => t.includes('PROBLEM.md')), JSON.stringify(await tabs()));
    // pause via palette, then save and finish later
    await palette('Mock Interviewer: Pause or resume'); await sleep(1500);
    check('palette "Pause or resume" pauses', await visible('#pause'));
    await w.locator('#saveLater').click(); await sleep(3000); await shot('saved-for-later');
    check('Save and finish later returns to setup with a resume card', (await visible('#setup')) && (await visible('#savedCard')));
    // "close VS Code": reload the whole window
    await openWs();
    await palette('Mock Interviewer: New interview'); await sleep(3000);
    const w2 = await W(); await shot('reopened-saved-card');
    check('after reopening VS Code, the saved interview is offered', await w2.locator('#savedCard').isVisible(), await w2.locator('#savedTitle').innerText().catch(() => ''));
    await w2.locator('#resumeSaved').click();
    await waitFor('interview after resume', async () => (await W()).locator('#interview').isVisible()); await sleep(2500); await shot('resumed-saved');
    check('resuming a saved interview restores the chat', (await logText()).includes('empty'), (await logText()).slice(0, 200));
    const w3 = await W();
    if (await w3.locator('#pause').isVisible()) await w3.locator('#resume').click();
    await sleep(2000);
    // solve: copy the reference into the workspace
    const gen = path.join(HOME, '.mock-interviewer/generated');
    const dirs = fs.readdirSync(gen).map((d) => path.join(gen, d)).filter((d) => fs.existsSync(d + '/reference'));
    const folder = fs.readdirSync(WS + '/mock-interviews').map((d) => path.join(WS, 'mock-interviews', d)).sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)[0];
    const ref = dirs.find((d) => path.basename(d) === path.basename(folder)) + '/reference';
    for (const f of fs.readdirSync(ref, { recursive: true })) { const src = path.join(ref, f); if (fs.statSync(src).isFile()) fs.copyFileSync(src, path.join(folder, f)); }
    await page.locator('.monaco-editor').first().click().catch(() => {});
    await page.keyboard.press('Control+Alt+KeyT');
    await waitFor('green badge', async () => /green/.test(await (await W()).locator('#testsBadge').getAttribute('class')), 300000); await sleep(1000); await shot('tests-pass');
    check('Ctrl+Alt+T runs tests; badge turns green after solving', true, await (await W()).locator('#testsBadge').innerText());
    // to the end via next until finish
    for (let i = 0; i < 8; i++) {
      const nx = await (await W()).locator('#next').innerText();
      if (/Finish/i.test(nx)) break;
      await (await W()).locator('#next').click(); await sleep(3500);
    }
    await shot('last-stage');
    check('last stage shows "Finish and grade"', /Finish/i.test(await (await W()).locator('#next').innerText()));
    await (await W()).locator('#next').click();
    await waitFor('scorecard', async () => (await W()).locator('#score').isVisible()); await sleep(1500); await shot('scorecard');
    const sc = await (await W()).locator('#score').innerText();
    check('grading shows the scorecard (overall, dimensions, verdict, next focus)', /\d/.test(await (await W()).locator('#scOverall').innerText()) && (await (await W()).locator('#scDims').innerText()).length > 20, sc.slice(0, 300));
    check('status bar clears after grading', !/\d+:\d\d/.test(await statusText()), (await statusText()).slice(0, 120));
    await (await W()).locator('#practise').click();
    await waitFor('practise preview', async () => (await W()).locator('#preview').isVisible()); await sleep(800); await shot('practise-gap');
    check('"Practise this gap" writes a new question', (await (await W()).locator('#pvTitle').innerText()).length > 3, await (await W()).locator('#pvTitle').innerText());
    await (await W()).locator('#back').click(); await sleep(500);
    // discard a saved interview: start, save, discard
    await (await W()).locator('#generate').click();
    await waitFor('preview 5', async () => (await W()).locator('#preview').isVisible());
    await (await W()).locator('#start').click();
    await waitFor('greeting 2', async () => (await logText()).trim().length > 20);
    await (await W()).locator('#pauseBtn').click(); await sleep(1500);
    await (await W()).locator('#saveLater').click(); await sleep(2500);
    await (await W()).locator('#discardSaved').click(); await sleep(2000); await shot('discarded');
    check('Discard removes the saved interview', !(await (await W()).locator('#savedCard').isVisible()));
    // end from palette
    await (await W()).locator('#generate').click();
    await waitFor('preview 6', async () => (await W()).locator('#preview').isVisible());
    await (await W()).locator('#start').click();
    await waitFor('greeting 3', async () => (await logText()).trim().length > 20);
    await palette('Mock Interviewer: End session and grade');
    await waitFor('scorecard 2', async () => (await W()).locator('#score').isVisible()); await shot('end-from-palette');
    check('palette "End session and grade" grades the interview', true);
    await palette('Mock Interviewer: Choose model'); await sleep(1500); await shot('choose-model');
    const qp = await page.locator('.quick-input-widget').innerText().catch(() => '');
    check('palette "Choose model" offers the two roles', /Interviewer/.test(qp) && /Grader/.test(qp), qp.slice(0, 200));
    await page.keyboard.press('Escape');
  } catch (e) {
    check('no crash', false, e.stack || String(e)); await shot('crash').catch(() => {});
  }
  fs.writeFileSync(OUT + '/bridge/DONE', '');
  log(`${checks.filter((c) => c.ok).length}/${checks.length} checks passed`);
  await browser.close();
})();
