"""Answers the website's bridge folder with canned replies, for checking the page's mechanics in a browser.
Not a model test: tools/e2e/MODEL_BRIEF.md describes the real-model runs.  Usage: python canned_bridge.py BRIDGE_DIR"""
import json
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "core")]
from test_app import DRAFT, card_for  # noqa: E402

bridge = Path(sys.argv[1])
bridge.mkdir(parents=True, exist_ok=True)
replies = iter(["Hi! This is a practical coding round. Start by asking me anything about the requirements.",
                "Good question: assume the list holds only integers. What edge cases do you see?",
                "Sounds good. Tell me your plan before you code."] + ["Noted. Keep going."] * 1000)
while not (bridge / "DONE").exists():
    for req in sorted(bridge.glob("req-*.json")):
        resp = bridge / req.name.replace("req-", "resp-")
        if resp.exists():
            continue
        role = json.loads(req.read_text(encoding="utf-8")).get("role")
        text = json.dumps(DRAFT) if role == "generator" else json.dumps(card_for("coding")) if role == "grader" else next(replies)
        tmp = resp.with_suffix(".tmp")
        tmp.write_text(json.dumps({"text": text}), encoding="utf-8")
        tmp.rename(resp)
    time.sleep(0.3)
