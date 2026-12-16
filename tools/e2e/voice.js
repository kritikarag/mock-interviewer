const { chromium } = require('playwright');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const checks = []; const check = (n, ok, d = '') => { checks.push([n, !!ok]); console.log(ok ? 'PASS' : 'FAIL', n, ok ? '' : d); };
(async () => {
  const b = await chromium.launch(); const page = await (await b.newContext({ viewport: { width: 1400, height: 900 } })).newPage();
  const shot = (n) => page.screenshot({ path: `${process.env.OUT || '/tmp/mi-ui'}/shots/voice-${n}.png` });
  async function W() { for (let i = 0; i < 120; i++) { for (const f of page.frames()) { try { if (await f.$('#generate')) return f; } catch {} } await sleep(500); } }
  const tabs = () => page.locator('.tabs-container .tab').allInnerTexts();
  await page.goto('http://127.0.0.1:8099/?folder=' + (process.env.WS || '/tmp/mi-uiws') + ''); await page.waitForSelector('.monaco-workbench'); await sleep(6000);
  await page.keyboard.press('F1'); await sleep(600); await page.keyboard.type('Mock Interviewer: New interview'); await sleep(800); await page.keyboard.press('Enter');
  const w = await W(); await sleep(2000);
  if (await w.locator('#savedCard').isVisible()) { await w.locator('#discardSaved').click(); await sleep(1500); }
  await w.locator('#generate').click();
  for (let i = 0; i < 120 && !(await w.locator('#preview').isVisible()); i++) await sleep(1000);
  await w.locator('#start').click();
  for (let i = 0; i < 60 && (await w.locator('#log').innerText()).trim().length < 3; i++) await sleep(500);
  await sleep(1500);
  // talk mode
  await w.locator('#mic').click(); await sleep(3000); await shot('1-listening');
  check('mic opens a "Speak here" editor', (await tabs()).some((t) => t.includes('Speak here')), JSON.stringify(await tabs()));
  check('mic button shows recording state', /rec/.test(await w.locator('#mic').getAttribute('class')));
  check('panel shows a listening tip', /Listening/.test(await w.locator('#voiceTip').innerText()), await w.locator('#voiceTip').innerText());
  // simulate dictation output: type into the focused Speak here editor
  await page.keyboard.type('Can the input list be empty', { delay: 20 }); await sleep(1500); await shot('2-live');
  check('spoken words appear live in the message box', (await w.locator('#composer').inputValue()).includes('input list be empty'), await w.locator('#composer').inputValue());
  const before = (await w.locator('#log').innerText()).length;
  await w.locator('#mic').click(); await sleep(3000); await shot('3-sent');
  const logT = await w.locator('#log').innerText();
  check('clicking the mic again sends the message', logT.includes('Can the input list be empty') && logT.length > before, logT.slice(-200));
  check('the Speak here tab closes', !(await tabs()).some((t) => t.includes('Speak here')), JSON.stringify(await tabs()));
  check('mic returns to idle', !/rec/.test(await w.locator('#mic').getAttribute('class')));
  // think aloud mode: chunks flush to notes on a pause
  await w.locator('.mode[data-mode="think"]').click();
  await w.locator('#mic').click(); await sleep(2500);
  await page.keyboard.type('First I will sort the intervals', { delay: 20 }); await sleep(6000);
  check('think aloud: a pause adds what you said to your notes', (await w.locator('#log').innerText()).includes('sort the intervals'));
  check('think aloud: still listening after the pause', /rec/.test(await w.locator('#mic').getAttribute('class')));
  await page.keyboard.type(' then merge the overlapping ones', { delay: 20 }); await sleep(1000);
  await w.locator('#mic').click(); await sleep(2500); await shot('4-think');
  const lt = await w.locator('#log').innerText();
  check('think aloud: stopping adds the rest to notes, without repeating', lt.includes('then merge the overlapping ones') && lt.split('sort the intervals').length === 2, lt.slice(-300));
  // silent tip
  await w.locator('.mode[data-mode="say"]').click();
  await w.locator('#mic').click(); await sleep(10000); await shot('5-silent-tip');
  check('if nothing is heard, a tip explains how to turn on voice', /Not hearing|isn't available/.test(await w.locator('#voiceTip').innerText()), await w.locator('#voiceTip').innerText());
  // pause while listening keeps words unsent
  await page.keyboard.type('half a sentence', { delay: 20 }); await sleep(800);
  const l2 = (await w.locator('#log').innerText()).length;
  await w.locator('#pauseBtn').click(); await sleep(3000);
  check('pausing stops listening and keeps your words unsent in the box', (await w.locator('#composer').inputValue()).includes('half a sentence') && !/rec/.test(await w.locator('#mic').getAttribute('class')) && !(await w.locator('#log').innerText()).slice(l2).includes('half a sentence'), await w.locator('#composer').inputValue());
  check('session stayed paused', await w.locator('#pause').isVisible());
  console.log(`${checks.filter((c) => c[1]).length}/${checks.length}`);
  await b.close();
})();
