"""The catalogue of interview types: fields (ML, security...), the rounds each one offers, and which workspace a round
opens. Data only, in catalog.json, so the VS Code panel can read the same file without starting Python.

A round maps to a format (formats/<kind>.py: stages, rubric, interviewer brief) plus an optional extra brief for the
question generator. Rounds marked "soon" need a workspace that isn't built yet; they're listed but can't be picked.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

PATH = Path(__file__).with_name("catalog.json")


@lru_cache(maxsize=1)
def catalog() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def field(field_id: str | None) -> dict | None:
    return next((f for f in catalog()["fields"] if f["id"] == field_id), None)


def round_info(round_id: str | None) -> dict | None:
    r = catalog()["rounds"].get(round_id or "")
    return {"id": round_id, **r} if r else None


def default_round_for_kind(kind: str) -> str:
    """Older callers (the terminal CLI, the website) send a format kind instead of a round."""
    return kind if kind in catalog()["rounds"] else "coding"
