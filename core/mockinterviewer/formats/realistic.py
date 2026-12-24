"""Real interview mode for the algorithms and practical coding rounds.

Practice mode shows the whole problem, offers hints and never cuts you off. A real round doesn't: you get a
sentence or two, you find out the rest by asking, and the clock ends it. This module holds what is different:

- three stages (introductions, coding, your questions) that the clock really enforces (session.py does that)
- the short problem and its hidden details, which the generator writes and `real_errors` checks
- the interviewer's instructions. It is told which details exist but not what they are: to answer a question it has
  to call `share_detail`, so code, not the model's memory, records what the candidate asked about.
"""
from __future__ import annotations

import re

from ..engine.clock import Stage
from . import Format, get

REAL_ROUNDS = {"algorithms", "coding"}   # catalogue round ids that can run as a real interview
INTRO_S = QUESTIONS_S = 5 * 60
NUDGE_AFTER_MIN = 4
FOLLOW_UP_MIN_LEFT_S = 5 * 60            # don't open part 2 with less coding time than this

RUBRIC = {
    "problem_solving": "Found the missing requirements by asking, compared approaches and picked a sound one, with correct "
                       "time and space costs.",
    "coding": "Wrote correct, readable, idiomatic code at a good pace, and got through the problem in the time.",
    "checking_your_work": "Traced the code by hand or tested it with well-chosen cases, and found and fixed their own bugs.",
    "communication": "Explained their thinking as they went, answered directly, and took nudges well.",
}
DECISIONS = {4: "Hire", 3: "Leaning hire", 2: "Leaning no hire", 1: "No hire"}

_FOCUS = {
    "algorithms": "This is an algorithms round. Expect them to compare approaches and state time and space complexity.",
    "coding": "This is a practical coding round. Expect a clean design, sensible naming and care with edge cases.",
}


def get_real(kind: str, minutes: int | None) -> Format:
    total = (minutes or 45) * 60
    base = get(kind)
    stages = [
        Stage("intro", "Introductions", INTRO_S, "Say hello and hear about the candidate's background."),
        Stage("coding", "Coding", total - INTRO_S - QUESTIONS_S, "Give the short problem and let them solve it."),
        Stage("questions", "Your questions", QUESTIONS_S, "Answer the candidate's questions about the job and the team."),
    ]
    return Format(base.kind, f"{base.label} (real interview)", stages, RUBRIC, _FOCUS[kind], base.uses_tests)


# ---- what the generator writes ----------------------------------------------------

GENERATOR_BRIEF = """This question will be used in a REAL INTERVIEW simulation: the candidate sees only a short prompt and has to ask for
everything else. Still write the full 'statement' as described (it is kept for the interviewer and the grader, and the
candidate never sees it), and add these three keys to the JSON object:
  "prompt": "<the problem the way an interviewer says it out loud: 1 or 2 plain sentences, under 300 characters. Say what to
             build, and leave out the rules, limits, formats and edge cases>",
  "details": [{"name": "<2 to 4 words naming the topic, e.g. 'Order of the input'>",
               "answer": "<what the interviewer says when asked, 1 short sentence>",
               "why": "<why asking mattered, 1 short sentence, shown on the scorecard>"}, ...],
  "follow_up": "<a harder second part for a candidate who finishes early, 1 or 2 sentences, building on the same code>"
Write 4 to 6 details. Each is one thing the prompt leaves open that a strong candidate would ask about: input size, order,
duplicates, empty or invalid input, ties, units, what to return. Every answer must agree with the statement and the tests.
Names never give the answer away ('Order of the input', not 'Input is unsorted').
The candidate can see the starter code from the start, so its comments, docstrings and names must not state any of the
details. A signature and one neutral line are enough. The visible tests are withheld from the candidate too."""


