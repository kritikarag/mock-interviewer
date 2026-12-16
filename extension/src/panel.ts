// The interview panel (a webview). Pure UI: it renders events from Python and
// posts the user's actions back. Screens: setup -> generating -> preview ->
// interview (with a pause overlay) -> scorecard. The timer ticks locally
// between state events and stops while paused.
export function panelHtml(): string {
  return /* html */ `<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<style>
  :root {
    --accent: #6d3df5; --accent-strong: #5a2ee0; --on-accent: #ffffff;
    --tint: rgba(109, 61, 245, .14); --tint-border: rgba(109, 61, 245, .55);
    --muted: var(--vscode-descriptionForeground); --border: var(--vscode-panel-border, rgba(128,128,128,.35));
    --field: var(--vscode-input-background); --warn: var(--vscode-charts-yellow, #d7a20b);
  }
  * { box-sizing: border-box; }
  body { font-family: var(--vscode-font-family); font-size: 13px; color: var(--vscode-foreground); padding: 0; margin: 0; }
  .screen { display: none; padding: 14px 14px 20px; }
  .screen.on { display: flex; flex-direction: column; gap: 14px; }
  h1 { font-size: 16px; margin: 0; font-weight: 600; }
  h2 { font-size: 12px; margin: 0 0 6px; font-weight: 600; }
  .sub { color: var(--muted); font-size: 12px; margin: 2px 0 0; line-height: 1.45; }
  .muted { color: var(--muted); }
  button { font-family: inherit; font-size: 12.5px; cursor: pointer; border-radius: 6px; }
  button:focus-visible, input:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .primary { background: var(--accent); color: var(--on-accent); border: none; font-weight: 600; min-height: 36px; padding: 0 14px; }
  .primary:hover { background: var(--accent-strong); }
  .primary:disabled { opacity: .5; cursor: default; }
  .ghost { background: transparent; color: var(--vscode-foreground); border: 1px solid var(--border); min-height: 34px; padding: 0 11px; }
  .ghost:hover { border-color: var(--tint-border); }
  #mic { min-width: 38px; padding: 0 9px; display: inline-flex; align-items: center; justify-content: center; }
  #mic svg { width: 16px; height: 16px; }
  #mic.rec { background: var(--accent); border-color: var(--accent); color: var(--on-accent); animation: pulse 1.4s ease-in-out infinite; }
  @keyframes pulse { 50% { opacity: .7; } }
  #voiceTip { font-size: 11.5px; color: var(--muted); display: none; }
  .link { background: none; border: none; padding: 0; color: var(--muted); text-decoration: underline; font-size: 12px; }
  .grid2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
  .card { text-align: left; padding: 8px 10px; border: 1px solid var(--border); background: transparent; color: inherit; }
  .card b { display: block; font-size: 12.5px; }
  .card span { display: block; font-size: 11.5px; color: var(--muted); margin-top: 2px; line-height: 1.35; }
  .card.sel { border: 2px solid var(--accent); padding: 7px 9px; background: var(--tint); }
  .chips { display: flex; flex-wrap: wrap; gap: 5px; }
  .chip { min-height: 28px; padding: 0 10px; border: 1px solid var(--border); background: transparent; color: inherit; }
  .chip.sel { background: var(--accent); border-color: var(--accent); color: var(--on-accent); font-weight: 600; }
  .chip:disabled { opacity: .45; cursor: not-allowed; }
  .seg { display: flex; gap: 4px; } .seg .chip { flex: 1; padding: 0 4px; }
  input[type=text] { width: 100%; background: var(--field); color: var(--vscode-input-foreground); border: 1px solid var(--vscode-input-border, var(--border));
    border-radius: 6px; padding: 7px 9px; font: inherit; }
  label.small { display: block; font-size: 11.5px; color: var(--muted); margin: 8px 0 4px; }
  .steps { display: flex; flex-direction: column; gap: 10px; }
  .step { display: flex; gap: 10px; align-items: flex-start; }
  .dot { width: 20px; height: 20px; flex: none; border-radius: 50%; border: 2px solid var(--border); display: flex; align-items: center; justify-content: center; font-size: 11px; }
  .dot.active { border-color: var(--accent); color: var(--accent); }
  .dot.done { background: var(--accent); border-color: var(--accent); color: var(--on-accent); }
  .dot.retry { border-color: var(--warn); color: var(--warn); }
  .tags { display: flex; flex-wrap: wrap; gap: 5px; }
  .tag { font-size: 11px; padding: 2px 8px; border-radius: 10px; background: var(--tint); }
  .box { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; line-height: 1.55; }
  .mono { font-family: var(--vscode-editor-font-family); font-size: 12px; }
  .row { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
  .spacer { flex: 1; }
  /* interview */
  #interview.on { gap: 0; padding: 0; height: 100vh; }
  .head { padding: 12px 14px 10px; border-bottom: 1px solid var(--border); display: flex; flex-direction: column; gap: 10px; }
  .title { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .clock { font-family: var(--vscode-editor-font-family); font-size: 16px; font-variant-numeric: tabular-nums; }
  .clock.over { color: var(--vscode-errorForeground); }
  .iconbtn { width: 36px; height: 36px; display: flex; align-items: center; justify-content: center; background: transparent; border: 1px solid var(--border); color: inherit; }
  .stages { display: flex; gap: 4px; }
  .stage { flex: 1; min-width: 0; }
  .bar { height: 4px; border-radius: 2px; background: var(--border); }
  .stage.done .bar { background: var(--accent); }
  .stage.active .bar { background: var(--warn); }
  .stage .nm { font-size: 10.5px; margin-top: 4px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .stage.active .nm { color: var(--vscode-foreground); font-weight: 600; }
  .goal { font-size: 12px; line-height: 1.45; padding: 7px 9px; border-radius: 6px; background: var(--tint); }
  .goal b { color: var(--accent); }
  body.vscode-dark .goal b, body.vscode-high-contrast .goal b { color: #b9a2ff; }
  #log { flex: 1; overflow-y: auto; padding: 12px 14px; display: flex; flex-direction: column; gap: 10px; min-height: 120px; }
  .msg { max-width: 92%; align-self: flex-start; }
  .msg.me { align-self: flex-end; }
  .who { font-size: 11px; color: var(--muted); margin-bottom: 3px; }
  .bubble { padding: 7px 10px; border-radius: 8px; line-height: 1.5; white-space: pre-wrap; word-break: break-word; background: var(--tint); }
  .me .bubble { background: var(--vscode-editor-inactiveSelectionBackground, rgba(128,128,128,.18)); }
  .think .bubble { background: transparent; border: 1px dashed var(--border); font-style: italic; }
  .hint .bubble { background: rgba(215, 162, 11, .16); }
  .sys .bubble { background: transparent; border: 1px solid var(--border); font-family: var(--vscode-editor-font-family); font-size: 12px; }
  .err .bubble { background: transparent; border: 1px solid var(--vscode-errorForeground); color: var(--vscode-errorForeground); }
  #offer { display: none; margin: 0 14px 8px; padding: 9px 11px; border: 1px solid var(--warn); border-radius: 8px; }
  .foot { border-top: 1px solid var(--border); padding: 10px 14px 12px; display: flex; flex-direction: column; gap: 8px; }
  .mode { min-height: 26px; padding: 0 10px; border-radius: 13px; border: 1px solid var(--border); background: transparent; color: var(--muted); font-size: 11.5px; }
  .mode.sel { color: var(--vscode-foreground); border-color: var(--tint-border); background: var(--tint); }
  .badge { font-size: 10.5px; padding: 1px 6px; border-radius: 8px; background: var(--tint); margin-left: 4px; }
  .badge.green { background: var(--accent); color: var(--on-accent); }
  #pause { display: none; position: fixed; inset: 0; background: var(--vscode-sideBar-background, var(--vscode-editor-background)); z-index: 5;
    align-items: center; justify-content: center; padding: 18px; }
  #pause .panel { max-width: 340px; text-align: center; display: flex; flex-direction: column; gap: 12px; }
  #pause h2 { font-size: 18px; margin: 0; }
  /* scorecard */
  .overall { width: 56px; height: 56px; border-radius: 50%; border: 3px solid var(--accent); display: flex; align-items: center; justify-content: center; font-size: 20px; font-weight: 700; flex: none; }
  .dim { font-size: 12px; } .dim .track { height: 6px; border-radius: 3px; background: var(--border); margin-top: 4px; }
  .dim .fill { height: 6px; border-radius: 3px; background: var(--accent); }
  .dim .fill.low { background: var(--warn); }
</style></head>
<body>

<section id="setup" class="screen on" aria-label="New interview">
  <div class="box" id="savedCard" style="display:none;border-color:var(--tint-border);background:var(--tint)">
    <div class="muted" style="font-size:11px;letter-spacing:.06em;text-transform:uppercase">Saved interview</div>
    <div style="font-weight:600;margin-top:3px" id="savedTitle"></div><div class="sub" id="savedMeta"></div>
    <div class="row" style="margin-top:8px"><button class="primary" id="resumeSaved">Resume interview</button><button class="ghost" id="discardSaved">Discard</button></div>
  </div>
  <div><h1>New interview</h1><p class="sub">Pick what to practise. A fresh question is generated and checked for you.</p></div>
  <div><h2>Challenge type</h2><div class="grid2" id="types"></div></div>
  <div><h2>Topics <span class="muted" style="font-weight:400">(pick up to 3)</span></h2><div class="chips" id="topics"></div>
    <label class="small" for="custom">Or describe your own</label><input type="text" id="custom" placeholder="e.g. rate limiter for a payments API"></div>
  <div><h2>Language</h2><div class="chips" id="langs"><span class="muted">Checking what's installed...</span></div></div>
  <div class="grid2" style="gap:12px"><div><h2>Difficulty</h2><div class="seg" id="diffs"></div></div><div><h2>Length</h2><div class="seg" id="durs"></div></div></div>
  <div><h2>Interviewer</h2><div class="seg" id="styles"></div></div>
  <button class="primary" id="generate">Generate question</button>
  <p class="sub" id="summary" style="text-align:center;margin-top:-6px"></p>
</section>

<section id="generating" class="screen" aria-label="Generating">
  <h1>Building your question</h1><p class="sub" id="genSummary"></p>
  <div class="steps" id="steps"></div>
  <p class="sub" id="genNote">This usually takes under a minute.</p>
</section>

<section id="preview" class="screen" aria-label="Question preview">
  <div class="muted" style="font-size:11px;letter-spacing:.06em;text-transform:uppercase">Your question is ready</div>
  <h1 id="pvTitle"></h1>
  <div class="tags" id="pvTags"></div>
  <p id="pvSummary" style="margin:0;line-height:1.55"></p>
  <div class="box"><b>Created in your workspace</b><div id="pvFiles" class="mono" style="margin-top:4px"></div>
    <div class="sub" id="pvCheck" style="margin-top:6px"></div></div>
  <div class="row"><button class="ghost" id="regen">Regenerate</button><button class="ghost" id="back">Change settings</button>
    <span class="spacer"></span><button class="primary" id="start">Start interview</button></div>
</section>

<section id="interview" class="screen" aria-label="Interview">
  <div class="head">
    <div class="row" style="flex-wrap:nowrap;gap:10px">
      <div style="flex:1;min-width:0"><div class="title" id="ivTitle"></div><div class="sub" id="total"></div></div>
      <div class="clock" id="clock"></div>
      <button class="iconbtn" id="pauseBtn" aria-label="Pause interview" title="Pause (Ctrl+Alt+P)">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M9 5v14M15 5v14"/></svg></button>
    </div>
    <div class="stages" id="stages"></div>
    <div class="goal"><b>Goal now: </b><span id="goal"></span></div>
  </div>
  <div id="log" aria-live="polite"></div>
  <div id="offer"><div id="offerText"></div>
    <div class="row" style="margin-top:6px"><button class="primary" id="offerYes">Give me a hint</button><button class="ghost" id="offerNo">More time</button></div></div>
  <div class="foot">
    <div class="row"><button class="mode sel" data-mode="say">Talk to interviewer</button><button class="mode" data-mode="think">Think aloud (notes)</button></div>
    <div class="row" style="flex-wrap:nowrap"><label for="composer" style="position:absolute;left:-9999px">Message</label>
      <input type="text" id="composer" placeholder="Ask or answer the interviewer...">
      <button class="ghost" id="mic" title="Speak instead of typing" aria-label="Speak instead of typing"><svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M8 10a2.5 2.5 0 0 0 2.5-2.5v-4a2.5 2.5 0 0 0-5 0v4A2.5 2.5 0 0 0 8 10zm4.5-2.5a.5.5 0 0 0-1 0 3.5 3.5 0 0 1-7 0 .5.5 0 0 0-1 0 4.5 4.5 0 0 0 4 4.47V14H6a.5.5 0 0 0 0 1h4a.5.5 0 0 0 0-1H8.5v-2.03a4.5 4.5 0 0 0 4-4.47z"/></svg></button>
      <button class="ghost" id="send">Send</button></div>
    <div id="voiceTip" role="status"></div>
    <div class="row">
      <button class="ghost" id="tests">Run tests<span class="badge" id="testsBadge">-</span></button>
      <button class="ghost" id="hint">Hint<span class="badge" id="hintBadge">0/4</span></button>
      <span class="spacer"></span><button class="primary" id="next">Next stage</button>
    </div>
    <div class="row"><button class="link" id="pauseLink">Pause</button><button class="link" id="endLink">End early and grade</button>
      <span class="spacer"></span><span class="sub">Ctrl+Alt+P pauses</span></div>
  </div>
</section>

<section id="score" class="screen" aria-label="Scorecard">
  <div class="row" style="flex-wrap:nowrap;gap:12px"><div class="overall" id="scOverall"></div>
    <div><h1 id="scVerdict"></h1><div class="sub" id="scMeta"></div></div></div>
  <div id="scDims" style="display:flex;flex-direction:column;gap:8px"></div>
  <div class="box"><b>Next focus</b><div id="scFocus" style="margin-top:3px"></div></div>
  <div class="row"><button class="primary" id="practise" style="flex:1">Practise this gap: new question</button><button class="ghost" id="newSetup">New setup</button></div>
  <p class="sub">The full report, with evidence for each score, is open beside your editor.</p>
</section>

<div id="pause" role="dialog" aria-modal="true" aria-label="Interview paused"><div class="panel">
  <svg width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="#6d3df5" stroke-width="2" stroke-linecap="round" style="align-self:center" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M10 8v8M14 8v8"/></svg>
  <h2>Interview paused</h2>
  <p class="sub" style="font-size:12.5px">The clock is stopped at <b id="pauseClock"></b>. The interviewer stays quiet and your challenge files are closed until you resume. Pauses are listed on the scorecard but not penalised.</p>
  <button class="primary" id="resume" style="min-height:42px;font-size:14px">Resume</button>
  <button class="ghost" id="saveLater">Save and finish later</button>
  <button class="ghost" id="pauseEnd">End and grade</button>
  <p class="sub">Saved interviews can be resumed from the setup screen, even after you close VS Code.</p>
</div></div>

<script>
  const vscode = acquireVsCodeApi();
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const mmss = (s) => { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  const send = (type, extra = {}) => vscode.postMessage({ type, ...extra });

  const TYPES = [['coding', 'Practical coding', 'Build a small feature with tests'], ['algorithms', 'Algorithms', 'Data structures and problem solving'],
                 ['debugging', 'Debugging', 'Find and fix a planted bug'], ['review', 'Code review', 'Review a pull request diff']];
  const TOPICS = ['Arrays & strings', 'Hash maps', 'Graphs', 'Dynamic programming', 'Caching', 'Concurrency', 'APIs & HTTP', 'SQL & data', 'Async & queues', 'Testing'];
  const DIFFS = ['easy', 'medium', 'hard'], DURS = [30, 45, 60], STYLES = ['strict', 'friendly'];
  const STEP_NAMES = ['Draft the question', 'Check the tests fail on the starter code', 'Check the reference solution passes', 'Write files to your workspace'];

  const saved = vscode.getState() || {};
  let setup = Object.assign({ kind: 'coding', topics: [], custom: '', language: 'Python', difficulty: 'medium', minutes: 45, style: 'strict' }, saved.setup || {});
  let langs = null, preview = null, lastSpec = null, state = null, receivedAt = 0, mode = 'say', notes = '', paused = false, lastCard = null, testsTotal = null;

  function persist() { vscode.setState({ setup }); }
  function show(id) {
    for (const s of document.querySelectorAll('.screen')) s.classList.toggle('on', s.id === id);
    // The pause screen sits over the interview only; leaving the interview (save for later, scorecard) must
    // never leave it covering the next screen.
    if (id !== 'interview') { paused = false; $('pause').style.display = 'none'; }
  }
  function chips(el, items, isSel, onPick, cls = 'chip') {
    el.innerHTML = '';
    for (const it of items) {
      const b = document.createElement('button');
      b.className = cls + (isSel(it) ? ' sel' : ''); b.type = 'button';
      b.innerHTML = it.html || esc(it.label);
      if (it.disabled) { b.disabled = true; b.title = it.reason || ''; }
      b.setAttribute('aria-pressed', isSel(it) ? 'true' : 'false');
      b.onclick = () => { onPick(it); persist(); renderSetup(); };
      el.appendChild(b);
    }
  }
  const cap = (s) => s[0].toUpperCase() + s.slice(1);
  function typeLabel(k) { return (TYPES.find(t => t[0] === k) || [, k])[1]; }
  function specSummary(sp) {
    const t = [...sp.topics, ...(sp.custom ? [sp.custom] : [])].join(', ') || 'any topic';
    return typeLabel(sp.kind) + ' · ' + t + ' · ' + sp.language + ' · ' + cap(sp.difficulty) + ' · ' + sp.minutes + ' min';
  }
  function renderSetup() {
    chips($('types'), TYPES.map(([id, label, desc]) => ({ id, html: '<b>' + esc(label) + '</b><span>' + esc(desc) + '</span>' })),
      it => it.id === setup.kind, it => setup.kind = it.id, 'card');
    chips($('topics'), TOPICS.map(t => ({ id: t, label: t })), it => setup.topics.includes(it.id), it => {
      setup.topics = setup.topics.includes(it.id) ? setup.topics.filter(x => x !== it.id) : [...setup.topics, it.id].slice(-3);
    });
    if (langs) {
      if (!langs.find(l => l.name === setup.language && l.available)) setup.language = (langs.find(l => l.available) || { name: 'Python' }).name;
      chips($('langs'), langs.map(l => ({ id: l.name, label: l.name, disabled: !l.available, reason: l.reason })), it => it.id === setup.language, it => setup.language = it.id);
    }
    chips($('diffs'), DIFFS.map(d => ({ id: d, label: cap(d) })), it => it.id === setup.difficulty, it => setup.difficulty = it.id);
    chips($('durs'), DURS.map(d => ({ id: d, label: d + ' min' })), it => it.id === setup.minutes, it => setup.minutes = it.id);
    chips($('styles'), STYLES.map(d => ({ id: d, label: cap(d) })), it => it.id === setup.style, it => setup.style = it.id);
    $('summary').textContent = specSummary(setup);
  }
  $('custom').value = setup.custom;
  $('custom').addEventListener('input', () => { setup.custom = $('custom').value.trim(); persist(); $('summary').textContent = specSummary(setup); });

  function generate(extra = {}) {
    lastSpec = { kind: setup.kind, language: setup.language, topics: setup.topics, customTopic: setup.custom,
                 difficulty: setup.difficulty, minutes: setup.minutes, ...extra };
    $('genSummary').textContent = specSummary(setup);
    $('genNote').textContent = 'This usually takes under a minute.';
    renderSteps({});
    show('generating');
    send('generate', { spec: lastSpec });
  }
  let stepState = {};
  function renderSteps(st) {
    stepState = st;
    $('steps').innerHTML = STEP_NAMES.map((name, i) => {
      const s = st[i] || {};
      const cls = s.status || '';
      const mark = s.status === 'done' ? '✓' : s.status === 'active' ? '•' : s.status === 'retry' ? '↻' : '';
      return '<div class="step"><span class="dot ' + cls + '">' + mark + '</span><div><div style="font-weight:600">' + esc(name) +
             '</div><div class="sub">' + esc(s.detail || '') + '</div></div></div>';
    }).join('');
  }
  $('generate').onclick = () => generate();
  $('regen').onclick = () => generate({ avoid: preview ? [preview.title] : [] });
  $('back').onclick = () => show('setup');
  $('start').onclick = () => { $('start').disabled = true; send('startInterview', { id: preview.id, style: setup.style, preview }); };

  // ---- interview ----
  function add(cls, who, text) {
    const d = document.createElement('div');
    d.className = 'msg ' + cls;
    d.innerHTML = (who ? '<div class="who">' + esc(who) + '</div>' : '') + '<div class="bubble">' + esc(text) + '</div>';
    $('log').appendChild(d); $('log').scrollTop = 1e9;
  }
  for (const b of document.querySelectorAll('.mode')) b.onclick = () => {
    mode = b.dataset.mode;
    for (const x of document.querySelectorAll('.mode')) x.classList.toggle('sel', x === b);
    $('composer').placeholder = mode === 'say' ? 'Ask or answer the interviewer...' : "What you're seeing, suspecting, trying next...";
    $('composer').focus();
  };
  function submit() {
    const t = $('composer').value.trim(); if (!t) return;
    $('composer').value = '';
    if (mode === 'say') { add('me', 'You', t); send('message', { text: t }); }
    else { add('me think', 'You (thinking aloud)', t); notes += (notes ? '\\n' : '') + t; send('notes', { text: notes }); }
  }
  $('composer').addEventListener('keydown', e => { if (e.key === 'Enter') submit(); });
  // ---- voice ----
  let listening = false;
  const tip = (t) => { $('voiceTip').textContent = t || ''; $('voiceTip').style.display = t ? 'block' : 'none'; };
  $('mic').onclick = () => {
    if (listening) send('voiceStop');
    else send('voiceStart', { mode });
  };
  $('send').onclick = submit;
  $('tests').onclick = () => send('runTests');
  $('hint').onclick = () => send('acceptHint');
  $('next').onclick = () => { if (isLastStage()) send('end'); else send('nextStage'); };
  $('pauseBtn').onclick = $('pauseLink').onclick = () => send('pause');
  $('resume').onclick = () => send('resume');
  $('saveLater').onclick = () => send('saveForLater');
  $('resumeSaved').onclick = () => send('resumeSaved');
  $('discardSaved').onclick = () => send('discardSaved');
  function renderSaved(sv) {
    $('savedCard').style.display = sv ? '' : 'none';
    if (!sv) return;
    $('savedTitle').textContent = sv.title;
    const when = new Date(sv.saved_at * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
    $('savedMeta').textContent = typeLabel(sv.kind) + (sv.language ? ' · ' + sv.language : '') + ' · ' + mmss(sv.elapsed_s) + ' done · saved ' + when;
  }
  $('endLink').onclick = $('pauseEnd').onclick = () => send('end');
  $('offerYes').onclick = () => { $('offer').style.display = 'none'; send('acceptHint'); };
  $('offerNo').onclick = () => { $('offer').style.display = 'none'; send('declineOffer'); };

  function isLastStage() { return state && state.current_stage === state.stages[state.stages.length - 1].id; }
  function render() {
    if (!state) return;
    const drift = state.paused ? 0 : (Date.now() - receivedAt) / 1000;
    const i = state.stages.findIndex(s => s.id === state.current_stage);
    const cur = state.stages[i];
    const el = cur.elapsed_s + drift;
    $('clock').textContent = mmss(el) + ' / ' + mmss(cur.budget_s);
    $('clock').className = 'clock' + (el > cur.budget_s ? ' over' : '');
    $('pauseClock').textContent = mmss(el) + ' in ' + cur.name;
    $('total').textContent = 'Total ' + mmss(state.total_elapsed_s + drift) + ' of ' + mmss(state.total_budget_s);
    $('goal').textContent = cur.goal || '';
    $('stages').innerHTML = state.stages.map(s => '<div class="stage ' + s.status + '"><div class="bar"></div><div class="nm">' + esc(s.name) + '</div></div>').join('');
    const nxt = state.stages[i + 1];
    $('next').textContent = nxt ? 'Done: go to ' + nxt.name : 'Finish and grade';
    $('hintBadge').textContent = (state.hints_used || []).length + '/4';
    if (state.format === 'review') $('tests').style.display = 'none'; else $('tests').style.display = '';
  }
  setInterval(render, 1000);
  function setPaused(p) {
    paused = p;
    $('pause').style.display = p ? 'flex' : 'none';
    if (p) $('resume').focus();
  }

  // ---- scorecard ----
  const hintsText = (n) => n === 1 ? '1 hint' : n + ' hints';
  function renderScore(card) {
    lastCard = card;
    $('scOverall').textContent = card.overall + '/4';
    $('scVerdict').textContent = card.verdict || 'Interview graded';
    $('scMeta').textContent = (preview ? preview.title + ' · ' : '') + (state ? mmss(state.total_elapsed_s) : '') + ' · ' + hintsText((state && state.hints_used || []).length);
    $('scDims').innerHTML = Object.entries(card.scores || {}).map(([k, v]) =>
      '<div class="dim" title="' + esc(v.evidence) + '"><div class="row"><span>' + esc(k.replace(/_/g, ' ')) + '</span><span class="spacer"></span><span class="muted">' + v.score + ' / 4</span></div>' +
      '<div class="track"><div class="fill' + (v.score < 3 ? ' low' : '') + '" style="width:' + (v.score * 25) + '%"></div></div></div>').join('');
    $('scFocus').textContent = card.next_focus || '';
    $('practise').style.display = card.next_focus ? '' : 'none';
    show('score');
  }
  $('practise').onclick = () => generate({ focus: lastCard && lastCard.next_focus, avoid: preview ? [preview.title] : [] });
  $('newSetup').onclick = () => show('setup');

  window.addEventListener('message', ({ data: ev }) => {
    switch (ev.type) {
      case 'languages': langs = ev.list; renderSetup(); break;
      case 'gen': { const st = { ...stepState }; if (ev.status === 'retry') { for (let k = 1; k < 4; k++) delete st[k]; }
        st[ev.step] = { status: ev.status, detail: ev.detail }; renderSteps(st); break; }
      case 'genError': show('setup'); $('summary').textContent = "Couldn't build a question: " + ev.text; break;
      case 'preview':
        preview = ev.preview;
        $('pvTitle').textContent = preview.title;
        $('pvTags').innerHTML = preview.tags.map(t => '<span class="tag">' + esc(t) + '</span>').join('');
        $('pvSummary').textContent = preview.summary;
        $('pvFiles').innerHTML = preview.files.map(esc).join('<br>');
        $('pvCheck').textContent = preview.kind === 'review' ? 'The planted issues are kept from you; the interviewer and grader use them.'
          : 'Checked before you see it: the tests fail on the starter code and pass on a hidden reference solution.';
        $('start').disabled = false;
        show('preview'); break;
      case 'reset':
        $('log').innerHTML = ''; notes = ''; state = null; testsTotal = null; $('testsBadge').textContent = '-'; $('testsBadge').className = 'badge';
        $('ivTitle').textContent = ev.title || (preview && preview.title) || ''; setPaused(false); show('interview'); break;
      case 'state': state = ev.state; receivedAt = Date.now(); setPaused(!!state.paused);
        if (!document.getElementById('interview').classList.contains('on') && !document.getElementById('score').classList.contains('on')) show('interview');
        render(); break;
      case 'message': add('', 'Interviewer', ev.text); break;
      case 'hint': add('hint', 'Hint · ' + ev.level, ev.text); break;
      case 'tests': add('sys', 'Tests' + (ev.by === 'interviewer' ? ' (run by interviewer)' : ''), ev.summary);
        if (typeof ev.passed === 'number') { const tot = ev.passed + (ev.failed || 0);
          $('testsBadge').textContent = tot ? ev.passed + '/' + tot : (ev.ok ? '✓' : '✗'); $('testsBadge').className = 'badge' + (ev.ok ? ' green' : ''); }
        break;
      case 'offer': $('offerText').textContent = ev.detail + '. Want a ' + ev.next_level + ' hint?'; $('offer').style.display = 'block'; break;
      case 'scorecard': setPaused(false); renderScore(ev.card); break;
      case 'voice':
        listening = ev.state === 'listening' || ev.state === 'silent';
        $('mic').classList.toggle('rec', listening);
        $('mic').title = listening ? 'Stop and send' : 'Speak instead of typing';
        if (ev.state === 'listening') tip(ev.mode === 'think'
          ? 'Listening. Think out loud: each pause adds what you said to your notes. Click the mic to stop.'
          : 'Listening. Speak, then click the mic to send.');
        else if (ev.state === 'silent') tip("Not hearing anything? Voice uses VS Code's dictation: on first use VS Code may ask to download its speech model, or to install the free “VS Code Speech” extension. You can also type in the “Speak here” editor.");
        else if (ev.state === 'unavailable') tip("Voice input isn't available in this VS Code: install the free “VS Code Speech” extension, or type instead.");
        else tip('');
        break;
      case 'voiceText': if (mode === 'say') $('composer').value = ev.text; break;
      case 'voiceDone': {
        const was = mode; mode = ev.mode; $('composer').value = ev.text; submit(); mode = was;
        if (ev.live) tip('Added to your notes. Keep talking, or click the mic to stop.');
        break;
      }
      case 'error': add('err', 'Error', ev.text); if (!$('interview').classList.contains('on')) { show('setup'); $('summary').textContent = ev.text; } break;
      case 'showSetup': show('setup'); break;
      case 'saved': renderSaved(ev.summary); break;
      case 'history':
        for (const c of ev.chat || []) {
          if (c.who === 'interviewer') add('', 'Interviewer', c.text);
          else if (c.who === 'candidate') add('me', 'You', c.text);
          else if (c.who === 'hint') add('hint', 'Hint · ' + c.level, c.text);
        }
        break;
    }
  });
  renderSetup();
  send('ready');
</script>
</body></html>`;
}
