"""A whole real interview through the real core over JSON-RPC, on this machine's toolchain: short problem, details on
request, the clock moving the round along, a nudge, part 2, a break, save and resume after a restart, code after time
not counting, and the hire decision. A scripted model answers, so this checks the plumbing on every OS, not the model.
The clock is moved with jump_clock.py, so it takes seconds.
usage: realistic.py OUTDIR [Python|JavaScript]"""
import json, shutil, subprocess, sys, threading, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakeext import Ext

out = Path(sys.argv[1]).resolve(); lang = sys.argv[2] if len(sys.argv) > 2 else "Python"
if out.exists(): shutil.rmtree(out)
out.mkdir(parents=True)
clock = out / "clock"; subprocess.run([sys.executable, str(Path(__file__).with_name("jump_clock.py")), str(clock)], check=True)
offset = 0
def jump(seconds):
    global offset
    offset += seconds
    tmp = clock / "offset.tmp"; tmp.write_text(str(offset)); tmp.replace(clock / "offset")

STATEMENT = ("# Merge bookings\nA calendar.\n## Task\nMerge them.\n## Function signature\nmerge(intervals)\n## Examples\n"
             "### Example 1\n**Input:** [[1,3],[2,6]]\n**Output:** [[1,6]]\n**Explanation:** they overlap.\n"
             "### Example 2\n**Input:** []\n**Output:** []\n**Explanation:** nothing.\n## Constraints\n0 <= n <= 10^5\n")
CASES = [("Overlapping bookings", "[[1, 3], [2, 6]]", "[[1, 6]]"), ("Unsorted bookings", "[[5, 6], [1, 2]]", "[[1, 2], [5, 6]]"),
         ("One booking inside another", "[[1, 10], [2, 3]]", "[[1, 10]]"), ("A single booking", "[[4, 5]]", "[[4, 5]]")]
if lang == "Python":
    code, stub = "intervals.py", "def merge(intervals):\n    raise NotImplementedError\n"
    solved = ("def merge(intervals):\n    out = []\n    for s, e in sorted(intervals):\n        if out and s <= out[-1][1]:\n"
              "            out[-1][1] = max(out[-1][1], e)\n        else:\n            out.append([s, e])\n    return out\n")
    show = "print(merge([[1, 2], [2, 3]]))\n"; shown = "[[1, 3]]"
    def test(a, b, n): return (f"import unittest\nfrom intervals import merge\n\nclass T{n}(unittest.TestCase):\n    def test_it(self):\n"
                               f"        self.assertEqual(merge({a}), {b})\n")
    visible = "test_intervals.py"
else:
    code, stub = "src/intervals.js", "export function merge(intervals) {\n  throw new Error('not implemented');\n}\n"
    solved = ("export function merge(intervals) {\n  const out = [];\n  for (const [s, e] of [...intervals].sort((a, b) => a[0] - b[0])) {\n"
              "    const last = out[out.length - 1];\n    if (last && s <= last[1]) last[1] = Math.max(last[1], e); else out.push([s, e]);\n  }\n  return out;\n}\n")
    show = "console.log(JSON.stringify(merge([[1, 2], [2, 3]])));\n"; shown = "[[1,3]]"
    def test(a, b, n): return (f"import test from 'node:test';\nimport assert from 'node:assert/strict';\nimport {{ merge }} from '../src/intervals.js';\n"
                               f"test('t{n}', () => assert.deepEqual(merge({a}), {b}));\n")
    visible = "test/intervals.test.js"
DRAFT = {"title": "Merge bookings", "summary": "Merge overlapping bookings.", "statement": STATEMENT,
         "starter_files": {code: stub, visible: test(*CASES[0][1:], 0)}, "solution_files": {code: solved},
         "hidden_tests": [{"what": w, "code": test(a, b, i)} for i, (w, a, b) in enumerate(CASES, 1)],
         "prompt": "You have bookings for one room. Return when the room is busy.",
         "follow_up": "Bookings now arrive one at a time.",
         "details": [{"name": n, "answer": a, "why": "It matters."} for n, a in (("Order of the input", "They come in any order."),
                     ("Touching bookings", "Treat them as one block."), ("Empty input", "Return an empty list."), ("Size of the input", "Up to 100,000."))]}
DIMS = ("problem_solving", "coding", "checking_your_work", "communication")
CARD = {"scores": {d: {"score": 3, "evidence": "seen"} for d in DIMS}, "overall": 3, "verdict": "Solid.", "strengths": [], "gaps": [], "next_focus": "Ask about ties."}

