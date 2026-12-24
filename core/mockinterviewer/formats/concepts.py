"""Concepts deep dive: a spoken-style round of questions with follow-ups, for any field.

Like a phone screen: the interviewer asks one question at a time from a plan the
generator wrote, then digs into the answer. No code and no tests; the candidate
talks (or types) and can jot things in notes.md.
"""
from __future__ import annotations

from ..engine.clock import Stage

MIN = 60
KIND = "concepts"
LABEL = "Concepts deep dive"
USES_TESTS = False

STAGES = [
    Stage("warm_up", "Warm-up", 3 * MIN,
          "Say briefly what you've worked on in this field, so the questions can meet you at your level."),
    Stage("core", "Core concepts", 15 * MIN,
          "Answer the core questions clearly, in your own words, with an example where you can."),
    Stage("deep_dive", "Deep dive", 12 * MIN,
          "Go deeper on follow-ups: trade-offs, edge cases, how it works under the hood."),
    Stage("scenario", "Scenario", 10 * MIN,
          "Apply what you know to a realistic situation: what would you do, and why?"),
    Stage("wrap_up", "Wrap-up", 5 * MIN,
          "Sum up what you'd want to learn more about, and ask the interviewer a question."),
]

RUBRIC = {
    "accuracy": "Answers were technically correct; no confident mistakes.",
    "depth": "Went beyond definitions: trade-offs, how things work underneath, when not to use them.",
    "examples": "Backed answers with concrete examples from real work or realistic cases.",
    "reasoning": "Thought through unfamiliar follow-ups out loud instead of guessing or giving up.",
    "clarity": "Answers were structured and easy to follow; said when unsure.",
    "independence": "Needed few or no hints (the hint ladder penalty is provided).",
    "time": "Kept answers to a sensible length and stayed close to stage budgets (pauses are not counted).",
}

BRIEF = """This is a concepts deep dive (like a technical phone screen). There is no code to write.
Your question plan is below, with what a strong answer covers and follow-ups for each question.
Behave like a real interviewer at a strong company:
- Ask the planned questions in order, ONE at a time, in your own natural words. Don't list several at once.
- After each answer, ask one or two follow-ups that probe what they said (the plan's follow-ups, or better ones
  that fit their answer). Move on when you have enough evidence, good or bad.
- Never read out or confirm the 'strong answer' points, and never lecture. If an answer is wrong, probe with a
  question ("what happens to X then?") rather than correcting it. Brief acknowledgements are fine.
- 'warm_up': one short question about their background. 'core': the first questions of the plan.
  'deep_dive': harder follow-ups. 'scenario': the plan's scenario question. 'wrap_up': invite their questions.
- If they're silent or stuck, re-ask more simply before offering a hint.
- Record observations as you go: accuracy, depth, examples, reasoning and clarity."""
