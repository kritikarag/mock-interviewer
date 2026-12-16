"""Hint ladder: hints get more specific one rung at a time.

The LLM writes the hint text, but code decides which rung it's allowed to use.
If the model tries to jump straight to "here's the fix", the give_hint tool
refuses and tells it which level is allowed. That's a guardrail enforced in
code, which is far more reliable than "please don't give away the answer" in a
prompt.
"""
from __future__ import annotations

from dataclasses import dataclass, field

LEVELS = ["nudge", "concept", "approach", "specific"]

LEVEL_GUIDE = {
    "nudge": "A question that points attention somewhere useful. No new information.",
    "concept": "Name the concept or area involved (e.g. 'off-by-one in the window boundary'). No code.",
    "approach": "Describe the approach to the fix in words. Still no code.",
    "specific": "Point at the exact line or condition that's wrong and what it should do.",
}

# Points taken off the hint-dependence score per rung used.
PENALTY = {"nudge": 0.5, "concept": 1.0, "approach": 1.5, "specific": 2.5}


@dataclass
class HintUse:
    level: str
    stage_id: str
    at_s: float
    text: str


@dataclass
class HintLadder:
    used: list[HintUse] = field(default_factory=list)

    @property
    def next_level(self) -> str | None:
        return LEVELS[len(self.used)] if len(self.used) < len(LEVELS) else None

    @property
    def max_level_used(self) -> int:
        """Index of the highest rung used, or -1. The spoiler guard uses this."""
        return len(self.used) - 1

    def record(self, level: str, stage_id: str, at_s: float, text: str) -> str | None:
        """Record a hint. Returns an error message if the level isn't allowed."""
        allowed = self.next_level
        if allowed is None:
            return "All hint levels have been used. Discuss the problem instead of hinting."
        if level != allowed:
            return f"Hint level '{level}' not allowed. The next allowed level is '{allowed}': {LEVEL_GUIDE[allowed]}"
        self.used.append(HintUse(level, stage_id, at_s, text))
        return None

    def penalty(self) -> float:
        return sum(PENALTY[h.level] for h in self.used)
