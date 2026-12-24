"""The agent loop.

This is the whole idea of an "agent" in about 40 lines:

    loop:
        reply = model(system, history, tools)
        if reply has no tool calls: return reply.text        # it's done
        run each tool call, append results to history         # it acted
        (repeat, up to a step limit)

Everything else in this project (guards, struggle detection, grading) is
there to make this loop safe, cheap, and useful.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..llm.base import AssistantMsg, LLMClient, Msg, ToolResultsMsg, UserMsg
from .tools import Tool, execute

MAX_STEPS = 8        # stop runaway loops: a confused model can call tools forever
MAX_HISTORY = 40     # keep the context window (and cost) bounded


@dataclass
class TurnResult:
    text: str
    steps: int
    tool_calls: list[str] = field(default_factory=list)
    hit_step_limit: bool = False


def trim_history(history: list[Msg], keep_first: int = 1, max_len: int = MAX_HISTORY) -> list[Msg]:
    """Drop old messages, but never split a tool call from its result.

    Providers reject a history where a tool result has no matching call (or the
    reverse), so we only cut at a plain user message.
    """
    if len(history) <= max_len:
        return history
    head = history[:keep_first]
    start = len(history) - (max_len - keep_first)
    # Walk back to the nearest plain user message at or before the cut. Walking
    # forward instead could skip past the current turn and drop its context.
    while start > keep_first and not isinstance(history[start], UserMsg):
        start -= 1
    return head + history[start:]


class Interviewer:
    def __init__(self, llm: LLMClient, system: str, tools: dict[str, Tool], max_history: int = MAX_HISTORY):
        self.llm = llm
        self.max_history = max_history
        self.system = system
        self.tools = tools
        self.history: list[Msg] = []

    def turn(self, trigger: str) -> TurnResult:
        self.history.append(UserMsg(trigger))
        specs = [t.spec for t in self.tools.values()]
        called: list[str] = []
        # Words the model writes alongside a tool call are meant for the candidate too (many models say
        # "Let me look at your code" and call get_diff in the same reply). Keep them instead of dropping them.
        said: list[str] = []

        def words(last: str) -> str:
            return "\n\n".join(t for t in [*said, last.strip()] if t)

        for step in range(1, MAX_STEPS + 1):
            self.history = trim_history(self.history, max_len=self.max_history)
            reply = self.llm.complete(self.system, self.history, specs)
            self.history.append(AssistantMsg(reply.text, reply.tool_calls))
            if not reply.tool_calls:
                return TurnResult(words(reply.text), step, called)
            if reply.text.strip():
                said.append(reply.text.strip())
            results = [execute(self.tools, c) for c in reply.tool_calls]
            called += [c.name for c in reply.tool_calls]
            self.history.append(ToolResultsMsg(results))

        # Out of steps: ask once more with tools disabled, so we always get words back.
        self.history.append(UserMsg("You've used your tool budget for this turn. Reply to the candidate now."))
        reply = self.llm.complete(self.system, self.history, None)
        self.history.append(AssistantMsg(reply.text))
        return TurnResult(words(reply.text), MAX_STEPS + 1, called, hit_step_limit=True)
