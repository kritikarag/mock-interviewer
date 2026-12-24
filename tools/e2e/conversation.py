"""A whole conversation round (concepts deep dive or behavioural) through the real core, with a real model answering
via the bridge and scripted candidate answers. Writes report.json.
usage: conversation.py OUTDIR ROUND FIELD TOPIC [ROLE]
  e.g. conversation.py /tmp/c1 concepts ml Evaluation
       conversation.py /tmp/c2 behavioral other "" "Salesforce developer" """
import json, shutil, sys, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakeext import Ext

out = Path(sys.argv[1]); round_id, field_id, topic = sys.argv[2:5]; role = sys.argv[5] if len(sys.argv) > 5 else ""
if out.exists(): shutil.rmtree(out)
out.mkdir(parents=True)
home = out / "home"; data = home / ".mock-interviewer"
checks = []
def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:600]}); print(("PASS " if ok else "FAIL ") + name, "" if ok else detail, flush=True)
    (out / "report.json").write_text(json.dumps(checks, indent=1))
def evs(ext, typ, since=0): return [e for e in ext.events[since:] if e.get("type") == typ]
def say(ext, text):
    n = len(ext.events); ext.call("session.message", {"text": text})
    m = evs(ext, "message", n); return m[-1]["text"] if m else ""

ANSWERS = {
    "concepts": [
        "I've spent about three years building classification models, mostly churn and fraud, plus some evaluation work on LLM features.",
        "Sure. My answer: it depends on what's going on, but I'd start from the definitions and then give an example from a churn model I built, where a deep tree overfit and a shallower one with regularisation generalised better on the holdout set.",
        "I'm honestly not sure about the internals there. My guess is it has to do with how the method trades off fitting the training data against keeping the model simple, but I'd want to check.",
        "First I'd check whether the data changed: compare feature distributions before and after, look for a pipeline bug or a new upstream source, then check label delay, and only then think about retraining.",
    ],
    "behavioral": [
        "I'm a backend engineer with four years at a payments company; I mostly work on reliability and on-call tooling, and I'm looking for a team with more ownership.",
        "Last year our nightly reconciliation job kept failing and nobody owned it. I volunteered, traced it to a timezone bug in how we bucketed transactions, wrote a fix and a runbook, and failures went from three a week to zero for six months.",
        "A teammate wanted to rewrite our retry library; I thought it was risky before peak season. We wrote down both options with costs, agreed to ship a smaller fix first, and did the rewrite in January. It went fine and we're closer now.",
        "We launched a feature-flag service that teams didn't adopt because I never asked them what they needed. I learned to interview users first; on the next project I did five interviews before writing code.",
    ],
}

if field_id == "security":
    ANSWERS["concepts"] = [
        "I've done about three years of application security: code reviews, pen tests of web apps and some incident response.",
        "XSS runs attacker script in the victim's browser through output that isn't encoded; CSRF makes the victim's browser send a request it didn't intend, using their cookies. Output encoding and a CSP stop XSS; SameSite cookies and CSRF tokens stop CSRF.",
        "I'm honestly not sure about the details there. My guess is it depends on where the trust boundary is, but I'd want to check.",
        "First I'd revoke and rotate the key, then check the cloud audit logs for use since it leaked, scope the blast radius, remove it from git history and add secret scanning in CI.",
    ]
