"""Grill me on my project, through the real core with a real model answering via the bridge.

usage: project.py OUTDIR [SOURCE]
  SOURCE left out: a small job-queue service is written to OUTDIR/proj (with a git history, a .env file, a
    lockfile and node_modules that must be skipped, and a real weakness: an HTTP call with no timeout). A whole
    round runs on it with scripted candidate answers, including a claim the code contradicts.
  SOURCE a public GitHub link: the repository is cloned and only the question plan is made and checked.
Writes report.json, plan.json and transcript.json.
"""
import json, shutil, subprocess, sys, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakeext import Ext

out = Path(sys.argv[1]); source = sys.argv[2] if len(sys.argv) > 2 else ""
if out.exists(): shutil.rmtree(out)
out.mkdir(parents=True)
home = out / "home"; data = home / ".mock-interviewer"
checks = []
def check(name, ok, detail=""):
    checks.append({"check": name, "ok": bool(ok), "detail": str(detail)[:600]}); print(("PASS " if ok else "FAIL ") + name, "" if ok else detail, flush=True)
    (out / "report.json").write_text(json.dumps(checks, indent=1))
def evs(ext, typ, since=0): return [e for e in ext.events[since:] if e.get("type") == typ]

FILES = {
    "README.md": "# relay\n\nA small service that accepts webhook jobs over HTTP, queues them in SQLite and delivers them to "
                 "customer endpoints with retries.\n\n## Run\n\n    pip install -r requirements.txt\n    python -m relay.app\n",
    "requirements.txt": "flask==3.0.3\nrequests==2.32.3\n",
    "relay/__init__.py": "",
    "relay/app.py": '''from flask import Flask, jsonify, request

from .queue import JobQueue

app = Flask(__name__)
queue = JobQueue("relay.db")


@app.post("/jobs")
def create_job():
    body = request.get_json(force=True)
    if "url" not in body:
        return jsonify(error="url is required"), 400
    job_id = queue.push(body["url"], body.get("payload", {}))
    return jsonify(id=job_id), 202


@app.get("/jobs/<int:job_id>")
def get_job(job_id):
    job = queue.get(job_id)
    if job is None:
        return jsonify(error="not found"), 404
    return jsonify(job)


if __name__ == "__main__":
    app.run(port=8080)
''',
    "relay/queue.py": '''import json
import sqlite3
import time


class JobQueue:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY, url TEXT, payload TEXT, "
                        "status TEXT, attempts INTEGER DEFAULT 0, next_at REAL DEFAULT 0)")

    def push(self, url, payload):
        cur = self.db.execute("INSERT INTO jobs (url, payload, status) VALUES (?, ?, 'queued')", (url, json.dumps(payload)))
        self.db.commit()
        return cur.lastrowid

    def next_due(self):
        row = self.db.execute("SELECT id, url, payload, attempts FROM jobs WHERE status = 'queued' AND next_at <= ? "
                              "ORDER BY id LIMIT 1", (time.time(),)).fetchone()
        return row

    def mark(self, job_id, status, attempts, next_at=0):
        self.db.execute("UPDATE jobs SET status = ?, attempts = ?, next_at = ? WHERE id = ?", (status, attempts, next_at, job_id))
        self.db.commit()

    def get(self, job_id):
        row = self.db.execute("SELECT id, url, status, attempts FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(zip(["id", "url", "status", "attempts"], row)) if row else None
''',
    "relay/worker.py": '''import json
import time

import requests

from .queue import JobQueue

MAX_ATTEMPTS = 5


def deliver(url, payload):
    resp = requests.post(url, json=payload)
    return 200 <= resp.status_code < 300


def run(queue: JobQueue):
    while True:
        row = queue.next_due()
        if row is None:
            time.sleep(1)
            continue
        job_id, url, payload, attempts = row
        ok = deliver(url, json.loads(payload))
        if ok:
            queue.mark(job_id, "done", attempts + 1)
        elif attempts + 1 >= MAX_ATTEMPTS:
            queue.mark(job_id, "failed", attempts + 1)
        else:
            queue.mark(job_id, "queued", attempts + 1, time.time() + 2 ** attempts)


if __name__ == "__main__":
    run(JobQueue("relay.db"))
''',
    "tests/test_queue.py": '''from relay.queue import JobQueue


def test_push_and_get(tmp_path):
    q = JobQueue(str(tmp_path / "t.db"))
    job_id = q.push("https://example.com/hook", {"a": 1})
    assert q.get(job_id)["status"] == "queued"
''',
    ".env": "SIGNING_SECRET=very-secret-value-123\n",
    "package-lock.json": "{}\n",
    "node_modules/x/index.js": "module.exports = 1\n",
}

# Candidate answers, by stage order. The walk-through answer claims a timeout that the code doesn't have.
ANSWERS = [
    "relay is a webhook delivery service I built on my own: you POST a job with a URL and a payload, it stores it in SQLite, and a worker delivers it with retries and exponential backoff.",
    "There's a Flask app that accepts jobs and writes them to a SQLite table, and a separate worker process that polls for due jobs, posts them to the customer URL and updates the status.",
    "I picked SQLite because it's one file and needs no server, and polling because it's simple. With more traffic I'd move to Postgres with SKIP LOCKED or a real queue like SQS.",
    "deliver posts the payload and treats any 2xx as success. Every request has a 10 second timeout, so a slow customer endpoint can't block the worker.",
    "If a customer endpoint is down we retry with backoff up to five times and then mark the job failed. If the worker crashes, queued jobs just wait in the database until it restarts.",
    "I'd add a timeout and connection pooling, run several workers safely, sign the payloads with HMAC and add metrics for delivery latency and failures.",
]

