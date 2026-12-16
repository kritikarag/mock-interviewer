"""Run the challenge's tests and turn the output into signals.

The struggle detector needs two things from a test run: how many tests passed,
and a *signature* of the first failure that stays the same when nothing
meaningful changed. Raw output can't be compared directly because line numbers,
addresses, timings and temp paths change every run, so we normalise them away.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

OUTPUT_TAIL = 4000


@dataclass
class TestRun:
    command: str
    exit_code: int
    passed: int
    failed: int
    output_tail: str
    failure_signature: str | None

    @property
    def ok(self) -> bool:
        return self.exit_code == 0

    def summary(self) -> str:
        status = "all passing" if self.ok else f"{self.failed or 'some'} failing"
        return f"{self.passed} passed, {status} (exit {self.exit_code})"


def detect_command(folder: Path) -> str | None:
    if (folder / "Makefile").exists() and re.search(r"^test:", (folder / "Makefile").read_text(), re.M):
        return "make test"
    if (folder / "package.json").exists():
        return "npm test --silent"
    if any(folder.rglob("test_*.py")) or any(folder.rglob("*_test.py")):
        return "python -m pytest -q"
    if (folder / "CMakeLists.txt").exists():
        return "cmake -S . -B build -DCMAKE_BUILD_TYPE=Debug && cmake --build build && ctest --test-dir build --output-on-failure"
    return None


_NOISE = [
    (re.compile(r"0x[0-9a-fA-F]+"), "0xADDR"),
    (re.compile(r"line \d+"), "line N"),
    (re.compile(r":\d+(:\d+)?"), ":N"),
    (re.compile(r"\d+(\.\d+)?\s*(ms|s|sec|seconds)\b"), "T"),
    (re.compile(r"/tmp/\S+"), "/tmp/X"),
    (re.compile(r"\s+"), " "),
]

_FAIL_LINE = re.compile(r"(Error|Exception|FAIL|FAILED|Assertion|assert|panic|Segmentation fault|expected)", re.I)


def failure_signature(output: str) -> str | None:
    for line in output.splitlines():
        if _FAIL_LINE.search(line):
            sig = line.strip()
            for pattern, repl in _NOISE:
                sig = pattern.sub(repl, sig)
            return sig[:200]
    return None


_COUNTS = [
    # pytest: "3 passed, 1 failed"
    (re.compile(r"(\d+) passed"), re.compile(r"(\d+) failed")),
    # jest: "Tests: 1 failed, 3 passed"
    (re.compile(r"Tests:.*?(\d+) passed"), re.compile(r"Tests:.*?(\d+) failed")),
    # ctest: "75% tests passed, 1 tests failed out of 4"
    (re.compile(r"tests passed, \d+ tests failed out of (\d+)"), re.compile(r"(\d+) tests failed")),
]


def _counts(output: str) -> tuple[int, int]:
    for p_re, f_re in _COUNTS:
        p, f = p_re.search(output), f_re.search(output)
        if p or f:
            passed = int(p.group(1)) if p else 0
            failed = int(f.group(1)) if f else 0
            if "out of" in p_re.pattern and p:  # ctest reports the total
                passed = passed - failed
            return passed, failed
    return 0, 0


def run_tests(folder: Path, command: str | None, timeout_s: int = 120) -> TestRun:
    cmd = command or detect_command(folder)
    if not cmd:
        return TestRun("", 2, 0, 0, "No test command found. Set one in the settings.", "no test command")
    try:
        proc = subprocess.run(cmd, shell=True, cwd=folder, capture_output=True, text=True, timeout=timeout_s)
        out = (proc.stdout + "\n" + proc.stderr).strip()
        code = proc.returncode
    except subprocess.TimeoutExpired:
        out, code = f"Tests timed out after {timeout_s}s (infinite loop or deadlock?)", 124
    passed, failed = _counts(out)
    sig = None if code == 0 else (failure_signature(out) or f"exit code {code}")
    return TestRun(cmd, code, passed, failed, out[-OUTPUT_TAIL:], sig)

