"""Adapters from LLMClient to real providers.

Each adapter only translates message shapes. Notice how different the
providers' wire formats are (tool calls, tool results, where the system
prompt goes) and how none of that leaks past this file.

- AnthropicClient: Claude models via the `anthropic` package.
- OpenAICompatClient: anything that speaks the OpenAI Chat Completions API,
  which covers OpenAI itself, Ollama (http://localhost:11434/v1),
  OpenRouter, and Gemini's OpenAI-compatible endpoint.
- The VS Code bridge (Copilot and any model added in VS Code) lives in
  bridge.py because it goes through the extension.
"""
from __future__ import annotations

import json
import os

from .base import AssistantMsg, Completion, Msg, ToolCall, ToolResultsMsg, ToolSpec, UserMsg


class AnthropicClient:
    def __init__(self, model: str = "claude-sonnet-5-5", api_key: str | None = None, max_tokens: int = 2048,
                 thinking: dict | None = None):
        import anthropic  # imported lazily so the package works without it installed

        self._client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))
        self.model = model
        self.max_tokens = max_tokens
        # This adapter replays only text and tool calls, never thinking blocks. Models that think by default
        # (Sonnet 5.5, Haiku 5.5) are therefore asked not to, so a replayed history is always complete.
        self.thinking = thinking if thinking is not None else default_thinking(model)
        self.label = f"{model} (anthropic)"

    def complete(self, system: str, messages: list[Msg], tools: list[ToolSpec] | None = None) -> Completion:
        wire = []
        for m in messages:
            if isinstance(m, UserMsg):
                wire.append({"role": "user", "content": m.text})
            elif isinstance(m, AssistantMsg):
                content = [{"type": "text", "text": m.text}] if m.text else []
                content += [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in m.tool_calls]
                wire.append({"role": "assistant", "content": content})
            elif isinstance(m, ToolResultsMsg):
                wire.append({
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": r.id, "content": r.content, "is_error": r.is_error}
                        for r in m.results
                    ],
                })
        kwargs = {}
        if tools:
            kwargs["tools"] = [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools]
        if self.thinking:
            kwargs["thinking"] = self.thinking
        resp = self._client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=system, messages=wire, **kwargs
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("The model declined this request. Try again, or change the topic.")
        text = "".join(b.text for b in resp.content if b.type == "text")
        calls = [ToolCall(b.id, b.name, dict(b.input)) for b in resp.content if b.type == "tool_use"]
        return Completion(text, calls)


def default_thinking(model: str) -> dict | None:
    """Thinking settings that keep a text-and-tools-only history valid on each Claude model."""
    if model.startswith("claude-sonnet-5-5"):
        return {"type": "between_tools"}
    if model.startswith("claude-haiku-5-5"):
        return {"type": "disabled"}
    return None


class OpenAICompatClient:
    def __init__(self, model: str, base_url: str | None = None, api_key: str | None = None):
        import openai

        self._client = openai.OpenAI(
            base_url=base_url,
            # Ollama ignores the key but the SDK requires one.
            api_key=api_key or os.environ.get("OPENAI_API_KEY") or "not-needed",
        )
        self.model = model
        self.label = f"{model} ({base_url or 'openai'})"

    def complete(self, system: str, messages: list[Msg], tools: list[ToolSpec] | None = None) -> Completion:
        wire: list[dict] = [{"role": "system", "content": system}]
        for m in messages:
            if isinstance(m, UserMsg):
                wire.append({"role": "user", "content": m.text})
            elif isinstance(m, AssistantMsg):
                msg: dict = {"role": "assistant", "content": m.text or None}
                if m.tool_calls:
                    msg["tool_calls"] = [
                        {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.input)}}
                        for c in m.tool_calls
                    ]
                wire.append(msg)
            elif isinstance(m, ToolResultsMsg):
                # OpenAI wants one message per tool result.
                wire += [{"role": "tool", "tool_call_id": r.id, "content": r.content} for r in m.results]
        kwargs = {}
        if tools:
            kwargs["tools"] = [
                {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.input_schema}}
                for t in tools
            ]
        resp = self._client.chat.completions.create(model=self.model, messages=wire, **kwargs)
        choice = resp.choices[0].message
        calls = []
        for c in choice.tool_calls or []:
            try:
                args = json.loads(c.function.arguments or "{}")
            except json.JSONDecodeError:
                # Small local models sometimes emit broken JSON. Pass it through
                # so the tool layer can return a clear error and the model can retry.
                args = {"_unparseable_arguments": c.function.arguments}
            calls.append(ToolCall(c.id, c.function.name, args))
        return Completion(choice.content or "", calls)
