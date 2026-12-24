// The thin VS Code shell. All interview logic lives in Python (../core).
// This file only: starts the Python core, forwards UI actions to it, shows its
// events, opens and closes the challenge files, and answers the core's model
// requests through vscode.lm.
import * as fs from 'fs';
import * as path from 'path';
import * as vscode from 'vscode';
import { complete, pickModel } from './models';
import { panelHtml } from './panel';
import { explainMissingPython, findPython } from './python';
import { PythonCore } from './rpc';
import { SystemVoice } from './systemvoice';
import { enableOnFirstMic, readSettings, writeSetting } from './talkback';
import { Voice } from './voice';

let core: PythonCore | undefined;
let view: vscode.WebviewView | undefined;
let ticker: NodeJS.Timeout | undefined;
let active: { folder: string; files: string[] } | undefined;
let paused = false;

// Listening (dictation) comes from the free VS Code Speech extension. Talk mode checks for it at the start.
const SPEECH_ID = 'ms-vscode.vscode-speech';
const speechReady = () => !!vscode.extensions.getExtension(SPEECH_ID);
const sendAfterPause = () => {
  const n = Number(vscode.workspace.getConfiguration('mockInterviewer.voice').get('sendAfterPause', 3));
  return Number.isFinite(n) ? Math.min(10, Math.max(0, n)) : 3;
};
async function installSpeech(post: (m: object) => unknown) {
  post({ type: 'speechStatus', ok: false, installing: true });
  try {
    await vscode.commands.executeCommand('workbench.extensions.installExtension', SPEECH_ID);
  } catch (e: any) {
    post({ type: 'speechStatus', ok: false, failed: String(e?.message ?? e) });
    return;
  }
  // The extension list catches up a moment after the install finishes.
  for (let i = 0; i < 20 && !speechReady(); i++) await new Promise((r) => setTimeout(r, 500));
  post(speechReady() ? { type: 'speechStatus', ok: true, justInstalled: true }
    : { type: 'speechStatus', ok: false, failed: 'it may need VS Code to reload' });
}
let real = false;    // a real interview: the clock and the interviewer run it
let locked = false;  // its coding time is over
const status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 100);

// Project rounds: the interviewer points at code in the candidate's project. Open the file beside the panel,
// select and highlight the lines, and scroll to them. The highlight goes when the next file is shown.
const codeMark = vscode.window.createTextEditorDecorationType({
  backgroundColor: new vscode.ThemeColor('editor.findMatchHighlightBackground'),
  isWholeLine: true,
  overviewRulerColor: new vscode.ThemeColor('editorOverviewRuler.findMatchForeground'),
  overviewRulerLane: vscode.OverviewRulerLane.Center,
});
let markedEditor: vscode.TextEditor | undefined;
async function showCode(file: string, start: number, end: number) {
  try {
    const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(file));
    const range = new vscode.Range(Math.max(0, start - 1), 0, Math.max(0, end - 1), Number.MAX_SAFE_INTEGER);
    const editor = await vscode.window.showTextDocument(doc, { viewColumn: vscode.ViewColumn.One, preview: true, preserveFocus: true, selection: new vscode.Selection(range.start, range.start) });
    markedEditor?.setDecorations(codeMark, []);
    editor.setDecorations(codeMark, [range]);
    editor.revealRange(range, vscode.TextEditorRevealType.InCenterIfOutsideViewport);
    markedEditor = editor;
  } catch { /* the file moved or was deleted: the interviewer still asks in words */ }
}

