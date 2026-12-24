"""Scripted model for the conversation-round flow (CI on Windows, macOS and Linux). Not a real-model test: it checks
the plumbing (catalog, generation checks, session, save and resume, grading) on each OS.
usage: canned_conversation.py BRIDGE_DIR"""
import json, time, sys
from pathlib import Path
b = Path(sys.argv[1]); b.mkdir(parents=True, exist_ok=True)
def q(stage, t): return {"stage": stage, "question": t, "strong_answer": ["alpha point here x", "beta point here y", "gamma point here z"], "follow_ups": ["Why?"]}
n = 0
while not (b / "DONE").exists():
    for r in sorted(b.glob("req-*.json")):
        resp = b / r.name.replace("req-", "resp-")
        if resp.exists(): continue
        d = json.loads(r.read_text()); s = d["system"]; n += 1
        if "You plan rounds" in s:
            beh = "Round: Behavioural" in d["messages"][0]["text"]
            qs = [q("story_1", f"Tell me about a time number one {n}?"), q("story_2", f"Describe a conflict number two {n}?"), q("story_3", f"Tell me about failure three {n}?")] if beh else \
                 [q("core", f"What is concept {i} number {n} really about?") for i in range(3)] + [q("deep_dive", f"How does internal {n} work underneath?"), q("scenario", f"Your system broke at noon {n}, what now?")]
            text = json.dumps({"title": f"Round {n}", "summary": "Covers things.", "statement": "# R\n## What this round covers\n- stuff\n## How it works\nTalk.\n## Tips\n- x\n", "questions": qs})
        elif "You grade" in s:
            dims = [l.split(":")[0][2:] for l in d["messages"][0]["text"].split("\n") if l.startswith("- ") and ":" in l][:7]
            text = json.dumps({"scores": {k: {"score": 3, "evidence": "e"} for k in dims}, "overall": 3, "verdict": "ok", "strengths": [], "gaps": [], "next_focus": "examples"})
        else:
            text = "Thanks. What would you do next?"
        tmp = resp.with_suffix(".tmp"); tmp.write_text(json.dumps({"text": text})); tmp.rename(resp)
    time.sleep(0.3)
