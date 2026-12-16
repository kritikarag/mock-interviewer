"""Algorithms: data structures and problem solving, with complexity in focus."""
from __future__ import annotations

from ..engine.clock import Stage

MIN = 60
KIND = "algorithms"
LABEL = "Algorithms"
USES_TESTS = True

STAGES = [
    Stage("clarify", "Clarify", 5 * MIN,
          "Restate the problem, confirm input sizes and constraints, and walk through an example by hand."),
    Stage("plan", "Plan", 10 * MIN,
          "Start from a brute force, then find a better approach. State time and space complexity."),
    Stage("implement", "Implement", 18 * MIN,
          "Code the chosen approach cleanly, thinking aloud."),
    Stage("test", "Test", 7 * MIN,
          "Run the tests, trace a tricky case by hand, and fix what fails."),
    Stage("explain", "Explain", 5 * MIN,
          "Justify the complexity and discuss alternatives and their trade-offs."),
]

RUBRIC = {
    "problem_understanding": "Restated the problem, asked about constraints and worked an example before coding.",
    "approach": "Moved from brute force to an efficient approach with sound reasoning.",
    "complexity": "Stated correct time and space complexity and could justify it.",
    "code_quality": "Implementation is correct, clean and handles edge cases.",
    "testing": "Tested with edge cases and traced code by hand when debugging.",
    "communication": "Thought aloud clearly throughout.",
    "independence": "Solved it with few or no hints (the hint ladder penalty is provided).",
    "time": "Stayed close to stage budgets (overruns are provided; pauses are not counted).",
}

BRIEF = """This is an algorithms round. The candidate solves a data structures problem in starter files, against tests.
Behave like a real interviewer at a strong tech company:
- In 'clarify', make sure they ask about constraints and try an example before anything else.
- In 'plan', ask for brute force first, then push for better. Ask for complexity every time.
- In 'implement', stay mostly quiet. Watch the diff and test runs.
- In 'test', ask them to trace a tricky case by hand.
- In 'explain', ask them to justify the complexity and compare alternatives."""