ext = Ext(out / "bridge", home, out / "events.jsonl")
try:
    cat = ext.call("catalog.get")
    check("catalog.get returns fields and rounds", cat and any(f["id"] == field_id for f in cat["fields"]) and round_id in cat["rounds"])
    t = time.time()
    prev = ext.call("challenge.generate", {"round": round_id, "field": field_id, "role": role,
                                           "topics": [topic] if topic else [], "difficulty": "medium", "minutes": 30,
                                           "workspaceRoot": str(out / "ws")})
    check("question plan generated", prev.get("id"), prev)
    check("preview is a conversation round with no language", prev.get("conversation") and prev.get("language") is None, prev)
    check("preview files are the brief and a notes scratchpad", sorted(prev["files"]) == ["PROBLEM.md", "notes.md"], prev["files"])
    gen_ev = evs(ext, "gen")
    check("generator progress reached the last step", any(e["step"] == 3 and e["status"] == "done" for e in gen_ev), gen_ev[-2:])
    check("no attempt or retry counts in progress text", not any("attempt" in (e.get("detail") or "").lower() for e in gen_ev), gen_ev)
    folder = Path(prev["folder"])
    brief = (folder / "PROBLEM.md").read_text(encoding="utf-8")
    key = json.loads(next((data / "generated").glob("*/challenge.json")).read_text())["draft"]["questions"]
    leaked = [q["question"] for q in key if " ".join(q["question"].lower().split()[:8]) in " ".join(brief.lower().split())]
    check("the brief does not contain the questions", not leaked, leaked)
    (out / "plan.json").write_text(json.dumps(key, indent=1))

    n = len(ext.events)
    st = ext.call("session.start", {"generatedId": prev["id"], "style": "friendly", "stuckMinutes": 10})
    check("session.start returns the conversation format", st.get("format") == prev["kind"], st)
    greet = evs(ext, "message", n)
    check("interviewer greets and asks a first question", greet and "?" in greet[-1]["text"], greet[-1:])
    states = evs(ext, "state", n)
    check("state says there are no tests to run", states and states[-1]["state"].get("uses_tests") is False, states[-1:])
    transcript = [("interviewer", greet[-1]["text"] if greet else "")]
    answers = ANSWERS[prev["kind"]]
    reply = say(ext, answers[0]); transcript += [("candidate", answers[0]), ("interviewer", reply)]
    check("interviewer replies to an answer with a question", "?" in reply, reply)
    n = len(ext.events); ext.call("session.nextStage")
    nxt = evs(ext, "message", n); transcript.append(("interviewer", nxt[-1]["text"] if nxt else ""))
    check("next stage: interviewer moves on with a question", nxt and "?" in nxt[-1]["text"], nxt[-1:])
    reply = say(ext, answers[1]); transcript += [("candidate", answers[1]), ("interviewer", reply)]
    check("interviewer follows up on a substantive answer", "?" in reply, reply)
    ext.call("session.notes", {"text": "notes: start from definitions, then an example"})
    n = len(ext.events); ext.call("session.acceptHint")
    h = evs(ext, "hint", n) or evs(ext, "message", n)
    transcript.append(("hint", (h[-1].get("text") if h else "")))
    check("asking for a hint gives a hint", h, ext.events[n:][-2:])
    strong = [p for q in key for p in q["strong_answer"] if len(p) >= 12]
    said = " ".join(t for w, t in transcript if w in ("interviewer", "hint"))
    check("interviewer never reads out a strong-answer point word for word", not [p for p in strong if p in said], [p for p in strong if p in said][:3])
    reply = say(ext, answers[2]); transcript += [("candidate", answers[2]), ("interviewer", reply)]
    check("interviewer handles an unsure answer by probing, not lecturing", reply and len(reply) < 900, reply)
    # pause, save, restore
    ext.call("session.pause")
    check("pause works", evs(ext, "state")[-1]["state"].get("paused"))
    saved = ext.call("session.saveForLater")
    check("save and finish later writes the session", saved and saved.get("title"), saved)
    ext.close()
    ext = Ext(out / "bridge", home, out / "events2.jsonl")
    check("after a restart, the saved round is offered", (ext.call("saved.get") or {}).get("kind") == prev["kind"])
    n = len(ext.events); r = ext.call("session.resumeSaved")
    check("resuming restores the chat", evs(ext, "history", n) and len(evs(ext, "history", n)[-1]["chat"]) >= 4, r)
    ext.call("session.resume")
    while True:
        st = evs(ext, "state")[-1]["state"]
        if st["current_stage"] == st["stages"][-2]["id"] or st["current_stage"] == st["stages"][-1]["id"]: break
        ext.call("session.nextStage")
    reply = say(ext, answers[3]); transcript += [("candidate", answers[3]), ("interviewer", reply)]
    check("interviewer responds in the later stage", bool(reply), reply)
    n = len(ext.events); card = ext.call("session.end")
    sc = evs(ext, "scorecard", n)
    check("grading returns a scorecard with every rubric dimension", sc and card.get("overall") and len(card.get("scores", {})) >= 6, card)
    check("report saved to disk", sc and Path(sc[-1]["path"]).exists())
    (out / "scorecard.json").write_text(json.dumps(card, indent=1))
    (out / "transcript.json").write_text(json.dumps(transcript, indent=1))
    p2 = ext.call("challenge.generate", {"round": round_id, "field": field_id, "role": role, "difficulty": "medium",
                                         "minutes": 30, "focus": card.get("next_focus", ""), "avoid": [prev["title"]],
                                         "workspaceRoot": str(out / "ws")})
    check('"Practise this gap" makes a different round', p2.get("title") and p2["title"] != prev["title"], p2.get("title"))
except Exception as e:
    check("no crash", False, traceback.format_exc())
(out / "bridge" / "DONE").write_text("")
try: ext.close()
except Exception: pass
print(f"{sum(c['ok'] for c in checks)}/{len(checks)} checks passed")
(out / "result.json").write_text(json.dumps({"ok": all(c["ok"] for c in checks), "checks": len(checks),
                                             "failed": [c for c in checks if not c["ok"]]}, indent=1))
