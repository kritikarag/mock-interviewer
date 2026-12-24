"""JSON-RPC over stdio: how the VS Code extension and the Python agent talk.

The extension starts `python -m mockinterviewer.rpc` and exchanges one JSON
object per line over stdin/stdout, the same pattern language servers use.

Traffic goes both ways:
- extension -> python requests: challenge.generate, session.start, session.pause, session.end ...
- python -> extension notifications: "event" (messages, hints, offers, state)
- python -> extension requests: "llm.complete". The agent asks the extension
  to call whichever model the user picked in VS Code (Copilot, BYOK, local).

Because Python sends requests while handling a request, incoming messages are
read on one thread and each request is handled on a worker thread. Otherwise
the reader would block waiting for an llm.complete reply it can never read.
stdout is shared, so every write takes a lock. Logs go to stderr, never stdout.
"""
from __future__ import annotations

import itertools
import json
import sys
import threading
import traceback
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from .content.bughunt import list_challenges, load_challenge
from .content.generator import Generated, Spec, available_languages, generate
from .formats.catalog import catalog
from .llm.base import AssistantMsg, Completion, Msg, ToolCall, ToolResultsMsg, ToolSpec, UserMsg
from .saved import discard as discard_saved, restore, summary as saved_summary
from .session import DATA_DIR, Session