def answer(req):
    """The scripted model: calls the tool the last message asks for, then talks."""
    last = req["messages"][-1]
    if "You write challenges" in req["system"]: return {"text": json.dumps(DRAFT)}
    if "You grade" in req["system"]: return {"text": json.dumps(CARD)}
    if last["role"] == "tool": return {"text": "Noted. Go on."}
    for word, tool, args in (("I'm a developer", "start_problem", {}), ("in order", "share_detail", {"id": "d1"}), ("I'm done", "start_follow_up", {})):
        if word in last["text"]: return {"text": "", "toolCalls": [{"id": "c1", "name": tool, "input": args}]}
    return {"text": "Where are you with it?" if "no visible progress" in last["text"] else "Hello."}

stop = False
def model(bridge):
    while not stop:
        for r in sorted(bridge.glob("req-*.json")):
            resp = bridge / r.name.replace("req-", "resp-")
            if resp.exists(): continue
            try: req = json.loads(r.read_text(encoding="utf-8"))
            except (ValueError, OSError): continue   # still being written
            tmp = resp.with_suffix(".tmp"); tmp.write_text(json.dumps(answer(req)), encoding="utf-8"); tmp.replace(resp)
        time.sleep(0.1)

checks = []
def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:400]}); print("PASS" if ok else "FAIL", name, "" if ok else detail, flush=True)
bridge = out / "bridge"; bridge.mkdir(); threading.Thread(target=model, args=(bridge,), daemon=True).start()
def ext(log): return Ext(bridge, out / "home", out / log, str(clock / "site"))
x = ext("events.jsonl")
def evs(typ): return [e for e in x.events if e.get("type") == typ]
def state(): return evs("state")[-1]["state"]
try:
    pv = x.call("challenge.generate", {"kind": "algorithms", "round": "algorithms", "language": lang, "minutes": 45, "mode": "real",
                                       "runCode": True, "workspaceRoot": str(out / "ws")})
    folder = Path(pv["folder"])
    files = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    check("the workspace has no tests and no problem page", not any("test" in f or f == "PROBLEM.md" for f in files), files)
    x.call("session.start", {"generatedId": pv["id"]})
    check("starts with introductions, counting down from 45 minutes", state()["current_stage"] == "intro" and state()["left_s"] > 2690, state())
    x.call("session.message", {"text": "I'm a developer."})
    page = folder / "PROBLEM.md"
    check("the short problem opens after introductions", evs("problem") and DRAFT["prompt"] in page.read_text(encoding="utf-8"))
    x.call("session.message", {"text": "Are they in order?"})
    text = page.read_text(encoding="utf-8")
    check("the detail asked about is pinned, and no other", "any order" in text and "one block" not in text, text)
    jump(270); x.call("session.tick")
    check("the interviewer nudges after four quiet minutes", any(e.get("nudge") for e in evs("message")))
    (folder / code).write_text(solved + show, encoding="utf-8")
    x.call("session.runTests")
    check("running the code shows its output", evs("run") and shown in evs("run")[-1]["output"], evs("run")[-1:])
    (folder / code).write_text(solved, encoding="utf-8")
    x.call("session.message", {"text": "I'm done with this."})
    check("part 2 opens", state()["follow_up"] and "Part 2" in page.read_text(encoding="utf-8"))
    x.call("session.pause"); before = state()["left_s"]; x.call("session.saveForLater"); x.close(); jump(9000)
    x = ext("events2.jsonl")
    sv = x.call("saved.get"); x.call("session.resumeSaved"); x.call("session.resume")
    check("a saved interview comes back with the same time left", sv["mode"] == "real" and abs(state()["left_s"] - before) <= 3, (before, state()["left_s"]))
    jump(state()["left_s"] - 295); x.call("session.tick")
    check("coding stops with five minutes left", state()["current_stage"] == "questions" and state()["locked"], state())
    (folder / code).write_text("too late", encoding="utf-8")
    jump(300); x.call("session.tick")
    card = evs("scorecard")[-1]["card"]
    check("the clock ends the round with a hire decision", card["decision"] == "Leaning hire" and card["real"]["ended_by_clock"], card)
    check("the code from before time ran out is what counts", card["hidden_tests"]["passed"] == card["hidden_tests"]["total"] == 4, card["hidden_tests"])
    check("the scorecard says what was asked", [d["asked"] for d in card["real"]["details"]] == [True, False, False, False] and card["real"]["breaks"] == 1, card["real"])
    check("no errors on the way", not evs("error"), evs("error"))
except Exception as e:
    traceback.print_exc(); check("no crash", False, f"{type(e).__name__}: {e}")
stop = True
x.close()
ok = all(c["ok"] for c in checks)
(out / "report.json").write_text(json.dumps(checks, indent=1), encoding="utf-8")
print(f"{sum(c['ok'] for c in checks)}/{len(checks)} checks passed"); sys.exit(0 if ok else 1)
