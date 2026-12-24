"""Question generator: writes a fresh, tested interview challenge.

You pick a challenge type, topics, a language, difficulty and length. One model
call drafts everything as a JSON object: the problem statement, starter files
(including visible tests) and a reference solution. Then code checks the draft
before you ever see it:

1. Paths are safe and the files are a sensible size.
2. The tests FAIL on the starter code (otherwise the task is already solved,
   or the tests don't test anything).
3. The tests PASS once the reference solution is applied (otherwise the tests
   or the solution are wrong).

If a check fails, the errors and test output go back to the model and it tries
again, up to `MAX_ATTEMPTS` times. This is the same idea as the grader's repair
loop: never trust generated output until code has checked it.

The reference solution becomes the answer key, as a diff from the starter
files. That's exactly the shape the bug-hunt answer-key branch has, so the
interviewer, the hint ladder and the spoiler guard work on generated questions
unchanged. The reference is saved outside your workspace so it's not sitting
next to your code.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Callable

from ..agent.grader import extract_json
from ..formats import CONVERSATION, get as get_format
from ..formats import realistic
from ..formats.catalog import default_round_for_kind, field as get_field, round_info
from ..llm.base import AssistantMsg, LLMClient, UserMsg
from ..workspace.tests import run_tests
from . import hidden, scaffolds
from .bughunt import Challenge
from .project import ProjectError, ProjectReader, resolve_source

MAX_ATTEMPTS = 3
MAX_FILES = 12
MAX_FILE_CHARS = 60_000


def _quote(path: str) -> str:
    """Quote a program path for the shell that run_tests uses: cmd.exe on Windows, sh elsewhere."""
    return subprocess.list2cmdline([path]) if os.name == "nt" else shlex.quote(path)


# What the generator needs to know per language: how tests run, what the model must write, and the
# build files the tool writes itself (never trusted to the model). Test frameworks ship with the toolchain,
# except JUnit, which Maven downloads on the first run.
LANGUAGES: dict[str, dict] = {
    "Python": {
        "needs": [], "test_command": f"{_quote(sys.executable)} -m unittest discover -v -s . -p \"test_*.py\"",
        "how": scaffolds.PYTHON_HOW,
    },
    "TypeScript": {
        "needs": ["node"], "min_node": (22, 18), "test_command": "node --test",
        "how": scaffolds.TS_HOW, "scaffold": {"package.json": scaffolds.PACKAGE_JSON},
    },
    "JavaScript": {
        "needs": ["node"], "test_command": "node --test",
        "how": scaffolds.JS_HOW, "scaffold": {"package.json": scaffolds.PACKAGE_JSON},
    },
    "Go": {
        "needs": ["go"], "test_command": "go test -v ./...",
        "how": scaffolds.GO_HOW, "scaffold": {"go.mod": scaffolds.GO_MOD},
    },
    "Rust": {
        "needs": ["cargo"], "test_command": "cargo test",
        "how": scaffolds.RUST_HOW, "scaffold": {"Cargo.toml": scaffolds.CARGO_TOML},
    },
    "Java": {
        "needs": ["mvn"], "test_command": "mvn -B -ntp test",
        "how": scaffolds.JAVA_HOW, "scaffold": {"pom.xml": scaffolds.POM_XML},
    },
    "C++": {
        # --config and -C pick the Debug build on multi-config generators (Visual Studio, Xcode);
        # single-config generators (Make, Ninja) ignore them.
        "needs": ["cmake"], "needs_cxx": True,
        "test_command": "cmake -S . -B build -DCMAKE_BUILD_TYPE=Debug && cmake --build build --config Debug "
                        "&& ctest --test-dir build -C Debug -V",
        "how": scaffolds.CPP_HOW, "scaffold": scaffolds.CPP_FILES,
    },
}

KIND_BRIEF = {
    "coding": "A practical coding task: implement a small, realistic feature (the kind of thing you'd build at work) "
              "behind a given interface. Starter files hold the interface with stub bodies that compile and run "
              "but return placeholder values or raise not-implemented, so the tests run and fail.",
    "algorithms": "An algorithms problem: a data structures or problem-solving task with a clear input and output. "
                  "Starter files hold the function signature with a stub body that compiles and runs but returns a "
                  "placeholder, so the tests run and fail. Include at least one large-input test that a brute force "
                  "solution would be too slow for, with a sensible time limit.",
    "debugging": "A debugging task: a small, working-looking codebase with exactly ONE realistic bug (an off-by-one, "
                 "a wrong condition, a shared mutable default, a race, a caching mistake...) that makes some tests "
                 "fail. The statement describes the symptom, never the cause. The solution files are the same files "
                 "with only the bug fixed: the smallest possible change.",
    "review": "A code review task: a pull request to review. starter_files must be exactly: PR.diff (a unified diff of "
              "60-150 lines adding or changing a feature), CONTEXT.md (what the PR is for, 1-2 paragraphs), and "
              "REVIEW.md (a short template for the candidate's comments). Plant 4 to 6 real issues in the diff, from "
              "serious bugs to design problems, and list them in 'issues'. No tests and no solution_files.",
}

# How PROBLEM.md must be laid out, per challenge type. The candidate reads this first, so it has to be enough to
# do a full mock walkthrough on paper: understand the task, trace the examples by hand, then code.
_EXAMPLE_RULE = (
    "Give 2 or 3 worked examples, each under its own '### Example N' heading with **Input:**, **Output:** and "
    "**Explanation:** (a short step-by-step trace of how the output is reached, that a candidate could follow by "
    "hand). Example 1 is a typical case; at least one other is an edge case. Every example MUST also be a test case "
    "with exactly the same input and expected output, so the examples are guaranteed to be right."
)
STATEMENT_LAYOUT = {
    "coding": "Layout of 'statement' (Markdown): '# <title>', then 1-2 paragraphs of realistic context (who needs this "
              "and why), then '## Task' (what to build, as a short list of requirements), '## Interface' (the exact "
              "signatures to implement, in a code block in the chosen language, with a one-line meaning for each "
              "parameter and the return value), '## Examples' (" + _EXAMPLE_RULE + "), '## Constraints' (input sizes, "
              "value ranges, error handling expected) and '## Notes' (assumptions and what is out of scope).",
    "algorithms": "Layout of 'statement' (Markdown): '# <title>', a short story-style framing (1 paragraph), "
                  "'## Task' (the precise problem), '## Function signature' (a code block in the chosen language), "
                  "'## Examples' (" + _EXAMPLE_RULE + "), '## Constraints' (exact bounds, e.g. 1 <= n <= 10^5, so "
                  "the candidate can reason about the target complexity) and '## Notes' (assumptions, tie-breaking "
                  "rules). Do not state the target complexity or the algorithm to use.",
    "debugging": "Layout of 'statement' (Markdown): '# <title>', '## Background' (what the code does and who uses it), "
                 "'## Bug report' (written like a real ticket: steps to reproduce, **Expected:** and **Actual:** with "
                 "concrete values), '## Your task' (find the root cause, fix it with the smallest change, explain it), "
                 "'## Examples' of correct behaviour (2 or 3 '### Example N' with **Input:**, **Output:** and "
                 "**Explanation:**; each is also a test case) and '## Where to look' (the files involved, without "
                 "pointing at the bug). Never reveal the cause.",
    "review": "Layout of 'statement' (Markdown): '# <title>', '## The change' (what the PR is meant to do, 1 paragraph), "
              "'## What to do' (review PR.diff and write comments in REVIEW.md: file and line, the problem, why it "
              "matters, a suggested fix; rank by severity) and '## What good looks like' (one example comment in "
              "that format, about something NOT among the planted issues).",
}


def tidy_statement(statement: str) -> str:
    """Put **Input:**, **Output:**, **Explanation:** (and Expected/Actual) on their own lines. Models often write them
    on consecutive lines, which Markdown joins into one hard-to-read paragraph."""
    return re.sub(r"[ \t]*\n?(?<!\n\n)(\*\*(?:Output|Explanation|Expected|Actual|Steps to reproduce):\*\*)", r"\n\n\1", statement)


def statement_errors(kind: str, statement: str) -> list[str]:
    """Check PROBLEM.md has the sections and worked examples a candidate needs for a walkthrough."""
    if not isinstance(statement, str):
        return []
    need = {"coding": ["## Task", "## Interface", "## Examples", "## Constraints"],
            "algorithms": ["## Task", "## Function signature", "## Examples", "## Constraints"],
            "debugging": ["## Bug report", "## Your task", "## Examples"],
            "review": ["## The change", "## What to do"]}.get(kind, [])
    errs = [f"the statement is missing the '{h}' section" for h in need if h.lower() not in statement.lower()]
    if kind in ("coding", "algorithms", "debugging"):
        examples = re.split(r"(?im)^###\s*Example\b", statement)[1:]
        if len(examples) < 2:
            errs.append("the statement needs at least 2 worked examples, each under a '### Example N' heading")
        for i, ex in enumerate(examples, 1):
            body = ex.split("\n## ", 1)[0].lower()
            missing = [w for w in ("input", "output", "explanation") if w not in body]
            if missing:
                errs.append(f"Example {i} in the statement is missing: {', '.join(missing)}")
    return errs


DIFFICULTY = {
    "easy": "Easy: a junior-level task, one main idea, few edge cases.",
    "medium": "Medium: a mid-level task with a couple of edge cases and a design choice to make.",
    "hard": "Hard: a senior-level task with subtle edge cases, a non-obvious approach, or concurrency/performance concerns.",
}

SYSTEM = """You write challenges for a mock interview practice tool. Every challenge must be original,
self-contained, realistic and solvable in the time given. Return ONLY one JSON object, no prose and no code fences:
{
  "title": "<short, specific title, under 60 characters. Shown before the candidate starts: never the bug, the technique or the answer>",
  "summary": "<1-2 sentences to the candidate ('you'): the situation and what to do. Nothing about the cause, the approach, the tests or how the question was made>",
  "statement": "<the full problem statement in Markdown, as PROBLEM.md: context, requirements, interface, examples, constraints>",
  "starter_files": {"<relative/path>": "<full file content>", ...},
  "solution_files": {"<relative/path>": "<full content of each file the reference solution changes>", ...},
  "issues": ["<only for code review: each planted issue, one sentence>"],
  "hidden_tests": [{"what": "<what this hidden test checks, one line>", "code": "<full test file content>"}, ...]
}
Rules:
- Paths are relative, use forward slashes, and stay inside the folder. At most 12 files in total.
- starter_files includes the visible tests. Build and project files are written by the tool: follow the
  language notes exactly for where code and tests go, and don't write the files they say the tool adds.
