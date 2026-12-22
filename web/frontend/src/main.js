// The Mock Interviewer page. It talks to the server over one WebSocket (see server/mockweb/hub.py).
import { EditorView, basicSetup } from 'codemirror';
import { EditorState, Compartment } from '@codemirror/state';
import { keymap } from '@codemirror/view';
import { indentWithTab } from '@codemirror/commands';
import { oneDark } from '@codemirror/theme-one-dark';
import { python } from '@codemirror/lang-python';
import { javascript } from '@codemirror/lang-javascript';
import { go } from '@codemirror/lang-go';
import { rust } from '@codemirror/lang-rust';
import { java } from '@codemirror/lang-java';
import { cpp } from '@codemirror/lang-cpp';
import { markdown } from '@codemirror/lang-markdown';
import { marked } from 'marked';
import DOMPurify from 'dompurify';

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const mmss = (s) => { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
const cap = (s) => s[0].toUpperCase() + s.slice(1);
const md = (text) => DOMPurify.sanitize(marked.parse(text || ''));

const TYPES = [['coding', 'Practical coding', 'Build a small feature with tests'], ['algorithms', 'Algorithms', 'Data structures and problem solving'],
  ['debugging', 'Debugging', 'Find and fix a planted bug'], ['review', 'Code review', 'Review a pull request diff']];
const TOPICS = ['Arrays & strings', 'Hash maps', 'Graphs', 'Dynamic programming', 'Caching', 'Concurrency', 'APIs & HTTP', 'SQL & data', 'Async & queues', 'Testing'];
const DIFFS = ['easy', 'medium', 'hard'], DURS = [30, 45, 60], STYLES = ['strict', 'friendly'];
const STAGES = {
  coding: [['Clarify', 5], ['Plan', 7], ['Implement', 20], ['Test', 8], ['Explain', 5]],
  algorithms: [['Clarify', 5], ['Plan', 10], ['Implement', 18], ['Test', 7], ['Explain', 5]],
  debugging: [['Understand and reproduce', 5], ['Hypothesize', 5], ['Fix', 15], ['Verify and explain', 5]],
  review: [['Read', 8], ['Find issues', 20], ['Suggest', 12], ['Wrap up', 5]],
};
const STEP_NAMES = ['Draft the question', 'Check the tests fail on the starter code', 'Check the reference answer passes', 'Check the hidden tests', 'Set up your files'];
const LOCK_SVG = '<svg class="lock" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>';
const typeLabel = (k) => (TYPES.find((t) => t[0] === k) || [, k])[1];

// ---- state ----------------------------------------------------------------------
const stored = JSON.parse(localStorage.getItem('mi-setup') || '{}');
const setup = Object.assign({ kind: 'coding', topics: [], custom: '', language: 'Python', difficulty: 'medium', minutes: 45, style: 'strict' }, stored);
let langs = null, preview = null, lastSpec = null, state = null, receivedAt = 0, mode = 'say', notes = '', lastCard = null;
let interview = null;   // {title, kind, language, files: [{path, content}], problem}
let currentScreen = 'login';

function persist() { localStorage.setItem('mi-setup', JSON.stringify(setup)); }
function show(id) {
  currentScreen = id;
  for (const s of document.querySelectorAll('.screen')) s.classList.toggle('on', s.id === id);
  if (id !== 'interview') $('pause').hidden = true;
  $('activeCard').hidden = !(id === 'home' && interview && !interview.ended);
  if (interview) $('activeTitle').textContent = interview.title;
  window.scrollTo(0, 0);
}
let toastTimer;
function toast(text) { $('toast').textContent = text; $('toast').hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { $('toast').hidden = true; }, 5000); }

