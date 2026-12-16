"""The question generator, with a scripted model and the real test runner (Python only)."""
import json

import pytest

from mockinterviewer.content.generator import (GenerationError, Spec, answer_key, available_languages,
                                               check_shape, generate)
from mockinterviewer.llm.base import Completion
from mockinterviewer.llm.fake import FakeLLM

STUB = "def merge(intervals):\n    raise NotImplementedError\n"
SOLVED = (
    "def merge(intervals):\n"
    "    out = []\n"
    "    for s, e in sorted(intervals):\n"
    "        if out and s <= out[-1][1]:\n"
    "            out[-1][1] = max(out[-1][1], e)\n"
    "        else:\n"
    "            out.append([s, e])\n"
    "    return out\n"
)
TESTS = (
    "import unittest\nfrom intervals import merge\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_overlap(self):\n        self.assertEqual(merge([[1, 3], [2, 6], [8, 10]]), [[1, 6], [8, 10]])\n"
    "    def test_empty(self):\n        self.assertEqual(merge([]), [])\n"
)


def draft(**over):
    d = {"title": "Merge booking windows", "summary": "Merge overlapping intervals.",
         "statement": "# Merge booking windows\nImplement merge().",
         "starter_files": {"intervals.py": STUB, "test_intervals.py": TESTS},
         "solution_files": {"intervals.py": SOLVED}}
    d.update(over)
    return Completion(json.dumps(d))


def run(script, tmp_path, **spec):
    llm = FakeLLM(script)
    steps = []
    g = generate(llm, Spec(kind="algorithms", language="Python", topics=["Arrays & strings"], **spec),
                 tmp_path / "ws", tmp_path / "data", lambda *a: steps.append(a))
    return g, llm, steps


def test_generates_a_validated_challenge(tmp_path):
    g, llm, steps = run([draft()], tmp_path)
    folder = g.challenge.folder
    assert (folder / "PROBLEM.md").read_text().startswith("# Merge booking windows")
    assert (folder / "intervals.py").read_text() == STUB          # the candidate gets the stub, not the answer
    assert "sorted(intervals)" in g.challenge.answer_diff         # the answer key is the reference, as a diff
    assert g.challenge.kind == "algorithms" and g.attempts == 1
    assert list((tmp_path / "data" / "generated").glob("*/reference/intervals.py"))
    assert ("Arrays & strings" in llm.calls[0]["messages"][0].text)
    assert [s for s in steps if s[1] == "done"][-1][0] == 3
    assert g.preview()["tags"][:2] == ["Algorithms", "Arrays & strings"]


def test_rejects_a_starter_that_already_passes_and_repairs(tmp_path):
    g, llm, _ = run([draft(starter_files={"intervals.py": SOLVED, "test_intervals.py": TESTS}), draft()], tmp_path)
    assert g.attempts == 2
    assert "PASS on the starter code" in llm.calls[1]["messages"][-1].text


def test_rejects_a_wrong_reference_solution(tmp_path):
    wrong = draft(solution_files={"intervals.py": "def merge(intervals):\n    return intervals\n"})
    g, llm, _ = run([wrong, draft()], tmp_path)
    assert "FAIL with the reference solution" in llm.calls[1]["messages"][-1].text


def test_gives_up_after_three_bad_drafts(tmp_path):
    with pytest.raises(GenerationError):
        run([Completion("not json")] * 3, tmp_path)


def test_shape_checks_block_unsafe_paths_and_test_edits():
    spec = Spec(kind="coding")
    bad = json.loads(draft(starter_files={"../evil.py": "x", "test_a.py": "t"},
                           solution_files={"test_a.py": "changed"}).text)
    errors = " ".join(check_shape(bad, spec))
    assert "unsafe path '../evil.py'" in errors and "changes the test file" in errors


def test_review_answer_key_lists_the_planted_issues():
    key = answer_key({"PR.diff": "..."}, {}, ["Retries forever on 4xx", "Cache key ignores user id"])
    assert "+ Retries forever on 4xx" in key


def test_python_is_always_available():
    langs = {l["name"]: l for l in available_languages()}
    assert langs["Python"]["available"] and set(langs) >= {"Python", "TypeScript", "Go", "Java"}