- solution_files never changes or adds test files: the reference solution must pass the SAME tests.
- hidden_tests is for every type except code review (leave it out there). It's never shown to the candidate.
- Tests are deterministic: no network, no real clock or sleeps longer than 100 ms, no randomness without a fixed seed.
- Don't put the solution, or hints toward it, in comments of the starter files, test names or file names.
- The title and summary are the first thing the candidate reads, so they must not give anything away. Debugging: name what
  goes wrong for the user ("Daily report shows the wrong total"), never the kind of bug ("Fix off-by-one error").
  Algorithms: name the problem, never the technique. Code review: name the change, never what's wrong with it."""

# ---- conversation rounds (concepts deep dive, behavioural) ---------------------------
# No files to code in and no tests: the model writes a question plan, and code checks the plan instead.

CONVERSATION_SYSTEM = """You plan rounds for a mock interview practice tool. This round is a conversation: no code.
Return ONLY one JSON object, no prose and no code fences:
{
  "title": "<short, specific title, under 60 characters>",
  "summary": "<2 sentences: what the round covers. Never quote or paraphrase the questions>",
  "statement": "<the round brief in Markdown, shown to the candidate before and during the round>",
  "questions": [
    {"stage": "<one of the stage ids given>", "question": "<the question, as the interviewer would first ask it>",
     "strong_answer": ["<a point a strong answer covers>", ...],
     "follow_ups": ["<a follow-up question that digs deeper>", ...]},
    ...
  ]
}
Rules:
- Every question is original, specific and realistic for the field and level: what strong interviewers really ask.
- The brief never contains, quotes or hints at the questions: the candidate must not be able to prepare answers.
- strong_answer points are short, factual and specific enough for a grader to check an answer against.
- Follow-ups probe depth: why, trade-offs, edge cases, what breaks, how they'd measure it."""

CONVERSATION_LAYOUT = {
    "concepts": "Layout of 'statement' (Markdown): '# <title>', '## What this round covers' (the field and 3 to 5 areas "
                "the questions touch, as a short list, WITHOUT the questions themselves), '## How it works' (one question "
                "at a time with follow-ups; talk out loud or type; notes.md is a scratchpad that isn't graded) and "
                "'## Tips' (3 short bullets on answering well in a concepts round).",
    "behavioral": "Layout of 'statement' (Markdown): '# <title>', '## What this round covers' (the 3 themes, such as "
                  "ownership or conflict, WITHOUT the exact questions), '## How it works' (an intro, then one question "
                  "per story with follow-ups, then their questions; notes.md is a scratchpad that isn't graded) and "
                  "'## Tips' (3 short bullets: real stories, what YOU did, results with numbers).",
}
CONVERSATION_PLAN = {
    "concepts": "Write 5 to 7 questions. Put 3 or 4 in stage 'core' (fundamentals first, then harder), 1 or 2 in "
                "'deep_dive' (how it works underneath, trade-offs), and exactly 1 in 'scenario' (a realistic situation "
                "to reason through). Each question has 3 to 6 strong_answer points and 2 or 3 follow_ups.",
    "behavioral": "Write exactly 3 questions, one each for stages 'story_1', 'story_2' and 'story_3', on different "
                  "themes that fit the role and level. strong_answer lists 3 to 5 things to listen for (specific "
                  "situation, their own actions, measurable result, what they learned, and anything theme-specific). "
                  "Each has 2 or 3 follow_ups.",
}
SENIORITY = {
    "easy": "Junior level: fundamentals and clear definitions, with gentle follow-ups.",
    "medium": "Mid level: how and why things work, trade-offs, and applying them to real problems.",
    "hard": "Senior level: deep internals, judgement calls, failure modes, and leading others through decisions.",
}
NOTES_TEMPLATE = "# Notes\n\nA scratchpad for this round: jot ideas, formulas or story outlines here. It isn't graded.\n\n"


