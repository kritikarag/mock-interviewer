// JSON-RPC over stdio to the Python core: one JSON object per line.
// Mirrors core/mockinterviewer/rpc.py. Requests flow both ways.
import { ChildProcessWithoutNullStreams, spawn } from 'child_process';
import * as readline from 'readline';

type Handler = (params: any) => Promise<any> | any;

export class PythonCore {
  private proc: ChildProcessWithoutNullStreams;
  private nextId = 1;
  private pending = new Map<number, { resolve: (v: any) => void; reject: (e: Error) => void }>();
  private handlers = new Map<string, Handler>();

  constructor(python: string, pythonDir: string, private log: (s: string) => void) {
    this.proc = spawn(python, ['-m', 'mockinterviewer.rpc'], {
      env: { ...process.env, PYTHONPATH: pythonDir, PYTHONUNBUFFERED: '1', PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
    });
    readline.createInterface({ input: this.proc.stdout }).on('line', (line) => this.onLine(line));
    this.proc.stderr.on('data', (d) => this.log(d.toString()));       // Python logs go to stderr
    this.proc.on('exit', (code) => this.log(`python core exited (${code})`));
  }

  on(method: string, h: Handler) {
    this.handlers.set(method, h);
  }

  request<T = any>(method: string, params: object = {}): Promise<T> {
    const id = this.nextId++;
    this.write({ jsonrpc: '2.0', id, method, params });
    return new Promise((resolve, reject) => this.pending.set(id, { resolve, reject }));
  }

  dispose() {
    this.proc.kill();
  }

  private write(obj: object) {
    this.proc.stdin.write(JSON.stringify(obj) + '\n');
  }

  private async onLine(line: string) {
    if (!line.trim()) return;
    let msg: any;
    try {
      msg = JSON.parse(line);
    } catch {
      this.log(`non-JSON from python: ${line}`);
      return;
    }
    if (msg.method) {
      const h = this.handlers.get(msg.method);
      try {
        const result = h ? await h(msg.params) : undefined;
        if (msg.id !== undefined) this.write({ jsonrpc: '2.0', id: msg.id, result });
      } catch (e: any) {
        if (msg.id !== undefined) this.write({ jsonrpc: '2.0', id: msg.id, error: { code: -32000, message: String(e?.message ?? e) } });
      }
    } else if (this.pending.has(msg.id)) {
      const p = this.pending.get(msg.id)!;
      this.pending.delete(msg.id);
      msg.error ? p.reject(new Error(msg.error.message)) : p.resolve(msg.result);
    }
  }
}
