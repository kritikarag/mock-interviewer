"""Behavioural round: questions about real past experience, answered as stories (STAR)."""
from __future__ import annotations

from ..engine.clock import Stage

MIN = 60
KIND = "behavioral"
LABEL = "Behavioural"
USES_TESTS = False

STAGES = [
    Stage("intro", "Intro", 4 * MIN,
          "Introduce yourself in a minute or two: your role, what you work on, what you're looking for."),
    Stage("story_1", "Story 1", 12 * MIN,
          "Answer the first question with one real story: situation, task, what YOU did, and the result."),
    Stage("story_2", "Story 2", 12 * MIN,
          "Second question: a different real story, with specifics and numbers where you can."),
    Stage("story_3", "Story 3", 12 * MIN,
          "Third question: a different story again, including what you learned or would do differently."),
    Stage("questions", "Your questions", 5 * MIN,
          "Ask the interviewer the questions you'd ask in a real interview."),
]

RUBRIC = {
    "specificity": "Told real, specific stories (names of systems, dates, numbers), not generalities.",
    "ownership": "Made clear what THEY did and decided, not just the team.",
    "impact": "Described concrete results and how they were measured.",
    "reflection": "Showed what they learned and what they'd do differently.",
    "structure": "Stories were easy to follow (situation, task, action, result) and a sensible length.",
    "independence": "Needed few or no hints (the hint ladder penalty is provided).",
    "time": "Stayed close to stage budgets (pauses are not counted).",
}

BRIEF = """This is a behavioural interview. There is no code. The candidate tells stories about real past work.
Your question plan is below: one main question per story stage, what to listen for, and follow-ups.
Behave like a thoughtful hiring manager:
- 'intro': ask them to introduce themselves briefly.
- 'story_1', 'story_2', 'story_3': ask the plan's question for that stage, then follow up until you know the
  situation, what they personally did, the result and what they learned. Push gently on vague answers
  ("what did you do specifically?", "how did you measure that?").
- Never suggest what a good answer would be, and don't share the 'listen for' points.
- 'questions': invite their questions and answer briefly as an interviewer at a typical company would.
- Record observations as you go: specificity, ownership, impact, reflection and structure."""
