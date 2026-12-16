"""A scripted LLM for tests.

Agent code is hard to test against a real model: it costs money, it's slow, and
the same prompt gives different answers. A fake model that replays a script
makes every test deterministic, so you can check the *loop* (did it call the
tool, did it feed the result back, did the guard fire) separately from the
*model's judgment*, which you evaluate another way (see the grader evals).
"""
from __future__ import annotations

from typing import Callable

from .base import Completion, Msg, ToolSpec

Step = Completion | Callable[[str, list[Msg], list[ToolSpec] | None], Completion]


class FakeLLM:
    def __init__(self, script: list[Step], label: str = "fake"):
        self.script = list(script)
        self.label = label
        self.calls: list[dict] = []  # every request, so tests can assert on what the model was shown

    def complete(self, system: str, messages: list[Msg], tools: list[ToolSpec] | None = None) -> Completion:
        self.calls.append({"system": system, "messages": list(messages), "tools": tools})
        if not self.script:
            raise AssertionError("FakeLLM ran out of scripted replies")
        step = self.script.pop(0)
        return step(system, messages, tools) if callable(step) else step
