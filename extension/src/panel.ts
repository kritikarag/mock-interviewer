// The interview panel (a webview). Pure UI: it renders events from Python and
// posts the user's actions back. Screens: setup -> generating -> preview ->
// interview (with a pause overlay) -> scorecard. The timer ticks locally
// between state events and stops while paused.
import { speakable } from './speakable';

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
  /* talk-back */
  .head { position: relative; }
  .head .iconbtn { width: 32px; height: 32px; }
  #tbBtn .off-only { display: none; } #tbBtn:not(.on) .on-only { display: none; } #tbBtn:not(.on) .off-only { display: inline; }
  #tbBtn.on { background: var(--tint); border-color: var(--tint-border); color: var(--accent); }
  body.vscode-dark #tbBtn.on, body.vscode-high-contrast #tbBtn.on { color: #b9a2ff; }
  #tbMenu { display: none; position: absolute; right: 14px; top: 56px; width: min(290px, calc(100vw - 28px)); z-index: 4; padding: 12px;
    background: var(--vscode-editorWidget-background, var(--vscode-sideBar-background)); border: 1px solid var(--vscode-editorWidget-border, var(--border));
    border-radius: 8px; box-shadow: 0 6px 24px rgba(0,0,0,.18); flex-direction: column; gap: 10px; }
  #tbMenu.open { display: flex; }
  #tbMenu label.chk { display: flex; gap: 8px; align-items: flex-start; line-height: 1.4; cursor: pointer; }
  #tbMenu input[type=checkbox] { accent-color: var(--accent); margin-top: 2px; }
  #tbMenu select { width: 100%; background: var(--vscode-dropdown-background, var(--field)); color: var(--vscode-dropdown-foreground, inherit);
    border: 1px solid var(--vscode-dropdown-border, var(--border)); border-radius: 6px; padding: 6px 8px; font: inherit; }
  .wv { display: inline-flex; gap: 2px; align-items: center; height: 11px; vertical-align: middle; }
  .wv i { display: block; width: 3px; height: 10px; border-radius: 2px; background: var(--accent); animation: wv .9s ease-in-out infinite; }
  .wv i:nth-child(2) { animation-delay: .15s; } .wv i:nth-child(3) { animation-delay: .3s; } .wv i:nth-child(4) { animation-delay: .45s; }
  @keyframes wv { 0%, 100% { transform: scaleY(.35); } 50% { transform: scaleY(1); } }
  .msg .wv { display: none; margin-left: 6px; } .msg.speaking .wv { display: inline-flex; }
  .msg.speaking .bubble { box-shadow: 0 0 0 2px var(--accent); }
  .replay { background: none; border: none; padding: 2px 0; margin-top: 2px; color: var(--muted); font-size: 11px; display: inline-flex; gap: 4px; align-items: center; }
  .replay:hover { color: var(--vscode-foreground); }
  .msg.speaking .replay { visibility: hidden; }
  #speaking { display: none; align-items: center; gap: 8px; padding: 5px 6px 5px 10px; border-radius: 6px; background: var(--tint); border: 1px solid var(--tint-border); font-size: 12px; }
  #speaking.on { display: flex; }
  #tbNotice { display: none; font-size: 11.5px; padding: 6px 9px; border-radius: 6px; border: 1px solid var(--tint-border); }
  #pauseSend { display: none; align-items: center; gap: 8px; padding: 5px 6px 5px 8px; border-radius: 6px; font-size: 12px;
    border: 1px solid var(--tint-border); background: var(--tint); }
  #pauseSend.on { display: flex; flex-wrap: wrap; } #pauseSend .acts { display: flex; gap: 6px; margin-left: auto; }
  #pauseSend svg { flex: none; } #pauseSend .ring { transition: stroke-dashoffset .1s linear; }
  #pauseSend .n { font: 700 10px var(--vscode-font-family); fill: currentColor; }
  #speechCard { display: none; } #speechCard.on { display: block; }
  #projWrap .opt { display: flex; gap: 8px; align-items: flex-start; padding: 6px 0; cursor: pointer; }
  #projWrap .opt input[type=radio] { margin-top: 3px; accent-color: var(--accent); }
  #pvProject { display: none; } #pvProject.on { display: block; }
  #pvUnderstood { line-height: 1.5; margin-top: 6px; } #pvUnderstood ul { margin: 4px 0; padding-left: 18px; } #pvUnderstood p { margin: 4px 0; }
  #scClaims { display: none; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px 6px; }
  #scClaims .claim { border-top: 1px solid var(--border); padding: 8px 0; font-size: 12.5px; display: grid; grid-template-columns: 22px 1fr; gap: 2px 6px; }
  #scClaims .claim .said { font-style: italic; } #scClaims .claim .where { font-size: 11px; color: var(--muted); }
  #scClaims .res { font-weight: 700; } #scClaims .res.bad { color: var(--warn); } #scClaims .res.ok { color: var(--accent); }
  @media (prefers-reduced-motion: reduce) { .wv i, #mic.rec { animation: none; } #pauseSend .ring { transition: none; } }
  .link { background: none; border: none; padding: 0; color: var(--muted); text-decoration: underline; font-size: 12px; }
  .grid2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
  .card { text-align: left; padding: 8px 10px; border: 1px solid var(--border); background: transparent; color: inherit; }
  .card b { display: block; font-size: 12.5px; }
  .card span { display: block; font-size: 11.5px; color: var(--muted); margin-top: 2px; line-height: 1.35; }
  .card.sel { border: 2px solid var(--accent); padding: 7px 9px; background: var(--tint); }
  .card:disabled { opacity: .5; cursor: not-allowed; }
  .card .soon { display: inline-block; font-size: 10px; margin-top: 4px; padding: 0 6px; border-radius: 8px; border: 1px solid var(--border); color: var(--muted); }
  .wsnote { font-size: 12px; line-height: 1.45; padding: 7px 9px; border-radius: 6px; background: var(--tint); margin-top: 8px; }
  .wsnote b { color: var(--accent); } body.vscode-dark .wsnote b, body.vscode-high-contrast .wsnote b { color: #b9a2ff; }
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
  .clock { margin: 0 4px; font-family: var(--vscode-editor-font-family); font-size: 16px; font-variant-numeric: tabular-nums; }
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
  /* hidden tests */
  .lock { width: 15px; height: 15px; flex: none; color: var(--accent); }
  body.vscode-dark .lock, body.vscode-high-contrast .lock { color: #b9a2ff; }
  .hiddenbox { border: 2px solid var(--accent); background: var(--tint); display: flex; gap: 9px; align-items: flex-start; padding: 9px 11px; }
  #hiddenNote { display: none; align-items: center; gap: 5px; font-size: 11.5px; color: var(--muted); }
  #scHidden { display: none; border: 2px solid var(--accent); border-radius: 8px; padding: 10px 12px 4px; }
  #scHidden .segs { display: flex; gap: 3px; margin: 9px 0 6px; } #scHidden .seg1 { flex: 1; height: 6px; border-radius: 3px; background: var(--accent); }
  #scHidden .seg1.bad { background: var(--warn); }
  #scHidden details { border-top: 1px solid var(--border); }
  #scHidden summary { display: flex; gap: 8px; align-items: flex-start; padding: 8px 2px; cursor: pointer; list-style: none; font-size: 12.5px; }
  #scHidden summary::-webkit-details-marker { display: none; }
  #scHidden summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .res { width: 18px; height: 18px; flex: none; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-size: 11px; }
  .res.ok { background: var(--accent); color: var(--on-accent); } .res.bad { border: 2px solid var(--warn); color: var(--warn); font-weight: 700; }
  #scHidden pre { margin: 0 2px 10px 28px; padding: 8px 10px; border-radius: 6px; background: var(--vscode-textCodeBlock-background, rgba(128,128,128,.12));
    font-family: var(--vscode-editor-font-family); font-size: 11.5px; white-space: pre-wrap; word-break: break-word; }
  /* real interview mode */
  .modes { display: flex; flex-direction: column; gap: 6px; }
  .nudge .bubble { background: rgba(215, 162, 11, .16); }
  .clock.low { color: var(--vscode-errorForeground); font-weight: 700; }
  #timesUp { display: none; margin: 10px 14px 0; padding: 8px 10px; border: 1px solid var(--warn); border-radius: 6px; font-size: 12.5px; line-height: 1.45; }
  .found { border: 1px solid var(--border); border-radius: 8px; padding: 8px 11px; font-size: 12.5px; line-height: 1.45; }
  .found b.ask { color: var(--accent); } body.vscode-dark .found b.ask, body.vscode-high-contrast .found b.ask { color: #b9a2ff; }
  .found b.miss { color: var(--vscode-errorForeground); }
</style></head>
<body>

<section id="setup" class="screen on" aria-label="New interview">
  <div class="box" id="savedCard" style="display:none;border-color:var(--tint-border);background:var(--tint)">
    <div class="muted" style="font-size:11px;letter-spacing:.06em;text-transform:uppercase">Saved interview</div>
    <div style="font-weight:600;margin-top:3px" id="savedTitle"></div><div class="sub" id="savedMeta"></div>
    <div class="row" style="margin-top:8px"><button class="primary" id="resumeSaved">Resume interview</button><button class="ghost" id="discardSaved">Discard</button></div>
  </div>
  <div><h1>New interview</h1><p class="sub">Pick any kind of interview. A fresh question is generated and checked for you.</p></div>
  <div><h2>Interview type</h2><div class="grid2" id="fields"><span class="muted">Loading...</span></div>
    <div id="roleWrap" style="display:none"><label class="small" for="role">Describe the role or interview</label>
    <input type="text" id="role" placeholder="e.g. Salesforce developer, quant researcher, game QA"></div></div>
  <div><h2>Round</h2><div class="grid2" id="rounds"></div><div class="wsnote" id="wsNote"></div></div>
  <div id="projWrap" style="display:none"><h2>Your project</h2>
    <label class="opt"><input type="radio" name="projSrc" value="open" id="projOpen"><span><b>The folder open in VS Code</b><br><span class="sub" id="projOpenNote">Works for private projects too. Nothing leaves your computer except what the interviewer reads.</span></span></label>
    <label class="opt"><input type="radio" name="projSrc" value="link" id="projLink"><span><b>A public GitHub link</b></span></label>
    <input type="text" id="projUrl" placeholder="https://github.com/you/your-project" aria-label="Repository link">
    <label class="small" for="projPart" style="margin-top:8px;display:block">Which part did you build? <span class="muted">(optional)</span></label>
    <input type="text" id="projPart" placeholder="e.g. the API and the job queue; the frontend was a teammate's"></div>
  <div id="modeWrap" style="display:none"><h2>How should it run?</h2><div class="modes" id="modes"></div>
    <div id="runWrap" style="margin-top:12px"><h2>Running your code</h2><div class="seg" id="runs"></div><p class="sub" id="runNote"></p></div></div>
  <div><h2>Topics <span class="muted" style="font-weight:400">(pick up to 3)</span></h2><div class="chips" id="topics"></div>
    <label class="small" for="custom" id="customLabel">Or describe your own</label><input type="text" id="custom" placeholder="e.g. rate limiter for a payments API"></div>
  <div id="langWrap"><h2>Language</h2><div class="chips" id="langs"><span class="muted">Checking what's installed...</span></div><p class="sub" id="langNote" style="display:none"></p></div>
  <div class="grid2" style="gap:12px"><div><h2>Difficulty</h2><div class="seg" id="diffs"></div></div><div><h2>Length</h2><div class="seg" id="durs"></div></div></div>
  <p class="sub" id="lenNote" style="margin-top:-8px"></p>
  <div><h2>Interviewer</h2><div class="seg" id="styles"></div></div>
  <div><h2>How you'll answer</h2><div class="grid2" id="answers"></div></div>
  <button class="primary" id="generate">Generate question</button>
  <p class="sub" id="summary" style="text-align:center;margin-top:-6px"></p>
</section>

<section id="generating" class="screen" aria-label="Generating">
  <h1>Building your question</h1><p class="sub" id="genSummary"></p>
  <div class="steps" id="steps"></div>
  <p class="sub" id="genNote">This usually takes under a minute.</p>
</section>

<section id="preview" class="screen" aria-label="Question preview">
  <div class="muted" style="font-size:11px;letter-spacing:.06em;text-transform:uppercase" id="pvReady">Your question is ready</div>
  <h1 id="pvTitle"></h1>
  <div class="tags" id="pvTags"></div>
  <p id="pvSummary" style="margin:0;line-height:1.55"></p>
  <div class="box" id="pvProject"><b>What I understood about your project</b><div class="sub" id="pvStats"></div>
    <div id="pvUnderstood"></div>
    <label class="small" for="pvCorrect" style="display:block;margin-top:8px">Anything I got wrong? <span class="muted">(optional, the interviewer will take it into account)</span></label>
    <input type="text" id="pvCorrect" placeholder="e.g. The queue is Redis, not in-memory; I didn't write the frontend"></div>
  <div class="box" id="pvReal" style="display:none"><b>Before you start</b><div class="sub" id="pvRealText"></div></div>
  <div class="box" id="pvMade"><b>Created in your workspace</b><div id="pvFiles" class="mono" style="margin-top:4px"></div>
    <div class="sub" id="pvCheck" style="margin-top:6px"></div></div>
  <div class="box hiddenbox" id="pvHidden" style="display:none"><svg class="lock" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg><div><b id="pvHiddenCount"></b>
    <div class="sub">They run when you finish and count toward your score. You'll see what each one checked on the scorecard.</div></div></div>
  <div class="row"><button class="ghost" id="regen">Regenerate</button><button class="ghost" id="back">Change settings</button>
    <span class="spacer"></span><button class="primary" id="start">Start interview</button></div>
</section>

<section id="interview" class="screen" aria-label="Interview">
  <div class="head">
    <div class="row" style="flex-wrap:nowrap;gap:6px">
      <div style="flex:1;min-width:0"><div class="title" id="ivTitle"></div><div class="sub" id="total"></div></div>
      <div class="clock" id="clock"></div>
      <button class="iconbtn" id="tbBtn" aria-label="Interviewer voice" aria-haspopup="dialog" aria-expanded="false" title="Interviewer voice"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4z"/><path class="on-only" d="M15.5 8.5a5 5 0 0 1 0 7"/><path class="on-only" d="M18.5 5.5a9 9 0 0 1 0 13"/><path class="off-only" d="m22 9-6 6"/><path class="off-only" d="m16 9 6 6"/></svg></button>
      <button class="iconbtn" id="pauseBtn" aria-label="Pause interview" title="Pause (Ctrl+Alt+P)">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M9 5v14M15 5v14"/></svg></button>
    </div>
    <div class="stages" id="stages"></div>
    <div class="goal" id="goalBox"><b>Goal now: </b><span id="goal"></span></div>
    <div id="tbMenu" role="dialog" aria-label="Interviewer voice">
      <div style="font-weight:600">Interviewer voice</div>
      <label class="chk"><input type="checkbox" id="tbOn"><span>Read the interviewer's replies aloud</span></label>
      <div><div class="sub" style="margin:0 0 4px">Speed</div><div class="seg" id="tbRates"></div></div>
      <div><label class="sub" for="tbVoice" style="display:block;margin:0 0 4px">Voice</label><select id="tbVoice"></select></div>
      <label class="chk"><input type="checkbox" id="tbHands"><span>Hands-free: start listening when it finishes talking<br><span class="sub">Like a real call. Click the mic to send what you said.</span></span></label>
      <div class="sub" id="tbNote"></div>
      <div class="row"><button class="ghost" id="tbTest">Test voice</button><span class="spacer"></span><button class="primary" id="tbDone" style="min-height:32px">Done</button></div>
    </div>
  </div>
  <div id="timesUp" role="status">Coding time is over and your code is locked. Use the last minutes for your questions.</div>
  <div id="log" aria-live="polite"></div>
  <div id="offer"><div id="offerText"></div>
    <div class="row" style="margin-top:6px"><button class="primary" id="offerYes">Give me a hint</button><button class="ghost" id="offerNo">More time</button></div></div>
  <div class="foot">
    <div id="speaking" role="status"><span class="wv" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
      <span style="flex:1">Interviewer is speaking. Click the mic to cut in.</span><button class="ghost" id="repeatSpeak" style="min-height:28px" title="Say it again from the start">Repeat</button><button class="ghost" id="stopSpeak" style="min-height:28px" title="Stop talking and let me answer">Skip</button></div>
    <div id="pauseSend" role="status"><svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="var(--tint-border)" stroke-width="3"/><circle class="ring" cx="12" cy="12" r="9" fill="none" stroke="var(--accent)" stroke-width="3" stroke-linecap="round" transform="rotate(-90 12 12)" stroke-dasharray="56.55" stroke-dashoffset="0"/><text class="n" x="12" y="15.5" text-anchor="middle" id="pauseN">3</text></svg>
      <span style="flex:1;min-width:110px" id="pauseText">Sending your answer</span><span class="acts"><button class="ghost" id="pauseWait" style="min-height:28px">Wait, I'm not done</button><button class="ghost" id="pauseNow" style="min-height:28px">Send now</button></span></div>
    <div class="box" id="speechCard" role="status"><b id="speechTitle">Talking needs VS Code Speech</b>
      <div class="sub" id="speechText">It's a free extension from Microsoft that turns your voice into text on your computer. Nothing is sent anywhere.</div>
      <div class="row" style="margin-top:6px"><button class="primary" id="speechInstall">Install VS Code Speech</button><button class="ghost" id="speechType">Type instead</button></div></div>
    <div id="tbNotice" role="status"></div>
    <div class="row"><button class="mode sel" data-mode="say">Talk to interviewer</button><button class="mode" data-mode="think">Think aloud (notes)</button></div>
    <div class="row" style="flex-wrap:nowrap"><label for="composer" style="position:absolute;left:-9999px">Message</label>
      <input type="text" id="composer" placeholder="Ask or answer the interviewer...">
      <button class="ghost" id="mic" title="Speak instead of typing" aria-label="Speak instead of typing"><svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M8 10a2.5 2.5 0 0 0 2.5-2.5v-4a2.5 2.5 0 0 0-5 0v4A2.5 2.5 0 0 0 8 10zm4.5-2.5a.5.5 0 0 0-1 0 3.5 3.5 0 0 1-7 0 .5.5 0 0 0-1 0 4.5 4.5 0 0 0 4 4.47V14H6a.5.5 0 0 0 0 1h4a.5.5 0 0 0 0-1H8.5v-2.03a4.5 4.5 0 0 0 4-4.47z"/></svg></button>
      <button class="ghost" id="send">Send</button></div>
    <div id="voiceTip" role="status"></div>
    <div class="row">
      <button class="ghost" id="tests">Run tests<span class="badge" id="testsBadge">-</span></button>
      <button class="ghost" id="runCode" style="display:none">Run my code</button>
      <button class="ghost" id="hint">Hint<span class="badge" id="hintBadge">0/4</span></button>
      <span class="spacer"></span><button class="primary" id="next">Next stage</button>
    </div>
    <div id="hiddenNote" title="Hidden tests aren't in your folder. They run on your code when you finish and count toward your score."><svg class="lock" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg><span id="hiddenNoteText"></span></div>
    <div class="row"><button class="link" id="pauseLink">Pause</button><button class="link" id="endLink">End early and grade</button>
      <span class="spacer"></span><span class="sub">Ctrl+Alt+P pauses</span></div>
  </div>
</section>

<section id="score" class="screen" aria-label="Scorecard">
  <div class="row" style="flex-wrap:nowrap;gap:12px"><div class="overall" id="scOverall"></div>
    <div><h1 id="scVerdict"></h1><div class="sub" id="scMeta"></div></div></div>
  <div id="scClaims"></div>
  <p id="scWhy" style="margin:0;line-height:1.5"></p>
  <div id="scReal" style="display:flex;flex-direction:column;gap:7px"></div>
  <div id="scHidden" aria-label="Hidden tests"></div>
  <div id="scDims" style="display:flex;flex-direction:column;gap:8px"></div>
  <div class="box"><b>Next focus</b><div id="scFocus" style="margin-top:3px"></div></div>
  <div class="row"><button class="primary" id="practise" style="flex:1">Practise this gap: new question</button><button class="ghost" id="newSetup">New setup</button></div>
  <p class="sub">The full report, with evidence for each score, is open beside your editor.</p>
</section>

<div id="pause" role="dialog" aria-modal="true" aria-label="Interview paused"><div class="panel">
  <svg width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="#6d3df5" stroke-width="2" stroke-linecap="round" style="align-self:center" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M10 8v8M14 8v8"/></svg>
  <h2 id="pauseTitle">Interview paused</h2>
  <p class="sub" id="pauseReal" style="font-size:12.5px;display:none">Real interviews don't pause, so this break is noted on your scorecard. It doesn't lower your score. Your files are closed until you resume.</p>
  <p class="sub" id="pauseText" style="font-size:12.5px">The clock is stopped at <b id="pauseClock"></b>. The interviewer stays quiet and your challenge files are closed until you resume. Pauses are listed on the scorecard but not penalised.</p>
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

  // Interview types (fields), their rounds and workspaces come from the core's catalog.json, sent by the extension.
  let CAT = null;
  const CONVERSATION = ['concepts', 'behavioral', 'project'];
  const DIFFS = ['easy', 'medium', 'hard'], DURS = [30, 45, 60], STYLES = ['strict', 'friendly'];
  const LOCK_SVG = '<svg class="lock" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>';
  const CODE_STEPS = ['Draft the question', 'Check the tests fail on the starter code', 'Check the reference solution passes', 'Check the hidden tests', 'Write files to your workspace'];
  const CONV_STEPS = ['Draft the question plan', 'Check every question has follow-ups and a model answer', "Check the brief doesn't give the questions away", 'Write files to your workspace'];
  const PROJECT_STEPS = ['Read your project and plan the questions', 'Check every question points at real code', 'Check the brief', 'Write the round files'];
  let STEP_NAMES = CODE_STEPS;

  const saved = vscode.getState() || {};
  let setup = Object.assign({ field: 'swe', round: '', role: '', topics: [], custom: '', language: 'Python', difficulty: 'medium', minutes: 45, style: 'strict', mode: 'practice', runCode: false,
                              answer: 'talk', projSrc: 'open', projUrl: '', projPart: '' }, saved.setup || {});
  let hasFolder = true;
  if (!setup.round) setup.round = setup.kind || 'coding';   // setups saved by older versions had only a kind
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
  const KIND_LABELS = { coding: 'Practical coding', algorithms: 'Algorithms', debugging: 'Debugging', review: 'Code review', concepts: 'Concepts deep dive', behavioral: 'Behavioural' };
  function typeLabel(k) { return KIND_LABELS[k] || k; }
  const fieldOf = (id) => CAT && (CAT.fields.find(f => f.id === id) || CAT.fields[0]);
  const roundOf = (id) => CAT && CAT.rounds[id];
  // Rounds that can run as a real interview (core: formats/realistic.py).
  const REAL_ROUNDS = ['algorithms', 'coding'];
  const isReal = (sp) => sp.mode === 'real' && REAL_ROUNDS.includes(sp.round);
  const isConv = (sp) => { const r = roundOf(sp.round); return !!r && CONVERSATION.includes(r.kind); };
  function allowedLangs(sp) { const r = roundOf(sp.round) || {}; return r.languages || (fieldOf(sp.field) || {}).languages || null; }
  function specSummary(sp) {
    if (!CAT) return '';
    const f = fieldOf(sp.field), r = roundOf(sp.round) || { label: sp.round };
    const where = f.id === 'other' ? (sp.role || 'Any role') : f.id === 'swe' ? '' : f.name;
    const t = [...sp.topics, ...(sp.custom ? [sp.custom] : [])].join(', ');
    return [r.label, where, t, isReal(sp) ? 'Real interview' : '', isConv(sp) ? '' : sp.language, cap(sp.difficulty), sp.minutes + ' min'].filter(Boolean).join(' · ');
  }
  function renderSetup() {
    if (!CAT) return;
    const f = fieldOf(setup.field); setup.field = f.id;
    const pickable = f.rounds.filter(id => !roundOf(id).soon);
    if (!f.rounds.includes(setup.round) || roundOf(setup.round).soon) setup.round = pickable[0];
    setup.topics = setup.topics.filter(t => f.topics.includes(t));
    chips($('fields'), CAT.fields.map(x => ({ id: x.id, html: '<b>' + esc(x.name) + '</b><span>' + esc(x.eg) + '</span>' })),
      it => it.id === setup.field, it => { if (setup.field !== it.id) { setup.field = it.id; setup.topics = []; } }, 'card');
    $('roleWrap').style.display = f.id === 'other' ? '' : 'none';
    chips($('rounds'), f.rounds.map(id => { const r = roundOf(id);
      return { id, disabled: !!r.soon, reason: r.soon ? 'Coming soon: needs the ' + CAT.workspaces[r.workspace].label.toLowerCase() + ', which is being built' : '',
               html: '<b>' + esc(r.label) + '</b><span>' + esc(r.desc) + '</span>' + (r.soon ? '<span class="soon">Coming soon</span>' : '') }; }),
      it => it.id === setup.round, it => setup.round = it.id, 'card');
    const r = roundOf(setup.round), ws = CAT.workspaces[r.workspace];
    $('wsNote').innerHTML = "<b>You'll work in:</b> " + esc(ws.label) + '. ' + esc(ws.note);
    chips($('topics'), f.topics.map(t => ({ id: t, label: t })), it => setup.topics.includes(it.id), it => {
      setup.topics = setup.topics.includes(it.id) ? setup.topics.filter(x => x !== it.id) : [...setup.topics, it.id].slice(-3);
    });
    $('topics').style.display = f.topics.length ? '' : 'none';
    $('customLabel').textContent = f.topics.length ? 'Or describe your own' : 'Topics to cover (optional)';
    const conv = isConv(setup), proj = r.kind === 'project';
    $('langWrap').style.display = conv ? 'none' : '';
    // Project rounds: your own code instead of topics.
    $('projWrap').style.display = proj ? '' : 'none';
    $('topics').parentElement.style.display = proj ? 'none' : '';
    if (proj) {
      if (!hasFolder && setup.projSrc === 'open') setup.projSrc = 'link';
      $('projOpen').checked = setup.projSrc === 'open'; $('projLink').checked = setup.projSrc === 'link';
      $('projOpen').disabled = !hasFolder;
      $('projOpenNote').textContent = hasFolder ? 'Works for private projects too. Nothing in it is changed.' : 'Open your project folder in VS Code first, or use a link.';
      $('projUrl').style.display = setup.projSrc === 'link' ? '' : 'none';
      $('generate').textContent = 'Read my project';
    } else $('generate').textContent = 'Generate question';
    if (langs && !conv) {
      const allowed = allowedLangs(setup);
      const list = langs.filter(l => !allowed || allowed.includes(l.name));
      if (!list.find(l => l.name === setup.language && l.available)) setup.language = (list.find(l => l.available) || list[0] || { name: 'Python' }).name;
      chips($('langs'), list.map(l => ({ id: l.name, label: l.name, disabled: !l.available, reason: l.reason })), it => it.id === setup.language, it => setup.language = it.id);
      $('langNote').style.display = allowed ? '' : 'none';
      $('langNote').textContent = allowed ? 'This round uses ' + allowed.join(' or ') + '.' : '';
    }
    chips($('diffs'), DIFFS.map(d => ({ id: d, label: cap(d) })), it => it.id === setup.difficulty, it => setup.difficulty = it.id);
    chips($('durs'), DURS.map(d => ({ id: d, label: d + ' min' })), it => it.id === setup.minutes, it => setup.minutes = it.id);
    const canReal = REAL_ROUNDS.includes(setup.round), real = isReal(setup);
    $('modeWrap').style.display = canReal ? '' : 'none';
    chips($('modes'), [
      { id: 'practice', html: '<b>Practice</b><span>The full problem up front, hints when you want them, and the clock never cuts you off.</span>' },
      { id: 'real', html: '<b>Real interview</b><span>A short problem you have to ask about, a clock that ends the round, and no hint button.</span>' },
    ], it => it.id === (real ? 'real' : 'practice'), it => setup.mode = it.id, 'card');
    $('runWrap').style.display = real ? '' : 'none';
    chips($('runs'), [{ id: false, label: 'Off' }, { id: true, label: 'Allowed' }], it => it.id === !!setup.runCode, it => setup.runCode = it.id);
    $('runNote').textContent = setup.runCode ? "You can run your code, but you get no tests. Write your own." : 'You check your code by hand, as in many big-company rounds. It is run after the interview, for your scorecard.';
    $('lenNote').textContent = real ? '5 min introductions, ' + (setup.minutes - 10) + ' min coding, 5 min for your questions.' : '';
    chips($('styles'), STYLES.map(d => ({ id: d, label: cap(d) })), it => it.id === setup.style, it => setup.style = it.id);
    chips($('answers'), [
      { id: 'talk', html: '<b>🎙 Talk</b><span>The interviewer speaks and listens, like a real call. Your answer sends when you pause.</span>' },
      { id: 'type', html: '<b>⌨️ Type</b><span>Read and type. You can still use the mic any time.</span>' },
    ], it => it.id === setup.answer, it => setup.answer = it.id, 'card');
    $('summary').textContent = specSummary(setup);
  }
  $('custom').value = setup.custom;
  $('projUrl').value = setup.projUrl || ''; $('projPart').value = setup.projPart || '';
  for (const el of [$('projOpen'), $('projLink')]) el.onchange = () => { setup.projSrc = el.value; persist(); renderSetup(); if (el.value === 'link') $('projUrl').focus(); };
  $('projUrl').addEventListener('input', () => { setup.projUrl = $('projUrl').value.trim(); persist(); });
  $('projPart').addEventListener('input', () => { setup.projPart = $('projPart').value.trim(); persist(); });
  $('role').value = setup.role || '';
  $('role').addEventListener('input', () => { setup.role = $('role').value.trim(); persist(); $('summary').textContent = specSummary(setup); });
  $('custom').addEventListener('input', () => { setup.custom = $('custom').value.trim(); persist(); $('summary').textContent = specSummary(setup); });

  function generate(extra = {}) {
    if (!CAT) return;
    const r = roundOf(setup.round);
    lastSpec = { round: setup.round, kind: r.kind, field: setup.field, role: setup.field === 'other' ? setup.role : '',
                 language: isConv(setup) ? null : setup.language, topics: setup.topics, customTopic: setup.custom,
                 difficulty: setup.difficulty, minutes: setup.minutes, mode: isReal(setup) ? 'real' : 'practice', runCode: isReal(setup) && !!setup.runCode, ...extra };
    if (r.kind === 'project') {
      if (setup.projSrc === 'link' && !/^https:\\/\\/(github\\.com|gitlab\\.com|bitbucket\\.org)\\/[^/\\s]+\\/[^/\\s]+/.test(setup.projUrl)) {
        $('summary').textContent = 'Paste a link like https://github.com/you/your-project, or pick the folder open in VS Code.'; $('projUrl').focus(); return;
      }
      Object.assign(lastSpec, { topics: [], customTopic: '', projectSource: setup.projSrc, project: setup.projSrc === 'link' ? setup.projUrl : '', projectPart: setup.projPart });
    }
    STEP_NAMES = r.kind === 'project' ? PROJECT_STEPS : isConv(setup) ? CONV_STEPS : CODE_STEPS;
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
      const mark = s.status === 'done' ? '✓' : s.status === 'active' ? '•' : '';
      return '<div class="step"><span class="dot ' + cls + '">' + mark + '</span><div><div style="font-weight:600">' + esc(name) +
             '</div><div class="sub">' + esc(s.detail || '') + '</div></div></div>';
    }).join('');
  }
  $('generate').onclick = () => generate();
  $('regen').onclick = () => generate({ avoid: preview ? [preview.title] : [] });
  $('back').onclick = () => show('setup');
  $('start').onclick = () => { $('start').disabled = true; talk.session(setup.answer === 'talk'); send('startInterview', { id: preview.id, style: setup.style, answer: setup.answer, preview, correction: preview.project ? $('pvCorrect').value.trim() : '' }); };

  // ---- interview ----
  const REPLAY_SVG = '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/></svg>';
  // Interviewer messages and hints can be read aloud again with their "Play again" button.
  function add(cls, who, text, speakableMsg = false) {
    const d = document.createElement('div');
    d.className = 'msg ' + cls;
    d.innerHTML = (who ? '<div class="who">' + esc(who) + '<span class="wv" aria-hidden="true"><i></i><i></i><i></i><i></i></span></div>' : '') +
      '<div class="bubble">' + esc(text) + '</div>' +
      (speakableMsg ? '<button class="replay" type="button" aria-label="Read this aloud again">' + REPLAY_SVG + 'Play again</button>' : '');
    if (speakableMsg) d.querySelector('.replay').onclick = () => talk.replay(text, d);
    $('log').appendChild(d); $('log').scrollTop = 1e9;
    return d;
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
    // Clicking the mic while the interviewer talks cuts it off, like interrupting on a call.
    if (talk.speaking()) { talk.stop(); if (!listening) send('voiceStart', { mode, talkSession: talk.inSession() }); return; }
    if (listening) send('voiceStop');
    else send('voiceStart', { mode, talkSession: talk.inSession() });
  };

  // ---- send after a pause: in Talk mode the answer goes when the candidate stops talking ----
  const autoSend = (() => {
    const LEN = 56.55;  // the ring's length: 2 * pi * 9
    let wait = null, tick = null;
    function clear() { clearTimeout(wait); clearInterval(tick); wait = tick = null; $('pauseSend').classList.remove('on'); }
    function active() { return talk.pauseSecs() > 0 && talk.handsFree() && mode === 'say' && listening && !paused; }
    // Each new piece of speech restarts the wait. After a second of quiet a coral ring counts down the rest.
    function heard(text) {
      clear();
      if (!text || !active()) return;
      wait = setTimeout(() => {
        const total = Math.max(1, talk.pauseSecs() - 1) * 1000, ends = Date.now() + total;
        $('pauseSend').classList.add('on');
        const draw = () => {
          const left = Math.max(0, ends - Date.now());
          $('pauseN').textContent = String(Math.ceil(left / 1000));
          document.querySelector('#pauseSend .ring').setAttribute('stroke-dashoffset', String(LEN * (1 - left / total)));
          if (left <= 0) { clear(); send('voiceStop'); }
        };
        draw(); tick = setInterval(draw, 100);
      }, Math.min(1000, talk.pauseSecs() * 1000));
    }
    $('pauseWait').onclick = () => { clear(); send('voiceRefocus'); tip("Take your time. It sends after your next pause, or click the mic to send now."); };
    $('pauseNow').onclick = () => { clear(); send('voiceStop'); };
    $('speechInstall').onclick = () => send('installSpeech');
    $('speechType').onclick = () => { $('speechCard').classList.remove('on'); setup.answer = 'type'; persist(); talk.session(false); };
    return { heard, clear };
  })();

  // ---- talk-back: the interviewer reads its replies aloud ----
  ${speakable.toString()}
  const talk = (() => {
    const synth = window.speechSynthesis;
    let tb = { enabled: false, handsFree: false, rate: 1, voice: '', engine: 'auto' };
    let sys = { available: false, voices: [], hint: '' };
    let panelVoices = [], panelBroken = false, queue = [], cur = null, seq = 0;
    // Talk mode ("How you'll answer: Talk") turns on speaking and hands-free listening for this interview only,
    // without changing the saved settings. micOk is false while VS Code Speech is missing.
    let sess = { speak: false, hands: false }, micOk = true, pauseSecs = 3, last = null;
    const on = () => tb.enabled || sess.speak;
    const hands = () => tb.handsFree || sess.hands;
    const RATES = [[0.85, 'Slower'], [1, 'Normal'], [1.25, 'Faster']];
    function loadVoices() {
      try { panelVoices = synth ? synth.getVoices() : []; } catch { panelVoices = []; }
      send('ttsCaps', { panelVoices: panelVoices.map(v => v.name) });
      renderMenu();
    }
    if (synth) { loadVoices(); synth.addEventListener('voiceschanged', loadVoices); }
    // Which voice speaks: the panel's own (browser) voices when it has working ones, else the system's speech tool.
    function engine() {
      const panelOk = !!synth && panelVoices.length > 0 && !panelBroken;
      if (tb.engine === 'panel') return panelOk ? 'panel' : null;
      if (tb.engine === 'system') return sys.available ? 'system' : null;
      return panelOk ? 'panel' : sys.available ? 'system' : null;
    }
    function voiceNames() { return engine() === 'system' ? sys.voices : panelVoices.map(v => v.name); }
    function mark(el) {
      for (const m of document.querySelectorAll('.msg.speaking')) m.classList.remove('speaking');
      if (el) el.classList.add('speaking');
      $('speaking').classList.toggle('on', !!cur);
    }
    function speaking() { return !!cur; }
    // Long text goes as sentence-sized pieces: some browser voices stop by themselves after about 15 seconds.
    function chunks(t) {
      const out = []; let buf = '';
      for (const sentence of t.split(/(?<=[.!?])\s+/)) {
        if (buf && (buf + ' ' + sentence).length > 220) { out.push(buf); buf = sentence; } else buf = buf ? buf + ' ' + sentence : sentence;
      }
      if (buf) out.push(buf);
      return out;
    }
    function enqueue(raw, el) {
      if (el) last = { raw, el };
      if (!on() || paused) return;
      const text = speakable(raw); if (!text) return;
      queue.push({ text, el });
      if (!cur) next();
    }
    function replay(raw, el, listenAfter = false) {
      const text = speakable(raw); if (!text) return;
      stop(); queue = [{ text, el, replay: !listenAfter }]; next();
    }
    // Starts listening for the answer, in Talk mode.
    function listen() {
      if (!on() || !hands() || !micOk || paused || listening || !$('interview').classList.contains('on')) return;
      if (mode !== 'say') document.querySelector('.mode[data-mode="say"]').click();
      send('voiceStart', { mode: 'say', talkSession: sess.speak });
    }
    function next() {
      cur = queue.shift() || null;
      mark(cur && cur.el);
      if (!cur) return;
      const id = ++seq, item = cur, eng = engine();
      if (!eng) { cur = null; queue = []; mark(null); notice(noVoiceText()); return; }
      if (eng === 'system') { send('ttsSpeak', { id, text: item.text }); return; }
      const parts = chunks(item.text); let started = false;
      parts.forEach((part, i) => {
        const u = new SpeechSynthesisUtterance(part);
        u.rate = tb.rate;
        const v = panelVoices.find(v => v.name === tb.voice); if (v) { u.voice = v; u.lang = v.lang; }
        u.onstart = () => { started = true; };
        if (i === parts.length - 1) u.onend = () => { if (id === seq) done(id, true); };
        u.onerror = (e) => {
          if (id !== seq || e.error === 'interrupted' || e.error === 'canceled') return;
          panelFailed(item);
        };
        synth.speak(u);
      });
      // A voice that never starts (seen on some Linux setups) counts as broken: use the system's speech tool instead.
      setTimeout(() => { if (id === seq && !started && !synth.speaking) panelFailed(item); }, 4000);
    }
    function panelFailed(item) {
      panelBroken = true; try { synth.cancel(); } catch {}
      send('ttsCaps', { panelVoices: panelVoices.map(v => v.name), broken: true });
      renderMenu();
      queue.unshift(item); cur = null; next();
    }
    function done(id, ok, error) {
      if (id !== seq || !cur) return;
      const wasReplay = cur.replay;
      cur = null; mark(null);
      if (!ok && error) notice(error);
      if (queue.length) return next();
      // Hands-free: when it finishes talking, start listening for the answer (Talk mode).
      if (ok && !wasReplay) listen();
    }
    function stop() {
      seq++; queue = [];
      if (cur) { try { synth && synth.cancel(); } catch {} send('ttsStop'); }
      cur = null; mark(null);
    }
    function noVoiceText() {
      if (tb.engine === 'panel') return "The panel has no voices here. Set Mock Interviewer > Talk Back: Engine to auto or system.";
      return sys.hint || "No voice is available on this computer.";
    }
    let noticeTimer;
    function notice(t) {
      $('tbNotice').textContent = t || ''; $('tbNotice').style.display = t ? 'block' : 'none';
      clearTimeout(noticeTimer); if (t) noticeTimer = setTimeout(() => notice(''), 20000);
    }
    function set(key, value) { tb[key] = value; send('talkBackSet', { key, value }); renderMenu(); }
    function renderMenu() {
      $('tbBtn').classList.toggle('on', on());
      $('tbBtn').title = on() ? 'Interviewer voice: on' : 'Interviewer voice: off';
      $('tbOn').checked = on(); $('tbHands').checked = hands();
      $('tbRates').innerHTML = '';
      for (const [r, label] of RATES) {
        const b = document.createElement('button'); b.type = 'button'; b.textContent = label;
        const sel = Math.abs(tb.rate - r) < 0.01; b.className = 'chip' + (sel ? ' sel' : ''); b.setAttribute('aria-pressed', sel ? 'true' : 'false');
        b.onclick = () => set('rate', r); $('tbRates').appendChild(b);
      }
      const names = voiceNames();
      $('tbVoice').innerHTML = '<option value="">System default</option>' + names.map(n => '<option' + (n === tb.voice ? ' selected' : '') + '>' + esc(n) + '</option>').join('');
      if (tb.voice && !names.includes(tb.voice)) $('tbVoice').value = '';
      $('tbVoice').disabled = !names.length;
      const eng = engine();
      $('tbNote').textContent = eng === 'panel' ? 'Uses the voices on your computer. Nothing is sent anywhere.'
        : eng === 'system' ? "Uses your computer's own speech tool. Nothing is sent anywhere."
        : noVoiceText();
    }
    $('tbBtn').onclick = () => {
      const open = !$('tbMenu').classList.contains('open');
      $('tbMenu').classList.toggle('open', open); $('tbBtn').setAttribute('aria-expanded', String(open));
      if (open) { renderMenu(); notice(''); $('tbOn').focus(); }
    };
    $('tbDone').onclick = () => { $('tbMenu').classList.remove('open'); $('tbBtn').setAttribute('aria-expanded', 'false'); $('tbBtn').focus(); };
    $('tbMenu').addEventListener('keydown', e => { if (e.key === 'Escape') $('tbDone').onclick(); });
    $('tbOn').onchange = () => { if (!$('tbOn').checked) sess.speak = false; set('enabled', $('tbOn').checked); if (!on()) stop(); notice(''); };
    $('tbHands').onchange = () => { if (!$('tbHands').checked) sess.hands = false; set('handsFree', $('tbHands').checked); };
    $('tbVoice').onchange = () => set('voice', $('tbVoice').value);
    $('tbTest').onclick = () => replay("Hi, I'm your interviewer. This is how I sound.", null);
    // Skip: stop talking and listen for the answer. Repeat: say the last question again from the start.
    $('stopSpeak').onclick = () => { stop(); listen(); };
    $('repeatSpeak').onclick = () => { if (last) replay(last.raw, last.el, true); };
    return {
      speaking, enqueue, replay, stop, notice, done, listen,
      handsFree: hands,
      pauseSecs: () => pauseSecs,
      session(v) { sess = { speak: v, hands: v }; micOk = true; renderMenu(); },
      inSession: () => sess.speak,
      setMic(ok) { micOk = ok; },
      settings(ev) {
        tb = Object.assign(tb, ev.settings || {}); sys = ev.system || sys;
        if (typeof ev.sendAfterPause === 'number') pauseSecs = Math.max(0, ev.sendAfterPause);
        if (!on()) stop();
        renderMenu();
        if (ev.justEnabled) notice('The interviewer will now read its replies aloud. Turn it off or change the voice with the speaker button at the top.');
      },
    };
  })();
  $('send').onclick = submit;
  $('tests').onclick = $('runCode').onclick = () => send('runTests');
  $('hint').onclick = () => send('acceptHint');
  $('next').onclick = () => { if (state && state.real || isLastStage()) send('end'); else send('nextStage'); };
  $('pauseBtn').onclick = $('pauseLink').onclick = () => send('pause');
  $('resume').onclick = () => send('resume');
  $('saveLater').onclick = () => send('saveForLater');
  $('resumeSaved').onclick = () => { talk.session(setup.answer === 'talk'); send('resumeSaved', { answer: setup.answer }); };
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
    renderMode(!!state.real);
    if (state.real) return renderReal(drift);
    $('clock').textContent = mmss(el) + ' / ' + mmss(cur.budget_s);
    $('clock').className = 'clock' + (el > cur.budget_s ? ' over' : '');
    $('pauseClock').textContent = mmss(el) + ' in ' + cur.name;
    $('total').textContent = 'Total ' + mmss(state.total_elapsed_s + drift) + ' of ' + mmss(state.total_budget_s);
    $('goal').textContent = cur.goal || '';
    $('stages').innerHTML = state.stages.map(s => '<div class="stage ' + s.status + '"><div class="bar"></div><div class="nm">' + esc(s.name) + '</div></div>').join('');
    const nxt = state.stages[i + 1];
    $('next').textContent = nxt ? 'Done: go to ' + nxt.name : 'Finish and grade';
    $('hintBadge').textContent = (state.hints_used || []).length + '/4';
    const noTests = state.uses_tests === false || state.format === 'review' || CONVERSATION.includes(state.format);
    $('tests').style.display = noTests ? 'none' : '';
    if (CONVERSATION.includes(state.format) && mode === 'say') $('composer').placeholder = 'Answer the interviewer, or click the mic and talk...';
  }
  // What a real interview hides: goals, hints, tests and the stage button. The interviewer and the clock run it.
  function renderMode(real) {
    $('goalBox').style.display = $('hint').style.display = real ? 'none' : '';
    $('runCode').style.display = real ? '' : 'none';
    $('pauseLink').textContent = real ? 'Something came up' : 'Pause';
    $('pauseBtn').title = real ? 'Something came up: stop the clock (Ctrl+Alt+P)' : 'Pause (Ctrl+Alt+P)';
    $('pauseTitle').textContent = real ? 'The clock is stopped' : 'Interview paused';
    $('pauseReal').style.display = real ? '' : 'none'; $('pauseText').style.display = real ? 'none' : '';
    $('timesUp').style.display = real && state.locked ? 'block' : 'none';
    if (!real) $('next').style.display = '';
  }
  function renderReal(drift) {
    const left = Math.max(0, state.left_s - drift);
    $('clock').textContent = mmss(left) + ' left'; $('clock').className = 'clock' + (left <= 300 ? ' low' : '');
    $('total').textContent = 'Real interview · ' + Math.round(state.total_budget_s / 60) + ' min';
    $('stages').innerHTML = state.stages.map(s => '<div class="stage ' + s.status + '" style="flex:' + s.budget_s + ' 1 64px"><div class="bar"></div><div class="nm">' + esc(s.name) + '</div></div>').join('');
    $('tests').style.display = 'none';
    $('runCode').disabled = !state.run_code || state.current_stage !== 'coding'; $('runCode').textContent = state.run_code ? 'Run my code' : 'Running is off';
    $('next').style.display = state.locked ? '' : 'none'; $('next').textContent = 'End interview';
  }
  setInterval(render, 1000);
  function setPaused(p) {
    if (p) autoSend.clear();
    if (p && !paused) talk.stop();
    paused = p;
    $('pause').style.display = p ? 'flex' : 'none';
    if (p) $('resume').focus();
  }

  // ---- scorecard ----
  const hintsText = (n) => n === 1 ? '1 hint' : n + ' hints';
  function renderScore(card) {
    lastCard = card;
    const real = card.real;
    renderFound(real);
    $('scOverall').textContent = card.overall + '/4';
    $('scVerdict').textContent = real ? card.decision : card.verdict || 'Interview graded';
    $('scWhy').textContent = real ? card.verdict || '' : '';
    $('scMeta').textContent = real ? [preview ? preview.title : '', 'Real interview', real.ended_by_clock ? 'ended by the clock' : 'ended early',
      real.nudges === 1 ? '1 nudge' : real.nudges + ' nudges', real.breaks ? (real.breaks === 1 ? '1 break' : real.breaks + ' breaks') : ''].filter(Boolean).join(' · ') : (preview ? preview.title + ' · ' : '') + (state ? mmss(state.total_elapsed_s) : '') + ' · ' + hintsText((state && state.hints_used || []).length);
    $('scDims').innerHTML = Object.entries(card.scores || {}).map(([k, v]) =>
      '<div class="dim" title="' + esc(v.evidence) + '"><div class="row"><span>' + esc(k.replace(/_/g, ' ')) + '</span><span class="spacer"></span><span class="muted">' + v.score + ' / 4</span></div>' +
      '<div class="track"><div class="fill' + (v.score < 3 ? ' low' : '') + '" style="width:' + (v.score * 25) + '%"></div></div></div>').join('');
    renderHidden(card.hidden_tests);
    renderClaims(card.claims);
    $('scFocus').textContent = card.next_focus || '';
    $('practise').style.display = card.next_focus ? '' : 'none';
    show('score');
  }
  // Project rounds: what the candidate said about their code, next to what the code shows.
  function renderClaims(list) {
    const box = $('scClaims');
    if (!list || !list.length) { box.style.display = 'none'; box.innerHTML = ''; return; }
    const off = list.filter(c => c.verdict !== 'matches').length;
    box.innerHTML = '<div class="row"><b>What you said vs what the code shows</b><span class="spacer"></span><span class="muted">' +
      (off ? off + ' of ' + list.length + " didn't match" : 'all ' + list.length + ' matched') + '</span></div>' +
      list.map(c => {
        const mark = c.verdict === 'matches' ? '<span class="res ok" aria-label="matches">✓</span>'
          : '<span class="res bad" aria-label="' + (c.verdict === 'partly' ? 'partly matches' : "doesn't match") + '">' + (c.verdict === 'partly' ? '~' : '✕') + '</span>';
        return '<div class="claim">' + mark + '<div><div class="said">“' + esc(c.said) + '”</div><div>' + esc(c.code_shows) + '</div>' +
          (c.where ? '<div class="where">' + esc(c.where) + '</div>' : '') + '</div></div>';
      }).join('');
    box.style.display = 'block';
  }
  // A small, safe Markdown subset for the project summary: paragraphs, bullet lists, **bold** and code spans.
  function mdLite(md) {
    const inline = (t) => esc(t).replace(/\\*\\*(.+?)\\*\\*/g, '<b>$1</b>').replace(/\x60([^\x60]+)\x60/g, '<code>$1</code>');
    const out = []; let list = false;
    for (const line of String(md || '').split('\\n')) {
      const m = line.match(/^\\s*[-*]\\s+(.*)/);
      if (m) { if (!list) { out.push('<ul>'); list = true; } out.push('<li>' + inline(m[1]) + '</li>'); continue; }
      if (list) { out.push('</ul>'); list = false; }
      if (line.trim()) out.push('<p>' + inline(line.replace(/^#+\\s*/, '')) + '</p>');
    }
    if (list) out.push('</ul>');
    return out.join('');
  }
  function renderFound(real) {
    if (!real) { $('scReal').innerHTML = ''; return; }
    const asked = real.details.filter(d => d.asked).length;
    $('scReal').innerHTML = '<div><b>You asked about ' + asked + ' of ' + real.details.length + ' hidden details</b><div class="sub">The problem left these out on purpose. Asking about them is part of the interview.</div></div>' +
      real.details.map(d => '<div class="found"><b class="' + (d.asked ? 'ask' : 'miss') + '">' + (d.asked ? 'Asked' : 'Missed') + '</b> <b>' + esc(d.name) + '</b><div class="muted">' + esc(d.answer) + ' ' + esc(d.why) + '</div></div>').join('') +
      '<div class="sub">' + (real.follow_up ? 'You reached the follow-up part.' : "You didn't get to the follow-up part.") + '</div>';
  }
  function renderHidden(h) {
    const box = $('scHidden');
    if (!h || !h.total) { box.style.display = 'none'; box.innerHTML = ''; return; }
    const real = lastCard && lastCard.real, badge = real ? '' : $('testsBadge').textContent, visible = badge.includes('/') ? 'Visible tests: ' + badge + ' at your last run. ' : '';
    box.innerHTML = '<div class="row" style="flex-wrap:nowrap">' + LOCK_SVG + '<b>' + (real ? 'Checks on your code' : 'Hidden tests') + '</b><span class="spacer"></span><b>' +
      h.passed + ' of ' + h.total + ' passed</b></div>' +
      '<div class="segs">' + h.results.map(r => '<div class="seg1' + (r.ok ? '' : ' bad') + '"></div>').join('') + '</div>' +
      '<div class="sub" style="margin-bottom:4px">' + visible + (h.results.some(r => r.detail) ? 'Open a failed test to see what went wrong.' : '') + '</div>' +
      (h.note ? '<div class="sub" style="color:var(--warn);margin-bottom:6px">' + esc(h.note) + '</div>' : '') +
      h.results.map(r => {
        const mark = r.ok ? '<span class="res ok" aria-label="passed">✓</span>' : '<span class="res bad" aria-label="failed">✕</span>';
        const head = '<summary>' + mark + '<span style="flex:1">' + esc(r.what) + '</span>' + (r.detail ? '<span class="muted" style="font-size:11px">Show</span>' : '') + '</summary>';
        return r.detail ? '<details>' + head + '<pre>' + esc(r.detail) + '</pre></details>'
                        : '<details>' + head.replace('<summary>', '<summary tabindex="-1" style="cursor:default">') + '</details>';
      }).join('');
    box.style.display = 'block';
  }
  $('practise').onclick = () => generate({ focus: lastCard && lastCard.next_focus, avoid: preview ? [preview.title] : [] });
  $('newSetup').onclick = () => show('setup');

  window.addEventListener('message', ({ data: ev }) => {
    switch (ev.type) {
      case 'languages': langs = ev.list; renderSetup(); break;
      case 'catalog': CAT = ev.catalog; renderSetup(); break;
      case 'gen': { const st = { ...stepState }; if (ev.step === 0 && ev.status === 'active') { for (let k = 1; k < STEP_NAMES.length; k++) delete st[k]; }
        st[ev.step] = { status: ev.status, detail: ev.detail }; renderSteps(st); break; }
      case 'genError': show('setup'); $('summary').textContent = "Couldn't build a question: " + ev.text; break;
      case 'preview':
        preview = ev.preview;
        $('pvTitle').textContent = preview.title;
        $('pvTags').innerHTML = preview.tags.map(t => '<span class="tag">' + esc(t) + '</span>').join('');
        $('pvSummary').textContent = preview.summary;
        $('pvFiles').innerHTML = preview.files.map(esc).join('<br>');
        $('pvCheck').textContent = preview.conversation ? 'The questions, follow-ups and model answers are kept from you; the interviewer and grader use them.'
          : preview.kind === 'review' ? 'The planted issues are kept from you; the interviewer and grader use them.'
          : 'Checked before you see it: the tests fail on the starter code and pass on a hidden reference solution.';
        const rl = preview.mode === 'real';
        $('pvReal').style.display = rl ? '' : 'none'; $('pvMade').style.display = rl ? 'none' : '';
        if (rl) {
          $('pvSummary').textContent = "You'll see the problem after introductions, as you would on the day.";
          $('pvRealText').innerHTML = ['The problem is short on purpose. Ask about anything unclear.', 'The interviewer steps in if you are stuck for a few minutes.',
            'Coding stops with 5 minutes left, even if you are not finished.', preview.runCode ? 'You can run your code, but you get no tests.' : "You can't run your code. Trace it by hand."].map(x => '<div style="margin-top:5px">' + esc(x) + '</div>').join('');
        }
        $('pvHidden').style.display = preview.hiddenTests && !rl ? 'flex' : 'none';
        $('pvHiddenCount').textContent = preview.hiddenTests + ' hidden tests';
        $('pvProject').classList.toggle('on', !!preview.project);
        $('pvReady').textContent = preview.project ? 'Your round is ready' : 'Your question is ready';
        if (preview.project) {
          const p = preview.project;
          $('pvStats').textContent = 'Read ' + p.name + ': ' + p.files + ' files, ' + p.lines.toLocaleString() + ' lines of code' +
            (p.languages.length ? ' (' + p.languages.join(', ') + ')' : '') + (p.commits ? ', ' + p.commits + ' recent commits' : '') +
            (p.skipped ? '. Skipped ' + p.skipped + ' files: dependencies, build output, binaries and secrets.' : '.');
          $('pvUnderstood').innerHTML = mdLite(p.understood || preview.summary);
          $('pvCorrect').value = '';
          $('pvMade').style.display = 'none';  // the round's own files are kept outside the project
        }
        $('start').disabled = false;
        show('preview'); break;
      case 'projectFolder': hasFolder = !!ev.open; renderSetup(); break;
      case 'reset':
        talk.stop(); talk.notice(''); $('log').innerHTML = ''; notes = ''; state = null; testsTotal = null; $('testsBadge').textContent = '-'; $('testsBadge').className = 'badge';
        $('ivTitle').textContent = ev.title || (preview && preview.title) || ''; setPaused(false); show('interview'); break;
      case 'state': {
        const before = state && state.current_stage;
        state = ev.state; receivedAt = Date.now(); setPaused(!!state.paused);
        $('hiddenNote').style.display = state.hidden_tests && !state.real ? 'flex' : 'none';
        $('hiddenNoteText').textContent = '+ ' + state.hidden_tests + ' hidden tests run when you finish';
        if (before && before !== state.current_stage && !state.paused && !state.real) {
          const cur = state.stages.find(s => s.id === state.current_stage);
          if (cur) talk.enqueue('Next stage: ' + cur.name + '. ' + (cur.goal || ''), null);
        }
        if (!document.getElementById('interview').classList.contains('on') && !document.getElementById('score').classList.contains('on')) show('interview');
        render(); break;
      }
      case 'message': talk.enqueue(ev.text, add(ev.nudge ? 'nudge' : '', 'Interviewer', ev.text, true)); break;
      case 'run': add('sys', 'Your code' + (ev.command ? ' · ' + ev.command : ''), ev.output); break;
      case 'hint': talk.enqueue(ev.text, add('hint', 'Hint · ' + ev.level, ev.text, true)); break;
      case 'talkBack': talk.settings(ev); break;
      case 'ttsDone': talk.done(ev.id, ev.ok, ev.error); break;
      case 'tests': add('sys', 'Tests' + (ev.by === 'interviewer' ? ' (run by interviewer)' : ''), ev.summary);
        if (typeof ev.passed === 'number') { const tot = ev.passed + (ev.failed || 0);
          $('testsBadge').textContent = tot ? ev.passed + '/' + tot : (ev.ok ? '✓' : '✗'); $('testsBadge').className = 'badge' + (ev.ok ? ' green' : ''); }
        break;
      case 'offer': $('offerText').textContent = ev.detail + '. Want a ' + ev.next_level + ' hint?'; $('offer').style.display = 'block'; break;
      case 'scorecard': setPaused(false); renderScore(ev.card); break;
      case 'voice':
        listening = ev.state === 'listening' || ev.state === 'silent';
        if (!listening) autoSend.clear();
        $('mic').classList.toggle('rec', listening);
        $('mic').title = listening ? 'Stop and send' : 'Speak instead of typing';
        if (ev.state === 'listening') tip(ev.mode === 'think'
          ? 'Listening. Think out loud: each pause adds what you said to your notes. Click the mic to stop.'
          : talk.pauseSecs() > 0 && talk.handsFree() ? 'Listening. Your answer sends when you pause, or click the mic to send it now.'
          : 'Listening. Speak, then click the mic to send.');
        else if (ev.state === 'silent') tip("Not hearing anything? Voice uses VS Code's dictation: on first use VS Code may ask to download its speech model, or to install the free “VS Code Speech” extension. You can also type in the “Speak here” editor.");
        else if (ev.state === 'unavailable') tip("Voice input isn't available in this VS Code: install the free “VS Code Speech” extension, or type instead.");
        else tip('');
        break;
      case 'voiceText': if (mode === 'say') { $('composer').value = ev.text; autoSend.heard(ev.text); } break;
      case 'speechStatus':
        // Talk mode needs VS Code Speech for listening. Without it the interviewer still talks; answers are typed.
        talk.setMic(!!ev.ok);
        $('speechCard').classList.toggle('on', !ev.ok);
        $('speechInstall').disabled = !!ev.installing;
        $('speechInstall').textContent = ev.installing ? 'Installing...' : 'Install VS Code Speech';
        $('speechText').textContent = ev.failed
          ? "Couldn't install it here (" + ev.failed + "). You can install “VS Code Speech” from the Extensions view, or type your answers."
          : "It's a free extension from Microsoft that turns your voice into text on your computer. Nothing is sent anywhere.";
        if (ev.ok && ev.justInstalled) { tip("VS Code Speech is ready. Answer out loud when the interviewer asks."); if (!talk.speaking()) talk.listen(); }
        break;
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
          if (c.who === 'interviewer') add(c.nudge ? 'nudge' : '', 'Interviewer', c.text, true);
          else if (c.who === 'candidate') add('me', 'You', c.text);
          else if (c.who === 'hint') add('hint', 'Hint · ' + c.level, c.text, true);
        }
        break;
    }
  });
  renderSetup();
  send('ready');
</script>
</body></html>`;
}