// ---- connection -------------------------------------------------------------------
let ws = null, nextId = 1, pending = new Map(), queue = [], reconnectDelay = 500;
function connect() {
  ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/api/ws');
  ws.onopen = () => {
    reconnectDelay = 500;
    for (const m of queue.splice(0)) ws.send(JSON.stringify(m));
    call('init').then(onInit).catch((e) => toast(e.message));
  };
  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.event) { onEvent(msg.event); return; }
    const p = pending.get(msg.id);
    if (!p) return;
    pending.delete(msg.id);
    if ('error' in msg) { const err = new Error(msg.error); err.code = msg.code; p.reject(err); } else p.resolve(msg.result);
  };
  ws.onclose = (e) => {
    if (e.code === 4401) { showLogin(); return; }
    for (const p of pending.values()) p.reject(new Error('Connection lost. Reconnecting...'));
    pending.clear();
    setTimeout(connect, reconnectDelay); reconnectDelay = Math.min(reconnectDelay * 2, 8000);
  };
}
function call(method, params = {}) {
  const id = nextId++;
  const msg = { id, method, params };
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg)); else queue.push(msg);
  });
}
const fire = (method, params) => call(method, params).catch((e) => addMsg('errm', 'Error', e.message));

// ---- sign in ----------------------------------------------------------------------
function showLogin() { $('nav').hidden = true; $('account').hidden = true; show('login'); $('name').focus(); }
$('loginForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('loginErr').textContent = '';
  const r = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: $('name').value, code: $('code').value }) });
  const data = await r.json();
  if (!r.ok) { $('loginErr').textContent = data.error || 'Sign-in failed.'; return; }
  start();
});
$('logout').onclick = async () => { await fetch('/api/logout', { method: 'POST' }); location.reload(); };

async function start() {
  const me = await (await fetch('/api/me')).json();
  if (!me.user) { showLogin(); return; }
  $('nav').hidden = false; $('account').hidden = false;
  $('avatar').textContent = me.user[0].toUpperCase();
  if (me.modelProblem) toast('The server has no AI model set up yet: ' + me.modelProblem + '.');
  connect();
}

function renderUsage(u) {
  if (!u) return;
  $('usage').textContent = u.limit ? u.left + ' of ' + u.limit + ' questions left this month' : '';
}
function onInit(info) {
  langs = info.languages; renderSetup(); renderSaved(info.saved); renderUsage(info.usage);
  if (info.active) { openInterview(info.active); state = info.active.state; receivedAt = Date.now(); render(); replay(info.active.chat); show('interview'); setPaused(!!state.paused); return; }
  if (currentScreen === 'login') show('home');
}