export function activate(ctx: vscode.ExtensionContext) {
  const out = vscode.window.createOutputChannel('Mock Interviewer');
  const post = (msg: object) => view?.webview.postMessage(msg);
  const voice = new Voice(vscode.Uri.joinPath(ctx.globalStorageUri, 'voice'), post);
  ctx.subscriptions.push(voice);
  const systemVoice = new SystemVoice();
  ctx.subscriptions.push(systemVoice);
  let panelCaps: { panelVoices: string[]; broken?: boolean } = { panelVoices: [] };
  let systemVoices: string[] | undefined;
  // Sends the talk-back settings, and what this computer's speech tool offers, to the panel.
  const postTalkBack = async (justEnabled = false) => {
    const available = await systemVoice.available();
    if (available && systemVoices === undefined) systemVoices = await systemVoice.voices();
    post({ type: 'talkBack', settings: readSettings(), justEnabled, sendAfterPause: sendAfterPause(),
      system: { available, voices: systemVoices ?? [], hint: available ? '' : SystemVoice.installHint() } });
  };
  ctx.subscriptions.push(codeMark, vscode.workspace.onDidChangeWorkspaceFolders(() => {
    post({ type: 'projectFolder', open: !!vscode.workspace.workspaceFolders?.length });
  }));
  ctx.subscriptions.push(vscode.workspace.onDidChangeConfiguration((e) => {
    if (e.affectsConfiguration('mockInterviewer.talkBack') || e.affectsConfiguration('mockInterviewer.voice')) void postTalkBack();
  }));

  // Starts the Python core on first use. Throws (after telling the user) if no usable Python exists.
  const ensureCore = async (): Promise<PythonCore> => {
    if (core) return core;
    const python = await findPython();
    if (!python) {
      await explainMissingPython();
      throw new Error('Python 3.10+ not found');
    }
    out.appendLine(`Using Python: ${python}`);
    core = new PythonCore(python, path.join(ctx.extensionPath, 'python'), (s) => out.append(s));
    core.on('llm.complete', (p) => complete(ctx, p));
    core.on('event', (ev) => {
      post(ev);
      if (ev.type === 'problem') void openProblem();
      if (ev.type === 'state') onState(ev.state);
      if (ev.type === 'showCode') void showCode(ev.path, ev.start, ev.end);
      if (ev.type === 'offer') status.backgroundColor = new vscode.ThemeColor('statusBarItem.warningBackground');
      if (ev.type === 'scorecard') {
        stopTicker();
        active = undefined;
        real = locked = false;
        setContext(false, false);
        status.hide();
        post({ type: 'saved', summary: null });  // grading deletes the save point
        vscode.window.showTextDocument(vscode.Uri.file(ev.path), { viewColumn: vscode.ViewColumn.Beside });
      }
    });
    return core;
  };

  const onState = (state: any) => {
    updateStatus(state);
    if (state.real && state.locked && !locked) {
      locked = true;
      void lockFiles();
    }
    if (!!state.paused !== paused) {
      paused = !!state.paused;
      setContext(true, paused);
      if (paused) { void voice.stop('keep'); systemVoice.stop(); }  // a pause also stops listening and talking; what you said is kept, not sent
      paused ? hideChallengeFiles() : showChallengeFiles();
    }
  };

  // The candidate's own files, to open when a real interview's problem is given.
  let startFiles: string[] = [];
  const openProblem = async () => {
    if (!active) return;
    active.files = filesToOpen(['PROBLEM.md', ...startFiles.filter((f) => f !== 'PROBLEM.md')]);
    if (!paused) await showChallengeFiles();
  };

  const startTicker = (c: PythonCore) => {
    stopTicker();
    // A real interview's clock ends stages by itself, so it's checked more often, with the latest code on disk.
    ticker = setInterval(async () => {
      if (real) await saveChallengeFiles();
      c.request('session.tick').catch(() => undefined);
    }, real ? 5_000 : 15_000);
  };

  const generate = async (spec: any) => {
    try {
      const c = await ensureCore();
      const workspaceRoot = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
      // "Grill me on my project" on the open folder: the project is the workspace itself.
      if (spec.projectSource === 'open') {
        if (!workspaceRoot) throw new Error('Open your project folder in VS Code first, or paste a link to it.');
        spec = { ...spec, project: workspaceRoot };
      }
      const preview = await c.request('challenge.generate', { ...spec, workspaceRoot });
      post({ type: 'preview', preview });
    } catch (e: any) {
      post({ type: 'genError', text: String(e?.message ?? e) });
    }
  };

  const startInterview = async (m: any) => {
    const c = await ensureCore();
    const cfg = vscode.workspace.getConfiguration('mockInterviewer');
    real = m.preview.mode === 'real';
    locked = false;
    // A real interview opens no files until the interviewer gives the problem.
    active = { folder: m.preview.folder, files: real ? [] : filesToOpen(m.preview?.files ?? []) };
    startFiles = m.preview?.files ?? [];
    post({ type: 'reset', title: m.preview.title });
    if (m.answer === 'talk') post({ type: 'speechStatus', ok: speechReady() });
    paused = false;
    setContext(true, false);
    await showChallengeFiles();
    await c.request('session.start', {
      generatedId: m.id,
      testCommand: cfg.get('testCommand'),
      stuckMinutes: cfg.get('stuckMinutes'),
      style: m.style ?? cfg.get('style'),
      correction: m.correction ?? '',
    });
    startTicker(c);
  };

  const endLocalSession = () => {
    void voice.stop(false);
    stopTicker();
    active = undefined;
    paused = real = locked = false;
    setContext(false, false);
    status.hide();
  };

  const saveForLater = async () => {
    const saved = await call('session.saveForLater');
    if (!saved) return;
    await hideChallengeFiles();
    endLocalSession();
    post({ type: 'saved', summary: saved });
    post({ type: 'showSetup' });
    vscode.window.showInformationMessage('Interview saved. Resume it from the Mock Interviewer panel whenever you like.');
  };

  const resumeSaved = async (answer?: string) => {
    const saved: any = await call('saved.get');
    if (!saved) { post({ type: 'saved', summary: null }); return; }
    real = saved.mode === 'real';
    locked = false;
    startFiles = saved.files;
    active = { folder: saved.folder, files: real && !saved.files.includes('PROBLEM.md') ? [] : filesToOpen(saved.files) };
    paused = true;  // it comes back paused; the files open when you press Resume
    setContext(true, true);
    post({ type: 'reset', title: saved.title });
    if (answer === 'talk') post({ type: 'speechStatus', ok: speechReady() });
    const res = await call('session.resumeSaved');
    if (!res) { endLocalSession(); post({ type: 'showSetup' }); return; }
    post({ type: 'saved', summary: null });
    startTicker(await ensureCore());
  };

  const call = async (method: string, params: object = {}) => {
    try {
      return await (await ensureCore()).request(method, params);
    } catch (e: any) {
      post({ type: 'error', text: String(e?.message ?? e) });
    }
  };

  ctx.subscriptions.push(
    status,
    { dispose: () => { stopTicker(); core?.dispose(); } },
    vscode.window.registerWebviewViewProvider('mockInterviewer.panel', {
      resolveWebviewView(v) {
        view = v;
        v.webview.options = { enableScripts: true };
        v.webview.html = panelHtml();
        v.webview.onDidReceiveMessage(async (m) => {
          switch (m.type) {
            case 'ready': {
              void postTalkBack();
              const catalog = readCatalog(ctx.extensionPath) ?? await call('catalog.get');
              if (catalog) post({ type: 'catalog', catalog });
              post({ type: 'projectFolder', open: !!vscode.workspace.workspaceFolders?.length });
              const list = await call('languages.list');
              if (list) post({ type: 'languages', list });
              post({ type: 'saved', summary: await call('saved.get') });
              return;
            }
            case 'saveForLater': return saveForLater();
            case 'resumeSaved': return resumeSaved(m.answer);
            case 'installSpeech': return installSpeech(post);
            case 'discardSaved': await call('saved.discard'); post({ type: 'saved', summary: null }); return;
            case 'generate': return generate(m.spec);
            case 'startInterview':
              try { return await startInterview(m); } catch (e: any) { post({ type: 'error', text: String(e?.message ?? e) }); return; }
            case 'end': return vscode.commands.executeCommand('mockInterviewer.end');
            case 'pause': return call('session.pause');
            case 'resume': return call('session.resume');
            case 'voiceStart':
              // The first time someone uses the mic, the interviewer starts answering out loud too.
              // (Not in Talk mode, which already talks for this interview without changing the settings.)
              if (!m.talkSession && await enableOnFirstMic(ctx.globalState)) await postTalkBack(true);
              return voice.start(m.mode === 'think' ? 'think' : 'say');
            case 'ttsCaps': panelCaps = { panelVoices: m.panelVoices ?? [], broken: !!m.broken }; return;
            case 'ttsSpeak': {
              const s = readSettings();
              const r = await systemVoice.speak(String(m.text ?? ''), s.rate, s.voice);
              post({ type: 'ttsDone', id: m.id, ...r });
              return;
            }
            case 'ttsStop': systemVoice.stop(); return;
            case 'talkBackSet':
              if (['enabled', 'handsFree', 'rate', 'voice'].includes(m.key)) await writeSetting(m.key, m.value);
              return;
            case 'voiceStop': return voice.stop(true);
            case 'voiceRefocus': return voice.refocus();
            case 'message': if (real) await saveChallengeFiles(); return call('session.message', { text: m.text });
            case 'notes': return call('session.notes', { text: m.text });
            case 'acceptHint': status.backgroundColor = undefined; return call('session.acceptHint');
            case 'declineOffer': status.backgroundColor = undefined; return call('session.declineOffer');
            case 'runTests': if (real) await saveChallengeFiles(); return call('session.runTests');
            case 'nextStage': return call('session.nextStage');
          }
        });
      },
    }, { webviewOptions: { retainContextWhenHidden: true } }),

    vscode.commands.registerCommand('mockInterviewer.pickModel', () => pickModel(ctx)),

    // Hidden, for tests: what voices the panel and the system speech tool have here.
    vscode.commands.registerCommand('mockInterviewer._talkBackInfo', async () => ({
      ...panelCaps, systemAvailable: await systemVoice.available(), systemVoices: await systemVoice.voices(), settings: readSettings(),
    })),

    vscode.commands.registerCommand('mockInterviewer.start', async () => {
      await vscode.commands.executeCommand('mockInterviewer.panel.focus');
      if (!active) post({ type: 'showSetup' });
    }),

    vscode.commands.registerCommand('mockInterviewer.togglePause', () => {
      if (active) return call(paused ? 'session.resume' : 'session.pause');
    }),

    vscode.commands.registerCommand('mockInterviewer.runTests', () => {
      if (active && !paused) return call('session.runTests');
    }),

    vscode.commands.registerCommand('mockInterviewer.end', async () => {
      stopTicker();
      try {
        if (real && !locked) await saveChallengeFiles();
        await (await ensureCore()).request('session.end');
      } catch (e: any) {
        vscode.window.showErrorMessage(`Grading failed: ${e?.message ?? e}`);
      }
    }),
  );
}

