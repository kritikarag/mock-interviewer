"""Stand-in for the VS Code extension: runs the real Python core over JSON-RPC (python -m mockinterviewer.rpc)
and answers its llm.complete requests through a file bridge, where a real model writes the replies.

Bridge protocol (dir = $BRIDGE): core asks -> req-0001.json {role, system, messages, tools}
model answers -> resp-0001.json {"text": "...", "toolCalls": [{"id": "...", "name": "...", "input": {...}}]}
"""
import json, os, subprocess, sys, threading, time, itertools
from pathlib import Path

CORE = str(Path(__file__).resolve().parents[2] / "core")


class Ext:
    def __init__(self, bridge: Path, home: Path, log: Path, extra_path: str = ""):
        self.bridge, self.log = bridge, log
        bridge.mkdir(parents=True, exist_ok=True); home.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in (extra_path, CORE) if p), "HOME": str(home), "USERPROFILE": str(home),
               "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
        self.p = subprocess.Popen([sys.executable, "-m", "mockinterviewer.rpc"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=open(log.with_suffix(".stderr"), "w"),
                                  text=True, encoding="utf-8", env=env)
        self.ids = itertools.count(1); self.pending = {}; self.events = []; self.lock = threading.Lock()
        self.nreq = len(list(bridge.glob("req-*.json")))
        threading.Thread(target=self._read, daemon=True).start()

    def _write(self, obj):
        with self.lock:
            self.p.stdin.write(json.dumps(obj) + "\n"); self.p.stdin.flush()

    def _read(self):
        for line in self.p.stdout:
            msg = json.loads(line)
            if msg.get("method") == "event":
                ev = msg["params"]; self.events.append(ev)
                with open(self.log, "a", encoding="utf-8") as f: f.write(json.dumps(ev) + "\n")
            elif msg.get("method") == "llm.complete":
                threading.Thread(target=self._llm, args=(msg,), daemon=True).start()
            elif "id" in msg and msg["id"] in self.pending:
                self.pending[msg["id"]].update(msg); self.pending[msg["id"]]["_done"] = True

    def _llm(self, msg):
        with self.lock:
            self.nreq += 1; n = self.nreq
        req = self.bridge / f"req-{n:04d}.json"; resp = self.bridge / f"resp-{n:04d}.json"
        req.write_text(json.dumps(msg["params"], indent=1), encoding="utf-8")
        while not resp.exists():
            time.sleep(0.5)
        time.sleep(0.3)
        try:
            out = json.loads(resp.read_text(encoding="utf-8"))
            self._write({"jsonrpc": "2.0", "id": msg["id"], "result": {"text": out.get("text", ""), "toolCalls": out.get("toolCalls", []), "model": "real-model-via-bridge"}})
        except Exception as e:
            self._write({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -1, "message": f"bad bridge reply: {e}"}})

    def call(self, method, params=None, timeout=1800):
        rid = next(self.ids); box = {}; self.pending[rid] = box
        self._write({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        t = time.time()
        while not box.get("_done"):
            if time.time() - t > timeout: raise TimeoutError(method)
            time.sleep(0.2)
        if "error" in box: raise RuntimeError(box["error"]["message"])
        return box.get("result")

    def close(self):
        self.p.stdin.close(); self.p.wait(10)
