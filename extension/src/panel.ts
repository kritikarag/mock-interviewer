// The interview panel (a webview). Pure UI: it renders events from Python and
// posts the user's actions back. The timer ticks locally between state events.
export function panelHtml(): string {
  return /* html */ `<!DOCTYPE html>
<html><head><meta charset="UTF-8">
<style>
  body { font-family: var(--vscode-font-family); font-size: 13px; color: var(--vscode-foreground); padding: 8px; }
  .timer { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 6px; }
  .timer .stage { font-weight: 600; }
  .timer .clock { font-variant-numeric: tabular-nums; font-size: 18px; }
  .over { color: var(--vscode-errorForeground); }
  .stages { display: flex; gap: 4px; margin-bottom: 8px; flex-wrap: wrap; }
  .pill { padding: 1px 6px; border-radius: 8px; border: 1px solid var(--vscode-panel-border); font-size: 11px; opacity: .7; }
  .pill.active { opacity: 1; border-color: var(--vscode-focusBorder); }
  .pill.done { text-decoration: line-through; }
  #log { max-height: 42vh; overflow-y: auto; border-top: 1px solid var(--vscode-panel-border); padding-top: 6px; }
  .msg { margin: 6px 0; line-height: 1.45; white-space: pre-wrap; }
  .who { font-size: 11px; opacity: .7; display: block; }
  .hint { border-left: 3px solid var(--vscode-charts-yellow); padding-left: 6px; }
  .sys { opacity: .75; font-style: italic; }
  .err { color: var(--vscode-errorForeground); }
  #offer { display: none; margin: 8px 0; padding: 8px; border: 1px solid var(--vscode-charts-yellow); border-radius: 4px; }
  textarea, input { width: 100%; box-sizing: border-box; background: var(--vscode-input-background); color: var(--vscode-input-foreground);
    border: 1px solid var(--vscode-input-border, transparent); padding: 4px; font-family: inherit; }
  textarea { min-height: 80px; resize: vertical; }
  label { display: block; margin: 8px 0 2px; font-size: 11px; opacity: .8; }
  .row { display: flex; gap: 4px; margin-top: 6px; flex-wrap: wrap; }
  button { background: var(--vscode-button-background); color: var(--vscode-button-foreground); border: none; padding: 4px 8px; cursor: pointer; }
  button.secondary { background: var(--vscode-button-secondaryBackground); color: var(--vscode-button-secondaryForeground); }
</style></head>
<body>
  <div id="idle"><p>No session running.</p><button onclick="send('start')">Start bug hunt round</button></div>
  <div id="live" style="display:none">
    <div class="timer"><span class="stage" id="stage"></span><span class="clock" id="clock"></span></div>
    <div class="stages" id="stages"></div>
    <div id="log"></div>
    <div id="offer"><div id="offerText"></div>
      <div class="row"><button onclick="answerOffer(true)">Give me a hint</button><button class="secondary" onclick="answerOffer(false)">More time</button></div>
    </div>
    <label for="notes">Think aloud (the interviewer reads this)</label>
    <textarea id="notes" placeholder="What you're seeing, what you suspect, what you'll try next..."></textarea>
    <label for="chat">Talk to the interviewer</label>
    <input id="chat" placeholder="Press Enter to send">
    <div class="row">
      <button onclick="send('runTests')">Run tests</button>
      <button class="secondary" onclick="send('acceptHint')">Ask for hint</button>
      <button class="secondary" onclick="send('nextStage')">Next stage</button>
      <button class="secondary" onclick="send('end')">End and grade</button>
    </div>
  </div>
<script>
  const vscode = acquireVsCodeApi();
  const $ = (id) => document.getElementById(id);
  let state = null, receivedAt = 0, notesTimer;

  function send(type, extra = {}) { vscode.postMessage({ type, ...extra }); }
  function esc(s) { return String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c])); }
  function mmss(s) { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); }
  function add(cls, who, text) {
    const d = document.createElement('div');
    d.className = 'msg ' + cls;
    d.innerHTML = (who ? '<span class="who">' + esc(who) + '</span>' : '') + esc(text);
    $('log').appendChild(d); $('log').scrollTop = 1e9;
  }
  function answerOffer(yes) { $('offer').style.display = 'none'; send(yes ? 'acceptHint' : 'declineOffer'); }

  $('chat').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && $('chat').value.trim()) { add('', 'You', $('chat').value); send('message', { text: $('chat').value }); $('chat').value = ''; }
  });
  $('notes').addEventListener('input', () => { clearTimeout(notesTimer); notesTimer = setTimeout(() => send('notes', { text: $('notes').value }), 1500); });

  function render() {
    if (!state) return;
    const drift = (Date.now() - receivedAt) / 1000;
    const cur = state.stages.find(s => s.id === state.current_stage);
    const el = cur.elapsed_s + drift;
    $('stage').textContent = cur.name;
    $('clock').textContent = mmss(el) + ' / ' + mmss(cur.budget_s);
    $('clock').className = 'clock' + (el > cur.budget_s ? ' over' : '');
    $('stages').innerHTML = state.stages.map(s => '<span class="pill ' + s.status + '">' + esc(s.name) + '</span>').join('');
  }
  setInterval(render, 1000);

  window.addEventListener('message', ({ data: ev }) => {
    switch (ev.type) {
      case 'reset': $('log').innerHTML = ''; $('notes').value = ''; $('idle').style.display = 'none'; $('live').style.display = 'block'; break;
      case 'state': state = ev.state; receivedAt = Date.now(); $('idle').style.display = 'none'; $('live').style.display = 'block'; render(); break;
      case 'message': add('', 'Interviewer', ev.text); break;
      case 'hint': add('hint', 'Hint (' + ev.level + ')', ev.text); break;
      case 'tests': add('sys', 'Tests' + (ev.by === 'interviewer' ? ' (run by interviewer)' : ''), ev.summary); break;
      case 'offer': $('offerText').textContent = ev.detail + '. Want a ' + ev.next_level + ' hint?'; $('offer').style.display = 'block'; break;
      case 'scorecard': add('sys', 'Scorecard', 'Overall ' + ev.card.overall + '/4. ' + (ev.card.verdict || '') + '\\nOpened beside your editor.'); break;
      case 'error': add('err', 'Error', ev.text); break;
    }
  });
</script>
</body></html>`;
}
