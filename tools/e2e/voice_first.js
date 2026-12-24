// Voice first ("How you'll answer: Talk") in the real extension in real VS Code (code-server).
//
// Checks: Talk is the default answer mode; the interviewer talks from its first message without changing the saved
// talk-back settings; the VS Code Speech check and its install button; Skip and Repeat; the mic opens by itself after
// the interviewer finishes; the answer sends after a pause with a countdown; "Wait, I'm not done".
//
// Setup as for talkback.js (ENGINE=panel): OUT, WS, code-server on 127.0.0.1:8099 with BRIDGE=$OUT/bridge and
// HOME=$OUT/home. A browser test has no microphone or speakers: speech is typed into the "Speak here" editor, and a
// stand-in for window.speechSynthesis records what is said. code-server can't run VS Code Speech, so after checking
// the install card the test tells the panel that speech is ready, as the extension does once it is installed.
const { chromium } = require('playwright');
const fs = require('fs');
const OUT = process.env.OUT || '/tmp/mi-vf', WS = process.env.WS || '/tmp/mi-vfws';
const ROUND = process.env.ROUND || '';   // e.g. "Concepts deep dive" with FIELD "Machine learning"
const FIELD = process.env.FIELD || '';
fs.mkdirSync(OUT + '/shots', { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const checks = [];
const check = (n, ok, d = '') => {
  checks.push({ check: n, ok: !!ok, detail: String(d).slice(0, 400) });
  console.log(new Date().toISOString().slice(11, 19), ok ? 'PASS' : 'FAIL', n, ok ? '' : d);
  fs.writeFileSync(`${OUT}/voice-first.json`, JSON.stringify(checks, null, 1));
};

const FAKE_SYNTH = () => {
  const voices = [{ name: 'Test Voice A', lang: 'en-US', default: true, localService: true, voiceURI: 'a' }];
  const log = [];
  let q = [], cur = null, timer = null;
  const synth = {
    speaking: false, pending: false, paused: false,
    getVoices: () => voices,
    speak(u) { q.push(u); if (!cur) run(); },
    cancel() {
      log.push({ cancel: true, t: Date.now() });
      clearTimeout(timer); const was = cur; q = []; cur = null; synth.speaking = false;
      if (was && was.onerror) was.onerror({ error: 'interrupted' });
    },
    addEventListener() {}, removeEventListener() {}, pause() {}, resume() {},
  };
  function run() {
    cur = q.shift();
    if (!cur) { synth.speaking = false; return; }
    synth.speaking = true;
    log.push({ text: cur.text, t: Date.now() });
    if (cur.onstart) cur.onstart({});
    timer = setTimeout(() => { const u = cur; cur = null; if (u.onend) u.onend({}); run(); }, 2000 + cur.text.length * 15);
  }
  Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
  window.SpeechSynthesisUtterance = function (text) { this.text = text; this.rate = 1; this.voice = null; this.lang = ''; };
  window.__tts = log;
};

(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 2 });
  await ctx.addInitScript(FAKE_SYNTH);
  const page = await ctx.newPage();
  let n = 0;
  const shot = (name) => page.screenshot({ path: `${OUT}/shots/vf-${String(++n).padStart(2, '0')}-${name}.png` });
  async function W() { for (let i = 0; i < 120; i++) { for (const f of page.frames()) { try { if (await f.$('#generate')) return f; } catch {} } await sleep(500); } throw new Error('no panel'); }
  const tabs = () => page.locator('.tabs-container .tab').allInnerTexts();
  async function waitFor(desc, fn, timeout = 900000) {
    const t = Date.now();
    while (Date.now() - t < timeout) { try { const v = await fn(); if (v) return v; } catch {} await sleep(300); }
    console.log('timed out waiting for ' + desc); return null;
  }
  const spoken = async (w) => (await w.evaluate(() => window.__tts || [])).filter((e) => !e.cancel);
  const interviewerCount = async (w) => w.locator('#log .msg:not(.me):not(.sys):not(.err)').count();
  const recording = async (w) => /rec/.test(await w.locator('#mic').getAttribute('class') || '');
  const settingsPath = `${OUT}/home/.local/share/code-server/User/settings.json`;
  const settings = () => { try { return JSON.parse(fs.readFileSync(settingsPath, 'utf8')); } catch { return {}; } };
  const typeInSpeakHere = async (text) => {
    // Dictation types into the "Speak here" editor in bursts, as you talk.
    for (const part of text.match(/.{1,25}(\s|$)/g)) { await page.keyboard.type(part, { delay: 10 }); await sleep(250); }
  };

  try {
    await page.goto(`http://127.0.0.1:8099/?folder=${WS}`); await page.waitForSelector('.monaco-workbench', { timeout: 120000 }); await sleep(6000);
    await page.keyboard.press('F1'); await sleep(600); await page.keyboard.type('Mock Interviewer: New interview'); await sleep(800); await page.keyboard.press('Enter');
    const w = await W(); await sleep(2500);
    if (await w.locator('#savedCard').isVisible()) { await w.locator('#discardSaved').click(); await sleep(1500); }

    // 1. Setup: Talk is the default
    const answerCards = await w.locator('#answers .card').allInnerTexts();
    check('setup asks "How you\'ll answer" with Talk and Type', answerCards.length === 2 && /Talk/.test(answerCards[0]) && /Type/.test(answerCards[1]), JSON.stringify(answerCards));
    check('Talk is picked by default', /\bsel\b/.test(await w.locator('#answers .card').first().getAttribute('class')));
    if (FIELD) await w.locator('#fields .card', { hasText: FIELD }).click();
    if (ROUND) await w.locator('#rounds .card', { hasText: ROUND }).click();
    else { await w.locator('#langs .chip', { hasText: /^Python$/ }).click().catch(() => {}); }
    await w.locator('#diffs button', { hasText: 'Easy' }).click();
    await w.locator('#durs button', { hasText: '30' }).click();
    await w.locator('#answers').scrollIntoViewIfNeeded(); await shot('setup');
    await w.locator('#generate').click();
    await waitFor('preview', () => w.locator('#preview').isVisible());
    await w.locator('#start').click();

    // 2. The VS Code Speech check
    await waitFor('speech card', () => w.locator('#speechCard').isVisible(), 60000);
    check('without VS Code Speech, the panel offers to install it or to type', await w.locator('#speechCard').isVisible() && /VS Code Speech/.test(await w.locator('#speechCard').innerText()), await w.locator('#speechCard').innerText().catch(() => ''));

    // 3. The interviewer talks from the first message
    await waitFor('first interviewer message', async () => (await interviewerCount(w)) > 0, 600000);
    await waitFor('speech', async () => (await spoken(w)).length > 0, 30000);
    await sleep(400); await shot('speaking-speech-card');
    check('in Talk mode the first question is read aloud', (await spoken(w)).length > 0, JSON.stringify(await spoken(w)));
    check('...without changing the saved talk-back settings', settings()['mockInterviewer.talkBack.enabled'] === undefined && settings()['mockInterviewer.talkBack.handsFree'] === undefined, JSON.stringify(settings()));
    check('the speaking bar has Repeat and Skip', await w.locator('#repeatSpeak').isVisible() && await w.locator('#stopSpeak').isVisible());
    await waitFor('first message finished', async () => !(await w.locator('#speaking').isVisible()), 120000); await sleep(2000);
    check('while VS Code Speech is missing, the mic does not open by itself', !(await recording(w)));

    // 4. Install button: in code-server the Microsoft extension isn't available, so it should say so
    await w.locator('#speechInstall').click();
    const installed = await waitFor('install result', async () => {
      const t = await w.locator('#speechCard').innerText().catch(() => '');
      return /Couldn't install/.test(t) || !(await w.locator('#speechCard').isVisible()) ? t || 'gone' : null;
    }, 120000);
    await shot('install-result');
    check('the install button reports what happened', !!installed, installed);

    // From here on, act as if VS Code Speech is installed.
    await w.evaluate(() => window.postMessage({ type: 'speechStatus', ok: true, justInstalled: true }, '*'));
    await sleep(2500);
    check('once speech is ready the card goes and the mic opens', !(await w.locator('#speechCard').isVisible()) && await recording(w)
      && (await tabs()).some((t) => t.includes('Speak here')), JSON.stringify(await tabs()));

    check('the tip says the answer sends on a pause', /sends when you pause/.test(await w.locator('#voiceTip').innerText()), await w.locator('#voiceTip').innerText());
    check('using the mic in Talk mode does not change the saved settings or show the "turned on" notice',
      settings()['mockInterviewer.talkBack.enabled'] === undefined && !(await w.locator('#tbNotice').isVisible()), JSON.stringify(settings()));

    // 5. Send after a pause, with a countdown
    let before = await interviewerCount(w);
    const ans1 = ROUND ? 'I would start with a simple baseline and then look at where it fails.' : 'Can the list be empty, and should I return zero then?';
    await typeInSpeakHere(ans1);
    const cd = await waitFor('countdown', () => w.locator('#pauseSend').isVisible(), 4000);
    await sleep(300); await shot('countdown');
    check('after a pause a countdown appears', !!cd && /Wait, I'm not done/.test(await w.locator('#pauseSend').innerText()));
    const sent = await waitFor('auto send', async () => (await w.locator('#log').innerText()).includes(ans1.slice(0, 30)), 6000);
    check('...and the answer sends by itself', !!sent);
    await waitFor('reply', async () => (await interviewerCount(w)) > before, 600000);

    // 6. Skip while it talks: it stops and listens
    await waitFor('reply read', () => w.locator('#speaking').isVisible(), 20000);
    await w.locator('#stopSpeak').click(); await sleep(2500);
    check('Skip stops the voice and opens the mic', !(await w.locator('#speaking').isVisible()) && await recording(w));

    // 7. Repeat: stop listening, then hear the question again; the mic opens after it
    await w.locator('#mic').click(); await sleep(1500);   // nothing said: nothing sent
    const nRep = (await spoken(w)).length;
    await w.locator('#log .msg:not(.me) .replay').last().click(); await sleep(800);
    await w.locator('#repeatSpeak').click(); await sleep(1000);
    check('Repeat says the question again', (await spoken(w)).length > nRep + 1, JSON.stringify((await spoken(w)).slice(nRep)));
    await waitFor('repeat finished', async () => !(await w.locator('#speaking').isVisible()), 120000); await sleep(2500);
    check('...and the mic opens after it', await recording(w));

    // 8. "Wait, I'm not done"
    before = await interviewerCount(w);
    await typeInSpeakHere('Let me think about the edge cases first.');
    await waitFor('countdown', () => w.locator('#pauseSend').isVisible(), 4000);
    await w.locator('#pauseWait').click(); await sleep(5000);
    check('"Wait, I\'m not done" stops the countdown and holds the answer', !(await w.locator('#pauseSend').isVisible())
      && !(await w.locator('#log').innerText()).includes('edge cases first'));
    await typeInSpeakHere(' The empty list and negative numbers.');
    await waitFor('auto send after more speech', async () => (await w.locator('#log').innerText()).includes('negative numbers'), 8000);
    const last = await w.locator('#log .msg.me').last().innerText();
    check('...and it sends everything after the next pause', /edge cases first[\s\S]*negative numbers/.test(last), last);
    await waitFor('reply', async () => (await interviewerCount(w)) > before, 600000);
    await sleep(1500); await shot('after-wait');
    await w.locator('#stopSpeak').click().catch(() => {}); await sleep(1500);
    if (await recording(w)) { await w.locator('#mic').click(); await sleep(1500); }

    // 9. Pause screen stops a countdown
    await w.locator('#mic').click(); await sleep(2000);
    await typeInSpeakHere('One more thing');
    await waitFor('countdown', () => w.locator('#pauseSend').isVisible(), 4000);
    await w.locator('#pauseBtn').click(); await sleep(4000);
    check('pausing the interview cancels the countdown', !(await w.locator('#pauseSend').isVisible()) && !(await w.locator('#log').innerText()).includes('One more thing'));
    await w.locator('#resume').click(); await sleep(2000);
    fs.writeFileSync(`${OUT}/spoken.json`, JSON.stringify(await spoken(w), null, 1));
  } catch (e) {
    check('test ran to the end', false, e.stack);
  }
  console.log(`${checks.filter((c) => c.ok).length}/${checks.length}`);
  await b.close();
})();
