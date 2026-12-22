"""Checks hidden grading tests on this machine's real toolchains, for every language.

The questions in hidden_fixtures/ were written by a real model through the bridge (see MODEL_BRIEF.md), with
gen.py, so this needs no model. For each one it runs, through the real core:
1. the generator's own checks: visible tests fail on the starter and pass on the reference; hidden tests pass
   on the reference and don't all pass on the starter;
2. the end-of-interview run on a candidate who solved it: every hidden test passes;
3. the same on a candidate with a realistic mistake: exactly the expected hidden tests fail, with details;
4. (Python) a candidate who renamed the function: the scorecard gets the "couldn't build" note.
The candidate's folder must be left exactly as it was.

usage: python tools/e2e/hidden_check.py [py js ts go rs java cpp]
"""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "core"))
from mockinterviewer.content import hidden  # noqa: E402
from mockinterviewer.content.generator import LANGUAGES, Spec, available_languages, validate_with_tests  # noqa: E402


def snapshot(folder: Path) -> dict:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def check(name: str) -> list[str]:
    fx = json.loads((HERE / "hidden_fixtures" / f"{name}.json").read_text(encoding="utf-8"))
    lang, draft, flaw = fx["language"], fx["draft"], fx["flaw"]
    spec = Spec(**{k: v for k, v in fx["spec"].items() if k in Spec.__dataclass_fields__})
    cmd, scaffold = LANGUAGES[lang]["test_command"], LANGUAGES[lang].get("scaffold") or {}
    tests = hidden.normalise(draft, lang)
    problems: list[str] = []

    t = time.time()
    gen_problems = validate_with_tests(draft, spec, lambda *a: None)
    print(f"  generator checks: {'ok' if not gen_problems else 'FAILED'} ({time.time() - t:.0f}s)", flush=True)
    problems += [f"generator: {p[:1500]}" for p in gen_problems]

    solved = draft["solution_files"]
    flawed = {}
    if flaw["replace"]:
        code = solved[flaw["file"]]
        for old, new in flaw["replace"]:
            if old not in code:
                return problems + [f"flaw text not found: {old!r}"]
            code = code.replace(old, new)
        flawed = {flaw["file"]: code}
    candidates = [("solved", solved, []), ("flawed", flawed, flaw["expect_failed"])]
    if lang == "Python":
        renamed = {f: c.replace("def longest_quiet_stretch", "def longest_stretch") for f, c in solved.items()}
        candidates.append(("renamed", renamed, [t["n"] for t in tests]))

    for label, files, expect_failed in candidates:
        with tempfile.TemporaryDirectory(prefix="mi-check-") as tmp:
            ws = Path(tmp) / "candidate"
            ws.mkdir()
            for rel, content in {**draft["starter_files"], **files}.items():
                dest = ws / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8", newline="\n")
            before = snapshot(ws)
            t = time.time()
            res = hidden.run_hidden(ws, tests, lang, cmd, scaffold)
            failed = [r["n"] for r in res["results"] if not r["ok"]]
            print(f"  {label}: {res['passed']} of {res['total']} passed, failed {failed} ({time.time() - t:.0f}s)", flush=True)
            for r in res["results"]:
                if not r["ok"]:
                    print("    - " + r["what"] + "\n      " + r["detail"].replace("\n", "\n      "))
            if res["note"]:
                print("    note: " + res["note"])
            if failed != expect_failed:
                problems.append(f"{label}: expected failed {expect_failed}, got {failed}")
            if any(not r["ok"] and not r["detail"].strip() for r in res["results"]):
                problems.append(f"{label}: a failed hidden test has no detail")
            if label == "renamed" and not res["note"]:
                problems.append("renamed: no 'couldn't build' note")
            if label != "renamed" and res["note"]:
                problems.append(f"{label}: unexpected note {res['note']!r}")
            if snapshot(ws) != before:
                problems.append(f"{label}: the candidate's folder was changed")
    return problems


def main() -> None:
    names = sys.argv[1:] or ["py", "js", "ts", "go", "rs", "java", "cpp"]
    avail = {x["name"]: x for x in available_languages()}
    failures = {}
    for name in names:
        lang = json.loads((HERE / "hidden_fixtures" / f"{name}.json").read_text(encoding="utf-8"))["language"]
        print(f"== {lang}", flush=True)
        if not avail[lang]["available"]:
            failures[name] = [f"toolchain missing: {avail[lang]['reason']}"]
            print("  " + failures[name][0])
            continue
        probs = check(name)
        if probs:
            failures[name] = probs
            print("  PROBLEMS:\n  " + "\n  ".join(probs))
    print("\nALL OK" if not failures else f"\nFAILED: {', '.join(failures)}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
