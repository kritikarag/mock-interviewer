"""Hidden grading tests: checks the candidate never sees, run when they finish.

Visible tests can be gamed without meaning to: you fix exactly the cases you can
see. Real interview platforms grade against hidden test cases too, so a "passing"
solution also has to handle the inputs nobody told you about.

The generator asks the model for a few hidden tests next to the visible ones.
Each hidden test is ONE whole test file that checks one thing, with a one-line
description ("Window longer than the data returns 0"). The tool picks every
file's name, so it fits the language's normal test layout and the build files
the tool already writes pick it up unchanged.

Before you see the question, code checks the hidden tests: together they must
pass on the reference solution and must not all pass on the starter code.
They're kept outside your workspace, next to the answer key.

When you finish, your code is copied to a temporary folder, your visible test
files are swapped for the hidden ones, and they run. If everything passes, one
run is enough. Otherwise each hidden test runs on its own, so every result can
be named, and a test that doesn't even build against your code (say you renamed
the function) is reported as such instead of silently counting as a failure.
Nothing here depends on parsing a particular test framework's output: a test
passed if its run exited 0.
"""
from __future__ import annotations

import fnmatch
import os
import re
import shutil
import tempfile
from pathlib import Path

from ..workspace.tests import run_tests

MIN_HIDDEN, MAX_HIDDEN = 3, 8
MAX_WHAT_CHARS = 140

# Where hidden test number N goes, per language. Java's class name must match its file.
_PATHS = {
    "Python": "test_hidden_{n}.py",
    "JavaScript": "test/hidden_{n}.test.js",
    "TypeScript": "test/hidden_{n}.test.ts",
    "Go": "hidden_{n}_test.go",
    "Rust": "tests/hidden_{n}.rs",
    "Java": "src/test/java/challenge/Hidden{n}Test.java",
    "C++": "tests/test_hidden_{n}.cpp",
}

# Extra rules per language so the hidden files sit beside the visible tests without clashing.
_NOTES = {
    "Python": "Each is a unittest module (one TestCase class) that imports the code by module name.",
    "JavaScript": "Each imports the code with a relative path from test/, like the visible tests.",
    "TypeScript": "Each imports the code with a relative path from test/, like the visible tests.",
    "Go": "All Go test files share package challenge, so name hidden test N's functions TestHiddenN or "
          "TestHiddenN_Something, and don't redeclare helpers from the visible tests (each hidden file must "
          "compile with only the code files, without the visible test files).",
    "Rust": "Each is its own integration test crate: 'use challenge::...;' at the top.",
    "Java": "Hidden test N is class HiddenNTest in package challenge (for example Hidden1Test).",
    "C++": "Each is its own program: #include \"check.h\" and the code's headers, and main() ends with "
           "'return check_summary();'.",
}

# The candidate's own test files, which are swapped out before the hidden tests run:
# whole folders, and file name patterns at the top level of the challenge folder.
_TEST_DIRS = {"JavaScript": ["test/"], "TypeScript": ["test/"], "Rust": ["tests/"], "Java": ["src/test/"], "C++": ["tests/"]}
_TEST_NAMES = {"Python": ["test_*.py", "*_test.py"], "Go": ["*_test.go"]}

# Build output and caches that never need copying (and can be large).
_SKIP_DIRS = {".git", "build", "target", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".idea", ".vscode"}


def supported(language: str | None) -> bool:
    return language in _PATHS


def path_for(language: str, n: int) -> str:
    return _PATHS[language].format(n=n)


def brief(language: str) -> str:
    """What the generator prompt says about hidden tests."""
    return (
        "Also write 4 to 6 hidden tests in 'hidden_tests'. The candidate never sees them: they run when the interview "
        "ends, to check the solution really works and isn't just fitted to the visible tests. Each hidden test checks "
        "ONE thing the visible tests don't: another edge case, a boundary, a large input, an input that breaks a fix "
        "that only patches the visible cases. Each is one complete, self-contained test file using the same framework "
        "as the visible tests, testing only through the public interface in the statement. 'what' says in plain words "
        "what it checks, under 100 characters, without giving away how to solve it. The tool saves hidden test N (from 1) "
        f"as {_PATHS[language].format(n='N')}. {_NOTES[language]} The reference solution must pass every "
        "hidden test."
    )


