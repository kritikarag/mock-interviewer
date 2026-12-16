# Canned model for UI mechanics repro only (not a real-model test).
import json, time, sys
from pathlib import Path
b = Path(sys.argv[1])
draft = {"title": "Sum of list", "summary": "Add numbers.", "statement": "# Sum of list\nImplement total(xs).",
 "starter_files": {"total.py": "def total(xs):\n    return -1\n", "test_total.py": "import unittest\nfrom total import total\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(total([1, 2]), 3)\n    def test_empty(self):\n        self.assertEqual(total([]), 0)\n"},
 "solution_files": {"total.py": "def total(xs):\n    return sum(xs)\n"}}
while not (b / "DONE").exists():
    for r in sorted(b.glob("req-*.json")):
        resp = b / r.name.replace("req-", "resp-")
        if resp.exists(): continue
        d = json.loads(r.read_text())
        text = json.dumps(draft) if "You write challenges" in d["system"] else "Noted."
        tmp = resp.with_suffix(".tmp"); tmp.write_text(json.dumps({"text": text})); tmp.rename(resp)
    time.sleep(0.5)