class RpcPeer:
    def __init__(self, inp=sys.stdin, out=sys.stdout):
        self.inp, self.out = inp, out
        self._write_lock = threading.Lock()
        self._ids = itertools.count(1)
        self._pending: dict[int, Future] = {}
        self._handlers: dict[str, Callable[[dict], Any]] = {}
        self._pool = ThreadPoolExecutor(max_workers=4)

    def on(self, method: str, fn: Callable[[dict], Any]) -> None:
        self._handlers[method] = fn

    def _send(self, obj: dict) -> None:
        with self._write_lock:
            self.out.write(json.dumps(obj) + "\n")
            self.out.flush()

    def notify(self, method: str, params: dict) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def request(self, method: str, params: dict, timeout: float = 300) -> Any:
        rid = next(self._ids)
        fut: Future = Future()
        self._pending[rid] = fut
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        return fut.result(timeout=timeout)

    def serve(self) -> None:
        for line in self.inp:
            if not line.strip():
                continue
            msg = json.loads(line)
            if "method" in msg:                      # a request or notification for us
                self._pool.submit(self._handle, msg)
            elif msg.get("id") in self._pending:     # a reply to one of our requests
                fut = self._pending.pop(msg["id"])
                if "error" in msg:
                    fut.set_exception(RuntimeError(msg["error"].get("message", "remote error")))
                else:
                    fut.set_result(msg.get("result"))

    def _handle(self, msg: dict) -> None:
        handler = self._handlers.get(msg["method"])
        try:
            if handler is None:
                raise KeyError(f"unknown method {msg['method']}")
            result = handler(msg.get("params") or {})
            if "id" in msg:
                self._send({"jsonrpc": "2.0", "id": msg["id"], "result": result})
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            if "id" in msg:
                self._send({"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32000, "message": f"{type(e).__name__}: {e}"}})


# ---- the VS Code model bridge ---------------------------------------------------

def msg_to_wire(m: Msg) -> dict:
    if isinstance(m, UserMsg):
        return {"role": "user", "text": m.text}
    if isinstance(m, AssistantMsg):
        return {"role": "assistant", "text": m.text,
                "toolCalls": [{"id": c.id, "name": c.name, "input": c.input} for c in m.tool_calls]}
    return {"role": "tool", "results": [{"id": r.id, "content": r.content} for r in m.results]}


class BridgeClient:
    """LLMClient that asks the VS Code extension to call the user's chosen model."""

    def __init__(self, peer: RpcPeer, role: str, label: str = "VS Code model"):
        self.peer, self.role, self.label = peer, role, label

    def complete(self, system: str, messages: list[Msg], tools: list[ToolSpec] | None = None) -> Completion:
        res = self.peer.request("llm.complete", {
            "role": self.role,
            "system": system,
            "messages": [msg_to_wire(m) for m in messages],
            "tools": [{"name": t.name, "description": t.description, "inputSchema": t.input_schema} for t in tools or []],
        })
        self.label = res.get("model", self.label)
        return Completion(res.get("text", ""), [ToolCall(c["id"], c["name"], c.get("input") or {}) for c in res.get("toolCalls", [])])


# ---- server -----------------------------------------------------------------------

def main() -> None:
    # The extension speaks UTF-8. Windows would otherwise default the pipes to a legacy code page
    # and garble (or crash on) any non-ASCII text from the model.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    peer = RpcPeer()
    state: dict = {"session": None, "generated": {}}

    def current() -> Session:
        s = state["session"]
        if s is None:
            raise RuntimeError("no active session")
        return s

    def top_gaps(limit: int = 3) -> list[str]:
        p = DATA_DIR / "gap-profile.json"
        if not p.exists():
            return []
        profile = json.loads(p.read_text(encoding="utf-8"))
        return [t for t, _ in sorted(profile.items(), key=lambda kv: -kv[1].get("count", 0))[:limit]]

    def gen(p: dict) -> dict:
        spec = Spec(
            kind=p.get("kind", "coding"), language=p.get("language") or "Python",
            round=p.get("round") or "", field_id=p.get("field") or "", role=(p.get("role") or "").strip()[:200],
            topics=list(p.get("topics") or []), custom_topic=(p.get("customTopic") or "").strip()[:200],
            difficulty=p.get("difficulty", "medium"), minutes=int(p.get("minutes", 45)),
            focus=(p.get("focus") or "")[:500], gaps=top_gaps(), avoid_titles=list(p.get("avoid") or [])[:10],
            project=str(p.get("project") or "")[:1000], project_part=str(p.get("projectPart") or "")[:300],
            mode="real" if p.get("mode") == "real" else "practice", run_code=bool(p.get("runCode")),
        )
        root = Path(p["workspaceRoot"]) if p.get("workspaceRoot") else DATA_DIR / "workspaces"
        g = generate(BridgeClient(peer, "generator"), spec, root, DATA_DIR,
                     lambda step, status, detail: peer.notify("event", {"type": "gen", "step": step, "status": status, "detail": detail}))
        state["generated"][g.id] = g
        return g.preview()

    def start(p: dict) -> dict:
        if p.get("generatedId"):
            g: Generated = state["generated"][p["generatedId"]]
            ch, minutes = g.challenge, g.spec.minutes
        else:  # the bug-hunt repo flow, still used by the terminal CLI
            repo = Path(p["repoRoot"])
            folder = Path(p["folder"]) if p.get("folder") else list_challenges(repo)[0]
            ch, minutes = load_challenge(repo, folder, p.get("answerBranch", "answer-key")), None
        s = Session(
            ch, BridgeClient(peer, "interviewer"), BridgeClient(peer, "grader"),
            lambda ev: peer.notify("event", ev),
            test_command=p.get("testCommand") or None,
            style=p.get("style", "strict"),
            stuck_minutes=float(p.get("stuckMinutes", 10)),
            candidate_note=str(p.get("correction") or ""),
            minutes=minutes,
        )
        state["session"] = s
        s.start()
        return {"challenge": ch.title, "folder": str(ch.folder), "hasAnswerKey": ch.answer_diff is not None,
                "format": s.format.kind}

    def save_for_later(p: dict) -> dict:
        res = current().save_for_later()
        state["session"] = None
        return res

    def resume_saved(p: dict) -> dict:
        s, data = restore(DATA_DIR, BridgeClient(peer, "interviewer"), BridgeClient(peer, "grader"),
                          lambda ev: peer.notify("event", ev))
        state["session"] = s
        cur = s.clock.current.stage
        s.emit({"type": "history", "chat": s.chat})
        s.emit({"type": "state", "state": s.state(), "model": s.interviewer_label})
        s.emit({"type": "message", "text": f"Welcome back. You were in '{cur.name}'. The clock starts again when you resume."})
        return {"challenge": s.challenge.title, "folder": str(s.challenge.folder), "files": data["files"], "format": s.format.kind}

    peer.on("languages.list", lambda p: available_languages())
    peer.on("catalog.get", lambda p: catalog())
    peer.on("saved.get", lambda p: saved_summary(DATA_DIR))
    peer.on("saved.discard", lambda p: discard_saved(DATA_DIR))
    peer.on("session.saveForLater", save_for_later)
    peer.on("session.resumeSaved", resume_saved)
    peer.on("challenge.generate", gen)
    peer.on("challenges.list", lambda p: [str(x) for x in list_challenges(Path(p["repoRoot"]))])
    peer.on("session.start", start)
    peer.on("session.tick", lambda p: current().tick())
    peer.on("session.pause", lambda p: current().pause())
    peer.on("session.resume", lambda p: current().resume())
    peer.on("session.message", lambda p: current().on_message(p["text"]))
    peer.on("session.notes", lambda p: current().on_notes(p["text"]))
    peer.on("session.acceptHint", lambda p: current().accept_hint())
    peer.on("session.declineOffer", lambda p: current().decline_offer())
    peer.on("session.runTests", lambda p: (r.summary() if (r := current().run_tests()) else None))
    peer.on("session.nextStage", lambda p: current().next_stage())
    peer.on("session.end", lambda p: current().end())
    peer.serve()


if __name__ == "__main__":
    main()
