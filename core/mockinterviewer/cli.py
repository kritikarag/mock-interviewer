"""Terminal mode: run a full session without VS Code.

Useful for learning (you see every event) and for trying different models:

    python -m mockinterviewer.cli ~/code/bug-hunt-practice --provider anthropic --model claude-sonnet-5-5
    python -m mockinterviewer.cli ~/code/bug-hunt-practice --provider ollama --model qwen3:14b

Type to talk to the interviewer. Commands: /tests  /next  /hint  /notes <text>  /state  /end
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from pathlib import Path

from .content.bughunt import list_challenges, load_challenge
from .session import Session


def make_llm(provider: str, model: str):
    from .llm.adapters import AnthropicClient, OpenAICompatClient

    if provider == "anthropic":
        return AnthropicClient(model)
    if provider == "openai":
        return OpenAICompatClient(model)
    if provider == "ollama":
        return OpenAICompatClient(model, base_url="http://localhost:11434/v1")
    if provider == "openrouter":
        return OpenAICompatClient(model, base_url="https://openrouter.ai/api/v1")
    raise SystemExit(f"unknown provider {provider}")


def show(ev: dict) -> None:
    t = ev["type"]
    if t == "message":
        print(f"\n[interviewer] {ev['text']}")
    elif t == "hint":
        print(f"\n[hint · {ev['level']}] {ev['text']}")
    elif t == "offer":
        print(f"\n[offer] {ev['detail']}. Type /hint for a {ev['next_level']} hint, or keep going.")
    elif t == "tests":
        print(f"\n[tests · {ev['by']}] {ev['summary']}")
    elif t == "scorecard":
        print(f"\n[scorecard] overall {ev['card']['overall']}/4, saved to {ev['path']}")
    elif t == "error":
        print(f"\n[error] {ev['text']}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", type=Path)
    ap.add_argument("--folder", type=Path, help="challenge folder (default: most recent)")
    ap.add_argument("--provider", default="anthropic")
    ap.add_argument("--model", default="claude-sonnet-5-5")
    ap.add_argument("--grader-model", help="defaults to --model")
    ap.add_argument("--test-command")
    ap.add_argument("--style", default="strict", choices=["strict", "friendly"])
    a = ap.parse_args()

    folder = a.folder or list_challenges(a.repo)[0]
    ch = load_challenge(a.repo, folder)
    print(f"Challenge: {ch.title} · answer key: {'yes' if ch.answer_diff else 'no'}")
    s = Session(ch, make_llm(a.provider, a.model), make_llm(a.provider, a.grader_model or a.model), show,
                test_command=a.test_command, style=a.style)

    stop = threading.Event()

    def ticker():
        while not stop.wait(15):
            if not s.ended:
                s.tick()

    threading.Thread(target=ticker, daemon=True).start()
    s.start()
    notes = ""
    while True:
        try:
            line = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            line = "/end"
        if not line:
            continue
        if line == "/tests":
            s.run_tests()
        elif line == "/next":
            s.next_stage()
        elif line == "/hint":
            s.accept_hint()
        elif line == "/state":
            print(json.dumps(s.state(), indent=1))
        elif line.startswith("/notes "):
            notes += line[7:] + "\n"
            s.on_notes(notes)
        elif line == "/end":
            stop.set()
            s.end()
            break
        else:
            s.on_message(line)


if __name__ == "__main__":
    main()
