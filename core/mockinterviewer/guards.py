"""Output guardrails.

The spoiler guard checks every message the interviewer is about to send. If it
contains a line of the answer key and you haven't reached the 'specific' hint
rung, the line is redacted before you see it.

Why in code and not just the prompt? A prompt saying "never reveal the answer"
works most of the time. A guard in code works every time, and you can test it.
Real AI systems layer both: the prompt shapes behaviour, code enforces the
lines that must never be crossed.
"""
from __future__ import annotations

import re

from .engine.hints import LEVELS

MIN_LINE_CHARS = 12  # shorter lines ("}", "return x") are too generic to count as spoilers


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def answer_lines(answer_diff: str | None) -> list[str]:
    """The lines the fix adds: the part that would give the answer away."""
    if not answer_diff:
        return []
    out = []
    for line in answer_diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            body = _norm(line[1:])
            if len(body) >= MIN_LINE_CHARS and not body.startswith(("#", "//", "/*", "*")):
                out.append(body)
    return out


def guard_spoilers(text: str, answer_diff: str | None, max_hint_level_used: int) -> tuple[str, int]:
    """Returns (safe_text, number_of_redactions)."""
    if max_hint_level_used >= LEVELS.index("specific"):
        return text, 0
    redactions = 0
    for line in answer_lines(answer_diff):
        pattern = re.compile(r"\s*".join(re.escape(tok) for tok in line.split(" ")))
        text, n = pattern.subn("[redacted: that would give the fix away]", text)
        redactions += n
    return text, redactions