def build_conversation_prompt(spec: Spec) -> str:
    fmt = get_format(spec.kind, spec.minutes)
    f = get_field(spec.field_id) or get_field("swe")
    who = spec.role.strip() if f["id"] == "other" else f["name"] + (f" ({spec.role.strip()})" if spec.role.strip() else "")
    topics = ", ".join([*spec.topics, *([spec.custom_topic] if spec.custom_topic else [])])
    lines = [
        f"Round: {get_format(spec.kind).label}. Field: {who or 'software engineering'}.",
        f"Topics to cover: {topics}." if topics else "Topics: pick the most important ones for this field and level.",
        f"Level: {SENIORITY.get(spec.difficulty, SENIORITY['medium'])}",
        f"Length: a {spec.minutes}-minute interview with these stages (id: name, minutes): "
        + "; ".join(f"{s.id}: {s.name}, {s.budget_s // 60}" for s in fmt.stages) + ".",
        CONVERSATION_PLAN[spec.kind],
        CONVERSATION_LAYOUT[spec.kind],
    ]
    if spec.focus:
        lines.append(f"The candidate wants to practise this: {spec.focus.rstrip('. ')}. Make the questions exercise it.")
    if spec.gaps:
        lines.append("The candidate's recurring weak spots (let these come up naturally): " + ", ".join(spec.gaps))
    if spec.avoid_titles:
        lines.append("Make it clearly different from these earlier rounds: " + "; ".join(spec.avoid_titles))
    return "\n".join(lines)


def _norm_words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def check_plan(draft: dict, spec: Spec) -> list[str]:
    """Check a conversation round's plan: the shape, enough questions in the right stages, and no leaks."""
    errors = []
    for key in ("title", "summary", "statement"):
        if not isinstance(draft.get(key), str) or not draft[key].strip():
            errors.append(f"'{key}' must be a non-empty string")
    if errors:
        return errors
    if len(draft["title"]) > 80:
        errors.append("'title' is too long (keep it under 60 characters)")
    for h in ("## What this round covers", "## How it works"):
        if h.lower() not in draft["statement"].lower():
            errors.append(f"the statement is missing the '{h}' section")
    qs = draft.get("questions")
    if not isinstance(qs, list) or not qs:
        return errors + ["'questions' must be a non-empty list"]
    stage_ids = [s.id for s in get_format(spec.kind).stages]
    min_points = 3
    for i, q in enumerate(qs, 1):
        if not isinstance(q, dict):
            errors.append(f"question {i} must be an object")
            continue
        text = q.get("question")
        if not isinstance(text, str) or len(text.strip()) < 15:
            errors.append(f"question {i} needs a full 'question'")
        if q.get("stage") not in stage_ids:
            errors.append(f"question {i} has stage {q.get('stage')!r}; use one of: {', '.join(stage_ids)}")
        pts = q.get("strong_answer")
        if not isinstance(pts, list) or len([p for p in pts if isinstance(p, str) and p.strip()]) < min_points:
            errors.append(f"question {i} needs at least {min_points} 'strong_answer' points")
        fus = q.get("follow_ups")
        if not isinstance(fus, list) or not [x for x in fus if isinstance(x, str) and x.strip()]:
            errors.append(f"question {i} needs at least one follow-up")
    stages = [q.get("stage") for q in qs if isinstance(q, dict)]
    if spec.kind == "concepts":
        if not 4 <= len(qs) <= 8:
            errors.append(f"write 5 to 7 questions (there are {len(qs)})")
        if stages.count("core") < 2:
            errors.append("put at least 2 questions in stage 'core'")
        if "scenario" not in stages:
            errors.append("include one question in stage 'scenario'")
    elif spec.kind == "behavioral":
        if sorted(s for s in stages if s) != ["story_1", "story_2", "story_3"]:
            errors.append("write exactly 3 questions, one each for stages 'story_1', 'story_2' and 'story_3'")
    seen = _norm_words(draft["statement"] + " " + draft["summary"])
    texts = [_norm_words(q["question"]) for q in qs if isinstance(q, dict) and isinstance(q.get("question"), str)]
    for i, t in enumerate(texts, 1):
        words = t.split()
        if len(words) >= 6 and " ".join(words[:8]) in seen:
            errors.append(f"the brief or summary gives away question {i}: keep the questions out of them")
    if len(set(texts)) != len(texts):
        errors.append("two questions are the same")
    return errors


# ---- grill me on my project ------------------------------------------------------------
# The planner reads the candidate's own code (content/project.py) and writes questions about it, each tied to the
# files and lines it's about. Code checks every reference points at a real file and real lines.

PROJECT_SYSTEM = """You prepare a mock interview in which a senior engineer questions a candidate about a project the
candidate built. You have the project's files, line-numbered, and its commit history. Read them closely.
Return ONLY one JSON object, no prose and no code fences:
{
  "title": "<'Your project: ' plus the project's name, under 60 characters>",
  "summary": "<2 sentences: what the project is and what the round will dig into, without the questions>",
  "statement": "<the round brief in Markdown, shown to the candidate before the round>",
  "questions": [
    {"stage": "<one of the stage ids given>", "question": "<the question, as the interviewer would first ask it>",
     "strong_answer": ["<a point a strong answer covers, grounded in what the code actually does>", ...],
     "follow_ups": ["<a follow-up that digs deeper>", ...],
     "refs": [{"path": "<file path exactly as listed>", "start": <first line>, "end": <last line>}]},
    ...
  ]
}
Rules:
- Ground everything in THIS code: name real files, functions and behaviour. Nothing generic that fits any project.
- Ask what strong interviewers ask about a candidate's project: why it's built this way, what the alternatives
  were, how data moves, what breaks, what is untested, what they'd change. Include at least one question about a
  real weakness you found in the code (a missing check, an unhandled error, a race, a scaling limit, no tests).
- refs point at the exact lines a question is about (at most 60 lines each). Code walk-through questions MUST
  have refs; others should when they are about specific code.
- strong_answer points say what the code shows and what a candidate who really built it would know.
- The statement never lists the questions."""

