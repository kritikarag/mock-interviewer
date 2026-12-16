"""One person's interviews: the website's version of what rpc.py does for the VS Code extension.

Each signed-in person gets a Hub with their own folder (questions, saved interview, scorecards, gap profile).
The browser talks to it over a WebSocket: it sends {"id", "method", "params"} and gets back
{"id", "result"} or {"id", "error"}, plus {"event": {...}} pushes for everything the session emits.
The core is blocking (model calls, test runs), so each request runs on a worker thread.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable

from mockinterviewer.content.generator import LANGUAGES, Generated, Spec, available_languages, generate
from mockinterviewer.saved import discard as discard_saved, restore, summary as saved_summary
from mockinterviewer.session import Session
from mockinterviewer.workspace.sandbox import Sandbox, SandboxError

from .llm import make_client

# Build and config files the generator writes itself. They stay on the server, out of the editor.
SCAFFOLD = re.compile(r"(^|/)(package\.json|package-lock\.json|tsconfig\.json|go\.mod|go\.sum|Cargo\.toml|Cargo\.lock|"
                      r"pom\.xml|CMakeLists\.txt|check\.h)$")
MAX_SAVE_BYTES = 200_000

# A small server runs few heavy jobs (question generation, test runs) at once; the rest wait their turn.
JOBS = threading.BoundedSemaphore(int(os.environ.get("MI_MAX_JOBS", "2")))


def editor_files(files: list[str]) -> list[str]:
    """The files a candidate works in, the main one first. PROBLEM.md is shown beside the editor instead."""
    if "PR.diff" in files:
        return ["PR.diff", *(["REVIEW.md"] if "REVIEW.md" in files else [])]
    shown = [f for f in files if f != "PROBLEM.md" and not SCAFFOLD.search(f) and not f.endswith(".md")]
    tests = [f for f in shown if re.search(r"test", f, re.I)]
    code = [f for f in shown if f not in tests]
    main = next((f for f in code if f.startswith("src/") and not re.search(r"\.(h|hpp)$", f)), code[0] if code else None)
    return ([main] if main else []) + [f for f in code if f != main] + tests


class LimitReached(Exception):
    pass


class Hub:
    def __init__(self, user: str, root: Path, monthly_limit: int):
        self.user = user
        self.dir = root / user
        self.dir.mkdir(parents=True, exist_ok=True)
        self.monthly_limit = monthly_limit
        self.session: Session | None = None
        self.generated: dict[str, Generated] = {}
        self.queues: set[asyncio.Queue] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.last_report: Path | None = None
        self._gen_lock = threading.Lock()
        self._ticker = threading.Thread(target=self._tick_loop, daemon=True)
        self._ticker.start()

    # ---- events --------------------------------------------------------------
    def emit(self, ev: dict) -> None:
        if ev.get("type") == "scorecard" and ev.get("path"):
            self.last_report = Path(ev["path"])
            ev = {k: v for k, v in ev.items() if k != "path"}  # the server's file paths stay on the server
        if self.loop is None:
            return
        for q in list(self.queues):
            self.loop.call_soon_threadsafe(q.put_nowait, {"event": ev})

    def _tick_loop(self) -> None:
        while True:
            time.sleep(15)
            s = self.session
            if s is not None and not s.ended:
                try:
                    s.tick()
                except Exception:  # a tick must never take the hub down
                    pass

    # ---- usage ---------------------------------------------------------------
    def _usage_path(self) -> Path:
        return self.dir / "usage.json"

    def usage(self) -> dict:
        month = time.strftime("%Y-%m")
        try:
            data = json.loads(self._usage_path().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        used = data.get(month, 0)
        return {"month": month, "used": used, "limit": self.monthly_limit,
                "left": max(0, self.monthly_limit - used) if self.monthly_limit else None}

    def _count_interview(self) -> None:
        u = self.usage()
        if self.monthly_limit and u["used"] >= self.monthly_limit:
            raise LimitReached(f"You've used all {self.monthly_limit} questions for this month.")
        try:
            data = json.loads(self._usage_path().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        data[u["month"]] = u["used"] + 1
        self._usage_path().write_text(json.dumps(data), encoding="utf-8")

    # ---- helpers -------------------------------------------------------------
    def current(self) -> Session:
        if self.session is None:
            raise RuntimeError("There's no interview running.")
        return self.session

    def _top_gaps(self, limit: int = 3) -> list[str]:
        p = self.dir / "gap-profile.json"
        if not p.exists():
            return []
        profile = json.loads(p.read_text(encoding="utf-8"))
        return [t for t, _ in sorted(profile.items(), key=lambda kv: -kv[1].get("count", 0))[:limit]]

    def _files_payload(self, folder: Path) -> dict:
        box = Sandbox(folder)
        names = box.list_files()
        problem = box.read("PROBLEM.md") if "PROBLEM.md" in names else ""
        return {"problem": problem, "files": [{"path": f, "content": box.read(f)} for f in editor_files(names)]}

    # ---- requests --------------------------------------------------------------
    def handle(self, method: str, p: dict) -> Any:
        fn: Callable[[dict], Any] | None = getattr(self, "do_" + method.replace(".", "_"), None)
        if fn is None:
            raise KeyError(f"unknown method {method}")
        return fn(p)

    def do_init(self, p: dict) -> dict:
        s = self.session
        active = None
        if s is not None and not s.ended:
            active = {"title": s.challenge.title, "kind": s.challenge.kind, "language": s.challenge.language,
                      "state": s.state(), "chat": s.chat, **self._files_payload(s.challenge.folder)}
        return {"user": self.user, "languages": available_languages(), "saved": saved_summary(self.dir),
                "usage": self.usage(), "active": active}

    def do_generate(self, p: dict) -> dict:
        language = p.get("language", "Python")
        if language not in LANGUAGES:
            raise ValueError(f"Unsupported language '{language}'")
        spec = Spec(
            kind=p.get("kind", "coding"), language=language,
            topics=[str(t)[:60] for t in (p.get("topics") or [])][:3], custom_topic=(p.get("customTopic") or "").strip()[:200],
            difficulty=p.get("difficulty", "medium"), minutes=int(p.get("minutes", 45)),
            focus=(p.get("focus") or "")[:500], gaps=self._top_gaps(), avoid_titles=[str(t)[:200] for t in (p.get("avoid") or [])][:10],
        )
        if not self._gen_lock.acquire(blocking=False):
            raise RuntimeError("A question is already being built. Wait for it to finish.")
        try:
            self._count_interview()
            self.emit({"type": "usage", "usage": self.usage()})
            with JOBS:
                g = generate(make_client("generator"), spec, self.dir / "workspaces", self.dir,
                             lambda step, status, detail: self.emit({"type": "gen", "step": step, "status": status, "detail": detail}))
        finally:
            self._gen_lock.release()
        self.generated[g.id] = g
        pv = g.preview()
        pv.pop("folder", None)
        pv["problem"] = (g.challenge.folder / "PROBLEM.md").read_text(encoding="utf-8") if (g.challenge.folder / "PROBLEM.md").exists() else ""
        self.emit({"type": "preview", "preview": pv})  # also reaches a page that reconnected while this was building
        return pv

    def do_start(self, p: dict) -> dict:
        g = self.generated.get(p.get("id", ""))
        if g is None:
            raise RuntimeError("That question is no longer available. Generate a new one.")
        if self.session is not None and not self.session.ended:
            self.session.ended = True  # starting a new interview abandons the old one
        s = Session(g.challenge, make_client("interviewer"), make_client("grader"), self.emit,
                    style=p.get("style", "strict"), stuck_minutes=float(p.get("stuckMinutes", 10)),
                    minutes=g.spec.minutes, data_dir=self.dir)
        self.session = s
        payload = {"title": g.challenge.title, "kind": g.spec.kind, "language": g.spec.language,
                   **self._files_payload(g.challenge.folder)}
        threading.Thread(target=s.start, daemon=True).start()  # the greeting is a model call: don't hold the reply
        return payload

    def do_file_save(self, p: dict) -> dict:
        s = self.current()
        content = str(p.get("content", ""))
        if len(content.encode("utf-8")) > MAX_SAVE_BYTES:
            raise ValueError("That file is too large to save.")
        path = s.sandbox.resolve(str(p.get("path", "")))
        rel = str(path.relative_to(s.sandbox.root))
        if rel not in editor_files(s.sandbox.list_files()):
            raise SandboxError(f"'{rel}' can't be edited")
        path.write_text(content, encoding="utf-8")
        return {"saved": rel}

    def do_message(self, p: dict) -> None:
        self.current().on_message(str(p.get("text", ""))[:4000])

    def do_notes(self, p: dict) -> None:
        self.current().on_notes(str(p.get("text", ""))[:20000])

    def do_acceptHint(self, p: dict) -> None:
        self.current().accept_hint()

    def do_declineOffer(self, p: dict) -> None:
        self.current().decline_offer()

    def do_runTests(self, p: dict) -> str:
        s = self.current()
        with JOBS:
            return s.run_tests().summary()

    def do_nextStage(self, p: dict) -> None:
        self.current().next_stage()

    def do_pause(self, p: dict) -> None:
        self.current().pause()

    def do_resume(self, p: dict) -> None:
        self.current().resume()

    def do_end(self, p: dict) -> dict:
        s = self.current()
        card = s.end()
        return card

    def do_saveForLater(self, p: dict) -> dict:
        res = self.current().save_for_later()
        self.session = None
        res = {k: v for k, v in res.items() if k not in ("folder", "files")} if isinstance(res, dict) else res
        return res

    def do_resumeSaved(self, p: dict) -> dict:
        s, data = restore(self.dir, make_client("interviewer"), make_client("grader"), self.emit)
        self.session = s
        cur = s.clock.current.stage
        payload = {"title": s.challenge.title, "kind": s.challenge.kind, "language": s.challenge.language,
                   "state": s.state(), "chat": s.chat, **self._files_payload(s.challenge.folder)}
        s.emit({"type": "message", "text": f"Welcome back. You were in '{cur.name}'. The clock starts again when you resume."})
        return payload

    def do_discardSaved(self, p: dict) -> None:
        discard_saved(self.dir)

    def do_report(self, p: dict) -> dict:
        if self.last_report is None or not self.last_report.exists():
            raise RuntimeError("There's no report yet.")
        return {"name": self.last_report.name, "markdown": self.last_report.read_text(encoding="utf-8")}
