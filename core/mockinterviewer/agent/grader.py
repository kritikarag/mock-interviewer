"""The grader: a separate model call with structured output.

Three AI engineering ideas live here:

1. Separation. The interviewer steered the conversation, so it shouldn't
   grade it. A fresh call that only sees the evidence is less biased.
2. Structured output. We ask for JSON, then VALIDATE it in code (every rubric
   dimension present, scores 1-4, evidence non-empty). Never trust the shape.
3. Repair loop. If validation fails, send the errors back once and ask for a
   corrected object. Most malformed outputs are fixed in one retry.
"""
from __future__ import annotations

import json
import re

from ..llm.base import AssistantMsg, LLMClient, UserMsg
from .prompts import GRADER_SYSTEM


class GradingError(Exception):
    pass


def extract_json(text: str) -> dict:
    """Models wrap JSON in prose or ``` fences despite instructions. Pull out the object."""
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    raw = fenced.group(1) if fenced else text[text.find("{"): text.rfind("}") + 1]
    if not raw:
        raise ValueError("no JSON object found")
    return json.loads(raw)


def validate(card: dict, rubric: dict[str, str]) -> list[str]:
    errors = []
    scores = card.get("scores")
    if not isinstance(scores, dict):
        return ["'scores' must be an object"]
    for dim in rubric:
        s = scores.get(dim)
        if not isinstance(s, dict):
            errors.append(f"missing dimension '{dim}'")
            continue
        if not isinstance(s.get("score"), int) or not 1 <= s["score"] <= 4:
            errors.append(f"'{dim}.score' must be an integer 1-4")
        if not str(s.get("evidence", "")).strip():
            errors.append(f"'{dim}.evidence' is empty")
    if not isinstance(card.get("overall"), int) or not 1 <= card["overall"] <= 4:
        errors.append("'overall' must be an integer 1-4")
    if not isinstance(card.get("gaps"), list):
        errors.append("'gaps' must be a list")
    return errors


def grade(llm: LLMClient, evidence: dict, rubric: dict[str, str], max_attempts: int = 2, notes: str = "") -> dict:
    prompt = (
        "Rubric (dimension: what a 4 looks like):\n"
        + "\n".join(f"- {k}: {v}" for k, v in rubric.items())
        + "\n\nSession evidence:\n" + json.dumps(evidence, indent=1)[:60_000]
    )
    history = [UserMsg(prompt)]
    last_problem = ""
    for _ in range(max_attempts):
        reply = llm.complete(GRADER_SYSTEM + (f"\n\n{notes}" if notes else ""), history, None)
        try:
            card = extract_json(reply.text)
            errors = validate(card, rubric)
        except (ValueError, json.JSONDecodeError) as e:
            errors = [f"not valid JSON: {e}"]
        if not errors:
            return card
        last_problem = "; ".join(errors)
        history += [AssistantMsg(reply.text),
                    UserMsg(f"That output failed validation: {last_problem}. Return the corrected JSON object only.")]
    raise GradingError(f"The scorecard came back in the wrong shape: {last_problem}")


def to_markdown(card: dict, meta: dict) -> str:
    lines = [
        f"# {meta['title']} · {meta['date']}",
        "",
        f"Format: {meta['format']} · Model: {meta['model']} · Total: {meta['total']}"
        + ("" if card.get("real") else f" · Hints: {meta['hints']}"),
        "",
        f"**{card['decision']}.** {card.get('verdict', '')}" if card.get("decision")
        else f"**Overall {card['overall']}/4.** {card.get('verdict', '')}",
        "",
        "| Dimension | Score | Evidence |",
        "| --- | --- | --- |",
    ]
    for dim, s in card["scores"].items():
        lines.append(f"| {dim} | {s['score']} | {str(s['evidence']).replace('|', '/')} |")
    real = card.get("real")
    if real:
        asked = sum(d["asked"] for d in real["details"])
        lines += ["", f"## You asked about {asked} of {len(real['details'])} hidden details", "",
                  "The problem left these out on purpose. Asking about them is part of the interview.", ""]
        lines += [f"- **{'Asked' if d['asked'] else 'Missed'}: {d['name']}.** {d['answer']} {d['why']}" for d in real["details"]]
        lines += ["", "You reached the follow-up part." if real["follow_up"] else "You didn't get to the follow-up part.",
                  f"Nudges from the interviewer: {real['nudges']}. Breaks: {real['breaks']} (not counted against you). "
                  + ("The clock ended the round." if real["ended_by_clock"] else "You ended the round before time ran out.")]
    hidden = card.get("hidden_tests")
    if hidden and hidden.get("total"):
        lines += ["", f"## Hidden tests: {hidden['passed']} of {hidden['total']} passed", ""]
        if hidden.get("note"):
            lines += [hidden["note"], ""]
        for r in hidden["results"]:
            lines.append(f"- {'✓' if r['ok'] else '✗'} {r['what']}")
            if r.get("detail"):
                lines += ["", "  ```", *[f"  {ln}" for ln in r["detail"].splitlines()], "  ```"]
    if card.get("strengths"):
        lines += ["", "## Strengths", *[f"- {x}" for x in card["strengths"]]]
    if card.get("gaps"):
        lines += ["", "## Gaps", *[f"- **{g.get('tag')}**: {g.get('detail')} Fix: {g.get('fix')}" for g in card["gaps"]]]
    if card.get("next_focus"):
        lines += ["", f"**Next session:** {card['next_focus']}"]
    return "\n".join(lines) + "\n"
