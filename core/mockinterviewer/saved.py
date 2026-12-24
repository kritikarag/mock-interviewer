"""Save and finish later: write a paused session to disk and bring it back.

Everything that makes the interview what it is gets saved: the clock, hints,
notes, chat, test runs, the interviewer's observations and its conversation
history, plus the starter files (so "what did you change" still works).

Times are saved as they are, with the moment of saving. On restore, every
timestamp moves forward by however long the session sat on disk. Because the
clock was paused when it was saved, that gap is simply part of the pause and
never counts against a stage budget.

One saved interview at a time, in ~/.mock-interviewer/saved/session.json.
Starting and finishing a different interview doesn't touch it; grading the
saved one deletes it.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from .content.bughunt import Challenge
from .engine.clock import StageRecord
from .engine.hints import HintUse
from .llm.base import AssistantMsg, LLMClient, Msg, ToolCall, ToolResult, ToolResultsMsg, UserMsg

VERSION = 1


def _path(data_dir: Path) -> Path:
    return data_dir / "saved" / "session.json"


def msg_to_dict(m: Msg) -> dict:
    if isinstance(m, UserMsg):
        return {"role": "user", "text": m.text}
    if isinstance(m, AssistantMsg):
        return {"role": "assistant", "text": m.text, "calls": [[c.id, c.name, c.input] for c in m.tool_calls]}
    return {"role": "tool", "results": [[r.id, r.content, r.is_error] for r in m.results]}


def msg_from_dict(d: dict) -> Msg:
    if d["role"] == "user":
        return UserMsg(d["text"])
    if d["role"] == "assistant":
        return AssistantMsg(d["text"], [ToolCall(*c) for c in d.get("calls", [])])
    return ToolResultsMsg([ToolResult(*r) for r in d["results"]])


def save(s) -> Path:
    now = s.now()
    c = s.challenge
    data = {
        "version": VERSION,
        "saved_at": now,
        "challenge": {"folder": str(c.folder), "repo_root": str(c.repo_root), "title": c.title, "statement": c.statement,
                      "answer_diff": c.answer_diff, "kind": c.kind, "test_command": c.test_command, "language": c.language,
                      "hidden_tests": c.hidden_tests, "real": c.real,
                      "project_root": str(c.project_root) if c.project_root else None, "project_name": c.project_name},
        "settings": {"minutes": s.minutes, "style": s.style, "stuck_minutes": s.stuck_minutes, "test_command": s.test_command},
        "clock": {"started_at": s.clock.started_at, "pauses": s.clock.pauses,
                  "records": [{"stage": r.stage.id, "started_at": r.started_at, "ended_at": r.ended_at,
                               "paused_s": r.paused_s, "paused_since": r.paused_since} for r in s.clock.records]},
        "last_progress_at": s.detector.last_progress_at,
        "hints": [h.__dict__ for h in s.hints.used],
        "notes": s.notes, "test_runs": s.test_runs, "observations": s.observations, "chat": s.chat,
        "redactions": s.redactions, "claims": s.claims, "candidate_note": s.candidate_note,
        "details_found": s.details_found, "follow_up": s.follow_up, "nudges": s.nudges,
        "starter_files": s.snapshot.files,
        "history": [msg_to_dict(m) for m in s.interviewer.history],
        "files": s.sandbox.list_files(),
    }
    p = _path(s.data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(p)  # atomic: a crash mid-write never leaves half a file
    return p


def load(data_dir: Path) -> dict | None:
    p = _path(data_dir)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if data.get("version") != VERSION or not Path(data["challenge"]["folder"]).is_dir():
        return None
    return data


def summary(data_dir: Path) -> dict | None:
    """What the setup screen shows on its "Resume saved interview" card."""
    data = load(data_dir)
    if not data:
        return None
    rec = data["clock"]["records"][-1]
    end = data["saved_at"]
    worked = end - data["clock"]["started_at"] - sum(p["seconds"] for p in data["clock"]["pauses"])
    if rec["paused_since"] is not None:
        worked -= end - rec["paused_since"]
    return {"title": data["challenge"]["title"], "kind": data["challenge"]["kind"], "language": data["challenge"]["language"],
            "stage": rec["stage"], "elapsed_s": max(0, round(worked)), "saved_at": data["saved_at"],
            "folder": data["challenge"]["folder"], "files": data["files"], "mode": "real" if data["challenge"].get("real") else "practice"}


def discard(data_dir: Path) -> None:
    _path(data_dir).unlink(missing_ok=True)


def restore(data_dir: Path, interviewer_llm: LLMClient, grader_llm: LLMClient, emit: Callable[[dict], None],
            clock: Callable[[], float] | None = None):
    from .session import Session  # here, to avoid an import cycle

    data = load(data_dir)
    if data is None:
        raise RuntimeError("There's no saved interview to resume (or its folder was moved or deleted).")
    ch = Challenge(repo_root=Path(data["challenge"]["repo_root"]), folder=Path(data["challenge"]["folder"]),
                   title=data["challenge"]["title"], statement=data["challenge"]["statement"],
                   answer_diff=data["challenge"]["answer_diff"], kind=data["challenge"]["kind"],
                   test_command=data["challenge"]["test_command"], language=data["challenge"]["language"],
                   hidden_tests=data["challenge"].get("hidden_tests"), real=data["challenge"].get("real"),
                   project_root=Path(data["challenge"]["project_root"]) if data["challenge"].get("project_root") else None,
                   project_name=data["challenge"].get("project_name"))
    st = data["settings"]
    kwargs = {"clock": clock} if clock else {}
    s = Session(ch, interviewer_llm, grader_llm, emit, test_command=st["test_command"], style=st["style"],
                stuck_minutes=st["stuck_minutes"], data_dir=data_dir, minutes=st["minutes"], **kwargs)

    shift = s.now() - data["saved_at"]
    move = lambda t: None if t is None else t + shift  # noqa: E731
    stages = {x.id: x for x in s.format.stages}
    s.clock.started_at = data["clock"]["started_at"] + shift
    s.clock.records = [StageRecord(stages[r["stage"]], move(r["started_at"]), move(r["ended_at"]),
                                   r["paused_s"], move(r["paused_since"])) for r in data["clock"]["records"]]
    s.clock.pauses = [{**p, "at": p["at"] + shift} for p in data["clock"]["pauses"]]
    s.detector.last_progress_at = data["last_progress_at"] + shift
    s.hints.used = [HintUse(**h) for h in data["hints"]]
    s.notes, s.test_runs, s.observations, s.chat = data["notes"], data["test_runs"], data["observations"], data["chat"]
    s.redactions = data["redactions"]
    s.claims = data.get("claims") or []
    s.candidate_note = data.get("candidate_note") or ""
    s.details_found = data.get("details_found") or []
    s.follow_up, s.nudges = bool(data.get("follow_up")), data.get("nudges") or 0
    s.snapshot.files = data["starter_files"]
    s._last_changed_chars = s.snapshot.changed_chars()
    s.interviewer.history = [msg_from_dict(m) for m in data["history"]]
    return s, data
