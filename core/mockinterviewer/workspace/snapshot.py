"""Snapshot the challenge at session start, so the agent can see exactly what you changed.

A unified diff of "start vs now" is the single most useful thing to show an
interviewer agent: it's compact, it's what a human interviewer would look at,
and it doesn't depend on git state.
"""
from __future__ import annotations

import difflib

from .sandbox import Sandbox


class Snapshot:
    def __init__(self, sandbox: Sandbox):
        self.sandbox = sandbox
        self.files = {rel: sandbox.read(rel) for rel in sandbox.list_files()}

    @classmethod
    def of(cls, sandbox: Sandbox, files: dict[str, str]) -> "Snapshot":
        """Compare another folder (a kept copy of the code) with the same starting files."""
        s = cls.__new__(cls)
        s.sandbox, s.files = sandbox, files
        return s

    def diff(self, max_chars: int = 12_000) -> str:
        current = {rel: self.sandbox.read(rel) for rel in self.sandbox.list_files()}
        chunks = []
        for rel in sorted(set(self.files) | set(current)):
            before, after = self.files.get(rel, ""), current.get(rel, "")
            if before != after:
                chunks.append("".join(difflib.unified_diff(
                    before.splitlines(keepends=True), after.splitlines(keepends=True),
                    fromfile=f"a/{rel}", tofile=f"b/{rel}",
                )))
        text = "\n".join(chunks) or "(no changes yet)"
        return text if len(text) <= max_chars else text[:max_chars] + "\n... (diff truncated)"

    def changed_chars(self) -> int:
        """Rough size of the change, used as a progress signal."""
        d = self.diff(max_chars=10**9)
        return sum(len(l) - 1 for l in d.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---")))