def real_errors(draft: dict) -> list[str]:
    """Check the parts of the draft that only a real interview has."""
    errs = []
    prompt = draft.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        errs.append("'prompt' must be the problem in 1 or 2 plain sentences")
    elif len(prompt) > 400:
        errs.append("'prompt' is too long: 1 or 2 sentences, under 300 characters")
    if not isinstance(draft.get("follow_up"), str) or not draft["follow_up"].strip():
        errs.append("'follow_up' must be a harder second part, in 1 or 2 sentences")
    details = draft.get("details")
    if not isinstance(details, list) or not 4 <= len(details) <= 6:
        return errs + ["'details' must be a list of 4 to 6 objects with 'name', 'answer' and 'why'"]
    names = set()
    code = " ".join(_words(c) for p, c in (draft.get("starter_files") or {}).items()
                    if isinstance(c, str) and "test" not in p.lower())
    for i, d in enumerate(details, 1):
        if not isinstance(d, dict) or any(not isinstance(d.get(k), str) or not d[k].strip() for k in ("name", "answer", "why")):
            errs.append(f"detail {i} needs a non-empty 'name', 'answer' and 'why'")
            continue
        if len(d["name"]) > 50:
            errs.append(f"detail {i}: 'name' is too long (2 to 4 words)")
        if len(d["answer"]) > 260:
            errs.append(f"detail {i}: 'answer' is too long (1 short sentence)")
        if d["name"].strip().lower() in names:
            errs.append(f"two details are called '{d['name']}'")
        names.add(d["name"].strip().lower())
        answer = _words(d["answer"])
        if len(answer.split()) >= 4 and (answer in code or answer in _words(prompt if isinstance(prompt, str) else "")):
            errs.append(f"detail {i} ('{d['name']}') is already given away in the prompt or the starter code")
    return errs


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def from_draft(draft: dict, run_code: bool) -> dict:
    """What the session keeps about a real interview's question."""
    return {"prompt": draft["prompt"].strip(), "follow_up": draft["follow_up"].strip(), "run_code": bool(run_code),
            "details": [{"id": f"d{i}", **{k: d[k].strip() for k in ("name", "answer", "why")}}
                        for i, d in enumerate(draft["details"], 1)]}


# ---- the problem page -------------------------------------------------------------

def problem_page(title: str, real: dict, found: list[str], follow_up: bool) -> str:
    """PROBLEM.md during the interview: the short prompt, plus each detail the candidate has asked about."""
    by_id = {d["id"]: d for d in real["details"]}
    page = f"# {title}\n\n{real['prompt']}\n"
    if follow_up:
        page += f"\n## Part 2\n\n{real['follow_up']}\n"
    if found:
        page += "\n## What you've found out\n\n" + "".join(f"- **{by_id[i]['name']}:** {by_id[i]['answer']}\n" for i in found if i in by_id)
    return page


# ---- the interviewer --------------------------------------------------------------

def interviewer_rules(challenge, fmt: Format) -> str:
    real = challenge.real
    topics = "\n".join(f"- {d['id']}: {d['name']}" for d in real["details"])
    running = ("The candidate may run their code, but gets no tests from you: they write their own."
               if real["run_code"] else
               "The candidate can't run code in this round. Ask them to trace it by hand with an example instead.")
    minutes = {s.id: s.budget_s // 60 for s in fmt.stages}
    return f"""{fmt.brief}
This is a REAL INTERVIEW simulation, not a lesson. Behave exactly as a good interviewer does on the day.

The round:
- intro (up to {minutes['intro']} min): greet them, say in a few words who you are (an engineer, no company name), and ask them to
  introduce themselves. After at most one short follow-up, call start_problem and give them the problem.
- coding ({minutes['coding']} min): say the prompt below in your own words, then ask what they'd like to know. After that, mostly listen.
- questions ({minutes['questions']} min): coding is over. Invite their questions and answer as an engineer on an ordinary product team
  would, in general terms. Don't grade them or tell them how they did, even if they ask.
The clock is enforced for you: coding stops with {minutes['questions']} minutes left and the round ends at zero.

The prompt, which is all the candidate has been told:
<prompt>
{real['prompt']}
</prompt>

Details you are holding back. You know the topics but not the answers:
{topics}
- When the candidate asks about one of these, or states an assumption about it, call share_detail with its id BEFORE you reply,
  then answer from what it returns. One question can cover two details: call it for each.
- For any other question about the problem, call read_full_problem and answer only what was asked.
- If a question is too vague to match a topic ("any constraints?"), ask them to be more specific.
- Never mention a detail they haven't asked about, and never say that there are details left or how many.

Helping:
- There are no hints to offer. If you're told the candidate has gone quiet, look at their code and give one small nudge:
  a question that points at the next step, never the step itself.
- {running}
- Don't tell them whether their code is right. Ask them to convince you.
- When they say they're finished, read their code with get_diff. If something is wrong, ask about a case that would show it.
  If part 1 works and there's time, call start_follow_up and give them part 2. If part 2 is done, or there's no time for it,
  call start_questions."""


GRADER_NOTES = """This was a simulation of a real interview. Grade it the way a hiring panel would.
- "overall" is the hiring decision: 4 = hire, 3 = leaning hire, 2 = leaning no hire, 1 = no hire. The "verdict" explains it.
- "hidden_details" lists what the prompt left out and whether the candidate asked. Missing the ones that changed the
  solution counts against problem_solving. Handling a case in code without asking is worth something, but less.
- Nudges are normal. Needing several to make progress is evidence; how well they used them matters more.
- Breaks are listed for the record. Never lower a score because of a break.
- The follow-up part is extra: reaching it is a good sign, and not reaching it is only a problem if they were slow.
- If "code_running" is false they could not run anything, so judge checking_your_work on tracing by hand, and don't
  expect tests. Small syntax slips matter little; wrong logic matters.
- Judge the code they had when coding time ended."""