// Interview types, rounds and workspaces: the core's catalog.json, read directly so the setup screen
// shows before Python starts.
function readCatalog(extensionPath: string): unknown {
  try {
    return JSON.parse(fs.readFileSync(path.join(extensionPath, 'python', 'mockinterviewer', 'formats', 'catalog.json'), 'utf8'));
  } catch {
    return undefined;
  }
}

// PROBLEM.md plus the main file to edit (the first one that isn't a test, doc or build file).
function filesToOpen(files: string[]): string[] {
  if (files.includes('PR.diff')) return ['PROBLEM.md', 'PR.diff', ...(files.includes('REVIEW.md') ? ['REVIEW.md'] : [])];
  const code = files.filter((f) => !/test|\.md$|\.json$|\.toml$|\.xml$|\.mod$|CMakeLists|\.diff$/i.test(f));
  // The file to write code in: prefer src/ (for C++ that's the .cpp, not the header in include/).
  const main = code.find((f) => f.startsWith('src/') && !/\.(h|hpp)$/i.test(f)) ?? code[0]
    ?? files.find((f) => f !== 'PROBLEM.md');
  return ['PROBLEM.md', ...(main ? [main] : [])];
}

function inChallenge(uri: vscode.Uri): boolean {
  return !!active && uri.scheme === 'file' && path.resolve(uri.fsPath).startsWith(path.resolve(active.folder) + path.sep);
}

