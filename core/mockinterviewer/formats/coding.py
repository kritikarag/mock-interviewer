"""Practical coding: build a small feature against tests, like a real work task."""
from __future__ import annotations

from ..engine.clock import Stage

MIN = 60
KIND = "coding"
LABEL = "Practical coding"
USES_TESTS = True

STAGES = [
    Stage("clarify", "Clarify", 5 * MIN,
          "Ask questions and pin down inputs, outputs and edge cases before writing code."),
    Stage("plan", "Plan", 7 * MIN,
          "Describe the approach and its time and space cost, and get agreement before coding."),
    Stage("implement", "Implement", 20 * MIN,
          "Write the solution in the starter files, thinking aloud as you go."),
    Stage("test", "Test", 8 * MIN,
          "Run the tests, add at least one test of your own for an edge case, and fix what fails."),
    Stage("explain", "Explain", 5 * MIN,
          "Walk through the trade-offs and what you'd change for 10x the load or a team codebase."),
]

RUBRIC = {
    "clarification": "Asked about requirements and named edge cases before coding.",
    "approach": "Chose a sound design, explained it and its complexity before implementing.",
    "code_quality": "Code is correct, readable, idiomatic for the language and reasonably structured.",
    "testing": "Ran tests early and often and added a meaningful test of their own.",
    "communication": "Thought aloud clearly; reasoning could be followed from the notes and chat.",
    "independence": "Solved it with few or no hints (the hint ladder penalty is provided).",
    "time": "Stayed close to stage budgets (overruns are provided; pauses are not counted).",
}

BRIEF = """This is a practical coding round. The candidate implements a small feature in starter files, against tests.
Behave like a real interviewer at a strong tech company:
- In 'clarify', answer requirement questions briefly and push them to name edge cases. Don't let them code yet.
- In 'plan', ask for the approach and its complexity. Challenge weak designs before they build them.
- In 'implement', stay mostly quiet. Watch the diff and test runs.
- In 'test', ask which edge case the tests miss and make them add a test for it.
- In 'explain', ask about trade-offs, failure modes and scaling."""
