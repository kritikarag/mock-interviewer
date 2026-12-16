// The thin VS Code shell. All interview logic lives in Python (../core).
// This file only: starts the Python core, forwards UI actions to it, shows its
// events, and answers its model requests through vscode.lm.
import * as path from 'path';
import * as vscode from 'vscode';
import { complete, pickModel } from './models';
import { panelHtml } from './panel';
import { explainMissingPython, findPython } from './python';
import { PythonCore } from './rpc';

let core: PythonCore | undefined;
let view: vscode.WebviewView | undefined;
let ticker: NodeJS.Timeout | undefined;
const status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 100);

export function activate(ctx: vscode.ExtensionContext) {
  const out = vscode.window.createOutputChannel('Mock Interviewer');
  const post = (msg: object) => view?.webview.postMessage(msg);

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
      if (ev.type === 'state') updateStatus(ev.state);
      if (ev.type === 'offer') status.backgroundColor = new vscode.ThemeColor('statusBarItem.warningBackground');
      if (ev.type === 'scorecard') {
        stopTicker();
        vscode.window.showTextDocument(vscode.Uri.file(ev.path), { viewColumn: vscode.ViewColumn.Beside });
      }
    });
    return core;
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
          if (m.type === 'start') return vscode.commands.executeCommand('mockInterviewer.start');
          if (m.type === 'end') return vscode.commands.executeCommand('mockInterviewer.end');
          try {
            const c = await ensureCore();
            switch (m.type) {
              case 'message': return await c.request('session.message', { text: m.text });
              case 'notes': return await c.request('session.notes', { text: m.text });
              case 'acceptHint': status.backgroundColor = undefined; return await c.request('session.acceptHint');
              case 'declineOffer': status.backgroundColor = undefined; return await c.request('session.declineOffer');
              case 'runTests': return await c.request('session.runTests');
              case 'nextStage': return await c.request('session.nextStage');
            }
          } catch (e: any) {
            post({ type: 'error', text: String(e?.message ?? e) });
          }
        });
      },
    }),

    vscode.commands.registerCommand('mockInterviewer.pickModel', () => pickModel(ctx)),

    vscode.commands.registerCommand('mockInterviewer.start', async () => {
      const repo = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
      if (!repo) return vscode.window.showWarningMessage('Open your bug-hunt repo folder first.');
      const c = await ensureCore().catch(() => undefined);
      if (!c) return; // the user has already been shown how to fix Python
      const folders: string[] = await c.request('challenges.list', { repoRoot: repo });
      const pick = await vscode.window.showQuickPick(
        folders.map((f, i) => ({ label: path.basename(f), description: i === 0 ? 'most recent' : '', f })),
        { placeHolder: 'Which challenge?' },
      );
      if (!pick) return;
      await vscode.commands.executeCommand('mockInterviewer.panel.focus');
      const cfg = vscode.workspace.getConfiguration('mockInterviewer');
      post({ type: 'reset' });
      const res: any = await c.request('session.start', {
        repoRoot: repo,
        folder: pick.f,
        testCommand: cfg.get('testCommand'),
        answerBranch: cfg.get('answerKeyBranch'),
        stuckMinutes: cfg.get('stuckMinutes'),
        style: cfg.get('style'),
      });
      if (!res.hasAnswerKey) vscode.window.showInformationMessage('No answer-key branch found; grading will rely on tests and reasoning.');
      stopTicker();
      ticker = setInterval(() => c.request('session.tick').catch(() => undefined), 15_000);
    }),

    vscode.commands.registerCommand('mockInterviewer.end', async () => {
      stopTicker();
      try {
        await (await ensureCore()).request('session.end');
      } catch (e: any) {
        vscode.window.showErrorMessage(`Grading failed: ${e?.message ?? e}`);
      }
    }),
  );
}

function updateStatus(state: any) {
  const cur = state.stages.find((s: any) => s.id === state.current_stage);
  const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  status.text = `$(clock) ${cur.name} ${mmss(cur.elapsed_s)} / ${mmss(cur.budget_s)}`;
  status.color = cur.overrun_s > 0 ? new vscode.ThemeColor('errorForeground') : undefined;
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