PROJECT_LAYOUT = ("Layout of 'statement' (Markdown): '# <title>', '## What I understood' (what the project does and for "
                  "whom; the stack; the main parts as a short list of 'part: what it does (key files)'; how a request or "
                  "piece of data flows through it, in one or two sentences), '## How it works' (the stages of the round; "
                  "files open in your editor when the interviewer asks about them; talk out loud or type; notes.md is a "
                  "scratchpad that isn't graded) and '## Tips' (3 short bullets: say what YOU built, give reasons for "
                  "decisions, it's fine to say you don't know and reason it out).")
PROJECT_PLAN = ("Write 7 to 10 questions: 1 in 'pitch', 1 or 2 in 'architecture', 1 or 2 in 'decisions', 2 or 3 in "
                "'walkthrough' (each about specific code, with refs), 1 or 2 in 'failure' and 1 in 'improve'. Each has "
                "2 to 5 strong_answer points and 2 or 3 follow_ups.")


def build_project_prompt(spec: Spec, digest: str) -> str:
    fmt = get_format("project", spec.minutes)
    lines = [
        f"Length: a {spec.minutes}-minute interview with these stages (id: name, minutes): "
        + "; ".join(f"{s.id}: {s.name}, {s.budget_s // 60}" for s in fmt.stages) + ".",
        f"Level: {SENIORITY.get(spec.difficulty, SENIORITY['medium'])}",
        PROJECT_PLAN,
        PROJECT_LAYOUT,
    ]
    ctx = field_context(spec)
    if ctx:
        lines.append(ctx + " Ask the questions an interviewer for that role would ask about this project.")
    if spec.project_part.strip():
        lines.append(f"The candidate says they built this part themselves: {spec.project_part.strip()}. Focus there.")
    if spec.focus:
        lines.append(f"The candidate wants to practise this: {spec.focus.rstrip('. ')}.")
    if spec.avoid_titles:
        lines.append("They've done this round before; ask different questions from last time.")
    lines += ["", "<project>", digest, "</project>"]
    return "\n".join(lines)


def check_project_plan(draft: dict, spec: Spec, reader: ProjectReader) -> list[str]:
    """The shape and stages of a project round's plan, and that every code reference is real."""
    errors = []
    for key in ("title", "summary", "statement"):
        if not isinstance(draft.get(key), str) or not draft[key].strip():
            errors.append(f"'{key}' must be a non-empty string")
    if errors:
        return errors
    if len(draft["title"]) > 80:
        errors.append("'title' is too long (keep it under 60 characters)")
    for h in ("## What I understood", "## How it works"):
        if h.lower() not in draft["statement"].lower():
            errors.append(f"the statement is missing the '{h}' section")
    qs = draft.get("questions")
    if not isinstance(qs, list) or not qs:
        return errors + ["'questions' must be a non-empty list"]
    stage_ids = [s.id for s in get_format("project").stages]
    for i, q in enumerate(qs, 1):
        if not isinstance(q, dict):
            errors.append(f"question {i} must be an object")
            continue
        if not isinstance(q.get("question"), str) or len(q["question"].strip()) < 15:
            errors.append(f"question {i} needs a full 'question'")
        if q.get("stage") not in stage_ids:
            errors.append(f"question {i} has stage {q.get('stage')!r}; use one of: {', '.join(stage_ids)}")
        pts = q.get("strong_answer")
        if not isinstance(pts, list) or len([p for p in pts if isinstance(p, str) and p.strip()]) < 2:
            errors.append(f"question {i} needs at least 2 'strong_answer' points")
        if not [x for x in q.get("follow_ups") or [] if isinstance(x, str) and x.strip()]:
            errors.append(f"question {i} needs at least one follow-up")
        refs = q.get("refs") or []
        if not isinstance(refs, list):
            errors.append(f"question {i}: 'refs' must be a list")
            continue
        if q.get("stage") == "walkthrough" and not refs:
            errors.append(f"question {i} is a code walk-through question, so it needs refs to the code it's about")
        for r in refs:
            if not isinstance(r, dict) or not isinstance(r.get("path"), str):
                errors.append(f"question {i}: each ref needs a 'path', 'start' and 'end'")
                continue
            n = reader.line_count(r["path"])
            if not n:
                errors.append(f"question {i}: there is no readable file '{r['path']}' (use a path exactly as listed)")
                continue
            try:
                a, b = int(r.get("start", 1)), int(r.get("end", r.get("start", 1)))
            except (TypeError, ValueError):
                errors.append(f"question {i}: ref {r['path']} needs whole-number 'start' and 'end' lines")
                continue
            if not 1 <= a <= b <= n:
                errors.append(f"question {i}: lines {a}-{b} aren't in {r['path']} (it has {n} lines)")
            elif b - a > 80:
                errors.append(f"question {i}: ref {r['path']} {a}-{b} is too long; point at 60 lines or fewer")
    stages = [q.get("stage") for q in qs if isinstance(q, dict)]
    if not 6 <= len(qs) <= 12:
        errors.append(f"write 7 to 10 questions (there are {len(qs)})")
    for sid in ("pitch", "architecture", "walkthrough", "failure"):
        if sid not in stages:
            errors.append(f"include a question in stage '{sid}'")
    if stages.count("walkthrough") < 2:
        errors.append("put at least 2 questions in stage 'walkthrough', about specific code")
    seen = _norm_words(draft["statement"] + " " + draft["summary"])
    for i, q in enumerate(qs, 1):
        words = _norm_words(q.get("question") or "").split() if isinstance(q, dict) else []
        if len(words) >= 6 and " ".join(words[:8]) in seen:
            errors.append(f"the brief or summary gives away question {i}: keep the questions out of them")
    return errors


def plan_key(questions: list[dict]) -> str:
    """The question plan as the interviewer sees it. Strong-answer points are '+' lines, so the spoiler guard
    stops the interviewer from reading them out to the candidate."""
    out = ["Question plan (confidential: ask the questions, never read out the strong-answer points)."]
    for i, q in enumerate(questions, 1):
        out.append(f"\nQ{i} [{q['stage']}]: {q['question'].strip()}")
        refs = [f"{r['path']}:{r.get('start')}-{r.get('end')}" for r in q.get("refs") or [] if isinstance(r, dict) and r.get("path")]
        if refs:
            out.append("  Code: " + ", ".join(refs))
        fus = [x.strip() for x in q.get("follow_ups") or [] if isinstance(x, str) and x.strip()]
        if fus:
            out.append("  Follow-ups: " + " | ".join(fus))
        out.append("  A strong answer covers:")
        out += [f"+ {p.strip()}" for p in q.get("strong_answer") or [] if isinstance(p, str) and p.strip()]
    return "\n".join(out)