// ---- home -------------------------------------------------------------------------
$('brand').onclick = () => { if (currentScreen !== 'login') show('home'); };
$('startPractice').onclick = $('navPractise').onclick = () => { if (currentScreen !== 'login') show('setup'); };
function renderSaved(sv) {
  $('savedCard').hidden = !sv;
  if (!sv) return;
  $('savedTitle').textContent = sv.title;
  const when = new Date(sv.saved_at * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  $('savedMeta').textContent = typeLabel(sv.kind) + (sv.language ? ' · ' + sv.language : '') + ' · ' + mmss(sv.elapsed_s) + ' done · saved ' + when;
}
$('resumeSaved').onclick = async () => {
  try {
    const res = await call('resumeSaved');
    renderSaved(null); clearInterview(); openInterview(res); state = res.state; receivedAt = Date.now();
    replay(res.chat); render(); show('interview'); setPaused(true);
  } catch (e) { toast(e.message); }
};
$('discardSaved').onclick = async () => { await call('discardSaved').catch(() => {}); renderSaved(null); };
$('backToInterview').onclick = () => show('interview');

// ---- setup ------------------------------------------------------------------------
function chips(el, items, isSel, onPick, cls = 'chip') {
  el.innerHTML = '';
  for (const it of items) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = cls + (isSel(it) ? ' sel' : '');
    b.innerHTML = it.html || esc(it.label);
    if (it.disabled) { b.disabled = true; b.title = it.reason || ''; }
    b.setAttribute('aria-pressed', isSel(it) ? 'true' : 'false');
    b.onclick = () => { onPick(it); persist(); renderSetup(); };
    el.appendChild(b);
  }
}
function specSummary(sp) {
  const t = [...sp.topics, ...(sp.custom ? [sp.custom] : [])].join(', ') || 'any topic';
  return typeLabel(sp.kind) + ' · ' + t + ' · ' + sp.language + ' · ' + cap(sp.difficulty) + ' · ' + sp.minutes + ' min';
}
function renderSetup() {
  chips($('types'), TYPES.map(([id, label, desc]) => ({ id, html: '<b>' + esc(label) + '</b><span>' + esc(desc) + '</span>' })),
    (it) => it.id === setup.kind, (it) => { setup.kind = it.id; }, 'card');
  chips($('topics'), TOPICS.map((t) => ({ id: t, label: t })), (it) => setup.topics.includes(it.id), (it) => {
    setup.topics = setup.topics.includes(it.id) ? setup.topics.filter((x) => x !== it.id) : [...setup.topics, it.id].slice(-3);
  });
  if (langs) {
    if (!langs.find((l) => l.name === setup.language && l.available)) setup.language = (langs.find((l) => l.available) || { name: 'Python' }).name;
    chips($('langs'), langs.map((l) => ({ id: l.name, label: l.name, disabled: !l.available, reason: l.reason })), (it) => it.id === setup.language, (it) => { setup.language = it.id; });
  }
  chips($('diffs'), DIFFS.map((d) => ({ id: d, label: cap(d) })), (it) => it.id === setup.difficulty, (it) => { setup.difficulty = it.id; });
  chips($('durs'), DURS.map((d) => ({ id: d, label: d + ' min' })), (it) => it.id === setup.minutes, (it) => { setup.minutes = it.id; });
  chips($('styles'), STYLES.map((d) => ({ id: d, label: cap(d) })), (it) => it.id === setup.style, (it) => { setup.style = it.id; });
  $('summary').textContent = specSummary(setup);
  const plan = STAGES[setup.kind], scale = setup.minutes / plan.reduce((a, x) => a + x[1], 0);
  $('stagePlan').innerHTML = plan.map(([n, m]) => '<div class="planrow"><span>' + esc(n) + '</span><span class="muted">' + Math.max(2, Math.round(m * scale)) + ' min</span></div>').join('');
}
$('custom').value = setup.custom;
$('custom').addEventListener('input', () => { setup.custom = $('custom').value.trim(); persist(); $('summary').textContent = specSummary(setup); });

// ---- generating -------------------------------------------------------------------
let stepState = {};
function renderSteps(st) {
  stepState = st;
  $('steps').innerHTML = STEP_NAMES.map((name, i) => {
    const s = st[i] || {};
    const mark = s.status === 'done' ? '✓' : s.status === 'active' ? '•' : s.status === 'failed' ? '!' : '';
    return '<div class="step"><span class="dot ' + esc(s.status || '') + '">' + mark + '</span><div><div class="strong">' + esc(name) +
      '</div><div class="sub">' + esc(s.detail || '') + '</div></div></div>';
  }).join('');
}
async function generate(extra = {}) {
  lastSpec = { kind: setup.kind, language: setup.language, topics: setup.topics, customTopic: setup.custom,
    difficulty: setup.difficulty, minutes: setup.minutes, ...extra };
  $('genSummary').textContent = specSummary(setup);
  $('genErr').textContent = '';
  renderSteps({}); show('generating');
  try {
    showPreview(await call('generate', lastSpec));
  } catch (e) {
    if (currentScreen === 'generating' || currentScreen === 'setup') { show('setup'); $('genErr').textContent = "Couldn't build a question: " + e.message; }
  }
}
$('generate').onclick = () => generate();
function showPreview(pv) {
  if (preview && preview.id === pv.id && currentScreen === 'preview') return;
  preview = pv;
  $('pvTitle').textContent = pv.title;
  $('pvTags').innerHTML = pv.tags.map((t) => '<span class="tag">' + esc(t) + '</span>').join('');
  $('pvProblem').innerHTML = md(pv.problem || pv.summary);
  $('pvCheck').textContent = pv.kind === 'review' ? 'The planted issues are kept from you; the interviewer and grader use them.'
    : 'Checked before you see it: the tests fail on the starter code and pass on a hidden reference answer.';
  $('pvHidden').hidden = !pv.hiddenTests;
  $('pvHiddenCount').textContent = pv.hiddenTests + ' hidden tests';
  $('start').disabled = false;
  show('preview');
}
$('regen').onclick = () => generate({ avoid: preview ? [preview.title] : [] });
$('back').onclick = () => show('setup');
$('start').onclick = async () => {
  $('start').disabled = true;
  clearInterview();  // before the call: the session's first events can arrive before its reply
  try {
    const res = await call('start', { id: preview.id, style: setup.style });
    openInterview(res); show('interview');
  } catch (e) { toast(e.message); $('start').disabled = false; }
};

