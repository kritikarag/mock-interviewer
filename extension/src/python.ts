// Finds a Python 3.10+ to run the agent core, so strangers don't hit a cryptic crash.
// Order: the user's explicit setting, then the interpreter the Python extension has
// selected, then common names on PATH. Each candidate is actually run to check its version.
import { execFile } from 'child_process';
import * as vscode from 'vscode';

const MIN = [3, 10];

function version(python: string): Promise<[number, number] | undefined> {
  return new Promise((resolve) => {
    execFile(python, ['-c', 'import sys; print(*sys.version_info[:2])'], { timeout: 8000 }, (err, stdout) => {
      if (err) return resolve(undefined);
      const [maj, min] = stdout.trim().split(' ').map(Number);
      resolve(Number.isFinite(maj) && Number.isFinite(min) ? [maj, min] : undefined);
    });
  });
}

async function fromPythonExtension(): Promise<string | undefined> {
  try {
    const ext = vscode.extensions.getExtension<any>('ms-python.python');
    if (!ext) return undefined;
    const api = ext.isActive ? ext.exports : await ext.activate();
    const env = await api?.environments?.getActiveEnvironmentPath?.(vscode.workspace.workspaceFolders?.[0]?.uri);
    return env?.path;
  } catch {
    return undefined; // the API shape can change; never let this break startup
  }
}

export async function findPython(): Promise<string | undefined> {
  const configured = vscode.workspace.getConfiguration('mockInterviewer').get<string>('pythonPath', '').trim();
  const candidates = [
    configured,
    await fromPythonExtension(),
    'python3',
    'python',
    ...(process.platform === 'win32' ? ['py'] : []),
  ].filter((c): c is string => !!c);

  for (const c of [...new Set(candidates)]) {
    const v = await version(c);
    if (v && (v[0] > MIN[0] || (v[0] === MIN[0] && v[1] >= MIN[1]))) return c;
  }
  return undefined;
}

export async function explainMissingPython(): Promise<void> {
  const install = 'Install Python';
  const settings = 'Set Python path';
  const choice = await vscode.window.showErrorMessage(
    'Mock Interviewer needs Python 3.10 or newer, and none was found. Install it, or point the "Python Path" setting at one.',
    install,
    settings,
  );
  if (choice === install) vscode.env.openExternal(vscode.Uri.parse('https://www.python.org/downloads/'));
  if (choice === settings) vscode.commands.executeCommand('workbench.action.openSettings', 'mockInterviewer.pythonPath');
}
