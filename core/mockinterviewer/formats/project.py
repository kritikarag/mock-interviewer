"""Grill me on my project: the interviewer has read the candidate's own code and questions them on it.

Like the "tell me about a project you built" part of real interviews, but with an interviewer who has actually
read the repository: it asks why things are built the way they are, points at specific code, and checks what
the candidate says against what the code does.
"""
from __future__ import annotations

from ..engine.clock import Stage

MIN = 60
KIND = "project"
LABEL = "Grill me on my project"
USES_TESTS = False

STAGES = [
    Stage("pitch", "Pitch", 5 * MIN,
          "Explain in two minutes what the project does, who it's for, and what YOU built."),
    Stage("architecture", "Architecture", 9 * MIN,
          "Walk through the main parts and how a request or a piece of data moves through them."),
    Stage("decisions", "Decisions", 9 * MIN,
          "Explain why you chose this stack and design, and what you weighed it against."),
    Stage("walkthrough", "Code walk-through", 12 * MIN,
          "Explain the code the interviewer points at: what it does, why it's written that way, what you'd change."),
    Stage("failure", "What breaks", 6 * MIN,
          "Say what happens under load, bad input or a failing dependency, and how you'd find out."),
    Stage("improve", "What you'd change", 4 * MIN,
          "Say what you'd do next or differently with more time, and why."),
]

RUBRIC = {
    "explanation": "Explained what the project does and how its parts fit together, clearly and at the right level.",
    "ownership": "Was clear about what they built and decided themselves.",
    "decisions": "Gave real reasons for the design and stack, with alternatives and trade-offs.",
    "code_knowledge": "Knew the code the interviewer pointed at: what it does and why it's written that way.",
    "accuracy": "What they said about the project matched what the code actually does.",
    "failure_thinking": "Reasoned about failure modes, limits, testing and how they'd notice problems in production.",
    "independence": "Needed few or no hints (the hint ladder penalty is provided).",
    "time": "Kept answers to a sensible length and stayed close to stage budgets (pauses are not counted).",
}

BRIEF = """This is a project deep dive: the candidate built the project below, and you have read its code.
Your question plan is below, with what a strong answer covers, follow-ups, and the code each question is about.
Behave like a senior engineer who read the repository before the interview:
- Ask the planned questions in order, ONE at a time, in your own words. Follow up on what they actually say.
- Be specific: name files, functions and lines. Before asking about a piece of code, call show_code so it opens
  in their editor with the lines highlighted, then ask about it.
- When they state something checkable about their code ("every request has a timeout", "we validate input
  there", "it's cached"), look it up with read_project_file or search_project before you move on, then call
  check_claim with what the code shows. If the code says otherwise, ask about it calmly ("I see the handler in
  api/jobs.py has no timeout, walk me through that"). Never accuse; they may know something you don't.
- Never read out the strong-answer points. If they don't know their own code, probe once, then move on.
- 'pitch': what it is and what they built. 'architecture': parts and data flow. 'decisions': why this design and
  stack. 'walkthrough': the code questions. 'failure': what breaks and how they'd know. 'improve': what next.
- Record observations as you go: explanation, ownership, decisions, code knowledge, accuracy, failure thinking."""