// ---- the editor ---------------------------------------------------------------------
const LANG_EXT = { py: python, ts: () => javascript({ typescript: true }), js: javascript, mjs: javascript, go, rs: rust, java, cpp, cc: cpp, h: cpp, hpp: cpp, md: markdown, diff: null };
const langFor = (path) => { const f = LANG_EXT[path.split('.').pop()]; return f ? [f()] : []; };
const editable = new Compartment();
let view = null, activeFile = null, docs = new Map(), dirty = new Set(), saveTimer = null;
function editorState(path, text) {
  return EditorState.create({ doc: text, extensions: [basicSetup, keymap.of([indentWithTab]), oneDark, ...langFor(path), editable.of(EditorView.editable.of(true)),
    EditorView.updateListener.of((u) => { if (u.docChanged) { dirty.add(activeFile); $('saveState').textContent = '· unsaved'; clearTimeout(saveTimer); saveTimer = setTimeout(flush, 800); } })] });
}
function openFile(path) {
  if (view && activeFile) docs.set(activeFile, view.state);
  activeFile = path;
  const st = docs.get(path) || editorState(path, interview.files.find((f) => f.path === path).content);
  if (!view) view = new EditorView({ state: st, parent: $('editor') }); else view.setState(st);
  for (const t of document.querySelectorAll('.tab')) t.classList.toggle('sel', t.dataset.path === path);
}
async function flush() {
  clearTimeout(saveTimer);
  if (view && activeFile) docs.set(activeFile, view.state);
  const todo = [...dirty]; dirty.clear();
  if (!todo.length) return;
  $('saveState').textContent = '· saving';
  try {
    await Promise.all(todo.map((p) => call('file.save', { path: p, content: docs.get(p).doc.toString() })));
    $('saveState').textContent = '· saved';
  } catch (e) { for (const p of todo) dirty.add(p); $('saveState').textContent = '· not saved: ' + e.message; }
}
window.addEventListener('beforeunload', (e) => { if (dirty.size) { flush(); e.preventDefault(); } });

function clearInterview() {
  $('log').innerHTML = ''; notes = ''; state = null; $('offer').hidden = true;
  $('testsBadge').textContent = '-'; $('testsBadge').className = 'badge'; $('output').textContent = 'Press Run tests to run the tests.';
  docs = new Map(); dirty.clear(); activeFile = null;
}
function openInterview(res) {
  interview = res;
  $('ivTitle').textContent = res.title;
  $('problem').innerHTML = md(res.problem);
  $('styleLabel').textContent = '· ' + cap(setup.style);
  $('tabs').innerHTML = '';
  for (const f of res.files) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'tab'; b.dataset.path = f.path; b.textContent = f.path; b.setAttribute('role', 'tab');
    b.onclick = () => openFile(f.path);
    $('tabs').appendChild(b);
  }
  if (res.files.length) openFile(res.files[0].path);
  $('tests').style.display = res.kind === 'review' ? 'none' : '';
}

