"""Code review: read a pull request diff and find what's wrong with it."""
from __future__ import annotations

from ..engine.clock import Stage

MIN = 60
KIND = "review"
LABEL = "Code review"
USES_TESTS = False

STAGES = [
    Stage("read", "Read", 8 * MIN,
          "Skim the change and its context, and say what it is trying to do."),
    Stage("find", "Find issues", 20 * MIN,
          "Write review comments in REVIEW.md: bugs, risks and design problems, most serious first."),
    Stage("suggest", "Suggest", 12 * MIN,
          "Propose concrete fixes and say which issues block the merge."),
    Stage("wrap_up", "Wrap up", 5 * MIN,
          "Summarise the review the way you would to the author."),
]

RUBRIC = {
    "understanding": "Correctly described what the change does and why.",
    "issues_found": "Found the planted issues (the answer key lists them); severe ones first.",
    "prioritisation": "Separated blocking problems from nits.",
    "suggestions": "Proposed concrete, correct fixes.",
    "communication": "Review comments are clear, specific and kind.",
    "independence": "Worked with few or no hints (the hint ladder penalty is provided).",
    "time": "Stayed close to stage budgets (overruns are provided; pauses are not counted).",
}

BRIEF = """This is a code review round. The candidate reviews PR.diff (context in CONTEXT.md) and writes comments in REVIEW.md.
The answer key lists the issues planted in the diff.
Behave like a senior engineer pairing on a review:
- In 'read', ask what the change is for before they start critiquing.
- In 'find issues', stay mostly quiet; read REVIEW.md with read_file to follow along.
- In 'suggest', ask which issues block the merge and how they'd fix them.
- In 'wrap up', ask for the two-sentence summary they'd post to the author."""
