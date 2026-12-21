// Talk-back settings: the interviewer reads its replies aloud. The speaking itself is in the panel (panel.ts)
// and, when the panel has no voices, in systemvoice.ts.
//
// The panel speaks with the browser speech voices it has (Web Speech API), which on macOS and Windows are the
// system's own voices, and which also play on your own computer when VS Code runs remotely (SSH, WSL, Codespaces).
// When the panel has no voices (common on Linux), it asks systemvoice.ts to speak with the operating system's own
// speech tool instead:
//   macOS:   `say` (built in)
//   Windows: System.Speech through PowerShell (built in)
//   Linux:   `espeak-ng`, `espeak` or `spd-say` (speech-dispatcher), whichever is installed
import * as vscode from 'vscode';

export interface TalkBackSettings { enabled: boolean; handsFree: boolean; rate: number; voice: string; engine: 'auto' | 'panel' | 'system' }

const SECTION = 'mockInterviewer.talkBack';
const AUTO_ON_KEY = 'talkBack.autoEnabledOnFirstMic';

export function readSettings(): TalkBackSettings {
  const c = vscode.workspace.getConfiguration(SECTION);
  const rate = Number(c.get('rate', 1));
  return {
    enabled: !!c.get('enabled', false),
    handsFree: !!c.get('handsFree', false),
    rate: Number.isFinite(rate) ? Math.min(2, Math.max(0.5, rate)) : 1,
    voice: String(c.get('voice', '') ?? ''),
    engine: (['auto', 'panel', 'system'].includes(String(c.get('engine'))) ? c.get('engine') : 'auto') as TalkBackSettings['engine'],
  };
}

export async function writeSetting(key: 'enabled' | 'handsFree' | 'rate' | 'voice', value: unknown) {
  await vscode.workspace.getConfiguration(SECTION).update(key, value, vscode.ConfigurationTarget.Global);
}

/** The first time someone uses the mic, talk-back turns on (unless they already chose on or off themselves).
 *  Returns true when it was turned on just now, so the panel can say so. */
export async function enableOnFirstMic(state: vscode.Memento): Promise<boolean> {
  if (state.get(AUTO_ON_KEY)) return false;
  await state.update(AUTO_ON_KEY, true);
  const i = vscode.workspace.getConfiguration(SECTION).inspect('enabled');
  const chosen = [i?.globalValue, i?.workspaceValue, i?.workspaceFolderValue].some((v) => v !== undefined);
  if (chosen) return false;
  await writeSetting('enabled', true);
  return true;
}