// ---- interview ------------------------------------------------------------------------
function addMsg(cls, who, text) {
  const d = document.createElement('div');
  d.className = 'msg ' + cls;
  d.innerHTML = (who ? '<div class="who">' + esc(who) + '</div>' : '') + '<div class="bubble">' + esc(text) + '</div>';
  $('log').appendChild(d); $('log').scrollTop = 1e9;
}
function replay(chat) {
  for (const c of chat || []) {
    if (c.who === 'interviewer') addMsg('', 'Interviewer', c.text);
    else if (c.who === 'candidate') addMsg('me', 'You', c.text);
    else if (c.who === 'hint') addMsg('hint', 'Hint · ' + c.level, c.text);
  }
}
for (const b of document.querySelectorAll('[data-mode]')) b.onclick = () => setMode(b.dataset.mode);
function setMode(m) {
  if (listening) stopVoice(true);
  mode = m;
  for (const x of document.querySelectorAll('[data-mode]')) x.classList.toggle('sel', x.dataset.mode === m);
  $('composer').placeholder = m === 'say' ? 'Ask or answer the interviewer...' : "What you're seeing, suspecting, trying next...";
  $('composer').focus();
}
function submit(asMode = mode) {
  const t = $('composer').value.trim(); if (!t) return;
  $('composer').value = '';
  if (asMode === 'say') { addMsg('me', 'You', t); flush().then(() => fire('message', { text: t })); }
  else { addMsg('me think', 'You (thinking aloud)', t); notes += (notes ? '\n' : '') + t; fire('notes', { text: notes }); }
}
$('composer').addEventListener('keydown', (e) => { if (e.key === 'Enter') { if (listening) stopVoice(false); submit(); } });
$('send').onclick = () => { if (listening) stopVoice(false); submit(); };
$('tests').onclick = async () => {
  $('tests').disabled = true; $('output').textContent = 'Running tests...';
  await flush(); await call('runTests').catch((e) => { $('output').textContent = e.message; });
  $('tests').disabled = false;
};
$('hint').onclick = () => fire('acceptHint');
$('next').onclick = async () => { await flush(); if (isLastStage()) endInterview(); else fire('nextStage'); };
async function doPause() { if (listening) stopVoice(true); await flush(); fire('pause'); }
$('pauseBtn').onclick = $('pauseLink').onclick = doPause;
document.addEventListener('keydown', (e) => {
  if (currentScreen === 'interview' && e.ctrlKey && e.altKey && e.key.toLowerCase() === 'p') { e.preventDefault(); if ($('pause').hidden) doPause(); else fire('resume'); }
});
$('resume').onclick = () => fire('resume');
$('saveLater').onclick = async () => {
  await flush();
  try {
    const sv = await call('saveForLater');
    interview = null; state = null; renderSaved(sv); show('home'); toast('Interview saved. Resume it here whenever you like.');
  } catch (e) { toast(e.message); }
};
$('endLink').onclick = $('pauseEnd').onclick = () => endInterview();
async function endInterview() {
  if (listening) stopVoice(true);
  await flush();
  show('grading');
  try { renderScore(await call('end')); } catch (e) { show('interview'); addMsg('errm', 'Error', e.message); }
}
$('offerYes').onclick = () => { $('offer').hidden = true; fire('acceptHint'); };
$('offerNo').onclick = () => { $('offer').hidden = true; fire('declineOffer'); };

