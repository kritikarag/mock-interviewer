"""Bug hunt content: today's challenge from your bug-hunt-practice repo.

Layout assumed: practice folders on the main branch, fixes on an
`answer-key` branch. The answer key is taken as `git diff HEAD..answer-key`
for the challenge folder, which works whatever the folder contains.

The interviewer can read the answer key (to calibrate hints and check your
fix), but the spoiler guard (guards.py) stops it from pasting it to you.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

PROBLEM_FILES = ["PROBLEM.md", "README.md", "problem.md", "readme.md", "CHALLENGE.md", "challenge.md", "BUG.md"]


@dataclass
class Challenge:
    repo_root: Path
    folder: Path
    title: str
    statement: str
    answer_diff: str | None  # None when there's no answer-key branch
    kind: str = "debugging"   # which interview format runs it (see formats/)
    test_command: str | None = None
    language: str | None = None
    hidden_tests: list[dict] | None = None  # generated questions only: see content/hidden.py
    project_root: Path | None = None        # project rounds: the candidate's own project (read-only)
    project_name: str | None = None
    real: dict | None = None  # real interview mode: prompt, details, follow_up, run_code (formats/realistic.py)


def _git(repo: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=20,
                           stdin=subprocess.DEVNULL)
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def list_challenges(repo_root: Path) -> list[Path]:
    """Top-level challenge folders, newest first (by last commit, falling back to mtime)."""
    dirs = [p for p in repo_root.iterdir() if p.is_dir() and not p.name.startswith(".")]

    def last_touched(p: Path) -> float:
        ts = _git(repo_root, "log", "-1", "--format=%ct", "--", p.name)
        return float(ts.strip()) if ts and ts.strip() else p.stat().st_mtime

    return sorted(dirs, key=last_touched, reverse=True)


def load_challenge(repo_root: Path, folder: Path, answer_branch: str = "answer-key") -> Challenge:
    statement = ""
    for name in PROBLEM_FILES:
        f = folder / name
        if f.is_file():
            statement = f.read_text(encoding="utf-8", errors="replace")
            break
    if not statement:
        statement = "(No problem statement file found. Read the code and the failing tests to work out the bug.)"

    rel = folder.resolve().relative_to(repo_root.resolve())
    answer = _git(repo_root, "diff", f"HEAD..{answer_branch}", "--", str(rel))
    return Challenge(
        repo_root=repo_root,
        folder=folder,
        title=folder.name,
        statement=statement[:6000],
        answer_diff=answer.strip() if answer and answer.strip() else None,
    )