def shape_errors(draft: dict, language: str) -> list[str]:
    """Check the draft's hidden_tests before anything runs."""
    hidden = draft.get("hidden_tests")
    if not isinstance(hidden, list) or not hidden:
        return ["'hidden_tests' must be a list of {\"what\": ..., \"code\": ...} objects (4 to 6 of them)"]
    errs = []
    if not MIN_HIDDEN <= len(hidden) <= MAX_HIDDEN:
        errs.append(f"write 4 to 6 hidden tests (got {len(hidden)})")
    for i, h in enumerate(hidden, 1):
        if not isinstance(h, dict) or not isinstance(h.get("what"), str) or not h["what"].strip():
            errs.append(f"hidden test {i} needs a non-empty 'what'")
        if not isinstance(h, dict) or not isinstance(h.get("code"), str) or not h["code"].strip():
            errs.append(f"hidden test {i} needs its full file content in 'code'")
        elif language == "Java" and not re.search(rf"\bclass\s+Hidden{i}Test\b", h["code"]):
            errs.append(f"hidden test {i} must be class Hidden{i}Test (it's saved as {path_for(language, i)})")
        elif language == "Go" and re.search(r"func\s+(Test(?!Hidden)\w*)\s*\(", h["code"]):
            errs.append(f"hidden test {i}: Go test functions must be named TestHidden{i}... so they don't clash "
                        "with the visible tests")
    return errs


def normalise(draft: dict, language: str) -> list[dict]:
    """The hidden tests as the session keeps them: number, what it checks, file path and code."""
    return [{"n": i, "what": h["what"].strip()[:MAX_WHAT_CHARS], "path": path_for(language, i), "code": h["code"]}
            for i, h in enumerate(draft.get("hidden_tests") or [], 1)]


def _is_candidate_test(rel: str, language: str) -> bool:
    if any(rel.startswith(d) for d in _TEST_DIRS.get(language, [])):
        return True
    return "/" not in rel and any(fnmatch.fnmatchcase(rel, g) for g in _TEST_NAMES.get(language, []))


def _copy_tree(src: Path, dest: Path) -> None:
    for item in src.iterdir():
        if item.name in _SKIP_DIRS or item.is_symlink():
            continue
        if item.is_dir():
            sub = dest / item.name
            sub.mkdir()
            _copy_tree(item, sub)
        elif item.is_file():
            shutil.copy2(item, dest / item.name)


def prepare(root: Path, language: str, scaffold: dict[str, str]) -> None:
    """Remove the candidate's test files from a copy and put back the tool's own build files."""
    for f in sorted(root.rglob("*")):
        if f.is_file() and _is_candidate_test(f.relative_to(root).as_posix(), language):
            f.unlink()
    for rel, content in scaffold.items():  # e.g. C++'s tests/check.h lives among the tests
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")


