"""Hidden grading tests: run on the candidate's final code, kept out of their workspace."""
import json
import sys

from mockinterviewer.agent.grader import to_markdown
from mockinterviewer.agent.prompts import interviewer_system
from mockinterviewer.content import hidden
from mockinterviewer.content.bughunt import Challenge
from mockinterviewer.formats.algorithms import RUBRIC
from mockinterviewer.llm.base import Completion
from mockinterviewer.llm.fake import FakeLLM
from mockinterviewer.saved import restore
from mockinterviewer.session import Session

CMD = f'"{sys.executable}" -m unittest discover -v -s . -p "test_*.py"'
# Drops the last window: right for the visible test only by luck of its input.
CODE = "def window_sum(xs, k):\n    return max((sum(xs[i:i + k]) for i in range(len(xs) - k)), default=0)\n"
VISIBLE = ("import unittest\nfrom window import window_sum\n\nclass V(unittest.TestCase):\n"
           "    def test_basic(self):\n        self.assertEqual(window_sum([5, 1, 1, 1], 2), 6)\n")


def h(n, what, call, want):
    return {"n": n, "what": what, "path": hidden.path_for("Python", n),
            "code": "import unittest\nfrom window import window_sum\n\nclass H(unittest.TestCase):\n"
                    f"    def test_it(self):\n        self.assertEqual({call}, {want})\n"}


TESTS = [h(1, "Best window at the very end", "window_sum([1, 1, 5, 5], 2)", 10),
         h(2, "Window as long as the list", "window_sum([1, 2, 3], 3)", 6),
         h(3, "Best window at the start", "window_sum([9, 9, 1, 1], 2)", 18)]


def workspace(tmp_path, code=CODE):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "window.py").write_text(code)
    (ws / "test_window.py").write_text(VISIBLE)
    (ws / "test_mine.py").write_text("import unittest\nclass M(unittest.TestCase):\n    def test_x(self):\n        self.fail('mine')\n")
    return ws


def test_runs_each_hidden_test_and_names_the_failures(tmp_path):
    ws = workspace(tmp_path)
    res = hidden.run_hidden(ws, TESTS, "Python", CMD)
    assert (res["passed"], res["total"]) == (1, 3)
    assert [r["ok"] for r in res["results"]] == [False, False, True]
    assert "10" in res["results"][0]["detail"]            # what was expected shows on the scorecard
    assert not res["note"]
    assert sorted(p.name for p in ws.iterdir()) == ["test_mine.py", "test_window.py", "window.py"]  # untouched


def test_all_pass_in_one_run(tmp_path):
    ws = workspace(tmp_path, CODE.replace("len(xs) - k)", "len(xs) - k + 1)"))
    res = hidden.run_hidden(ws, TESTS, "Python", CMD)
    assert (res["passed"], res["total"]) == (3, 3)


def test_code_that_no_longer_matches_the_interface_gets_a_note(tmp_path):
    ws = workspace(tmp_path, "def best_window(xs, k):\n    return 0\n")
    res = hidden.run_hidden(ws, TESTS, "Python", CMD)
    assert res["passed"] == 0 and "could build or run" in res["note"]


def test_shape_checks():
    assert hidden.shape_errors({}, "Python")
    ok = {"hidden_tests": [{"what": "x", "code": "y"}] * 4}
    assert hidden.shape_errors(ok, "Python") == []
    java = {"hidden_tests": [{"what": "x", "code": "class Hidden1Test {}"}, {"what": "x", "code": "class Foo {}"},
                             {"what": "x", "code": "class Hidden3Test {}"}]}
    assert hidden.shape_errors(java, "Java") == ["hidden test 2 must be class Hidden2Test (it's saved as "
                                                 "src/test/java/challenge/Hidden2Test.java)"]
    go = {"hidden_tests": [{"what": "x", "code": "func TestBasic(t *testing.T) {}"}] * 3}
    assert "TestHidden" in hidden.shape_errors(go, "Go")[0]


def test_session_runs_hidden_tests_at_the_end_and_grades_with_them(tmp_path):
    ws = workspace(tmp_path)
    ch = Challenge(repo_root=ws, folder=ws, title="Busiest window", statement="Find the busiest window.",
                   answer_diff=None, kind="algorithms", test_command=CMD, language="Python", hidden_tests=TESTS)
    card = {"scores": {d: {"score": 3, "evidence": "e"} for d in RUBRIC}, "overall": 3, "verdict": "ok",
            "gaps": [], "next_focus": "edges"}
    grader = FakeLLM([Completion(json.dumps(card))], "g")
    events = []
    s = Session(ch, FakeLLM([Completion("Hi.")], "i"), grader, events.append, data_dir=tmp_path / "data")
    assert "3 hidden tests run when the candidate finishes" in s.interviewer.system
    assert "Best window at the very end" not in s.interviewer.system     # the interviewer can't leak them
    s.start()
    out = s.end()
    assert out["hidden_tests"]["passed"] == 1
    assert '"hidden_tests"' in grader.calls[0]["messages"][0].text
    assert events[-1]["type"] == "scorecard" and events[-1]["card"]["hidden_tests"]["total"] == 3
    report = next((tmp_path / "data" / "sessions").glob("*.md")).read_text(encoding="utf-8")
    assert "## Hidden tests: 1 of 3 passed" in report and "✗ Window as long as the list" in report


def test_hidden_tests_survive_save_and_resume(tmp_path):
    ws = workspace(tmp_path)
    ch = Challenge(repo_root=ws, folder=ws, title="W", statement="s", answer_diff=None, kind="algorithms",
                   test_command=CMD, language="Python", hidden_tests=TESTS)
    s = Session(ch, FakeLLM([Completion("Hi.")], "i"), FakeLLM([], "g"), lambda e: None, data_dir=tmp_path / "data")
    s.start()
    s.save_for_later()
    s2, _ = restore(tmp_path / "data", FakeLLM([], "i"), FakeLLM([], "g"), lambda e: None)
    assert s2.challenge.hidden_tests == TESTS


def test_markdown_without_hidden_tests_is_unchanged():
    card = {"scores": {"a": {"score": 3, "evidence": "e"}}, "overall": 3}
    meta = {"title": "t", "date": "d", "format": "f", "model": "m", "total": "1:00", "hints": 0}
    assert "Hidden" not in to_markdown(card, meta)


def test_only_the_candidates_test_files_are_swapped_out():
    cases = {"Python": (["test_a.py", "a_test.py"], ["a.py", "pkg/test_b.py", "testing.py"]),
             "JavaScript": (["test/a.test.js", "test/helpers.js"], ["src/a.js", "src/test.js"]),
             "Go": (["a_test.go"], ["a.go"]),
             "Rust": (["tests/a.rs", "tests/common/mod.rs"], ["src/lib.rs", "src/tests.rs"]),
             "Java": (["src/test/java/challenge/ATest.java"], ["src/main/java/challenge/A.java"]),
             "C++": (["tests/test_a.cpp", "tests/check.h"], ["src/a.cpp", "include/a.h"])}
    for lang, (tests, code) in cases.items():
        assert all(hidden._is_candidate_test(p, lang) for p in tests), lang
        assert not any(hidden._is_candidate_test(p, lang) for p in code), lang
