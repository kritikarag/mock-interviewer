"""Real interview mode's "Run my code": run what the candidate wrote, without giving them any tests.

If they've written tests of their own, those run with the language's normal test command. If not, a script language
runs the file itself, so a few print lines are enough. A compiled language's starter is a library with no main, so
there the answer is where to put a test.
"""
from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

from .tests import TestRun, run_tests

_SCRIPTS = {"Python": ("*.py", sys.executable), "JavaScript": ("*.js", "node"), "TypeScript": ("*.ts", "node")}
_TESTS = {"Python": ["test_*.py"], "JavaScript": ["test/*.test.*"], "TypeScript": ["test/*.test.*"], "Go": ["*_test.go"],
          "Rust": ["tests/*.rs"], "Java": ["src/test/java/**/*Test.java"], "C++": ["tests/*.cpp", "tests/*.cc"]}
_WHERE = {"Go": "a file ending in _test.go", "Rust": "a file in tests/, such as tests/mine.rs",
          "Java": "a class ending in Test in src/test/java/challenge/", "C++": "a .cpp file in tests/ that includes check.h"}


def _quote(args: list[str]) -> str:
    return subprocess.list2cmdline(args) if os.name == "nt" else shlex.join(args)


def _newest_script(folder: Path, pattern: str) -> Path | None:
    """The file the candidate is most likely working in: the one changed last."""
    files = [p for p in folder.rglob(pattern) if not {"node_modules", "__pycache__", "test", "tests"} & set(p.relative_to(folder).parts)]
    return max(files, key=lambda p: (p.stat().st_mtime, p.as_posix()), default=None)


def run_candidate(folder: Path, language: str | None, test_command: str | None, timeout_s: int = 60) -> TestRun:
    lang = language or ""
    if any(any(folder.glob(g)) for g in _TESTS.get(lang, [])):
        run = run_tests(folder, test_command, timeout_s)
        return TestRun("your tests", run.exit_code, run.passed, run.failed, run.output_tail, run.failure_signature)
    if lang in _SCRIPTS:
        pattern, exe = _SCRIPTS[lang]
        script = _newest_script(folder, pattern)
        if script:
            rel = script.relative_to(folder).as_posix()
            run = run_tests(folder, _quote([exe, rel]), timeout_s)
            out = run.output_tail or "(It ran and printed nothing. Add a print to see a result.)"
            return TestRun(f"{Path(exe).stem if lang != 'Python' else 'python'} {rel}", run.exit_code, 0, 0, out, run.failure_signature)
    where = _WHERE.get(lang, "a test file")
    return TestRun("", 0, 0, 0, f"There's nothing to run yet. Write a small test in {where}, then run again.", None)
