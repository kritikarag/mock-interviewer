"""Checks that every language's tests run on this machine, with a tiny passing project per language.

The Docker build runs it, which also fills the caches (Maven's JUnit download, Go and Cargo build caches)
so the first real test run on the server is fast. Exit code 1 if any language fails.
Usage: python web/check_toolchains.py [Language ...]
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

from mockinterviewer.content.generator import LANGUAGES, _write  # noqa: E402
from mockinterviewer.workspace.tests import run_tests  # noqa: E402

PROJECTS = {
    "Python": {"calc.py": "def add(a, b):\n    return a + b\n",
               "test_calc.py": "import unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n"
                               "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n"},
    "JavaScript": {"src/calc.js": "export function add(a, b) { return a + b; }\n",
                   "test/calc.test.js": 'import { test } from "node:test";\nimport assert from "node:assert/strict";\n'
                                        'import { add } from "../src/calc.js";\ntest("add", () => assert.equal(add(2, 3), 5));\n'},
    "TypeScript": {"src/calc.ts": "export function add(a: number, b: number): number { return a + b; }\n",
                   "test/calc.test.ts": 'import { test } from "node:test";\nimport assert from "node:assert/strict";\n'
                                        'import { add } from "../src/calc.ts";\ntest("add", () => assert.equal(add(2, 3), 5));\n'},
    "Go": {"calc.go": "package challenge\n\nfunc Add(a, b int) int { return a + b }\n",
           "calc_test.go": 'package challenge\n\nimport "testing"\n\nfunc TestAdd(t *testing.T) {\n\tif Add(2, 3) != 5 {\n\t\tt.Fatal("bad")\n\t}\n}\n'},
    "Rust": {"src/lib.rs": "pub fn add(a: i32, b: i32) -> i32 { a + b }\n",
             "tests/calc.rs": "use challenge::add;\n\n#[test]\nfn adds() { assert_eq!(add(2, 3), 5); }\n"},
    "Java": {"src/main/java/challenge/Calc.java": "package challenge;\n\npublic class Calc {\n    public static int add(int a, int b) { return a + b; }\n}\n",
             "src/test/java/challenge/CalcTest.java": "package challenge;\n\nimport org.junit.jupiter.api.Test;\n"
                                                      "import static org.junit.jupiter.api.Assertions.*;\n\nclass CalcTest {\n"
                                                      "    @Test\n    void adds() { assertEquals(5, Calc.add(2, 3)); }\n}\n"},
    "C++": {"include/calc.h": "#pragma once\nint add(int a, int b);\n", "src/calc.cpp": '#include "calc.h"\nint add(int a, int b) { return a + b; }\n',
            "tests/test_calc.cpp": '#include "check.h"\n#include "calc.h"\nint main() {\n    CHECK_EQ(add(2, 3), 5);\n    return check_summary();\n}\n'},
}


def main(names: list[str]) -> int:
    failed = []
    for name in names or list(PROJECTS):
        info = LANGUAGES[name]
        with tempfile.TemporaryDirectory(prefix="mi-check-") as tmp:
            root = Path(tmp)
            _write(root, {**PROJECTS[name], **(info.get("scaffold") or {})})
            run = run_tests(root, info["test_command"], timeout_s=600)
        good = run.ok and run.passed >= 1
        print(f"{'ok  ' if good else 'FAIL'} {name}: {run.summary()}", flush=True)
        if not good:
            print(run.output_tail[-3000:], flush=True)
            failed.append(name)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
