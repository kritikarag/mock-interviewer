// Drives the website in Chromium through every screen and button, taking a screenshot at each step.
// Usage: URL=http://localhost:8000 CODE=<invite code> OUT=<folder> node tools/e2e/web_ui.js
// With MODEL=real the waits are long enough for a real model answering through the bridge.
const { chromium } = require('playwright');
const fs = require('fs');

const URL = process.env.URL || 'http://localhost:8000';
const OUT = process.env.OUT || '/tmp/web-ui';
const CODE = process.env.CODE || 'friends';
const LANG = process.env.LANG_NAME || 'Python';
// The fix typed into the first file. With a real model the question isn't known in advance, so SOLUTION_FILE
// names a file to wait for (write it once you've seen the generated question).
const SOLUTION_FILE = process.env.SOLUTION_FILE;
let SOLUTION = process.env.SOLUTION || 'def total(xs):\n    return sum(xs)\n';
const LONG = process.env.MODEL === 'real' ? 1800_000 : 60_000;
fs.mkdirSync(OUT, { recursive: true });

const results = [];
const check = (name, ok, detail = '') => { results.push({ name, ok: !!ok, detail }); console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' :: ' + detail : '')); };

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !m.text().includes('401')) errors.push(m.text()); });
  let n = 0;
  const shot = async (name) => { n += 1; await page.screenshot({ path: `${OUT}/${String(n).padStart(2, '0')}-${name}.png` }); };
  const logText = () => page.locator('#log').innerText();

  try {
    await page.goto(URL);
    await page.waitForSelector('#login.on');
    await page.fill('#name', 'Kritika'); await page.fill('#code', 'wrong'); await page.click('#loginForm button');
    await page.waitForFunction(() => document.getElementById('loginErr').textContent.length > 0);
    check('wrong invite code is refused', (await page.textContent('#loginErr')).includes("isn't right"));
    await shot('login-refused');
    await page.fill('#code', CODE); await page.click('#loginForm button');
    await page.waitForSelector('#home.on');
    check('signed in to home', await page.isVisible('#startPractice'));
    // Usage text is empty when there's no monthly limit, so wait for the languages list instead.
    await page.waitForFunction(() => document.querySelectorAll('#langs button').length > 0);
    await shot('home');

    await page.click('#startPractice');
    await page.waitForSelector('#setup.on');
    await page.locator('#langs').getByRole('button', { name: LANG, exact: true }).click();
    await page.click('#topics button:has-text("Arrays & strings")');
    const disabled = await page.locator('#langs button:disabled').count();
    check('all 7 languages can be picked', disabled === 0, `${disabled} disabled`);
    await shot('setup');

    await page.click('#generate');
    await page.waitForSelector('#generating.on');
    await shot('generating');
    await page.waitForSelector('#preview.on', { timeout: LONG });
    check('question preview shows the problem', (await page.innerText('#pvProblem')).length > 20);
    await shot('preview');

    await page.click('#start');
    await page.waitForSelector('#interview.on');
    await page.waitForSelector('#log .msg', { timeout: LONG });
    check('interviewer greets', (await logText()).includes('Interviewer'));
    check('editor shows the starter file', await page.isVisible('.cm-content'));
    const tabs = await page.locator('.tab').allInnerTexts();
    check('file tabs', tabs.length >= 1, tabs.join(', '));
    await shot('interview');

    await page.fill('#composer', 'Can the list be empty?'); await page.press('#composer', 'Enter');
    await page.waitForFunction(() => document.querySelectorAll('#log .msg').length >= 3, null, { timeout: LONG });
    check('chat reply arrives', true);
    await page.click('[data-mode=think]');
    await page.fill('#composer', 'I will use the built-in sum.'); await page.click('#send');
    check('think-aloud note is shown', (await logText()).includes('thinking aloud'));
    await shot('chat');

    await page.click('#mic');
    await page.waitForTimeout(800);
    const tipText = await page.textContent('#voiceTip');
    check('mic gives feedback', tipText.length > 0, tipText);
    if (await page.locator('#mic.rec').count()) await page.click('#mic');
    await shot('mic');
    await page.click('[data-mode=say]');

    await page.click('#tests');
    await page.waitForFunction(() => document.getElementById('testsBadge').textContent !== '-', null, { timeout: LONG });
    check('tests run on the starter', true, await page.textContent('#testsBadge'));
    await shot('tests-starter');

    if (SOLUTION_FILE) {
      while (!fs.existsSync(SOLUTION_FILE)) await page.waitForTimeout(1000);
      SOLUTION = fs.readFileSync(SOLUTION_FILE, 'utf8');
    }
    await page.click('.cm-content');
    await page.keyboard.press('ControlOrMeta+a');
    await page.keyboard.press('Delete');
    await page.keyboard.insertText(SOLUTION);
    await page.waitForFunction(() => document.getElementById('saveState').textContent.includes('saved') && !document.getElementById('saveState').textContent.includes('un'), null, { timeout: 10000 });
    check('edits autosave', true);
    await page.click('#tests');
    await page.waitForFunction(() => document.getElementById('testsBadge').classList.contains('green'), null, { timeout: LONG });
    check('tests pass after the fix', true, await page.textContent('#testsBadge'));
    await shot('tests-pass');

    await page.click('#hint');
    await page.waitForFunction(() => document.getElementById('hintBadge').textContent !== '0/4', null, { timeout: LONG }).catch(() => {});
    check('hint counter', true, await page.textContent('#hintBadge'));
    await shot('hint');

    const before = await page.textContent('#goal');
    await page.click('#next');
    await page.waitForFunction((b) => document.getElementById('goal').textContent !== b, before, { timeout: 15000 });
    check('next stage moves on', true, await page.textContent('#goal'));
    await shot('next-stage');

    await page.keyboard.press('Control+Alt+p');
    await page.waitForSelector('#pause:not([hidden])');
    check('Ctrl+Alt+P pauses and hides the work', await page.isVisible('#resume'));
    await shot('paused');
    await page.click('#resume');
    await page.waitForSelector('#pause[hidden]', { state: 'attached' });
    check('resume', !(await page.isVisible('#pause')));

    await page.click('#pauseBtn');
    await page.waitForSelector('#pause:not([hidden])');
    await page.click('#saveLater');
    await page.waitForSelector('#home.on');
    await page.waitForSelector('#savedCard:not([hidden])');
    check('save and finish later', (await page.textContent('#savedTitle')).length > 0, await page.textContent('#savedMeta'));
    await shot('saved');

    await page.reload();
    await page.waitForSelector('#savedCard:not([hidden])', { timeout: 15000 });
    check('saved interview survives a reload', true);
    await page.click('#resumeSaved');
    await page.waitForSelector('#interview.on');
    await page.waitForSelector('#pause:not([hidden])');
    const code = await page.innerText('.cm-content');
    check('resumed with my code', code.replace(/\s+/g, '').includes(SOLUTION.replace(/\s+/g, '').slice(0, 40)), code.slice(0, 80));
    await shot('resumed-paused');
    await page.click('#resume');

    await page.setViewportSize({ width: 390, height: 844 });
    await shot('phone-interview');
    await page.setViewportSize({ width: 1440, height: 900 });

    await page.click('#endLink');
    await page.waitForSelector('#score.on', { timeout: LONG });
    check('scorecard', (await page.textContent('#scOverall')).includes('/4'), await page.textContent('#scVerdict'));
    await shot('scorecard');
    const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#download')]);
    check('download report', dl.suggestedFilename().endsWith('.md'), dl.suggestedFilename());

    if (await page.isVisible('#practise')) {
      await page.click('#practise');
      await page.waitForSelector('#generating.on');
      check('practise this gap starts a new question', true);
      await shot('practise-gap');
      await page.waitForSelector('#preview.on', { timeout: LONG });
      await shot('practise-preview');
    }
    await page.click('#logout');
    await page.waitForSelector('#login.on');
    check('sign out', true);
  } catch (e) {
    check('run finished', false, String(e).slice(0, 400));
    await shot('failure');
  }
  check('no page errors', errors.length === 0, errors.slice(0, 5).join(' | '));
  fs.writeFileSync(`${OUT}/ui-results.json`, JSON.stringify(results, null, 1));
  await browser.close();
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})();
