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


ALGO_STATEMENT = (
    "# Merge booking windows\nA calendar merges overlapping bookings.\n## Task\nImplement merge().\n"
    "## Function signature\n```python\ndef merge(intervals): ...\n```\n## Examples\n"
    "### Example 1\n**Input:** [[1,3],[2,6],[8,10]]\n**Output:** [[1,6],[8,10]]\n**Explanation:** 1-3 and 2-6 overlap.\n"
    "### Example 2\n**Input:** []\n**Output:** []\n**Explanation:** nothing to merge.\n"
    "## Constraints\n0 <= n <= 10^5\n"
)
CODING_STATEMENT = ALGO_STATEMENT.replace("## Function signature", "## Interface")
REVIEW_STATEMENT = "# Review\n## The change\nAdds endpoints.\n## What to do\nReview PR.diff.\n"


def hidden_test(name, call, expected):
    return {"what": f"Checks {name}", "code": "import unittest\nfrom intervals import merge\n\n"
            f"class H(unittest.TestCase):\n    def test_{name}(self):\n        self.assertEqual({call}, {expected})\n"}


HIDDEN = [hidden_test("touching", "merge([[1, 2], [2, 3]])", "[[1, 3]]"),
          hidden_test("unsorted", "merge([[5, 6], [1, 2]])", "[[1, 2], [5, 6]]"),
          hidden_test("nested", "merge([[1, 10], [2, 3]])", "[[1, 10]]"),
          hidden_test("single", "merge([[4, 4]])", "[[4, 4]]")]


def draft(**over):
    d = {"title": "Merge booking windows", "summary": "Merge overlapping intervals.",
         "statement": ALGO_STATEMENT,
         "starter_files": {"intervals.py": STUB, "test_intervals.py": TESTS},
         "solution_files": {"intervals.py": SOLVED}, "hidden_tests": HIDDEN}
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
    assert "attempts" not in g.preview()
    assert list((tmp_path / "data" / "generated").glob("*/reference/intervals.py"))
    assert ("Arrays & strings" in llm.calls[0]["messages"][0].text)
    assert [s for s in steps if s[1] == "done"][-1][0] == 4
    assert g.preview()["hiddenTests"] == 4
    assert not list(folder.glob("test_hidden*"))                  # hidden tests never reach the workspace
    assert [t["path"] for t in g.challenge.hidden_tests][:2] == ["test_hidden_1.py", "test_hidden_2.py"]
    assert list((tmp_path / "data" / "generated").glob("*/hidden/test_hidden_4.py"))
    assert g.preview()["tags"][:2] == ["Algorithms", "Arrays & strings"]


def test_rejects_a_starter_that_already_passes_and_repairs(tmp_path):
    g, llm, steps = run([draft(starter_files={"intervals.py": SOLVED, "test_intervals.py": TESTS}), draft()], tmp_path)
    assert g.attempts == 2
    # A redraft is invisible in the panel: no "retry" status, no attempt counts, no pass/fail counts.
    assert {s[1] for s in steps} == {"active", "done"}
    assert all(not s[2] for s in steps if s[0] in (1, 2))
    assert not any("ttempt" in s[2] for s in steps)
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


# ---- C++ and cross-platform -------------------------------------------------------

import shutil
import subprocess

from mockinterviewer.content import generator as gen
from mockinterviewer.content.scaffolds import CPP_FILES

CPP_HEADER = "#pragma once\n#include <vector>\nint total(const std::vector<int>& v);\n"
CPP_STUB = '#include "total.h"\nint total(const std::vector<int>&) { return -1; }\n'
CPP_SOLVED = '#include "total.h"\nint total(const std::vector<int>& v) { int s = 0; for (int x : v) s += x; return s; }\n'
CPP_TEST = ('#include "total.h"\n#include "check.h"\n'
            'int main() { CHECK_EQ(total({1, 2, 3}), 6); CHECK_EQ(total({}), 0); return check_summary(); }\n')
BROKEN_CMAKE = "cmake_minimum_required(VERSION 3.10)\nproject(x)\nadd_executable(t tests/test_total.cpp)\n"


def cpp_draft(stub=CPP_STUB):
    return {"title": "Sum it", "summary": "Add numbers.", "statement": CODING_STATEMENT,
            "starter_files": {"CMakeLists.txt": BROKEN_CMAKE, "include/total.h": CPP_HEADER,
                              "src/total.cpp": stub, "tests/test_total.cpp": CPP_TEST},
            "solution_files": {"src/total.cpp": CPP_SOLVED, "CMakeLists.txt": BROKEN_CMAKE},
            "hidden_tests": [{"what": f"Sum of {xs}", "code": '#include "total.h"\n#include "check.h"\n'
                              f'int main() {{ CHECK_EQ(total({{{xs}}}), {want}); return check_summary(); }}\n'}
                             for xs, want in [("5", 5), ("-1, 1", 0), ("2, 2, 2", 6)]]}


def test_cpp_build_files_come_from_the_tool_not_the_model():
    d = cpp_draft()
    gen.apply_scaffold(d, "C++")
    assert d["starter_files"]["CMakeLists.txt"] == CPP_FILES["CMakeLists.txt"]
    assert "tests/check.h" in d["starter_files"]
    assert sorted(d["solution_files"]) == ["src/total.cpp"]
    assert check_shape(d, Spec(kind="coding", language="C++")) == []


def test_cpp_tests_must_sit_in_tests_folder():
    d = cpp_draft()
    d["starter_files"]["test_total.cpp"] = d["starter_files"].pop("tests/test_total.cpp")
    gen.apply_scaffold(d, "C++")
    assert any("tests/" in e for e in check_shape(d, Spec(kind="coding", language="C++")))