ProgressFn = Callable[[int, str, str], None]  # (step, status, detail); status: active | done
# A redraft restarts step 0 as "active" with no detail: the panel never shows retry or pass/fail counts.
STEPS = ["Draft the question", "Check the tests fail on the starter code",
         "Check the reference solution passes", "Check the hidden tests", "Write files to your workspace"]
CONVERSATION_STEPS = ["Draft the question plan", "Check every question has follow-ups and a model answer",
                      "Check the brief doesn't give the questions away", "Write files to your workspace"]


class GenerationError(Exception):
    pass


@dataclass
class Spec:
    kind: str = "coding"
    language: str = "Python"
    topics: list[str] = field(default_factory=list)
    custom_topic: str = ""
    difficulty: str = "medium"
    minutes: int = 45
    focus: str = ""                      # e.g. the scorecard's next_focus, for "practise this gap"
    gaps: list[str] = field(default_factory=list)   # recurring gap tags from past sessions
    avoid_titles: list[str] = field(default_factory=list)
    round: str = ""                      # a catalogue round id (formats/catalog.json); sets kind when given
    field_id: str = ""                   # a catalogue field id, e.g. "ml" or "security"
    role: str = ""                       # the candidate's own words for the role, for "Any other role"
    project: str = ""                    # project rounds: a local folder or a public Git link
    project_part: str = ""               # project rounds: the part the candidate says they built
    mode: str = "practice"               # "real": short prompt, hidden details, a clock that ends the round
    run_code: bool = False               # real mode only: may the candidate run their code?


def resolve(spec: Spec) -> Spec:
    """Fill in the format kind from the round, and check the round can be generated with this language."""
    if not spec.round:
        spec.round = default_round_for_kind(spec.kind)
    r = round_info(spec.round)
    if r is None:
        raise GenerationError(f"Unknown round '{spec.round}'")
    if r.get("soon") or not r.get("kind"):
        raise GenerationError(f"'{r['label']}' rounds aren't available yet")
    spec.kind = r["kind"]
    if spec.round not in realistic.REAL_ROUNDS:
        spec.mode = "practice"
    if spec.kind not in CONVERSATION:
        allowed = r.get("languages") or (get_field(spec.field_id) or {}).get("languages")
        if allowed and spec.language not in allowed:
            spec.language = allowed[0]
    return spec


def round_label(spec: Spec) -> str:
    r = round_info(spec.round)
    return r["label"] if r else get_format(spec.kind).label


def field_context(spec: Spec) -> str:
    """One line telling the model which field (and role) the candidate is practising for."""
    f = get_field(spec.field_id)
    role = spec.role.strip()
    if f is None or (f["id"] == "swe" and not role):
        return ""
    if f["id"] == "other":
        return f"The candidate is practising for this role: {role or 'a technical role'}. Set everything in that role's domain."
    return (f"The candidate is practising for a {f['name']} interview" + (f" ({role})" if role else "")
            + ". Set everything in that field's domain, the way interviews for it really go.")


@dataclass
class Generated:
    id: str
    challenge: Challenge
    summary: str
    files: list[str]
    attempts: int
    spec: Spec
    project: dict | None = None          # project rounds: name, file and line counts, "what I understood"

    def preview(self) -> dict:
        conv = self.spec.kind in CONVERSATION
        f = get_field(self.spec.field_id)
        where = (self.spec.role.strip() if f and f["id"] == "other" else f["name"]) if f and f["id"] != "swe" else ""
        tags = [round_label(self.spec), *([where] if where else []), *self.spec.topics,
                *([self.spec.custom_topic] if self.spec.custom_topic else []),
                *([] if conv else [self.spec.language]), self.spec.difficulty.capitalize()]
        real = self.challenge.real
        return {"id": self.id, "title": self.challenge.title, "mode": self.spec.mode,
                "runCode": bool(real and real["run_code"]),
                # A real interview's summary would describe the problem before the interviewer does.
                "summary": "" if real else self.summary, "files": self.files,
                "folder": str(self.challenge.folder), "kind": self.spec.kind, "round": self.spec.round,
                "conversation": conv, "language": None if conv else self.spec.language,
                "minutes": self.spec.minutes, "tags": tags, "hiddenTests": len(self.challenge.hidden_tests or []),
                **({"project": self.project} if self.project else {})}


# ---- toolchains -----------------------------------------------------------------

