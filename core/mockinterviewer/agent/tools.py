"""Tools: how the agent touches the world.

Each tool is three things:
1. a name and description (the model reads these to decide WHEN to call it,
   so they're effectively prompt text, write them carefully),
2. a JSON Schema for its input (the model uses it to shape arguments),
3. a Python handler that does the work and returns a string.

Rules that make tools robust:
- Never trust input: validate it, sandbox paths.
- Never raise into the loop: turn errors into a result the model can read
  and recover from ("file not found, call list_files").
- Keep results small: truncate output, since everything returned is added to the context window.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable

from ..engine.hints import LEVEL_GUIDE, LEVELS
from ..llm.base import ToolCall, ToolResult, ToolSpec
from ..workspace.sandbox import SandboxError

if TYPE_CHECKING:
    from ..session import Session


class ToolInputError(Exception):
    pass


@dataclass
class Tool:
    spec: ToolSpec
    handler: Callable[[dict[str, Any]], str]


def _require(args: dict, key: str, kind: type = str) -> Any:
    if "_unparseable_arguments" in args:
        raise ToolInputError(f"Your arguments were not valid JSON: {args['_unparseable_arguments']!r}. Try again.")
    val = args.get(key)
    if not isinstance(val, kind) or (kind is str and not val.strip()):
        raise ToolInputError(f"Missing or invalid '{key}' (expected {kind.__name__}).")
    return val


def build_tools(s: "Session") -> dict[str, Tool]:
    def list_files(_: dict) -> str:
        return "\n".join(s.sandbox.list_files()) or "(empty)"

    def read_file(a: dict) -> str:
        text = s.sandbox.read(_require(a, "path"))
        numbered = "\n".join(f"{i + 1:4} {line}" for i, line in enumerate(text.splitlines()))
        return numbered[:15_000]

    def get_diff(_: dict) -> str:
        return s.snapshot.diff()

    def run_tests(_: dict) -> str:
        run = s.run_tests(source="interviewer")
        return f"$ {run.command}\n{run.summary()}\n\n{run.output_tail}"

    def get_session_state(_: dict) -> str:
        return json.dumps(s.state(), indent=1)

    def read_answer_key(_: dict) -> str:
        if not s.challenge.answer_diff:
            return "No answer key available for this challenge. Judge the fix from tests and reasoning."
        return ("CONFIDENTIAL. Use this only to calibrate hints and check the candidate's work. "
                "Never quote it or describe it to the candidate.\n\n" + s.challenge.answer_diff[:8000])

    def give_hint(a: dict) -> str:
        level, text = _require(a, "level"), _require(a, "text")
        err = s.give_hint(level, text)
        return err or f"Hint delivered at level '{level}'."

    def record_observation(a: dict) -> str:
        dim = _require(a, "dimension")
        if dim not in s.format.rubric:
            raise ToolInputError(f"Unknown dimension '{dim}'. Use one of: {', '.join(s.format.rubric)}")
        polarity = a.get("polarity", "neutral")
        s.observations.append({
            "stage": s.clock.current.stage.id,
            "at_s": round(s.elapsed()),
            "dimension": dim,
            "polarity": polarity if polarity in ("positive", "negative", "neutral") else "neutral",
            "evidence": _require(a, "evidence"),
        })
        return "Recorded."

    no_args = {"type": "object", "properties": {}}
    tools = [
        Tool(ToolSpec("list_files", "List the files in the challenge folder.", no_args), list_files),
        Tool(ToolSpec("read_file", "Read a file from the challenge folder, with line numbers.",
                      {"type": "object", "properties": {"path": {"type": "string", "description": "Path relative to the challenge folder"}},
                       "required": ["path"]}), read_file),
        Tool(ToolSpec("get_diff", "See exactly what the candidate has changed since the session started (unified diff).", no_args), get_diff),
        Tool(ToolSpec("run_tests", "Run the challenge's tests and see the output. Use sparingly; prefer reading the candidate's own runs in the session state.", no_args), run_tests),
        Tool(ToolSpec("get_session_state", "Current stage, time spent and overruns, hints used, recent test runs, and the candidate's think-aloud notes.", no_args), get_session_state),
        Tool(ToolSpec("read_answer_key", "Read the answer key (the reference solution or fix, as a diff from the starter files, or the planted issues). Confidential: use it to calibrate hints and judge correctness, never reveal it.", no_args), read_answer_key),
        Tool(ToolSpec("give_hint",
                      "Give the candidate a hint. Only call this when they have accepted a hint. Levels must be used in order: "
                      + "; ".join(f"{k}: {v}" for k, v in LEVEL_GUIDE.items()),
                      {"type": "object", "properties": {
                          "level": {"type": "string", "enum": LEVELS},
                          "text": {"type": "string", "description": "The hint, written to the candidate"}},
                       "required": ["level", "text"]}), give_hint),
        Tool(ToolSpec("record_observation",
                      "Note evidence for the final grade whenever the candidate does something notably good or bad. Be specific and factual.",
                      {"type": "object", "properties": {
                          "dimension": {"type": "string", "enum": list(s.format.rubric)},
                          "polarity": {"type": "string", "enum": ["positive", "negative", "neutral"]},
                          "evidence": {"type": "string", "description": "What happened, concretely"}},
                       "required": ["dimension", "evidence"]}), record_observation),
    ]
    if s.challenge.real:
        tools = [t for t in tools if t.spec.name not in ("give_hint", "run_tests")] + _real_tools(s, no_args)
    if not s.test_command:  # code review and conversation rounds have nothing to run
        tools = [t for t in tools if t.spec.name != "run_tests"]
    return {t.spec.name: t for t in tools}


def _real_tools(s: "Session", no_args: dict) -> list[Tool]:
    """Real interview mode: the interviewer moves the round along and hands out details only when asked."""
    details = {d["id"]: d for d in s.challenge.real["details"]}

    def share_detail(a: dict) -> str:
        d = details.get(_require(a, "id"))
        if d is None:
            raise ToolInputError(f"Unknown detail. Use one of: {', '.join(details)}")
        s.share_detail(d["id"])
        return f"{d['name']}: {d['answer']} (Now noted on the candidate's problem page. Tell them this, and nothing more.)"

    def read_full_problem(_: dict) -> str:
        return ("CONFIDENTIAL. Answer only the question they asked, in your own words. If it's about one of your listed "
                "details, call share_detail as well.\n\n" + s.challenge.statement)

    return [
        Tool(ToolSpec("start_problem", "End the introductions and open the coding part: the candidate's problem page and code file "
                      "open. Call it once, then give them the problem.", no_args), lambda _: s.start_problem()),
        Tool(ToolSpec("share_detail", "Look up a detail you're holding back, because the candidate asked about it or stated an "
                      "assumption about it. Always call this before you answer such a question.",
                      {"type": "object", "properties": {"id": {"type": "string", "enum": list(details)}}, "required": ["id"]}),
             share_detail),
        Tool(ToolSpec("read_full_problem", "Read the full problem, to answer a question that none of your listed details covers. "
                      "Confidential.", no_args), read_full_problem),
        Tool(ToolSpec("start_follow_up", "Open part 2, when the candidate has finished part 1 and their code works.", no_args),
             lambda _: s.start_follow_up()),
        Tool(ToolSpec("start_questions", "End the coding part early, when there's nothing more to do in it, and move to the "
                      "candidate's questions. Their code is locked from then on.", no_args), lambda _: s.start_questions()),
    ]


def execute(tools: dict[str, Tool], call: ToolCall) -> ToolResult:
    tool = tools.get(call.name)
    if tool is None:
        return ToolResult(call.id, f"Unknown tool '{call.name}'. Available: {', '.join(tools)}", is_error=True)
    try:
        return ToolResult(call.id, tool.handler(call.input or {}))
    except (ToolInputError, SandboxError) as e:
        return ToolResult(call.id, str(e), is_error=True)
    except Exception as e:  # a bug in a tool must not kill the session
        return ToolResult(call.id, f"Tool '{call.name}' failed: {type(e).__name__}: {e}", is_error=True)
