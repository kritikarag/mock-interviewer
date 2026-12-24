// "Grill me on my project" in the real extension in real VS Code (code-server), with a real model on the bridge.
//
// Open code-server on a project folder (WS), for example the job-queue service project.py writes to OUTDIR/proj.
// Checks: the round in the picker, the "Your project" choices, the link check, reading the open folder, the
// "What I understood" preview with a correction, files opening with lines highlighted when the interviewer asks
// about code, and the scorecard's "What you said vs what the code shows".
// Setup as for ui.js: OUT, WS, code-server on 127.0.0.1:8099 with BRIDGE=$OUT/bridge and HOME=$OUT/home.
const { chromium } = require('playwright');
const fs = require('fs');
const OUT = process.env.OUT || '/tmp/mi-up', WS = process.env.WS || '/tmp/mi-upws';
fs.mkdirSync(OUT + '/shots', { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const checks = [];
const check = (n, ok, d = '') => {
  checks.push({ check: n, ok: !!ok, detail: String(d).slice(0, 400) });
  console.log(new Date().toISOString().slice(11, 19), ok ? 'PASS' : 'FAIL', n, ok ? '' : d);
  fs.writeFileSync(`${OUT}/ui-project.json`, JSON.stringify(checks, null, 1));
};

(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  let n = 0;
  const shot = (name) => page.screenshot({ path: `${OUT}/shots/up-${String(++n).padStart(2, '0')}-${name}.png` });
  async function W() { for (let i = 0; i < 120; i++) { for (const f of page.frames()) { try { if (await f.$('#generate')) return f; } catch {} } await sleep(500); } throw new Error('no panel'); }
  const tabs = () => page.locator('.tabs-container .tab').allInnerTexts();
  async function waitFor(desc, fn, timeout = 900000) {
    const t = Date.now();
    while (Date.now() - t < timeout) { try { const v = await fn(); if (v) return v; } catch {} await sleep(500); }
    console.log('timed out waiting for ' + desc); return null;
  }
  const interviewerCount = async (w) => w.locator('#log .msg:not(.me):not(.sys):not(.err)').count();
  async function say(w, text) {
    const before = await interviewerCount(w);
    await w.locator('#composer').fill(text); await w.locator('#send').click();
    await waitFor('reply', async () => (await interviewerCount(w)) > before, 600000);
  }

  try {
    await page.goto(`http://127.0.0.1:8099/?folder=${WS}`); await page.waitForSelector('.monaco-workbench', { timeout: 120000 }); await sleep(6000);
    await page.keyboard.press('F1'); await sleep(600); await page.keyboard.type('Mock Interviewer: New interview'); await sleep(800); await page.keyboard.press('Enter');
    const w = await W(); await sleep(2500);
    if (await w.locator('#savedCard').isVisible()) { await w.locator('#discardSaved').click(); await sleep(1500); }

    // 1. Setup
    await w.locator('#fields .card', { hasText: 'Software engineering' }).click();
    const round = w.locator('#rounds .card', { hasText: 'Grill me on my project' });
    check('"Grill me on my project" is a round', await round.count() === 1);
    await round.click(); await sleep(500);
    check('it asks for your project instead of topics and language', await w.locator('#projWrap').isVisible()
      && !(await w.locator('#topics').isVisible()) && !(await w.locator('#langWrap').isVisible()));
    check('the open folder is picked by default', await w.locator('#projOpen').isChecked());
    check('the button says "Read my project"', (await w.locator('#generate').innerText()).includes('Read my project'));
    await w.locator('#projLink').check(); await sleep(300);
    await w.locator('#projUrl').fill('not a link'); await w.locator('#generate').click(); await sleep(500);
    check('a bad link is caught before anything runs', /Paste a link like/.test(await w.locator('#summary').innerText()) && await w.locator('#setup').isVisible(),
      await w.locator('#summary').innerText());
    await w.locator('#projOpen').check(); await sleep(300);
    check('the link box hides again for the open folder', !(await w.locator('#projUrl').isVisible()));
    await w.locator('#projPart').fill('All of it: the API, the queue and the worker');
    await w.locator('#answers .card', { hasText: 'Type' }).click();
    await w.locator('#durs button', { hasText: '30' }).click();
    await w.locator('#projWrap').scrollIntoViewIfNeeded(); await shot('setup');

    // 2. Reading and the preview
    await w.locator('#generate').click();
    await waitFor('preview', () => w.locator('#preview').isVisible());
    await shot('preview');
    check('the preview says what was read', /Read .+: \d+ files, [\d,]+ lines of code/.test(await w.locator('#pvStats').innerText()), await w.locator('#pvStats').innerText());
    const understood = await w.locator('#pvUnderstood').innerText();
    check('the preview shows "What I understood" about the project', understood.length > 60 && /queue|webhook|job/i.test(understood), understood);
    check('you can correct it', await w.locator('#pvCorrect').isVisible());
    await w.locator('#pvCorrect').fill('The worker runs as its own process, not a thread.');

    // 3. The interview
    await w.locator('#start').click();
    await waitFor('first question', async () => (await interviewerCount(w)) > 0, 600000);
    await sleep(1500); await shot('started');
    check('the round starts with the pitch stage', /Pitch/.test(await w.locator('#stages').innerText()));
    await say(w, 'relay is a webhook delivery service I built alone: you POST a job, it goes into SQLite, and a worker process delivers it with retries.');
    // Go to the code walk-through, where it points at code.
    for (let i = 0; i < 3; i++) {
      const before = await interviewerCount(w);
      await w.locator('#next').click();
      await waitFor('stage question', async () => (await interviewerCount(w)) > before, 600000); await sleep(800);
    }
    const opened = await waitFor('a project file opens', async () => (await tabs()).some((t) => /worker\.py|queue\.py|app\.py/.test(t)), 120000);
    await sleep(1500); await shot('code-opened');
    check('the interviewer opens the code it asks about, in the editor', !!opened, JSON.stringify(await tabs()));
    const highlighted = await page.locator('.monaco-editor [class*="ced-"]').count().catch(() => 0);
    check('...with the lines highlighted', highlighted > 0, highlighted);
    await say(w, 'deliver posts the payload and treats any 2xx as success. Every request has a 10 second timeout, so a slow endpoint cannot block the worker.');
    await sleep(1500); await shot('claim-reply');

    // 4. Scorecard
    await w.locator('#endLink').click();
    await waitFor('scorecard', () => w.locator('#score').isVisible(), 900000);
    await sleep(1500);
    await w.locator('#scClaims').scrollIntoViewIfNeeded().catch(() => {}); await shot('scorecard');
    const claims = await w.locator('#scClaims').innerText().catch(() => '');
    check('the scorecard shows "What you said vs what the code shows"', /What you said vs what the code shows/.test(claims), claims);
    check('...including the timeout claim the code contradicts', /timeout/i.test(claims) && /didn't match/.test(claims), claims);
  } catch (e) {
    check('test ran to the end', false, e.stack);
  }
  console.log(`${checks.filter((c) => c.ok).length}/${checks.length}`);
  await b.close();
})();