def test_cpp_test_command_works_with_multi_config_generators():
    cmd = gen.LANGUAGES["C++"]["test_command"]
    assert "--config Debug" in cmd and "-C Debug" in cmd


def test_key_errors_pull_compiler_errors_out_of_a_long_log():
    log = "-- Detecting CXX compiler\n" * 200 + "src/a.cpp:5:3: error: expected ';'\n" + "noise\n" * 200
    assert gen.key_errors(log) == ["src/a.cpp:5:3: error: expected ';'"]


def test_failure_message_is_short_and_points_to_a_full_log(tmp_path):
    problems = ["The starter code did not compile or link, so no tests ran.\nErrors:\nsrc/a.cpp:5:3: error: boom\n"
                + "x" * 5000]
    msg = gen._failure_message(Spec(kind="coding", language="C++"), problems, tmp_path)
    assert "src/a.cpp:5:3: error: boom" in msg and len(msg) < 1200
    log = tmp_path / "generated" / "last-failure.log"
    assert str(log) in msg and "x" * 5000 in log.read_text(encoding="utf-8")


def test_python_path_is_quoted_for_the_platform_shell(monkeypatch):
    monkeypatch.setattr(gen.os, "name", "nt")
    assert gen._quote(r"C:\Program Files\Python\python.exe") == r'"C:\Program Files\Python\python.exe"'
    monkeypatch.setattr(gen.os, "name", "posix")
    assert gen._quote("/opt/my python/bin/python") == "'/opt/my python/bin/python'"


def test_generated_files_are_utf8(tmp_path):
    gen._write(tmp_path, {"PROBLEM.md": "Café → naïve ✓"})
    assert (tmp_path / "PROBLEM.md").read_bytes().decode("utf-8") == "Café → naïve ✓"


needs_cpp = pytest.mark.skipif(not (shutil.which("cmake") and gen._has_cxx_compiler()), reason="needs cmake and a C++ compiler")


@needs_cpp
def test_cpp_challenge_builds_fails_on_stub_and_passes_with_solution():
    d = cpp_draft()
    gen.apply_scaffold(d, "C++")
    assert gen.validate_with_tests(d, Spec(kind="coding", language="C++"), lambda *a: None) == []


@needs_cpp
def test_cpp_compile_error_is_reported_with_the_error_line():
    d = cpp_draft(stub='#include "total.h"\nint total(const std::vector<int>&) { return "no"; }\n')
    gen.apply_scaffold(d, "C++")
    [problem] = gen.validate_with_tests(d, Spec(kind="coding", language="C++"), lambda *a: None)
    assert problem.startswith("The starter code did not compile") and "error" in problem.split("End of the output")[0]


def test_code_review_question_is_written_without_reference_files(tmp_path):
    # Found with a real model: a review has no solution files, and saving its record crashed.
    review = {"title": "Review: user endpoints", "summary": "Review a PR.", "statement": REVIEW_STATEMENT,
              "starter_files": {"PR.diff": "--- a/x\n+++ b/x\n", "CONTEXT.md": "ctx", "REVIEW.md": ""},
              "solution_files": {}, "issues": ["SQL injection", "Leaks password hash", "Swallows errors"]}
    g = generate(FakeLLM([Completion(json.dumps(review))]), Spec(kind="review", language="TypeScript"),
                 tmp_path / "ws", tmp_path / "data")
    assert list((tmp_path / "data" / "generated").glob("*/challenge.json"))
    assert "+ SQL injection" in g.challenge.answer_diff


def test_statement_must_have_sections_and_worked_examples():
    from mockinterviewer.content.generator import statement_errors
    assert statement_errors("algorithms", ALGO_STATEMENT) == []
    bare = "# Merge\nImplement merge().\n### Example 1\n**Input:** [] **Output:** []\n"
    errs = statement_errors("algorithms", bare)
    assert any("## Constraints" in e for e in errs)
    assert any("at least 2 worked examples" in e for e in errs)
    assert any("Example 1" in e and "explanation" in e for e in errs)


def test_the_prompt_asks_for_the_layout_and_tested_examples():
    from mockinterviewer.content.generator import build_prompt
    p = build_prompt(Spec(kind="algorithms", language="Python"))
    assert "### Example N" in p and "Every example MUST also be a test case" in p


def test_example_fields_get_their_own_lines():
    from mockinterviewer.content.generator import tidy_statement
    assert tidy_statement("**Input:** 1\n**Output:** 2\n**Explanation:** x") == "**Input:** 1\n\n**Output:** 2\n\n**Explanation:** x"
    assert tidy_statement("**Input:** 1\n\n**Output:** 2") == "**Input:** 1\n\n**Output:** 2"


def test_a_debugging_question_never_names_its_bug():
    from mockinterviewer.content.generator import spoiler_errors
    ok = {"title": "Array sum returns wrong totals", "summary": "Some totals come out wrong. Find out why and fix it.",
          "statement": "## Bug report", "starter_files": {"sum.py": "def total(xs):\n    return 0\n"}}
    assert spoiler_errors(ok) == []
    assert "title" in spoiler_errors({**ok, "title": "Fix Off-by-One Error in Array Sum"})[0]
    assert "summary" in spoiler_errors({**ok, "summary": "Fix the race condition in the counter."})[0]
    assert "test_sum.py" in spoiler_errors({**ok, "starter_files": {"test_sum.py": "def test_off_by_one(self): pass"}})[0]


def test_only_debugging_questions_are_checked_for_bug_names():
    d = json.loads(draft(title="Avoid deadlock in a job queue").text)
    assert not any("gives the bug away" in e for e in check_shape(d, Spec(kind="algorithms", language="Python")))
    assert any("gives the bug away" in e for e in check_shape(d, Spec(kind="debugging", language="Python")))