function isLastStage() { return state && state.current_stage === state.stages[state.stages.length - 1].id; }
function render() {
  if (!state) return;
  const drift = state.paused ? 0 : (Date.now() - receivedAt) / 1000;
  const i = state.stages.findIndex((s) => s.id === state.current_stage);
  const cur = state.stages[i];
  const el = cur.elapsed_s + drift;
  $('clock').textContent = mmss(el) + ' / ' + mmss(cur.budget_s);
  $('clock').className = 'clock' + (el > cur.budget_s ? ' over' : '');
  $('pauseClock').textContent = mmss(el) + ' in ' + cur.name;
  $('total').textContent = 'Total ' + mmss(state.total_elapsed_s + drift) + ' of ' + mmss(state.total_budget_s);
  $('goal').textContent = cur.goal || '';
  $('stages').innerHTML = state.stages.map((s) => '<div class="stage ' + esc(s.status) + '"><div class="bar"></div><div class="nm">' + esc(s.name) + '</div></div>').join('');
  const nxt = state.stages[i + 1];
  $('next').textContent = nxt ? 'Done: go to ' + nxt.name : 'Finish and grade';
  $('hintBadge').textContent = (state.hints_used || []).length + '/4';
}
setInterval(render, 1000);
function setPaused(p) {
  $('pause').hidden = !p;
  if (view) view.dispatch({ effects: editable.reconfigure(EditorView.editable.of(!p)) });
  if (p) $('resume').focus();
}

// ---- voice: the browser's own speech recognition --------------------------------------
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null, listening = false, said = '';
const tip = (t) => { $('voiceTip').textContent = t || ''; $('voiceTip').hidden = !t; };
function startVoice() {
  if (!Speech) { tip("Your browser can't turn speech into text. Use Chrome, Edge or Safari, or type instead."); return; }
  rec = new Speech(); rec.continuous = true; rec.interimResults = true; rec.lang = navigator.language || 'en-US';
  said = $('composer').value ? $('composer').value + ' ' : '';
  const voiceMode = mode;
  rec.onresult = (e) => {
    let interim = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) {
        if (voiceMode === 'think') { $('composer').value = r[0].transcript.trim(); submit('think'); tip('Added to your notes. Keep talking, or click the mic to stop.'); }
        else said += r[0].transcript.trim() + ' ';
      } else interim += r[0].transcript;
    }
    if (voiceMode === 'say') $('composer').value = (said + interim).trimStart();
  };
  rec.onerror = (e) => {
    tip(e.error === 'not-allowed' || e.error === 'service-not-allowed' ? 'Microphone access was blocked. Allow it in the address bar, or type instead.'
      : e.error === 'no-speech' ? 'Not hearing anything. Check your microphone, or type instead.' : 'Voice stopped: ' + e.error);
  };
  rec.onend = () => { if (listening) { try { rec.start(); } catch { setListening(false); } } };
  rec.start(); setListening(true);
  tip(voiceMode === 'think' ? 'Listening. Think out loud: each pause adds what you said to your notes. Click the mic to stop.'
    : 'Listening. Speak, then click the mic to send.');
}
function stopVoice(keep) {
  setListening(false);
  try { rec && rec.stop(); } catch {}
  tip('');
  if (!keep && mode === 'say') submit('say');
}
function setListening(on) { listening = on; $('mic').classList.toggle('rec', on); $('mic').title = on ? 'Stop and send' : 'Speak instead of typing'; }
$('mic').onclick = () => (listening ? stopVoice(false) : startVoice());

