"""Drive the real RPC server as a subprocess, playing the part of the VS Code extension."""
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

from test_session import repo  # noqa: F401  (fixture)

CORE = Path(__file__).resolve().parents[1]


def test_rpc_round_trip_with_llm_bridge(repo, tmp_path):  # noqa: F811
    env = {**os.environ, "PYTHONPATH": str(CORE), "HOME": str(tmp_path)}
    err = open(tmp_path / "stderr.txt", "w+", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "mockinterviewer.rpc"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8", env=env, bufsize=1)
    # Read on a thread so a silent server fails the test with its stderr instead of hanging the run.
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x) for x in proc.stdout] + [lines.put(None)], daemon=True).start()
    seen: list[str] = []

    def read() -> dict:
        try:
            line = lines.get(timeout=30)
        except queue.Empty:
            line = None
        if line is None:
            proc.kill()
            err.seek(0)
            raise AssertionError(f"server went quiet. exit={proc.poll()}\nstdout so far:\n{''.join(seen)}\nstderr:\n{err.read()[-4000:]}")
        seen.append(line)
        return json.loads(line)

    def send(obj):
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()

    send({"jsonrpc": "2.0", "id": 1, "method": "session.start", "params": {"repoRoot": str(repo)}})

    # The agent's opening turn: it asks US (the "extension") to run the model.
    llm_replies = [
        {"text": "", "toolCalls": [{"id": "t1", "name": "get_session_state", "input": {}}], "model": "Fake (test)"},
        {"text": "Welcome. Reproduce the failure first.", "toolCalls": [], "model": "Fake (test)"},
    ]
    events, start_result, seen_tool_result = [], None, False
    while start_result is None:
        msg = read()
        if msg.get("method") == "llm.complete":
            if msg["params"]["messages"][-1]["role"] == "tool":
                seen_tool_result = True
            send({"jsonrpc": "2.0", "id": msg["id"], "result": llm_replies.pop(0)})
        elif msg.get("method") == "event":
            events.append(msg["params"])
        elif msg.get("id") == 1:
            start_result = msg["result"]

    proc.stdin.close()
    proc.wait(timeout=10)
    assert start_result["challenge"] == "day-01-window" and start_result["hasAnswerKey"]
    assert seen_tool_result
    assert any(e["type"] == "message" and "Reproduce" in e["text"] for e in events)