def _write_hidden(root: Path, tests: list[dict]) -> None:
    for t in tests:
        dest = root / t["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(t["code"], encoding="utf-8", newline="\n")


def _remove_hidden(root: Path, tests: list[dict]) -> None:
    for t in tests:
        (root / t["path"]).unlink(missing_ok=True)


# Signs that a hidden test couldn't even load or compile against the code (rather than running and failing).
_BUILD_FAILED = re.compile(
    r"ImportError|ModuleNotFoundError|cannot import name|SyntaxError: |does not provide an export named"
    r"|ERR_MODULE_NOT_FOUND|cannot find symbol|COMPILATION ERROR|undefined: |: error[: ]|^error(\[E\d+\])?: (?!test failed)"
    r"|LNK\d{4}|undefined reference|Undefined symbols|could not compile|\[build failed\]", re.M)


def build_failed(output: str) -> bool:
    return bool(_BUILD_FAILED.search(output))


_DETAIL = re.compile(r"(FAIL|Error|error|assert|expected|Expected|got|panicked|left:|right:|actual|Actual"
                     r"|Exception|timed out|want|!=)")
# Lines that are true but say nothing about this failure: runner banners, stack frames, rerun hints.
_NOISE = re.compile(r"^(Traceback \(most recent|File \"|FAIL: |FAIL$|FAIL\t|not ok \d|ok \d|--- FAIL|=+$|-+$|stack:|at |"
                    r"Test\.|TestContext|async |node:internal|note: run with|error: test failed, to rerun|\[INFO\]|-- |"
                    r"\[ERROR\] (Tests run:|Failures:|$|To see|Re-run|-> \[Help|For more|Failed to execute)|\d+% tests passed|"
                    r"The following tests FAILED|Errors while running CTest|Output from these tests|Use \"--rerun-failed|"
                    r"failures:$|test result: |name: '|\+ actual - expected|\[ERROR\] \[Help|running \d+ tests?|ERROR: |Ran \d+ tests?|FAILED \(|\w+ \(\S+\) \.\.\. )")
# Node's test runner prints the assertion as YAML: keep these keys with their indented values.
_YAML_KEYS = ("error: |-", "error: '", "expected:", "actual:")


def failure_detail(output: str, limit: int = 10) -> str:
    """The lines of a test run that show what went wrong, trimmed for the scorecard."""
    out, seen = [], set()
    keep_indent = None  # inside a YAML value we're keeping
    for raw in output.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        if keep_indent is not None and stripped and indent > keep_indent:
            take = True
        else:
            keep_indent = None
            if stripped.startswith(_YAML_KEYS):
                keep_indent = indent
                take = stripped not in ("error: |-",)
            else:
                take = bool(stripped) and bool(_DETAIL.search(stripped)) and not _NOISE.match(stripped)
        if take and stripped and stripped not in seen and not _NOISE.match(stripped):
            seen.add(stripped)
            out.append(stripped[:240])
    return "\n".join(out[:limit]) or output.strip()[-600:]


def run_together(folder: Path, tests: list[dict], language: str, test_command: str,
                 scaffold: dict[str, str] | None = None, timeout_s: int = 180):
    """One run of every hidden test together, in a copy of `folder` without its visible tests."""
    with tempfile.TemporaryDirectory(prefix="mi-hidden-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        _copy_tree(folder, root)
        prepare(root, language, scaffold or {})
        _write_hidden(root, tests)
        return run_tests(root, test_command, timeout_s)


def run_hidden(folder: Path, tests: list[dict], language: str, test_command: str,
               scaffold: dict[str, str] | None = None, timeout_s: int = 180) -> dict:
    """Run the hidden tests against the code in `folder` (left untouched) and say which passed.

    Returns {"total", "passed", "results": [{"n", "what", "ok", "detail"}], "note"}.
    """
    results: list[dict] = []
    note = ""
    with tempfile.TemporaryDirectory(prefix="mi-hidden-", ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        _copy_tree(folder, root)
        prepare(root, language, scaffold or {})
        _write_hidden(root, tests)
        together = run_tests(root, test_command, timeout_s)
        if together.ok:
            results = [{"n": t["n"], "what": t["what"], "ok": True, "detail": ""} for t in tests]
        else:
            # One at a time, reusing the same folder so compiled code is cached between runs.
            _remove_hidden(root, tests)
            builds = 0
            for t in tests:
                _write_hidden(root, [t])
                run = run_tests(root, test_command, timeout_s)
                _remove_hidden(root, [t])
                ran = run.ok or (run.passed + run.failed > 0 and not build_failed(run.output_tail))
                builds += ran
                # Temp paths mean nothing to the candidate: show paths relative to their folder.
                detail = "" if run.ok else failure_detail(run.output_tail).replace(str(root) + os.sep, "").replace(
                    root.as_posix() + "/", "")
                if not run.ok and not ran:
                    detail = "Didn't build or run with your code:\n" + detail
                results.append({"n": t["n"], "what": t["what"], "ok": run.ok, "detail": detail})
            if tests and builds == 0:
                note = ("None of the hidden tests could build or run against your code. Did a function or class "
                        "name, or its parameters, change from the starter code?")
    passed = sum(r["ok"] for r in results)
    return {"total": len(results), "passed": passed, "results": results, "note": note}


def summary_line(hidden: dict | None) -> str:
    if not hidden or not hidden.get("total"):
        return ""
    return f"{hidden['passed']} of {hidden['total']} hidden tests passed"
