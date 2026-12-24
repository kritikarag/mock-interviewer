# Canned model for UI mechanics repro only (not a real-model test).
import json, time, sys
from pathlib import Path
b = Path(sys.argv[1])
draft = {"title": "Sum of list", "summary": "Add numbers.", "statement": "# Sum of list\nAdd up numbers.\n## Task\nImplement total(xs).\n## Function signature\n```python\ndef total(xs): ...\n```\n## Interface\nSame as above.\n## Examples\n### Example 1\n**Input:** [1, 2]\n**Output:** 3\n**Explanation:** 1 + 2 = 3.\n### Example 2\n**Input:** []\n**Output:** 0\n**Explanation:** empty sum.\n## Constraints\n0 <= n <= 100\n",
 "starter_files": {"total.py": "def total(xs):\n    return -1\n", "test_total.py": "import unittest\nfrom total import total\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(total([1, 2]), 3)\n    def test_empty(self):\n        self.assertEqual(total([]), 0)\n"},
 "solution_files": {"total.py": "def total(xs):\n    return sum(xs)\n"},
 "hidden_tests": [{"what": "Negative numbers", "code": "import unittest\nfrom total import total\n\nclass H(unittest.TestCase):\n    def test_it(self):\n        self.assertEqual(total([-1, -2]), -3)\n"}, {"what": "A single number", "code": "import unittest\nfrom total import total\n\nclass H(unittest.TestCase):\n    def test_it(self):\n        self.assertEqual(total([7]), 7)\n"}, {"what": "Floats", "code": "import unittest\nfrom total import total\n\nclass H(unittest.TestCase):\n    def test_it(self):\n        self.assertEqual(total([0.5, 0.25]), 0.75)\n"}, {"what": "A long list", "code": "import unittest\nfrom total import total\n\nclass H(unittest.TestCase):\n    def test_it(self):\n        self.assertEqual(total(list(range(100))), 4950)\n"}]}
while not (b / "DONE").exists():
    for r in sorted(b.glob("req-*.json")):
        resp = b / r.name.replace("req-", "resp-")
        if resp.exists(): continue
        d = json.loads(r.read_text())
        text = json.dumps(draft) if "You write challenges" in d["system"] else "Noted."
        tmp = resp.with_suffix(".tmp"); tmp.write_text(json.dumps({"text": text})); tmp.rename(resp)
    time.sleep(0.5)