async function saveChallengeFiles() {
  if (locked) return;
  for (const d of vscode.workspace.textDocuments) if (d.isDirty && inChallenge(d.uri)) await d.save();
}

// Coding time is over: make the open code read-only. The core has already kept a copy to grade, so this is only
// so that nobody spends their last minutes on edits that don't count.
async function lockFiles() {
  if (!active) return;
  for (const rel of active.files.filter((f) => f !== 'PROBLEM.md')) {
    try {
      await vscode.window.showTextDocument(vscode.Uri.file(path.join(active.folder, rel)), { viewColumn: vscode.ViewColumn.One });
      await vscode.commands.executeCommand('workbench.action.files.setActiveEditorReadonlyInSession');
    } catch { /* closed or not available: the kept copy still decides */ }
  }
}

function setContext(isActive: boolean, isPaused: boolean) {
  vscode.commands.executeCommand('setContext', 'mockInterviewer.active', isActive);
  vscode.commands.executeCommand('setContext', 'mockInterviewer.paused', isPaused);
}

// While paused, the challenge's files are saved and closed so a pause can't be used as extra thinking time.
async function hideChallengeFiles() {
  if (!active) return;
  await vscode.workspace.saveAll(false);
  const root = path.resolve(active.folder) + path.sep;
  const tabs = vscode.window.tabGroups.all.flatMap((g) => g.tabs).filter((t) => {
    const uri = (t.input as any)?.uri as vscode.Uri | undefined;
    if (uri?.scheme === 'file') return path.resolve(uri.fsPath).startsWith(root);
    // The rendered problem statement is a Markdown preview tab, which has no file uri: match it by title.
    return t.input instanceof vscode.TabInputWebview && active!.files.some((f) => f.endsWith('.md') && t.label.includes(path.basename(f)));
  });
  if (tabs.length) await vscode.window.tabGroups.close(tabs, true);
}

