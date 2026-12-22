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
    """Guess how to run the challenge's tests from the files in its folder."""
    if (folder / "Makefile").exists() and re.search(r"^test:", (folder / "Makefile").read_text(encoding="utf-8", errors="replace"), re.M):
        return "make test"
    if (folder / "package.json").exists():
        return "npm test --silent"
    if (folder / "go.mod").exists() or any(folder.glob("*_test.go")):
        return "go test -v ./..."  # -v prints one --- PASS/--- FAIL line per test, which we count
    if (folder / "Cargo.toml").exists():
        return "cargo test"
    if (folder / "pom.xml").exists():
        return "mvn -B -ntp test" if not (folder / "mvnw").exists() else "./mvnw -B -ntp test"
    if (folder / "build.gradle").exists() or (folder / "build.gradle.kts").exists():
        return "./gradlew test" if (folder / "gradlew").exists() else "gradle test"
    if any(folder.glob("*.sln")) or any(folder.glob("*.csproj")):
        return "dotnet test"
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


def _cargo(out: str) -> tuple[int, int] | None:
    # "test result: FAILED. 3 passed; 1 failed; ..." once per test binary: add them up.
    rows = re.findall(r"test result: \w+\. (\d+) passed; (\d+) failed", out)
    return (sum(int(p) for p, _ in rows), sum(int(f) for _, f in rows)) if rows else None


def _go(out: str) -> tuple[int, int] | None:
    # go test -v: one "--- PASS: TestName" / "--- FAIL: TestName" line per test and subtest.
    passed, failed = len(re.findall(r"^\s*--- PASS:", out, re.M)), len(re.findall(r"^\s*--- FAIL:", out, re.M))
    return (passed, failed) if passed or failed else None


def _maven(out: str) -> tuple[int, int] | None:
    # Surefire: "Tests run: 5, Failures: 1, Errors: 0, Skipped: 0", per class and then a total: take the last.
    rows = re.findall(r"Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+)", out)
    if not rows:
        return None
    run, fail, err, skip = map(int, rows[-1])
    return run - fail - err - skip, fail + err


def _gradle(out: str) -> tuple[int, int] | None:
    # Gradle prints counts only when something fails: "5 tests completed, 1 failed".
    m = re.search(r"(\d+) tests? completed, (\d+) failed", out)
    return (int(m.group(1)) - int(m.group(2)), int(m.group(2))) if m else None


def _dotnet(out: str) -> tuple[int, int] | None:
    # VSTest: "Failed!  - Failed: 1, Passed: 2, Skipped: 0, Total: 3"
    # Microsoft.Testing.Platform: "total: 3  failed: 1  succeeded: 2  skipped: 0"
    vstest = re.findall(r"Failed:\s*(\d+),\s*Passed:\s*(\d+)", out)
    if vstest:
        return sum(int(p) for _, p in vstest), sum(int(f) for f, _ in vstest)
    m = re.search(r"failed:\s*(\d+)\s+succeeded:\s*(\d+)", out, re.I)
    return (int(m.group(2)), int(m.group(1))) if m else None


def _checks(out: str) -> tuple[int, int] | None:
    # Generated C++ challenges: each test program ends with "7/9 checks passed" (tests/check.h). Add them up,
    # so progress is counted per check rather than per test program.
    rows = re.findall(r"^(?:\d+: )?(\d+)/(\d+) checks passed", out, re.M)
    if not rows:
        return None
    passed, total = sum(int(p) for p, _ in rows), sum(int(t) for _, t in rows)
    crashed = _ctest(out)
    extra = max(0, (crashed[1] if crashed else 0) - sum(1 for p, t in rows if p != t))
    return passed, total - passed + extra  # a program that crashed before its summary still counts as a failure


def _ctest(out: str) -> tuple[int, int] | None:
    # "75% tests passed, 1 tests failed out of 4"
    m = re.search(r"tests passed, (\d+) tests failed out of (\d+)", out)
    return (int(m.group(2)) - int(m.group(1)), int(m.group(1))) if m else None


def _unittest(out: str) -> tuple[int, int] | None:
    # "Ran 5 tests in 0.01s" then "OK" or "FAILED (failures=1, errors=1)"
    m = re.search(r"^Ran (\d+) tests? in", out, re.M)
    if not m:
        return None
    bad = sum(int(n) for n in re.findall(r"(?:failures|errors)=(\d+)", out))
    return int(m.group(1)) - bad, bad


def _node(out: str) -> tuple[int, int] | None:
    # node --test, TAP ("# pass 3") or spec reporter ("ℹ pass 3")
    p, f = re.search(r"^(?:#|ℹ) pass (\d+)", out, re.M), re.search(r"^(?:#|ℹ) fail (\d+)", out, re.M)
    return (int(p.group(1)), int(f.group(1)) if f else 0) if p else None


def _generic(out: str) -> tuple[int, int] | None:
    # pytest "3 passed, 1 failed", jest "Tests: 1 failed, 3 passed", vitest "Tests  1 failed | 3 passed"
    p, f = re.search(r"(\d+) passed", out), re.search(r"(\d+) failed", out)
    if not (p or f):
        return None
    return (int(p.group(1)) if p else 0, int(f.group(1)) if f else 0)


# Most specific first: the generic "N passed / N failed" pattern would misread
# the Gradle and Cargo summaries.
_PARSERS = [_cargo, _go, _maven, _gradle, _dotnet, _checks, _ctest, _unittest, _node, _generic]


def _counts(output: str) -> tuple[int, int]:
    for parse in _PARSERS:
        found = parse(output)
        if found is not None:
            return found
    return 0, 0


def run_tests(folder: Path, command: str | None, timeout_s: int = 120) -> TestRun:
    cmd = command or detect_command(folder)
    if not cmd:
        return TestRun("", 2, 0, 0, "No test command found. Set one in the settings.", "no test command")
    try:
        # stdin=DEVNULL: the RPC server reads its own stdin pipe on another thread, and on Windows a child
        # that inherits that pipe makes Popen block until the pending read finishes (a hang).
        proc = subprocess.run(cmd, shell=True, cwd=folder, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              encoding="utf-8", errors="replace", timeout=timeout_s)
        out = (proc.stdout + "\n" + proc.stderr).strip()
        code = proc.returncode
    except subprocess.TimeoutExpired:
        out, code = f"Tests timed out after {timeout_s}s (infinite loop or deadlock?)", 124
    passed, failed = _counts(out)
    sig = None if code == 0 else (failure_signature(out) or f"exit code {code}")
    return TestRun(cmd, code, passed, failed, out[-OUTPUT_TAIL:], sig)