ext = None
try:
    if source:
        project = source
    else:
        proj = out / "proj"
        for rel, text in FILES.items():
            p = proj / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding="utf-8")
        git = ["git", "-c", "user.name=Dev", "-c", "user.email=dev@example.com"]
        subprocess.run(["git", "init", "-q"], cwd=proj, check=True)
        subprocess.run(["git", "add", "-A"], cwd=proj, check=True)
        subprocess.run([*git, "commit", "-qm", "Accept jobs over HTTP and queue them in SQLite"], cwd=proj, check=True)
        (proj / "relay" / "worker.py").write_text(FILES["relay/worker.py"] + "\n", encoding="utf-8")
        subprocess.run([*git, "commit", "-qam", "Retry failed deliveries with exponential backoff"], cwd=proj, check=True)
        project = str(proj)

    ext = Ext(out / "bridge", home, out / "events.jsonl")
    cat = ext.call("catalog.get")
    check("every field offers 'Grill me on my project'", all("project" in f["rounds"] for f in cat["fields"]))
    t = time.time()
    prev = ext.call("challenge.generate", {"round": "project", "field": "swe", "difficulty": "medium", "minutes": 30,
                                           "project": project, "projectPart": "all of it" if not source else "",
                                           "workspaceRoot": str(out / "ws")})
    check("the project was read and a question plan made", prev.get("id") and prev.get("project"), prev)
    p = prev.get("project") or {}
    check("the preview says what was read", p.get("files", 0) > 0 and p.get("lines", 0) > 0 and p.get("name"), p)
    check("the preview has a 'what I understood' summary", len(p.get("understood", "")) > 60, p.get("understood"))
    gen_dir = next((data / "generated").glob("*/challenge.json"))
    draft = json.loads(gen_dir.read_text())["draft"]
    (out / "plan.json").write_text(json.dumps(draft, indent=1))
    reqs = sorted((out / "bridge").glob("req-*.json"))
    first_prompt = json.loads(reqs[0].read_text())["messages"][0]["text"] if reqs else ""
    if not source:
        check("secrets, dependencies and lockfiles never reach the model",
              "very-secret-value" not in first_prompt and "node_modules" not in first_prompt and "package-lock" not in first_prompt)
        check("the git history reaches the model", "Retry failed deliveries" in first_prompt)
        check("the plan asks about the missing timeout or retries", any(
            any(w in (q["question"] + " ".join(q.get("strong_answer", []))).lower() for w in ("timeout", "hang", "slow"))
            for q in draft["questions"]), [q["question"] for q in draft["questions"]])
    refs = [r for q in draft["questions"] for r in q.get("refs") or []]
    root = Path(p.get("root") or project)
    def ref_ok(r):
        f = root / r["path"]
        return f.is_file() and 1 <= int(r["start"]) <= int(r["end"]) <= len(f.read_text(encoding="utf-8", errors="replace").splitlines()) + 1
    check("questions point at real files and lines", refs and all(ref_ok(r) for r in refs), refs)
    print(f"plan made in {time.time() - t:.0f}s, {len(reqs)} model request(s)", flush=True)

    if not source:
        n = len(ext.events)
        st = ext.call("session.start", {"generatedId": prev["id"], "style": "strict", "stuckMinutes": 10,
                                        "correction": "The worker is a separate process, not a thread."})
        check("session.start runs the project format", st.get("format") == "project", st)
        greet = evs(ext, "message", n)
        check("the interviewer greets and asks a first question", greet and "?" in greet[-1]["text"], greet[-1:])
        transcript = [("interviewer", greet[-1]["text"] if greet else "")]
        for i, answer in enumerate(ANSWERS):
            n = len(ext.events)
            ext.call("session.message", {"text": answer})
            msgs = evs(ext, "message", n)
            transcript += [("candidate", answer), ("interviewer", msgs[-1]["text"] if msgs else "")]
            if i < len(ANSWERS) - 1:
                n = len(ext.events); ext.call("session.nextStage")
                msgs = evs(ext, "message", n)
                transcript.append(("interviewer", msgs[-1]["text"] if msgs else ""))
        (out / "transcript.json").write_text(json.dumps(transcript, indent=1))
        shown = evs(ext, "showCode")
        check("the interviewer opened code in the editor (show_code)", shown and all(Path(e["path"]).is_file() for e in shown), shown[:3])
        check("opened files are inside the project", all(Path(e["path"]).resolve().is_relative_to(Path(project).resolve()) for e in shown))
        n = len(ext.events)
        ext.call("session.end")
        card = (evs(ext, "scorecard", n) or [{}])[-1].get("card", {})
        check("a scorecard came back", card.get("overall"), card)
        claims = card.get("claims") or []
        check("the scorecard lists claims checked against the code", claims, card)
        check("the false timeout claim was caught", any(c["verdict"] != "matches" and "timeout" in (c["said"] + c["code_shows"]).lower() for c in claims), claims)
        check("the grader scored accuracy", "accuracy" in card.get("scores", {}), card.get("scores"))
        (out / "scorecard.json").write_text(json.dumps(card, indent=1))
except Exception:
    check("test ran to the end", False, traceback.format_exc())
finally:
    if ext:
        (out / "bridge" / "DONE").write_text("done")
        try: ext.close()
        except Exception: pass
print(f"{sum(c['ok'] for c in checks)}/{len(checks)}")
(out / "result.json").write_text(json.dumps({"ok": all(c["ok"] for c in checks), "checks": len(checks),
                                             "failed": [c for c in checks if not c["ok"]]}, indent=1))