// ---- scorecard --------------------------------------------------------------------------
function renderScore(card) {
  lastCard = card;
  if (interview) interview.ended = true;
  $('scOverall').textContent = card.overall + '/4';
  $('scVerdict').textContent = card.verdict || 'Interview graded';
  const hints = (state && state.hints_used || []).length;
  $('scMeta').textContent = (interview ? interview.title + ' · ' : '') + (state ? mmss(state.total_elapsed_s) : '') + ' · ' + hints + (hints === 1 ? ' hint' : ' hints');
  $('scDims').innerHTML = Object.entries(card.scores || {}).map(([k, v]) =>
    '<div class="dim"><div class="head"><b>' + esc(cap(k.replace(/_/g, ' '))) + '</b><span>' + esc(v.score) + ' / 4</span></div>' +
    '<div class="track"><div class="fill' + (v.score < 3 ? ' low' : '') + '" style="width:' + (Number(v.score) * 25) + '%"></div></div>' +
    '<div class="ev">' + esc(v.evidence || '') + '</div></div>').join('');
  renderHidden(card.hidden_tests);
  $('scFocus').textContent = card.next_focus || '';
  $('practise').style.display = card.next_focus ? '' : 'none';
  show('score');
}
function renderHidden(h) {
  const box = $('scHidden');
  if (!h || !h.total) { box.hidden = true; box.innerHTML = ''; return; }
  const badge = $('testsBadge').textContent, visible = badge.includes('/') ? 'Visible tests: ' + badge + ' at your last run. ' : '';
  box.innerHTML = '<div class="row nowrap">' + LOCK_SVG + '<b>Hidden tests</b><span class="grow"></span><b>' + h.passed + ' of ' + h.total + ' passed</b></div>' +
    '<div class="segs">' + h.results.map((r) => '<div class="seg1' + (r.ok ? '' : ' bad') + '"></div>').join('') + '</div>' +
    '<p class="sub">' + esc(visible) + (h.results.some((r) => r.detail) ? 'Open a failed test to see what went wrong.' : '') + '</p>' +
    (h.note ? '<p class="sub" style="color:#8a5f00">' + esc(h.note) + '</p>' : '') +
    h.results.map((r) => {
      const mark = r.ok ? '<span class="res ok" aria-label="passed">✓</span>' : '<span class="res bad" aria-label="failed">✕</span>';
      const head = mark + '<span class="grow">' + esc(r.what) + '</span>';
      return r.detail ? '<details><summary>' + head + '<span class="sub small">Show</span></summary><pre>' + esc(r.detail) + '</pre></details>'
                      : '<details><summary tabindex="-1" style="cursor:default">' + head + '</summary></details>';
    }).join('');
  box.hidden = false;
}
$('practise').onclick = () => generate({ focus: lastCard && lastCard.next_focus, avoid: interview ? [interview.title] : [] });
$('newSetup').onclick = () => show('setup');
$('download').onclick = async () => {
  try {
    const r = await call('report');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([r.markdown], { type: 'text/markdown' })); a.download = r.name; a.click();
  } catch (e) { toast(e.message); }
};

// ---- events from the server -----------------------------------------------------------
function onEvent(ev) {
  switch (ev.type) {
    case 'gen': { const st = { ...stepState }; if (ev.step === 0 && ev.status === 'active') { for (let k = 1; k < STEP_NAMES.length; k++) delete st[k]; }
      st[ev.step] = { status: ev.status, detail: ev.detail }; renderSteps(st); break; }
    case 'preview': if (currentScreen === 'generating') showPreview(ev.preview); break;
    case 'usage': renderUsage(ev.usage); break;
    case 'state': state = ev.state; receivedAt = Date.now(); setPaused(!!state.paused);
      $('hiddenNote').hidden = !state.hidden_tests; $('hiddenNoteText').textContent = '+ ' + state.hidden_tests + ' hidden tests run when you finish';
      render(); break;
    case 'message': addMsg('', 'Interviewer', ev.text); break;
    case 'hint': addMsg('hint', 'Hint · ' + ev.level, ev.text); break;
    case 'tests':
      addMsg('sys', 'Tests' + (ev.by === 'interviewer' ? ' (run by interviewer)' : ''), ev.summary);
      $('output').textContent = (ev.summary || '') + '\n\n' + (ev.output || '');
      if (typeof ev.passed === 'number') { const tot = ev.passed + (ev.failed || 0);
        $('testsBadge').textContent = tot ? ev.passed + '/' + tot : (ev.ok ? '✓' : '✗'); $('testsBadge').className = 'badge' + (ev.ok ? ' green' : ''); }
      break;
    case 'offer': $('offerText').textContent = ev.detail + '. Want a ' + ev.next_level + ' hint?'; $('offer').hidden = false; break;
    case 'scorecard': if (currentScreen === 'grading' || currentScreen === 'interview') renderScore(ev.card); break;
    case 'error': addMsg('errm', 'Error', ev.text); break;
  }
}

renderSetup();
start();