def _node_version() -> tuple[int, int] | None:
    try:
        out = subprocess.run(["node", "--version"], capture_output=True, text=True, timeout=10,
                             stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.match(r"v(\d+)\.(\d+)", out.strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


def _has_cxx_compiler() -> bool:
    if any(shutil.which(c) for c in ("c++", "g++", "clang++", "cl")):
        return True
    if os.name == "nt":
        # Visual Studio isn't on PATH outside a developer prompt, but CMake finds it through vswhere.
        base = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
        return Path(base, "Microsoft Visual Studio", "Installer", "vswhere.exe").exists()
    return False


def available_languages() -> list[dict]:
    """Which languages can run tests on this machine. The setup screen greys out the rest."""
    out = []
    for name, info in LANGUAGES.items():
        missing = [t for t in info["needs"] if shutil.which(t) is None]
        if info.get("needs_cxx") and not _has_cxx_compiler():
            missing.append("a C++ compiler (Xcode Command Line Tools, Visual Studio Build Tools, GCC or Clang)")
        reason = f"needs {', '.join(missing)} on your PATH" if missing else ""
        if not missing and "min_node" in info:
            v = _node_version()
            need = info["min_node"]
            if v is None or v < need:
                reason = f"needs Node {need[0]}.{need[1]} or newer"
        out.append({"name": name, "available": not reason, "reason": reason})
    return out


# ---- the draft --------------------------------------------------------------------

def build_prompt(spec: Spec) -> str:
    lang = LANGUAGES[spec.language]
    real = spec.mode == "real"
    fmt = realistic.get_real(spec.kind, spec.minutes) if real else get_format(spec.kind, spec.minutes)
    topics = ", ".join([*spec.topics, *([spec.custom_topic] if spec.custom_topic else [])]) or "any topic that suits the type"
    lines = [
        f"Challenge type: {KIND_BRIEF[spec.kind]}",
        f"Topics: {topics}.",
        f"Difficulty: {DIFFICULTY.get(spec.difficulty, DIFFICULTY['medium'])}",
        f"Length: a {spec.minutes}-minute interview with these stages: "
        + "; ".join(f"{s.name} {s.budget_s // 60} min" for s in fmt.stages)
        + ". Size the work so a strong candidate finishes comfortably.",
    ]
    extra = (round_info(spec.round) or {}).get("brief")
    if extra:
        lines.append(extra)
    ctx = field_context(spec)
    if ctx:
        lines.append(ctx)
    lines.append(STATEMENT_LAYOUT[spec.kind])
    if spec.kind != "review":
        lines.append(f"Language: {spec.language}. {lang['how']} Tests run with: {lang['test_command']}")
        lines.append("Write 5 to 12 focused test cases, including edge cases. The statement's worked examples are "
                     "among them, with the same inputs and expected outputs.")
        lines.append(hidden.brief(spec.language))
        if real:
            lines.append(realistic.GENERATOR_BRIEF)
    else:
        lines.append(f"Language of the code in the diff: {spec.language}.")
    if spec.focus:
        lines.append(f"The candidate wants to practise this: {spec.focus.rstrip('. ')}. Make the challenge exercise it.")
    if spec.gaps:
        lines.append("The candidate's recurring weak spots (design so these come up naturally): " + ", ".join(spec.gaps))
    if spec.avoid_titles:
        lines.append("Make it clearly different from these earlier challenges: " + "; ".join(spec.avoid_titles))
    return "\n".join(lines)


def _safe_rel(path: str) -> str:
    p = PurePosixPath(path.replace("\\", "/"))
    if p.is_absolute() or not p.parts or any(part in ("..", "") for part in p.parts) or ":" in p.parts[0]:
        raise ValueError(f"unsafe path '{path}'")
    return str(p)


def _is_test_file(rel: str) -> bool:
    name = PurePosixPath(rel).name.lower()
    return "test" in name or "/test/" in f"/{rel.lower()}" or rel.lower().startswith(("tests/", "src/test/"))


_REL_IMPORT = re.compile(r"""(?:from|import)\s*['"](\.{1,2}/[^'"]+)['"]""")


def layout_errors(language: str, starter: dict, solution: dict) -> list[str]:
    """Catch, before running anything, the layout mistakes that stop a language's tests from even starting."""
    files = {**starter, **solution}
    paths = [p.replace("\\", "/") for p in files]
    errs: list[str] = []
    if language == "Python":
        if not any(re.fullmatch(r"test_[^/]+\.py", p) for p in paths):
            errs.append("Python tests must be test_*.py files at the top level of the folder (not in a subfolder)")
    elif language in ("JavaScript", "TypeScript"):
        ext = "ts" if language == "TypeScript" else "js"
        if not any(re.fullmatch(rf"test/[^/]+\.test\.(c|m)?{ext}", p) for p in paths):
            errs.append(f"{language} tests must be test/*.test.{ext} files")
        for p, src in files.items():
            if not isinstance(src, str) or not re.search(r"\.(c|m)?[jt]s$", p):
                continue
            for spec_ in _REL_IMPORT.findall(src):
                if not re.search(r"\.(c|m)?[jt]s$", spec_):
                    errs.append(f"{p}: relative import '{spec_}' needs its file extension ('{spec_}.{ext}')")
            if language == "TypeScript":
                if re.search(r"^\s*(export\s+)?(const\s+)?enum\s", src, re.M):
                    errs.append(f"{p}: 'enum' isn't supported by Node's type stripping; use a union of string literals")
                if re.search(r"^\s*(export\s+)?namespace\s", src, re.M):
                    errs.append(f"{p}: 'namespace' isn't supported by Node's type stripping")
                if re.search(r"constructor\s*\([^)]*\b(private|public|protected|readonly)\s+\w", src):
                    errs.append(f"{p}: constructor parameter properties aren't supported by Node's type stripping; "
                                "declare the field and assign it in the constructor")
    elif language == "Go":
        if any(p.endswith(".go") and "/" in p for p in paths):
            errs.append("Go files must all be at the top level of the folder, in package challenge")
        if not any(p.endswith("_test.go") for p in paths):
            errs.append("Go tests must be *_test.go files")
    elif language == "Rust":
        if "src/lib.rs" not in files:
            errs.append("Rust code must be in src/lib.rs")
        if not any(re.fullmatch(r"tests/[^/]+\.rs", p) for p in paths):
            errs.append("Rust tests must be integration tests in tests/*.rs")
        if any(p.startswith("src/") and isinstance(c, str) and "#[cfg(test)]" in c for p, c in files.items()):
            errs.append("Rust: don't put #[cfg(test)] tests in src/; put every test in tests/*.rs")
    elif language == "Java":
        if not any(re.fullmatch(r"src/test/java/.+Test\.java", p) for p in paths):
            errs.append("Java tests must be in src/test/java/challenge/ with class names ending in Test")
        if not any(p.startswith("src/main/java/") and p.endswith(".java") for p in paths):
            errs.append("Java code must be in src/main/java/challenge/")
    elif language == "C++":
        if not any(re.fullmatch(r"tests/[^/]+\.(cpp|cc)", p) for p in paths):
            errs.append("C++ tests must be .cpp files directly in tests/ (for example tests/test_cache.cpp)")
    return errs


# Names for a kind of bug. In a debugging question, any of these where the candidate can read it is the answer.
_BUG_NAMES = re.compile(
    r"\boff[-_ ]?by[-_ ]?(?:one|1)\b|\brace[-_ ]conditions?\b|\bdata race\b|\bdeadlock|\bmutable[-_ ]default|\bshared[-_ ]mutable"
    r"|\binteger[-_ ]overflow|\bmemory[-_ ]leak|\buse[-_ ]after[-_ ]free|\bfloating[-_ ]point (?:error|rounding|precision)"
    r"|\b(?:wrong|incorrect|inverted|missing|flipped) (?:condition|comparison|operator|boundary check|bounds check|null check|lock)\b"
    r"|\bstale (?:cache|closure)\b|\bshallow copy\b", re.I)


def spoiler_errors(draft: dict) -> list[str]:
    """A debugging question must not name its own bug in anything the candidate reads."""
    shown = {"the title": draft.get("title"), "the summary": draft.get("summary"), "the statement": draft.get("statement")}
    for path, content in (draft.get("starter_files") or {}).items():
        shown[f"'{path}'"] = f"{path}\n{content}"
    errs = []
    for where, text in shown.items():
        # test_off_by_one: "_" is a word character, so split names into words first.
        m = _BUG_NAMES.search(text.replace("_", " ")) if isinstance(text, str) else None
        if m:
            errs.append(f"{where} gives the bug away (\"{m.group(0)}\"): describe only what goes wrong, never the cause")
    return errs


def check_shape(draft: dict, spec: Spec) -> list[str]:
    errors = statement_errors(spec.kind, draft.get("statement"))
    for key in ("title", "summary", "statement"):
        if not isinstance(draft.get(key), str) or not draft[key].strip():
            errors.append(f"'{key}' must be a non-empty string")
    starter, solution = draft.get("starter_files"), draft.get("solution_files") or {}
    if not isinstance(starter, dict) or not starter:
        return errors + ["'starter_files' must be a non-empty object of path -> content"]
    if not isinstance(solution, dict):
        return errors + ["'solution_files' must be an object of path -> content"]
    if len(starter) + len(solution) > MAX_FILES * 2 or len(starter) > MAX_FILES:
        errors.append(f"too many files (at most {MAX_FILES} starter files)")
    for group in (starter, solution):
        for path, content in group.items():
            try:
                _safe_rel(path)
            except ValueError as e:
                errors.append(str(e))
            if not isinstance(content, str):
                errors.append(f"content of '{path}' must be a string")
            elif len(content) > MAX_FILE_CHARS:
                errors.append(f"'{path}' is too long")
    if spec.kind == "review":
        for need in ("PR.diff", "CONTEXT.md"):
            if need not in starter:
                errors.append(f"code review needs '{need}' in starter_files")
        if not isinstance(draft.get("issues"), list) or len(draft["issues"]) < 3:
            errors.append("code review needs at least 3 planted 'issues'")
    else:
        if not solution:
            errors.append("'solution_files' is empty: include the files the reference solution changes")
        if not any(_is_test_file(p) for p in starter):
            errors.append("no test files in starter_files")
        errors += layout_errors(spec.language, starter, solution)
        for p in solution:
            if _is_test_file(p) and starter.get(p) != solution[p]:
                errors.append(f"solution_files changes the test file '{p}': the solution must pass the same tests")
        errors += hidden.shape_errors(draft, spec.language)
        if spec.kind == "debugging":
            errors += spoiler_errors(draft)
        if spec.mode == "real":
            errors += realistic.real_errors(draft)
        taken = {hidden.path_for(spec.language, n) for n in range(1, hidden.MAX_HIDDEN + 1)}
        for p in [*starter, *solution]:
            if p.replace("\\", "/") in taken:
                errors.append(f"'{p}' is where the tool saves a hidden test: put hidden tests in 'hidden_tests' only, "
                              "and give visible files other names")
    return errors


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        dest = root / _safe_rel(rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")


_BUILD_ERROR = re.compile(
    r"(\berror\b|fatal error|undefined reference|Undefined symbols|ld: |LNK\d{4}|CMake Error|No tests were found"
    r"|SyntaxError|ModuleNotFoundError|ImportError|Cannot find module|cannot find symbol|could not compile)", re.I)


def key_errors(output: str, limit: int = 20) -> list[str]:
    """The lines of a build or test log that say what broke, so they survive any trimming."""
    lines = [ln.rstrip() for ln in output.splitlines() if _BUILD_ERROR.search(ln)]
    seen, out = set(), []
    for ln in lines:
        if ln not in seen:
            seen.add(ln)
            out.append(ln[:300])
    return out[:limit]


def _did_not_run(output: str, language: str) -> str:
    if "No tests were found" in output:
        what = "The build worked but no tests were registered, so nothing ran."
    elif language == "C++":
        what = "The starter code did not compile or link, so no tests ran."
    else:
        what = "The tests did not run on the starter code (build or import error?)."
    errs = key_errors(output)
    return (what + " The starter must build and run, with stubs that make the tests fail on their checks."
            + ("\nErrors:\n" + "\n".join(errs) if errs else "")
            + "\nEnd of the output:\n" + output[-2000:])


def apply_scaffold(draft: dict, language: str) -> None:
    """Swap in the build files the tool owns for this language, whatever the model wrote."""
    scaffold = LANGUAGES.get(language, {}).get("scaffold") or {}
    if not scaffold or not isinstance(draft.get("starter_files"), dict):
        return
    draft["starter_files"].update(scaffold)
    if isinstance(draft.get("solution_files"), dict):
        for rel in scaffold:
            draft["solution_files"].pop(rel, None)


def validate_with_tests(draft: dict, spec: Spec, progress: ProgressFn, timeout_s: int = 300) -> list[str]:
    """Run the tests on the starter (must fail) and on the reference (must pass), in a throwaway folder."""
    cmd = LANGUAGES[spec.language]["test_command"]
    # ignore_cleanup_errors: on Windows a just-exited test program can keep a file locked for a moment.
    with tempfile.TemporaryDirectory(prefix="mi-gen-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        _write(root, draft["starter_files"])
        progress(1, "active", "")
        before = run_tests(root, cmd, timeout_s)
        if before.ok:
            return ["The tests PASS on the starter code, so there is nothing to do. Stubs must not solve the task, "
                    "and the tests must check the required behaviour."]
        if before.passed + before.failed == 0:
            return [_did_not_run(before.output_tail, spec.language)]
        progress(1, "done", "")
        progress(2, "active", "")
        # Start the reference from a clean build: macOS make compares times to the second, so a solution
        # written in the same second as the starter's build would reuse the starter's compiled objects.
        shutil.rmtree(root / "build", ignore_errors=True)
        _write(root, draft["solution_files"])
        after = run_tests(root, cmd, timeout_s)
        if not after.ok:
            errs = key_errors(after.output_tail)
            return ["The tests FAIL with the reference solution applied. Fix the solution or the tests so the "
                    "solution passes every test." + ("\nErrors:\n" + "\n".join(errs) if errs else "")
                    + "\nEnd of the output:\n" + after.output_tail[-2500:]]
        progress(2, "done", "")
        progress(3, "active", "")
        problems = check_hidden(draft, spec, root, timeout_s)
        if problems:
            return problems
        progress(3, "done", "")
    return []


def check_hidden(draft: dict, spec: Spec, solved: Path, timeout_s: int = 300) -> list[str]:
    """The hidden tests must pass on the reference solution and must not all pass on the starter code."""
    tests = hidden.normalise(draft, spec.language)
    if not tests:
        return []
    cmd = LANGUAGES[spec.language]["test_command"]
    scaffold = LANGUAGES[spec.language].get("scaffold") or {}
    on_ref = hidden.run_together(solved, tests, spec.language, cmd, scaffold, timeout_s)
    if not on_ref.ok:
        errs = key_errors(on_ref.output_tail)
        return ["The hidden tests FAIL with the reference solution applied (they run on their own, without the visible "
                "test files). Fix the hidden tests or the solution so the solution passes every hidden test."
                + ("\nErrors:\n" + "\n".join(errs) if errs else "") + "\nEnd of the output:\n" + on_ref.output_tail[-2500:]]
    with tempfile.TemporaryDirectory(prefix="mi-gen-", ignore_cleanup_errors=True) as tmp:
        start = Path(tmp)
        _write(start, draft["starter_files"])
        on_starter = hidden.run_together(start, tests, spec.language, cmd, scaffold, timeout_s)
    if on_starter.ok:
        return ["The hidden tests PASS on the starter code, so they don't check anything the candidate has to build. "
                "Each hidden test must check required behaviour that the stubs don't have."]
    return []


def answer_key(starter: dict[str, str], solution: dict[str, str], issues: list[str] | None) -> str:
    if issues:
        return "Planted issues the candidate should find:\n" + "\n".join(f"+ {i}" for i in issues)
    chunks = []
    for rel in sorted(solution):
        chunks.append("".join(difflib.unified_diff(
            starter.get(rel, "").splitlines(keepends=True), solution[rel].splitlines(keepends=True),
            fromfile=f"a/{rel}", tofile=f"b/{rel}")))
    return "\n".join(c for c in chunks if c)


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48] or "challenge"


def _failure_message(spec: Spec, problems: list[str], data_dir: Path) -> str:
    """A short message for the panel, with the full story in a log file."""
    log = data_dir / "generated" / "last-failure.log"
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(f"{spec.language} {spec.kind} challenge, {MAX_ATTEMPTS} attempts.\n\n" + "\n\n".join(problems),
                       encoding="utf-8")
        where = f" Full log: {log}"
    except OSError:
        where = ""
    first = problems[0].split("\n", 1)[0] if problems else "unknown problem"
    rest = "\n".join(problems).split("\n", 1)[1] if "\n" in "\n".join(problems) else ""
    errs = key_errors(rest, limit=3)
    detail = (" First error: " + " | ".join(e.strip() for e in errs)) if errs else ""
    if spec.kind == "project":
        return f"Couldn't prepare questions about this project this time. {first}. Please try again.{where}"
    if spec.kind in CONVERSATION:
        return f"Couldn't build a good question plan this time. {first}. Try again, or pick other topics.{where}"
    return f"Couldn't produce a working {spec.language} challenge this time. Please try again. {first}{detail[:500]}{where}"


def generate(llm: LLMClient, spec: Spec, workspace_root: Path, data_dir: Path,
             progress: ProgressFn = lambda *_: None) -> Generated:
    resolve(spec)
    conv = spec.kind in CONVERSATION
    if not conv and spec.kind not in KIND_BRIEF:
        raise GenerationError(f"Unknown challenge type '{spec.kind}'")
    if not conv and spec.language not in LANGUAGES:
        raise GenerationError(f"Unsupported language '{spec.language}'")

    reader = None
    if spec.kind == "project":
        try:
            root, name = resolve_source(spec.project, data_dir)
            reader = ProjectReader(root, name)
            first = build_project_prompt(spec, reader.digest())
        except ProjectError as e:
            raise GenerationError(str(e)) from None
        system = PROJECT_SYSTEM
        # The round's own files (brief, notes) never go into the candidate's project: it must stay untouched.
        workspace_root = data_dir / "workspaces"
    else:
        system = CONVERSATION_SYSTEM if conv else SYSTEM
        first = build_conversation_prompt(spec) if conv else build_prompt(spec)
    history: list = [UserMsg(first)]
    draft: dict = {}
    problems: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        progress(0, "active", "")
        reply = llm.complete(system, history, None)
        try:
            draft = extract_json(reply.text)
            if reader:
                problems = check_project_plan(draft, spec, reader)
            elif conv:
                problems = check_plan(draft, spec)
            else:
                if isinstance(draft.get("statement"), str):
                    draft["statement"] = tidy_statement(draft["statement"])
                apply_scaffold(draft, spec.language)
                problems = check_shape(draft, spec)
        except (ValueError, json.JSONDecodeError, AttributeError) as e:
            problems = [f"not a valid JSON object: {e}"]
        if not problems:
            progress(0, "done", draft["title"])
            if conv:
                progress(1, "done", "")
                progress(2, "done", "")
            elif get_format(spec.kind).uses_tests:
                problems = validate_with_tests(draft, spec, progress)
        if not problems:
            break
        history += [AssistantMsg(reply.text),
                    UserMsg("That challenge failed its checks:\n- " + "\n- ".join(problems)
                            + "\nReturn the complete corrected JSON object only.")]
    else:
        raise GenerationError(_failure_message(spec, problems, data_dir))

    write_step = len(CONVERSATION_STEPS if conv else STEPS) - 1
    progress(write_step, "active", "")
    gid = uuid.uuid4().hex[:8]
    slug = _slug(draft["title"])
    folder = workspace_root / "mock-interviews" / f"{date.today().isoformat()}-{slug}"
    if folder.exists():
        folder = folder.with_name(f"{folder.name}-{gid}")
    if conv:
        starter = {"PROBLEM.md": draft["statement"], "notes.md": NOTES_TEMPLATE}
    else:
        starter = {_safe_rel(k): v for k, v in draft["starter_files"].items()}
    starter["PROBLEM.md"] = draft["statement"]  # the checked statement always wins over a model-written PROBLEM.md
    real = spec.mode == "real"
    if real:
        # No tests, and no problem page yet: the session writes PROBLEM.md when the coding part starts.
        scaffold = LANGUAGES[spec.language].get("scaffold") or {}
        starter = {k: v for k, v in starter.items() if k != "PROBLEM.md" and (k in scaffold or not _is_test_file(k))}
    _write(folder, starter)
    solution = {_safe_rel(k): v for k, v in (draft.get("solution_files") or {}).items()}
    issues = draft.get("issues") if spec.kind == "review" else None

    # The reference lives outside the workspace, with the spec, so a session can be traced back to how it was made.
    ref_dir = data_dir / "generated" / f"{folder.name}"
    ref_dir.mkdir(parents=True, exist_ok=True)  # a code review has no reference files, but still gets challenge.json
    _write(ref_dir / "reference", solution)
    hidden_tests = hidden.normalise(draft, spec.language) if get_format(spec.kind).uses_tests else []
    _write(ref_dir / "hidden", {t["path"]: t["code"] for t in hidden_tests})
    (ref_dir / "challenge.json").write_text(
        json.dumps({"spec": spec.__dict__, "draft": draft, "attempts": attempt}, indent=1), encoding="utf-8")

    challenge = Challenge(
        repo_root=folder, folder=folder, title=draft["title"].strip(), statement=draft["statement"][:6000],
        answer_diff=(plan_key(draft["questions"]) if conv else answer_key(starter, solution, issues)) or None,
        kind=spec.kind,
        test_command=None if spec.kind == "review" or conv else LANGUAGES[spec.language]["test_command"],
        language=None if conv else spec.language, hidden_tests=hidden_tests or None,
        project_root=reader.root if reader else None, project_name=reader.name if reader else None,
        real=realistic.from_draft(draft, spec.run_code) if real else None,
    )
    progress(write_step, "done", str(folder))
    project = None
    if reader:
        project = {**reader.stats(), "root": str(reader.root), "understood": understood_section(draft["statement"])}
    return Generated(gid, challenge, draft["summary"].strip(), sorted(starter), attempt, spec, project)


def understood_section(statement: str) -> str:
    """The '## What I understood' part of a project round's brief, shown on the preview for the candidate to correct."""
    m = re.search(r"^##\s*What I understood\s*$(.*?)(?=^##\s|\Z)", statement, re.M | re.S | re.I)
    return m.group(1).strip() if m else ""
