// Speaks with the operating system's own speech tool, for when the panel has no voices (see talkback.ts).
// Text goes to the tool on stdin, never on a command line, so nothing in it can be run as a command.
// No vscode import here, so scripts/check-talkback.js can test it with plain Node on each OS.
import { ChildProcess, execFile, spawn } from 'child_process';

type Tool = { cmd: string; args: (rate: number, voice: string) => string[]; stopAll?: string[] };

// Words per minute at normal speed, for tools that take a rate in words per minute.
const WPM = 175;

const PS_SPEAK = [
  '$ErrorActionPreference = "Stop"',
  '[Console]::InputEncoding = [Text.Encoding]::UTF8',
  'Add-Type -AssemblyName System.Speech',
  '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer',
  '$s.Rate = [int]$env:MI_RATE',
  'if ($env:MI_VOICE) { try { $s.SelectVoice($env:MI_VOICE) } catch {} }',
  'if ($env:MI_OUT) { $s.SetOutputToWaveFile($env:MI_OUT) } else { $s.SetOutputToDefaultAudioDevice() }',
  '$s.Speak([Console]::In.ReadToEnd())',
  '$s.Dispose()',
].join('; ');

const PS_VOICES = 'Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | '
  + 'Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo.Name }';

function toolsFor(platform: NodeJS.Platform): Tool[] {
  if (platform === 'darwin') {
    return [{ cmd: 'say', args: (r, v) => ['-r', String(Math.round(WPM * r)), ...(v ? ['-v', v] : []), '-f', '-'] }];
  }
  if (platform === 'win32') {
    // SAPI rate runs from -10 to 10; 0 is normal. Roughly +/-1 per 10% faster or slower.
    return [{ cmd: 'powershell.exe', args: () => ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', PS_SPEAK] }];
  }
  return [
    { cmd: 'espeak-ng', args: (r, v) => ['-s', String(Math.round(WPM * r)), ...(v ? ['-v', v] : []), '--stdin'] },
    { cmd: 'espeak', args: (r, v) => ['-s', String(Math.round(WPM * r)), ...(v ? ['-v', v] : []), '--stdin'] },
    // spd-say hands the text to the speech-dispatcher service; killing spd-say doesn't stop the service, so stop with -C.
    { cmd: 'spd-say', args: (r) => ['-w', '-r', String(Math.round(Math.min(100, Math.max(-100, (r - 1) * 100)))), '-e'], stopAll: ['-C'] },
  ];
}

const sapiRate = (r: number) => String(Math.round(Math.min(10, Math.max(-10, (r - 1) * 10))));

function onPath(cmd: string): Promise<boolean> {
  const probe = process.platform === 'win32' ? ['where', [cmd]] as const : ['sh', ['-c', `command -v ${cmd}`]] as const;
  return new Promise((res) => execFile(probe[0], [...probe[1]], { timeout: 4000, windowsHide: true }, (err) => res(!err)));
}

export class SystemVoice {
  private proc: ChildProcess | undefined;
  private tool: Tool | null | undefined;  // undefined = not looked for yet, null = none installed

  constructor(private readonly platform: NodeJS.Platform = process.platform, private readonly env: NodeJS.ProcessEnv = {}) {}

  /** The speech tool this computer has, or null. */
  async find(): Promise<Tool | null> {
    if (this.tool !== undefined) return this.tool;
    for (const t of toolsFor(this.platform)) {
      if (await onPath(t.cmd)) return (this.tool = t);
    }
    return (this.tool = null);
  }

  async available(): Promise<boolean> { return (await this.find()) !== null; }

  /** What to tell someone whose computer has no speech tool. */
  static installHint(platform: NodeJS.Platform = process.platform): string {
    if (platform === 'linux') return 'To hear the interviewer on Linux, install espeak-ng (for example: sudo apt install espeak-ng), then try again.';
    if (platform === 'win32') return "Windows' built-in speech (through PowerShell) isn't available here.";
    return "The built-in 'say' command isn't available here.";
  }

  async voices(): Promise<string[]> {
    const t = await this.find();
    if (!t) return [];
    const run = (cmd: string, args: string[]) => new Promise<string>((res) =>
      execFile(cmd, args, { timeout: 8000, windowsHide: true, maxBuffer: 1 << 20 }, (err, out) => res(err ? '' : String(out))));
    if (t.cmd === 'say') {
      // "Alex                en_US    # Most people recognize me by my voice." -> "Alex"
      const out = await run('say', ['-v', '?']);
      return out.split('\n').map((l) => l.split(/\s{2,}/)[0].trim()).filter(Boolean);
    }
    if (t.cmd === 'powershell.exe') {
      return (await run('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', PS_VOICES])).split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
    }
    return [];  // espeak and spd-say voices are language codes, not names: keep the default
  }

  /** Speaks text and resolves when it has finished, been stopped, or failed. With outFile (tests only),
   *  writes the audio to that file instead of playing it, where the tool can. */
  async speak(text: string, rate: number, voice: string, outFile?: string): Promise<{ ok: boolean; error?: string }> {
    this.stop();
    const t = await this.find();
    if (!t) return { ok: false, error: SystemVoice.installHint(this.platform) };
    let args = t.args(rate, voice);
    if (outFile) {
      if (t.cmd === 'say') args = [...args, '-o', outFile];
      else if (t.cmd.startsWith('espeak')) args = [...args, '-w', outFile];
    }
    const env = { ...process.env, ...this.env, MI_RATE: sapiRate(rate), MI_VOICE: voice, ...(outFile ? { MI_OUT: outFile } : {}) };
    return new Promise((res) => {
      let errText = '';
      const p = spawn(t.cmd, args, { env, windowsHide: true, stdio: ['pipe', 'ignore', 'pipe'] });
      this.proc = p;
      p.stderr?.on('data', (d) => { errText += String(d); });
      p.on('error', (e) => { if (this.proc === p) this.proc = undefined; res({ ok: false, error: String(e.message) }); });
      p.on('close', (code, signal) => {
        if (this.proc === p) this.proc = undefined;
        res(code === 0 || signal ? { ok: true } : { ok: false, error: errText.trim().slice(0, 300) || `${t.cmd} exited with ${code}` });
      });
      p.stdin?.on('error', () => undefined);
      p.stdin?.end(text, 'utf8');
    });
  }

  stop() {
    const p = this.proc;
    this.proc = undefined;
    if (p && p.exitCode === null) {
      try { p.kill(); } catch { /* already gone */ }
    }
    if (p && this.tool?.stopAll) spawn(this.tool.cmd, this.tool.stopAll, { stdio: 'ignore', windowsHide: true }).on('error', () => undefined);
  }

  dispose() { this.stop(); }
}
