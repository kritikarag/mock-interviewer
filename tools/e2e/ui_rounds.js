// Drives the real extension in real VS Code (code-server) through the interview-type picker and conversation rounds.
// Same setup as ui.js: bridge-lm installed, code-server started with BRIDGE=$OUT/bridge and HOME=$OUT/home.
const { chromium } = require('playwright');
const fs = require('fs');
const OUT = process.env.OUT || '/tmp/mi-rounds', SHOTS = OUT + '/shots', WS = process.env.WS || '/tmp/mi-roundsws';
const PORT = process.env.PORT || 8099;
fs.mkdirSync(SHOTS, { recursive: true });
const checks = []; let shotN = 0;
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);
function check(name, ok, detail = '') { checks.push({ check: name, ok: !!ok, detail: String(detail).slice(0, 400) }); log(ok ? 'PASS' : 'FAIL', name, ok ? '' : detail); fs.writeFileSync(OUT + '/report.json', JSON.stringify(checks, null, 1)); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 2 });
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
  const vis = async (sel) => (await W()).locator(sel).isVisible().catch(() => false);
  const txt = async (sel) => (await W()).locator(sel).innerText().catch(() => '');
  async function waitFor(desc, fn, timeout = 1800000) {
    const t = Date.now();
    while (Date.now() - t < timeout) { try { const v = await fn(); if (v) return v; } catch {} await sleep(1000); }
    throw new Error('timed out waiting for ' + desc);
  }
  async function palette(cmd) {
    await page.keyboard.press('F1'); await sleep(700);
    await page.keyboard.type(cmd, { delay: 15 }); await sleep(900);
    await page.keyboard.press('Enter'); await sleep(1500);
  }
  const tabs = async () => page.locator('.tabs-container .tab').allInnerTexts();
  const logLen = async () => (await txt('#log')).length;
  async function sendAnswer(text) {
    const w = await W(); const before = await logLen();
    await w.locator('#composer').fill(text); await w.locator('#send').click();
    await waitFor('reply', async () => (await logLen()) > before + text.length + 40);
    await sleep(1500);
  }
  async function generateAndPreview(label) {
    const w = await W();
    await w.locator('#generate').click(); await sleep(1200); await shot(label + '-generating');
    const steps = await txt('#steps');
    await waitFor(label + ' preview', () => vis('#preview')); await sleep(800); await shot(label + '-preview');
    return steps;
  }
  try {
    await page.goto(`http://127.0.0.1:${PORT}/?folder=${WS}`);
    await page.waitForSelector('.monaco-workbench', { timeout: 120000 }); await sleep(6000);
    await palette('Mock Interviewer: New interview');
    let w = await W(); await sleep(2500); await shot('setup');
    const fields = await w.locator('#fields button').allInnerTexts();
    check('setup shows the interview types', fields.length === 10 && fields.some((f) => /Machine learning/.test(f)) && fields.some((f) => /Cybersecurity/.test(f)) && fields.some((f) => /Any other role/.test(f)), JSON.stringify(fields));

    // ---- ML: concepts deep dive -------------------------------------------------
    await w.locator('#fields button', { hasText: 'Machine learning' }).click(); await sleep(400);
    const rounds = await w.locator('#rounds button').evaluateAll((els) => els.map((e) => ({ t: e.innerText.replace(/\s+/g, ' '), d: e.disabled })));
    check('ML offers concepts, ML coding and behavioural rounds', ['Concepts deep dive', 'ML coding', 'Behavioural'].every((n) => rounds.some((r) => r.t.includes(n) && !r.d)), JSON.stringify(rounds));
    check('rounds that need an unbuilt workspace show "Coming soon" and cannot be picked', rounds.some((r) => /ML system design/.test(r.t) && /Coming soon/.test(r.t) && r.d), JSON.stringify(rounds));
    await w.locator('#rounds button', { hasText: 'Concepts deep dive' }).click(); await sleep(300);
    check('a conversation round hides the language picker', !(await vis('#langWrap')));
    check('the workspace note says it is a conversation', /Conversation/.test(await txt('#wsNote')), await txt('#wsNote'));
    const topics = await w.locator('#topics .chip').allInnerTexts();
    check('topics change to the field\'s topics', topics.includes('Evaluation') && !topics.includes('Hash maps'), JSON.stringify(topics));
    await w.locator('#topics .chip', { hasText: 'Evaluation' }).click();
    await w.locator('#diffs button', { hasText: 'Medium' }).click();
    await w.locator('#durs button', { hasText: '30' }).click();
    await shot('ml-concepts-setup');
    check('summary line describes the round', /Concepts deep dive · Machine learning \/ AI · Evaluation · Medium · 30 min/.test(await txt('#summary')), await txt('#summary'));
    const steps = await generateAndPreview('ml-concepts');
    check('progress steps describe a question plan', /question plan/.test(steps), steps);
    const tags = await txt('#pvTags');
    check('preview tags show the round and field, no language', /Concepts deep dive/.test(tags) && /Machine learning/.test(tags) && !/Python/.test(tags), tags);
    check('preview says the questions are kept hidden', /questions/.test(await txt('#pvCheck')), await txt('#pvCheck'));
    check('files are the brief and notes', /PROBLEM\.md/.test(await txt('#pvFiles')) && /notes\.md/.test(await txt('#pvFiles')), await txt('#pvFiles'));
    await w.locator('#start').click();
    await waitFor('interview', () => vis('#interview'));
    await waitFor('greeting', async () => (await logLen()) > 20); await sleep(2500); await shot('ml-concepts-start');
    check('the interviewer opens with a question', /\?/.test(await txt('#log')), (await txt('#log')).slice(0, 300));
    const t1 = await tabs();
    check('the round brief and notes.md open in the editor', t1.some((t) => t.includes('PROBLEM.md')) && t1.some((t) => t.includes('notes.md')), JSON.stringify(t1));
    check('there is no Run tests button in a conversation round', !(await vis('#tests')));
    check('stages fit the round', /Warm-up/.test(await txt('#stages')) && /Scenario/.test(await txt('#stages')), await txt('#stages'));
    await sendAnswer('I have about three years of ML work: churn and fraud classifiers, and evaluating an LLM summariser.');
    await w.locator('#next').click(); await sleep(5000);
    await sendAnswer('Accuracy can hide a lot when classes are imbalanced: with 1% fraud, predicting "not fraud" always gets 99%. I would look at precision, recall, PR-AUC, and the cost of each error type, then pick a threshold on validation data.');
    await shot('ml-concepts-chat');
    check('the interviewer follows up', /\?/.test((await txt('#log')).slice(-600)), (await txt('#log')).slice(-400));
    await w.locator('.mode[data-mode="think"]').click();
    await w.locator('#composer').fill('note: PR curve vs ROC when positives are rare'); await w.locator('#send').click(); await sleep(1500);
    await w.locator('.mode[data-mode="say"]').click();
    const before = await logLen();
    await w.locator('#hint').click();
    await waitFor('hint', async () => (await logLen()) > before + 30); await sleep(3000); await shot('ml-concepts-hint');
    check('Hint works in a conversation round', /1\/4/.test(await txt('#hintBadge')), await txt('#hintBadge'));
    await w.locator('#pauseBtn').click(); await sleep(2500); await shot('ml-concepts-paused');
    check('pause shows the pause screen and closes the files', (await vis('#pause')) && !(await tabs()).some((t) => t.includes('notes.md')), JSON.stringify(await tabs()));
    await w.locator('#resume').click(); await sleep(2500);
    check('resume reopens the brief and notes', (await tabs()).some((t) => t.includes('notes.md')), JSON.stringify(await tabs()));
    for (let i = 0; i < 8; i++) {
      if (/Finish/i.test(await txt('#next'))) break;
      await w.locator('#next').click(); await sleep(4500);
    }
    await sendAnswer('I would compare feature distributions before and after the drop, check for a pipeline or upstream change, check label delay, and only then retrain.');
    await w.locator('#next').click();
    await waitFor('scorecard', () => vis('#score')); await sleep(1500); await shot('ml-concepts-scorecard');
    const dims = await txt('#scDims');
    check('the scorecard grades conversation dimensions', /accuracy/.test(dims) && /depth/.test(dims) && /examples/.test(dims), dims.slice(0, 300));
    await w.locator('#newSetup').click(); await sleep(800);

    // ---- Any other role: behavioural ----------------------------------------------
    await w.locator('#fields button', { hasText: 'Any other role' }).click(); await sleep(300);
    check('"Any other role" asks for a description', await vis('#role'));
    await w.locator('#role').fill('Salesforce developer');
    await w.locator('#rounds button', { hasText: 'Behavioural' }).click();
    await shot('other-behavioural-setup');
    await generateAndPreview('behavioural');
    check('preview tags include the role', /Salesforce developer/.test(await txt('#pvTags')), await txt('#pvTags'));
    await w.locator('#start').click();
    await waitFor('greeting 2', async () => (await vis('#interview')) && (await logLen()) > 20); await sleep(2500);
    check('Story stages are shown', /Story 1/.test(await txt('#stages')), await txt('#stages'));
    await sendAnswer('I am a Salesforce developer at a logistics company; I build Apex integrations and Lightning components, and lead our release process.');
    await shot('behavioural-chat');
    await palette('Mock Interviewer: End session and grade');
    await waitFor('scorecard 2', () => vis('#score')); await sleep(1500); await shot('behavioural-scorecard');
    check('the behavioural scorecard grades story dimensions', /ownership/.test(await txt('#scDims')) && /impact/.test(await txt('#scDims')), (await txt('#scDims')).slice(0, 300));
    await w.locator('#newSetup').click(); await sleep(800);

    // ---- language rules for code rounds -------------------------------------------
    await w.locator('#fields button', { hasText: 'Frontend' }).click();
    await w.locator('#rounds button', { hasText: 'Practical coding' }).click(); await sleep(300);
    const fl = await w.locator('#langs .chip').allInnerTexts();
    check('Frontend code rounds offer only JavaScript and TypeScript', fl.length === 2 && fl.includes('JavaScript') && fl.includes('TypeScript'), JSON.stringify(fl));
    await w.locator('#fields button', { hasText: 'Data engineering' }).click();
    await w.locator('#rounds button', { hasText: 'Pipeline coding' }).click(); await sleep(300);
    check('Pipeline coding uses Python', JSON.stringify(await w.locator('#langs .chip').allInnerTexts()) === '["Python"]' && /Python/.test(await txt('#langNote')));
    await shot('pipeline-setup');

    // ---- security: secure code review (a code round in a new field) -------------------
    await w.locator('#fields button', { hasText: 'Cybersecurity' }).click();
    await w.locator('#rounds button', { hasText: 'Secure code review' }).click();
    await w.locator('#topics .chip', { hasText: 'Auth and sessions' }).click();
    check('a code round shows the language picker again', await vis('#langWrap'));
    await w.locator('#langs .chip', { hasText: /^Python$/ }).click();
    await generateAndPreview('secure-review');
    check('secure code review writes a pull request to review', /PR\.diff/.test(await txt('#pvFiles')) && /Secure code review/.test(await txt('#pvTags')), (await txt('#pvFiles')) + ' | ' + (await txt('#pvTags')));
    await w.locator('#start').click();
    await waitFor('greeting 3', async () => (await vis('#interview')) && (await logLen()) > 20); await sleep(2500); await shot('secure-review-start');
    const t3 = await tabs();
    check('the diff and review file open', t3.some((t) => t.includes('PR.diff')), JSON.stringify(t3));
    check('no Run tests button for a review', !(await vis('#tests')));
    await palette('Mock Interviewer: End session and grade');
    await waitFor('scorecard 3', () => vis('#score')); await sleep(1000);
    check('it can be ended and graded', await vis('#score'));
  } catch (e) {
    check('no crash', false, e.stack || String(e)); await shot('crash').catch(() => {});
  }
  fs.writeFileSync(OUT + '/bridge/DONE', '');
  log(`${checks.filter((c) => c.ok).length}/${checks.length} checks passed`);
  await browser.close();
})();
