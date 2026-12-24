"""Interview formats. A format is data: stages, a rubric and an interviewer brief.

`get(kind, minutes)` returns the format with stage budgets scaled to the
length the candidate picked, keeping each stage's share of the total.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import ModuleType

from ..engine.clock import Stage
from . import algorithms, behavioral, coding, concepts, debugging, project, review

DEFAULT_MINUTES = 45


@dataclass(frozen=True)
class Format:
    kind: str
    label: str
    stages: list[Stage]
    rubric: dict[str, str]
    brief: str
    uses_tests: bool


_MODULES: dict[str, ModuleType] = {m.KIND: m for m in (coding, algorithms, debugging, review, concepts, behavioral, project)}
KINDS = list(_MODULES)
# Rounds with no code: the candidate talks (or types) and the generator writes a question plan, not files and tests.
CONVERSATION = {"concepts", "behavioral", "project"}


def get(kind: str, minutes: int | None = None) -> Format:
    m = _MODULES.get(kind)
    if m is None:
        raise ValueError(f"Unknown format '{kind}'. Use one of: {', '.join(KINDS)}")
    base = sum(s.budget_s for s in m.STAGES)
    scale = (minutes * 60 / base) if minutes else 1.0
    stages = [Stage(s.id, s.name, max(60, round(s.budget_s * scale / 60) * 60), s.goal) for s in m.STAGES]
    return Format(m.KIND, m.LABEL, stages, m.RUBRIC, m.BRIEF, m.USES_TESTS)
