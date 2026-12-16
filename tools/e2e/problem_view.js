const { chromium } = require('playwright');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const b = await chromium.launch(); const page = await (await b.newContext({ viewport: { width: 1400, height: 900 } })).newPage();
  async function W() { for (let i = 0; i < 120; i++) { for (const f of page.frames()) { try { if (await f.$('#generate')) return f; } catch {} } await sleep(500); } }
  const tabs = () => page.locator('.tabs-container .tab').allInnerTexts();
  await page.goto('http://127.0.0.1:8099/?folder=' + (process.env.WS || '/tmp/mi-uiws') + ''); await page.waitForSelector('.monaco-workbench'); await sleep(6000);
  await page.keyboard.press('F1'); await sleep(600); await page.keyboard.type('Mock Interviewer: New interview'); await sleep(800); await page.keyboard.press('Enter');
  const w = await W(); await sleep(2000);
  if (await w.locator('#savedCard').isVisible()) { await w.locator('#discardSaved').click(); await sleep(1500); }
  await w.locator('#generate').click();
  for (let i = 0; i < 120 && !(await w.locator('#preview').isVisible()); i++) await sleep(1000);
  await w.locator('#start').click(); await sleep(6000);
  console.log('tabs at start', JSON.stringify(await tabs()));
  await page.screenshot({ path: '' + (process.env.OUT || '/tmp/mi-ui') + '/shots/problem-view.png' });
  await w.locator('#pauseBtn').click(); await sleep(3000);
  console.log('tabs paused', JSON.stringify(await tabs()));
  await w.locator('#resume').click(); await sleep(4000);
  console.log('tabs resumed', JSON.stringify(await tabs()));
  await b.close();
})();
