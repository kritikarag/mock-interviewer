"""Provider-neutral LLM interface.

The agent loop only ever talks to `LLMClient`. Swapping Copilot for Claude,
GPT, Gemini or a local Ollama model means writing one small adapter class;
nothing in the agent changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, Union


@dataclass
class ToolSpec:
    """What the model sees about a tool: a name, when to use it, and a JSON Schema for its input."""
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class UserMsg:
    text: str
    role: Literal["user"] = "user"


@dataclass
class AssistantMsg:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    role: Literal["assistant"] = "assistant"


@dataclass
class ToolResult:
    id: str
    content: str
    is_error: bool = False


@dataclass
class ToolResultsMsg:
    results: list[ToolResult]
    role: Literal["tool"] = "tool"


Msg = Union[UserMsg, AssistantMsg, ToolResultsMsg]


@dataclass
class Completion:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLMClient(Protocol):
    label: str

    def complete(self, system: str, messages: list[Msg], tools: list[ToolSpec] | None = None) -> Completion:
        ...


# Roles let a cheap, fast model run the frequent interviewer turns while a
# strong model does the one grading call at the end.
ModelRole = Literal["interviewer", "grader"]