async function showChallengeFiles() {
  if (!active) return;
  const uri = (rel: string) => vscode.Uri.file(path.join(active!.folder, rel));
  const code = active.files.filter((f) => f !== 'PROBLEM.md');
  for (const rel of code) {
    try { await vscode.window.showTextDocument(uri(rel), { preview: false, viewColumn: vscode.ViewColumn.One }); } catch { /* not created: skip */ }
  }
  if (active.files.includes('PROBLEM.md')) {
    // The problem, rendered (headings, worked examples, code blocks), beside the code so both stay in view.
    const shown = await vscode.commands.executeCommand(code.length ? 'markdown.showPreviewToSide' : 'markdown.showPreview', uri('PROBLEM.md'))
      .then(() => true, () => false);
    if (!shown) await vscode.window.showTextDocument(uri('PROBLEM.md'), { preview: false, viewColumn: vscode.ViewColumn.Beside });
    // Put the cursor back in the code.
    if (code.length) { try { await vscode.window.showTextDocument(uri(code[code.length - 1]), { viewColumn: vscode.ViewColumn.One }); } catch { /* */ } }
  }
}

function updateStatus(state: any) {
  const cur = state.stages.find((s: any) => s.id === state.current_stage);
  const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  const left = state.real ? state.left_s : undefined;
  status.text = state.paused
    ? `$(debug-pause) Interview paused`
    : left !== undefined ? `$(clock) ${cur.name}, ${mmss(left)} left` : `$(clock) ${cur.name} ${mmss(cur.elapsed_s)} / ${mmss(cur.budget_s)}`;
  status.command = 'mockInterviewer.togglePause';
  status.tooltip = state.paused ? 'Resume the interview' : 'Pause the interview (Ctrl+Alt+P)';
  status.color = !state.paused && (left !== undefined ? left <= 300 : cur.overrun_s > 0) ? new vscode.ThemeColor('errorForeground') : undefined;
  status.show();
}

function stopTicker() {
  if (ticker) clearInterval(ticker);
  ticker = undefined;
}

export function deactivate() {
  stopTicker();
  core?.dispose();
}
