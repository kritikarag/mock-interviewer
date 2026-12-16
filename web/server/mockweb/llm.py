"""Which model the website uses, chosen by environment variables.

MI_PROVIDER    anthropic (default) | openai | bridge
MI_MODEL       model name (default claude-sonnet-5-5 for anthropic)
ANTHROPIC_API_KEY             for anthropic
OPENAI_BASE_URL, OPENAI_API_KEY   for openai: any OpenAI-compatible API, such as Groq, OpenRouter,
                                  Gemini's OpenAI endpoint or a local Ollama
MI_BRIDGE_DIR  for bridge: a folder where each request is written as req-NNNN.json and the reply is
               read from resp-NNNN.json. Only for end-to-end tests (see tools/e2e/MODEL_BRIEF.md).
"""
from __future__ import annotations

import itertools
import json
import os
import threading
import time
from pathlib import Path

from mockinterviewer.llm.base import Completion, Msg, ToolCall, ToolSpec
from mockinterviewer.rpc import msg_to_wire

# How long each role's reply may be. A generated question holds every starter, test and reference file.
MAX_TOKENS = {"generator": 16000, "interviewer": 2048, "grader": 4096}


class BridgeClient:
    """LLMClient that hands each request to whatever answers files in a folder."""

    _lock = threading.Lock()
    _counter: itertools.count | None = None

    def __init__(self, folder: Path, role: str):
        self.folder, self.role = folder, role
        self.label = "real model via bridge"
        folder.mkdir(parents=True, exist_ok=True)
        with BridgeClient._lock:
            if BridgeClient._counter is None:
                BridgeClient._counter = itertools.count(len(list(folder.glob("req-*.json"))) + 1)

    def complete(self, system: str, messages: list[Msg], tools: list[ToolSpec] | None = None) -> Completion:
        with BridgeClient._lock:
            n = next(BridgeClient._counter)
        req, resp = self.folder / f"req-{n:04d}.json", self.folder / f"resp-{n:04d}.json"
        req.write_text(json.dumps({
            "role": self.role, "system": system, "messages": [msg_to_wire(m) for m in messages],
            "tools": [{"name": t.name, "description": t.description, "inputSchema": t.input_schema} for t in tools or []],
        }, indent=1), encoding="utf-8")
        deadline = time.time() + float(os.environ.get("MI_BRIDGE_TIMEOUT", "3600"))
        while not resp.exists():
            if time.time() > deadline:
                raise TimeoutError("no reply from the bridge model")
            time.sleep(0.5)
        time.sleep(0.3)
        out = json.loads(resp.read_text(encoding="utf-8"))
        return Completion(out.get("text", ""), [ToolCall(c["id"], c["name"], c.get("input") or {}) for c in out.get("toolCalls", [])])


def provider() -> str:
    return os.environ.get("MI_PROVIDER", "anthropic").strip().lower()


def make_client(role: str):
    kind = provider()
    if kind == "bridge":
        return BridgeClient(Path(os.environ["MI_BRIDGE_DIR"]), role)
    if kind == "openai":
        from mockinterviewer.llm.adapters import OpenAICompatClient
        return OpenAICompatClient(os.environ.get("MI_MODEL", "llama-3.3-70b-versatile"),
                                  base_url=os.environ.get("OPENAI_BASE_URL") or None,
                                  api_key=os.environ.get("OPENAI_API_KEY") or None)
    if kind == "anthropic":
        from mockinterviewer.llm.adapters import AnthropicClient
        return AnthropicClient(os.environ.get("MI_MODEL", "claude-sonnet-5-5"), max_tokens=MAX_TOKENS.get(role, 4096))
    raise RuntimeError(f"Unknown MI_PROVIDER '{kind}': use anthropic, openai or bridge")


def check_config() -> str | None:
    """A sentence saying what's missing, or None when the model settings look complete."""
    kind = provider()
    if kind == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
        return "ANTHROPIC_API_KEY is not set"
    if kind == "openai" and not os.environ.get("OPENAI_API_KEY") and not os.environ.get("OPENAI_BASE_URL"):
        return "OPENAI_BASE_URL and OPENAI_API_KEY are not set"
    if kind == "bridge" and not os.environ.get("MI_BRIDGE_DIR"):
        return "MI_BRIDGE_DIR is not set"
    if kind not in ("anthropic", "openai", "bridge"):
        return f"MI_PROVIDER '{kind}' is not one of anthropic, openai, bridge"
    return None
