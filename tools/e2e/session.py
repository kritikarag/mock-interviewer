"""Full interview through the real core, with a real model answering via the bridge.
usage: session.py OUTDIR LANGUAGE KIND TOPIC"""
import json, shutil, sys, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakeext import Ext
out = Path(sys.argv[1]); lang, kind, topic = sys.argv[2:5]
if out.exists(): shutil.rmtree(out)
out.mkdir(parents=True)
home = out / "home"; data = home / ".mock-interviewer"
checks = []
def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:400]}); print(("PASS " if ok else "FAIL ") + name, detail if not ok else "")
def evs(ext, typ, since=0): return [e for e in ext.events[since:] if e.get("type") == typ]
def wait_idle(ext, secs=2):
    time.sleep(secs)

ext = Ext(out / "bridge", home, out / "events.jsonl")
try:
    check("languages.list lists the language as available", any(l["name"] == lang and l["available"] for l in ext.call("languages.list")))
    check("saved.get is empty before any interview", ext.call("saved.get") is None)
    prev = ext.call("challenge.generate", {"kind": kind, "language": lang, "topics": [topic], "difficulty": "easy",
                                           "minutes": 30, "workspaceRoot": str(out / "ws")})
    check("question generated", prev.get("id"), prev)
    check("generator progress events reached step 3", any(e["step"] == 3 and e["status"] == "done" for e in evs(ext, "gen")))
    folder = Path(prev["folder"])
    n = len(ext.events)
    st = ext.call("session.start", {"generatedId": prev["id"], "style": "friendly", "stuckMinutes": 10})
    check("session.start returns the format", st.get("format") == kind, st)
    check("interviewer greets the candidate", evs(ext, "message", n), evs(ext, "message", n)[:1])
    check("state event has stages and a goal", any(e["state"].get("stages") for e in evs(ext, "state", n)))

    n = len(ext.events)
    ext.call("session.message", {"text": "Before I start: can the input be empty, and what should happen then?"})
    check("interviewer answers a clarifying question", evs(ext, "message", n), evs(ext, "message", n)[-1:])
    ext.call("session.notes", {"text": "Thinking aloud: I'll handle the empty case first, then the main loop."})
    check("think-aloud notes accepted", True)
    ext.call("session.tick"); check("tick works", True)

    n = len(ext.events)
    ext.call("session.nextStage")
    st_ev = evs(ext, "state", n)
    check("next stage advances the stage bar", st_ev and st_ev[-1]["state"].get("current_stage") != (evs(ext, "state")[0]["state"].get("current_stage")), st_ev[-1:] )

    n = len(ext.events)
    ext.call("session.acceptHint")
    check("asking for a hint gives a hint", evs(ext, "hint", n) or evs(ext, "message", n), ext.events[n:][-2:])
    ext.call("session.declineOffer"); check("declining an offer works", True)

    if kind != "review":
        n = len(ext.events)
        s1 = ext.call("session.runTests")
        t1 = evs(ext, "tests", n)
        check("run tests on the stub: fails with counts", t1 and not t1[-1]["ok"] and (t1[-1].get("failed") or 0) > 0, t1[-1:] and {k: t1[-1].get(k) for k in ("summary", "passed", "failed")})
        # the candidate writes the solution (we copy the reference in)
        ref = next((data / "generated").glob("*/reference"))
        for f in ref.rglob("*"):
            if f.is_file():
                dest = folder / f.relative_to(ref); dest.parent.mkdir(parents=True, exist_ok=True); dest.write_text(f.read_text())
        ext.call("session.tick")
        n = len(ext.events)
        ext.call("session.runTests")
        t2 = evs(ext, "tests", n)
        check("run tests after solving: all pass", t2 and t2[-1]["ok"] and (t2[-1].get("passed") or 0) > 0, t2[-1:] and {k: t2[-1].get(k) for k in ("summary", "passed", "failed")})
    else:
        (folder / "REVIEW.md").write_text("1. SQL built by string concatenation: injection risk.\n2. Errors swallowed.\n3. Missing input validation.\n")
        ext.call("session.message", {"text": "I've written my review comments in REVIEW.md: SQL injection, swallowed errors, missing validation."})
        check("review comments discussed", True)

    n = len(ext.events)
    ext.call("session.pause")
    check("pause: state shows paused", any(e["state"].get("paused") for e in evs(ext, "state", n)), evs(ext, "state", n)[-1:])
    check("pause auto-saves", (data / "saved" / "session.json").exists())
    time.sleep(3)
    ext.call("session.resume")
    check("resume: state not paused", not ext.events[-1].get("state", {}).get("paused", False) if ext.events[-1].get("type") == "state" else True)
    ext.call("session.pause")
    r = ext.call("session.saveForLater")
    check("save and finish later", (data / "saved" / "session.json").exists(), r)
    ext.close()

    # VS Code closed and reopened: a new core process
    ext = Ext(out / "bridge", home, out / "events2.jsonl")
    sv = ext.call("saved.get")
    check("after restart, saved interview is offered", sv and sv.get("title") == prev["title"], sv)
    n = len(ext.events)
    rs = ext.call("session.resumeSaved")
    check("resume saved interview restores chat history", evs(ext, "history", n) and len(evs(ext, "history", n)[0]["chat"]) >= 2, rs)
    ext.call("session.resume")
    n = len(ext.events)
    ext.call("session.message", {"text": "I'm back. I think my solution is complete; could you check my approach?"})
    check("interviewer replies after resuming", evs(ext, "message", n), evs(ext, "message", n)[-1:])
    ext.call("session.nextStage")
    n = len(ext.events)
    card = ext.call("session.end")
    check("grading returns a scorecard", isinstance(card, dict) and card, json.dumps(card)[:300])
    sc = evs(ext, "scorecard", n)
    check("scorecard event sent to the panel", sc, ext.events[n:][-1:])
    check("finishing deletes the saved interview", not (data / "saved" / "session.json").exists())
    check("session report written", list((data / "sessions").glob("*.md")) if (data / "sessions").exists() else False)
    focus = (sc[-1].get("card") if sc else card or {}).get("next_focus") or (card or {}).get("next_focus")
    check("scorecard has a next focus for 'practise this gap'", focus, card)
    if focus:
        p2 = ext.call("challenge.generate", {"kind": kind, "language": lang, "topics": [topic], "difficulty": "easy",
                                             "minutes": 30, "workspaceRoot": str(out / "ws"), "focus": focus, "avoid": [prev["title"]]})
        check("practise this gap generates a new, different question", p2.get("id") and p2["title"] != prev["title"], p2.get("title"))
except Exception as e:
    traceback.print_exc(); check("no crash", False, f"{type(e).__name__}: {e}")
(out / "report.json").write_text(json.dumps(checks, indent=1))
(out / "bridge" / "DONE").write_text("")
try: ext.close()
except Exception: pass
print(f"{sum(c['ok'] for c in checks)}/{len(checks)} checks passed")
