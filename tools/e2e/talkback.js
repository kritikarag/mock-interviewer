// Talk-back (the interviewer reads its replies aloud) in the real extension in real VS Code (code-server).
//
// ENGINE=panel (default): the panel's browser voices. A headless browser has no speakers, so a stand-in for
//   window.speechSynthesis is put into every frame; it records what it was asked to say, how fast, in which
//   voice, and when it was cut off. Everything else (the extension, VS Code, the model) is real.
// ENGINE=system: the operating system's speech tool. Put tools/e2e/fake-espeak first on PATH for code-server:
//   it logs each call to $TTS_LOG and then runs the real espeak-ng, writing the audio to a file.
//
// Setup as for ui.js / voice.js: OUT, WS, code-server on 127.0.0.1:8099 with BRIDGE=$OUT/bridge, HOME=$OUT/home.
// The mic is tested by typing into the "Speak here" editor, because a browser test has no microphone.
const { chromium } = require('playwright');
const fs = require('fs');
const OUT = process.env.OUT || '/tmp/mi-tb', WS = process.env.WS || '/tmp/mi-tbws', ENGINE = process.env.ENGINE || 'panel';
const TTS_LOG = process.env.TTS_LOG || OUT + '/tts.log';
fs.mkdirSync(OUT + '/shots', { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const checks = [];
const check = (n, ok, d = '') => {
  checks.push({ check: n, ok: !!ok, detail: String(d).slice(0, 400) });
  console.log(new Date().toISOString().slice(11, 19), ok ? 'PASS' : 'FAIL', n, ok ? '' : d);
  fs.writeFileSync(`${OUT}/talkback-${ENGINE}.json`, JSON.stringify(checks, null, 1));
};

const FAKE_SYNTH = () => {
  const voices = [{ name: 'Test Voice A', lang: 'en-US', default: true, localService: true, voiceURI: 'a' },
                  { name: 'Test Voice B', lang: 'en-GB', default: false, localService: true, voiceURI: 'b' }];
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
    log.push({ text: cur.text, rate: cur.rate, voice: cur.voice && cur.voice.name, t: Date.now() });
    if (cur.onstart) cur.onstart({});
    timer = setTimeout(() => { const u = cur; cur = null; if (u.onend) u.onend({}); run(); }, 2500 + cur.text.length * 20);
  }
  Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
  window.SpeechSynthesisUtterance = function (text) { this.text = text; this.rate = 1; this.voice = null; this.lang = ''; };
  window.__tts = log;
};

(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1400, height: 900 } });
  if (ENGINE === 'panel') await ctx.addInitScript(FAKE_SYNTH);
  const page = await ctx.newPage();
  let n = 0;
  const shot = (name) => page.screenshot({ path: `${OUT}/shots/tb-${ENGINE}-${String(++n).padStart(2, '0')}-${name}.png` });
  async function W() { for (let i = 0; i < 120; i++) { for (const f of page.frames()) { try { if (await f.$('#generate')) return f; } catch {} } await sleep(500); } throw new Error('no panel'); }
  const tabs = () => page.locator('.tabs-container .tab').allInnerTexts();
  async function waitFor(desc, fn, timeout = 900000) {
    const t = Date.now();
    while (Date.now() - t < timeout) { try { const v = await fn(); if (v) return v; } catch {} await sleep(700); }
    console.log('timed out waiting for ' + desc); return null;
  }
  // What was spoken: the stand-in's log (panel) or the fake espeak log (system).
  const spoken = async (w) => {
    if (ENGINE === 'panel') return (await w.evaluate(() => window.__tts || [])).filter((e) => !e.cancel);
    if (!fs.existsSync(TTS_LOG)) return [];
    return fs.readFileSync(TTS_LOG, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l)).filter((e) => e.text !== undefined);
  };
  const cancels = async (w) => ENGINE === 'panel'
    ? (await w.evaluate(() => window.__tts || [])).filter((e) => e.cancel).length
    : (fs.existsSync(TTS_LOG) ? fs.readFileSync(TTS_LOG, 'utf8').split('\n').filter((l) => l.includes('"killed"')).length : 0);
  const logText = async (w) => w.locator('#log').innerText();
  const interviewerCount = async (w) => w.locator('#log .msg:not(.me):not(.sys):not(.err)').count();
  async function sayViaMic(w, text) {
    if (!/rec/.test(await w.locator('#mic').getAttribute('class') || '')) { await w.locator('#mic').click(); await sleep(2500); }
    // the focused editor is "Speak here": type as dictation would
    await page.keyboard.type(text, { delay: 15 }); await sleep(1200);
    await w.locator('#mic').click(); await sleep(1500);
  }
  async function newReply(w, before) { return waitFor('interviewer reply', async () => (await interviewerCount(w)) > before); }

  try {
    await page.goto(`http://127.0.0.1:8099/?folder=${WS}`); await page.waitForSelector('.monaco-workbench', { timeout: 120000 }); await sleep(6000);
    await page.keyboard.press('F1'); await sleep(600); await page.keyboard.type('Mock Interviewer: New interview'); await sleep(800); await page.keyboard.press('Enter');
    const w = await W(); await sleep(2500);
    if (await w.locator('#savedCard').isVisible()) { await w.locator('#discardSaved').click(); await sleep(1500); }
    // This test covers the talk-back settings themselves, so it answers by typing (Talk mode turns voice on by itself).
    await w.locator('#answers .card', { hasText: 'Type' }).click();
    await w.locator('#langs .chip', { hasText: /^Python$/ }).click().catch(() => {});
    await w.locator('#diffs button', { hasText: 'Easy' }).click();
    await w.locator('#durs button', { hasText: '30' }).click();
    await w.locator('#generate').click();
    await waitFor('preview', () => w.locator('#preview').isVisible());
    await shot('preview');
    await w.locator('#start').click();
    await waitFor('first interviewer message', async () => (await interviewerCount(w)) > 0, 600000);
    await sleep(3000); await shot('started');

    // 1. Off until the mic is used
    check('talk-back starts off (speaker button shows off)', !/\bon\b/.test(await w.locator('#tbBtn').getAttribute('class') || ''));
    check('nothing is read aloud while talk-back is off', (await spoken(w)).length === 0, JSON.stringify(await spoken(w)));

    // 2. First mic use turns it on, with a notice
    let before = await interviewerCount(w);
    await sayViaMic(w, 'Can the input list be empty, and can it contain negative numbers?');
    check('first use of the mic turns talk-back on', /\bon\b/.test(await w.locator('#tbBtn').getAttribute('class') || ''));
    check('the panel says talk-back was turned on, and how to turn it off', /read its replies aloud/.test(await w.locator('#tbNotice').innerText()), await w.locator('#tbNotice').innerText());
    await newReply(w, before);
    const reply1 = (await w.locator('#log .msg:not(.me) .bubble').last().innerText()).trim();
    await waitFor('speech', async () => (await spoken(w)).length > 0, 30000);
    await sleep(500); await shot('speaking');
    const s1 = await spoken(w);
    check('the interviewer reply is read aloud', s1.length > 0 && reply1.split(/\s+/).slice(0, 4).join(' ').replace(/[`*_]/g, '').length > 0
      && s1.map((e) => e.text).join(' ').includes(reply1.replace(/[`*_#]/g, '').split(/[.!?\n]/)[0].trim().split(' ').slice(0, 3).join(' ')), JSON.stringify({ reply1, s1 }));
    check('the reply being read is highlighted, with a "speaking" bar and Stop button', await w.locator('.msg.speaking').count() === 1 && await w.locator('#speaking').isVisible());
    // settings were saved to VS Code settings
    const settingsPath = `${OUT}/home/.local/share/code-server/User/settings.json`;
    const settings = () => { try { return JSON.parse(fs.readFileSync(settingsPath, 'utf8')); } catch { return {}; } };
    check('turning on is saved in VS Code settings', settings()['mockInterviewer.talkBack.enabled'] === true, JSON.stringify(settings()));

    // 3. Clicking the mic while it speaks cuts it off and starts listening
    const c0 = await cancels(w);
    await w.locator('#mic').click(); await sleep(2500);
    check('clicking the mic while it talks stops the voice', (await cancels(w)) > c0 && !(await w.locator('#speaking').isVisible()));
    check('...and starts listening', /rec/.test(await w.locator('#mic').getAttribute('class') || '') && (await tabs()).some((t) => t.includes('Speak here')));
    before = await interviewerCount(w);
    await page.keyboard.type('Should I return zero for an empty list?', { delay: 15 }); await sleep(1000);
    await w.locator('#mic').click();
    await newReply(w, before); await sleep(1500);

    // 4. Speed and voice from the speaker menu
    await w.locator('#stopSpeak').click().catch(() => {});
    await w.locator('#tbBtn').click(); await sleep(800); await shot('menu');
    check('the speaker button opens the voice menu', await w.locator('#tbMenu').isVisible());
    await w.locator('#tbRates button', { hasText: 'Faster' }).click(); await sleep(800);
    const voiceOpts = await w.locator('#tbVoice option').allInnerTexts();
    check('the voice list shows the voices available', voiceOpts.length >= (ENGINE === 'panel' ? 3 : 1), JSON.stringify(voiceOpts));
    if (ENGINE === 'panel') await w.locator('#tbVoice').selectOption('Test Voice B');
    check('the menu says where the voice comes from', /(voices on your computer|own speech tool)/.test(await w.locator('#tbNote').innerText()), await w.locator('#tbNote').innerText());
    const nTest = (await spoken(w)).length;
    await w.locator('#tbTest').click(); await sleep(3000);
    const sTest = (await spoken(w)).slice(nTest);
    check('Test voice speaks a sample at the chosen speed', sTest.some((e) => /how I sound/.test(e.text)) &&
      (ENGINE === 'panel' ? sTest.some((e) => e.rate === 1.25 && e.voice === 'Test Voice B') : sTest.some((e) => /-s 219\b/.test(e.args))), JSON.stringify(sTest));
    await sleep(3000);
    await w.locator('#tbDone').click(); await sleep(500);
    check('speed and voice are saved', settings()['mockInterviewer.talkBack.rate'] === 1.25 && (ENGINE !== 'panel' || settings()['mockInterviewer.talkBack.voice'] === 'Test Voice B'), JSON.stringify(settings()));

    // 5. Play again
    const nPlay = (await spoken(w)).length;
    await w.locator('#log .msg:not(.me) .replay').first().click(); await sleep(2500);
    check('"Play again" reads an earlier reply again', (await spoken(w)).length > nPlay, JSON.stringify((await spoken(w)).slice(nPlay)));
    await w.locator('#stopSpeak').click(); await sleep(800);
    check('Stop stops it', !(await w.locator('#speaking').isVisible()));

    // 6. Hands-free: after it speaks, it listens
    await w.locator('#tbBtn').click(); await sleep(500); await w.locator('#tbHands').check(); await w.locator('#tbDone').click(); await sleep(800);
    check('hands-free is saved', settings()['mockInterviewer.talkBack.handsFree'] === true);
    before = await interviewerCount(w);
    await w.locator('#composer').fill('My plan: loop once and keep a running total, which is linear time.');
    await w.locator('#send').click();
    await newReply(w, before);
    await waitFor('reply read', async () => await w.locator('#speaking').isVisible(), 20000);
    await waitFor('reply finished', async () => !(await w.locator('#speaking').isVisible()), 120000);
    await sleep(3000); await shot('hands-free-listening');
    check('hands-free: when it finishes talking, the mic starts listening', /rec/.test(await w.locator('#mic').getAttribute('class') || '') && (await tabs()).some((t) => t.includes('Speak here')), JSON.stringify(await tabs()));
    before = await interviewerCount(w);
    await page.keyboard.type('Great, I will start coding now.', { delay: 15 }); await sleep(1000);
    await w.locator('#mic').click(); await sleep(2500);
    check('hands-free: clicking the mic sends the answer', (await logText(w)).includes('start coding now'));
    await newReply(w, before);

    // 7. Pause stops it mid-sentence; resume doesn't repeat
    await waitFor('reply read', async () => await w.locator('#speaking').isVisible(), 20000);
    const c1 = await cancels(w);
    await w.locator('#pauseBtn').click(); await sleep(2500); await shot('paused');
    check('pause stops the voice', (await cancels(w)) > c1 && !(await w.locator('#speaking').isVisible()));
    const nPause = (await spoken(w)).length;
    await w.locator('#resume').click(); await sleep(4000);
    check('resume does not repeat the reply', (await spoken(w)).length === nPause, JSON.stringify((await spoken(w)).slice(nPause)));
    if (/rec/.test(await w.locator('#mic').getAttribute('class') || '')) { await w.locator('#mic').click(); await sleep(1500); }

    // 8. A new stage is announced
    await w.locator('#tbBtn').click(); await sleep(400); await w.locator('#tbHands').uncheck(); await w.locator('#tbDone').click(); await sleep(500);
    const nStage = (await spoken(w)).length;
    await w.locator('#next').click();
    await waitFor('stage announced', async () => (await spoken(w)).slice(nStage).some((e) => /Next stage/.test(e.text)), 60000);
    check('moving to the next stage reads its goal aloud', (await spoken(w)).slice(nStage).some((e) => /Next stage: \w+/.test(e.text)), JSON.stringify((await spoken(w)).slice(nStage)));
    await sleep(1500); await w.locator('#stopSpeak').click().catch(() => {});

    // 9. Turned off: silent again
    await w.locator('#tbBtn').click(); await sleep(400); await w.locator('#tbOn').uncheck(); await w.locator('#tbDone').click(); await sleep(800);
    check('turning it off is saved', settings()['mockInterviewer.talkBack.enabled'] === false);
    const nOff = (await spoken(w)).length;
    before = await interviewerCount(w);
    await w.locator('#composer').fill('Quick question: should I handle None as input?');
    await w.locator('#send').click();
    await newReply(w, before); await sleep(5000);
    check('when off, replies are not read aloud', (await spoken(w)).length === nOff, JSON.stringify((await spoken(w)).slice(nOff)));
    check('...and the mic does not turn it back on', await (async () => { await w.locator('#mic').click(); await sleep(2000); await w.locator('#mic').click(); await sleep(1500); return !/\bon\b/.test(await w.locator('#tbBtn').getAttribute('class') || ''); })());
    await shot('off');
    fs.writeFileSync(`${OUT}/spoken-${ENGINE}.json`, JSON.stringify(await spoken(w), null, 1));
  } catch (e) {
    check('test ran to the end', false, e.stack);
  }
  console.log(`${checks.filter((c) => c.ok).length}/${checks.length}`);
  await b.close();
})();
