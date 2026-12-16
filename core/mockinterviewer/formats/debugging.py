"""The debugging format: stages, rubric and interviewer brief.

A format is data, not code. Coding, design, deep-dive and practical-build
formats will be more files like this one; domains (frontend, ML, GenAI...)
will be content packs that plug into them.
"""
from __future__ import annotations

from ..engine.clock import Stage

MIN = 60
KIND = "debugging"
LABEL = "Debugging"
USES_TESTS = True

STAGES = [
    Stage("understand", "Understand and reproduce", 5 * MIN,
          "Run the failing tests, read the code, and state expected vs actual behaviour in your own words."),
    Stage("hypothesize", "Hypothesize", 5 * MIN,
          "List possible causes, pick the most likely one, and say what evidence would confirm it."),
    Stage("fix", "Fix", 15 * MIN,
          "Make the smallest change that fixes the root cause (not just the symptom) and get the tests green."),
    Stage("explain", "Verify and explain", 5 * MIN,
          "Explain the root cause, why the fix works, where else this bug could hide, and what test you'd add."),
]

# 1-4 scale per dimension. The grader must cite evidence for every score.
RUBRIC = {
    "reproduction": "Ran the tests first and stated expected vs actual precisely before touching code.",
    "hypotheses": "Generated more than one plausible cause and tested the likeliest with evidence, not guesses.",
    "root_cause": "Identified the true root cause, not a symptom.",
    "fix_quality": "Fix is minimal, correct, and doesn't break other behaviour.",
    "verification": "Confirmed the fix with tests and considered edge cases or similar bugs elsewhere.",
    "communication": "Thought aloud clearly throughout; reasoning could be followed from the notes and chat.",
    "independence": "Solved it with few or no hints (the hint ladder penalty is provided).",
    "time": "Stayed close to stage budgets (overruns are provided; never a reason to skip a stage).",
}

BRIEF = """This is a debugging round. The candidate has a small codebase with a bug and failing tests.
Behave like a real interviewer at a strong tech company:
- In 'understand', make sure they reproduce the failure and state expected vs actual before editing.
- In 'hypothesize', push for more than one hypothesis and for evidence.
- In 'fix', stay mostly quiet. Watch the diff and test runs. Challenge symptom-patching.
- In 'explain', ask why the fix works, where else the bug could hide, and what test they'd add."""
