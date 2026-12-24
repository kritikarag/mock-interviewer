"""Grill me on my project: reading the candidate's repository, planning questions about it, and the interviewer's
read-only project tools. Scripted model, no API calls."""
import json
import subprocess

import pytest

from mockinterviewer.content.generator import GenerationError, Spec, check_project_plan, generate, resolve, understood_section
from mockinterviewer.content.project import ProjectError, ProjectReader, redact, resolve_source
from mockinterviewer.formats import get as get_format
from mockinterviewer.formats.catalog import catalog
from mockinterviewer.llm.base import Completion, ToolCall
from mockinterviewer.llm.fake import FakeLLM
from mockinterviewer.saved import restore
from mockinterviewer.session import Session

APP = """import time
import requests

API_KEY = "sk-live-abcdefghijklmnopqrstuvwxyz123456"


def fetch_jobs(url):
    # no timeout here
    return requests.get(url).json()


def run(queue):
    while True:
        job = queue.pop()
        handle(job)
        time.sleep(1)


def handle(job):
    return job["id"]
"""


def make_project(root):
    (root / "jobs").mkdir(parents=True)
    (root / "README.md").write_text("# Job runner\nRuns background jobs from a queue.\n")
    (root / "requirements.txt").write_text("requests\n")
    (root / "jobs" / "worker.py").write_text(APP)
    (root / "jobs" / "store.py").write_text("\n".join(f"line {i}" for i in range(1, 41)) + "\n")
    (root / "tests").mkdir()
    (root / "tests" / "test_worker.py").write_text("def test_handle():\n    assert True\n")
    (root / ".env").write_text("DB_PASSWORD=hunter2\n")
    (root / "id_rsa").write_text("-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----\n")
    (root / "node_modules" / "left-pad").mkdir(parents=True)
    (root / "node_modules" / "left-pad" / "index.js").write_text("module.exports = 1\n")
    (root / "package-lock.json").write_text("{}\n")
    (root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\0\0\0")
    (root / "mock-interviews" / "old").mkdir(parents=True)
    (root / "mock-interviews" / "old" / "PROBLEM.md").write_text("# old round\n")
    return root


# ---- the reader ----------------------------------------------------------------------

def test_reader_skips_secrets_dependencies_and_binaries(tmp_path):
    r = ProjectReader(make_project(tmp_path / "proj"))
    s = r.scan()
    assert sorted(s.files) == ["README.md", "jobs/store.py", "jobs/worker.py", "requirements.txt", "tests/test_worker.py"]
    assert s.skipped >= 4 and s.languages["Python"] > 0
    assert s.picked[0] == "README.md" and s.picked.index("jobs/worker.py") < s.picked.index("tests/test_worker.py")
    d = r.digest()
    assert "hunter2" not in d and "PRIVATE KEY" not in d and "left-pad" not in d and "old round" not in d
    assert "sk-live" not in d and "[redacted]" in d
    assert '<file path="jobs/worker.py"' in d and "    9     return requests.get(url).json()" in d


def test_reader_tools_stay_inside_the_project(tmp_path):
    r = ProjectReader(make_project(tmp_path / "proj"))
    assert "fetch_jobs" in r.read("jobs/worker.py", 7, 9) and "def run" not in r.read("jobs/worker.py", 7, 9)
    for bad in ("../outside.txt", ".env", "node_modules/left-pad/index.js", "nope.py", ""):
        with pytest.raises(ProjectError):
            r.read(bad)
    assert "jobs/worker.py:9:" in r.search("requests.get")
    assert "No lines contain" in r.search("definitely-not-here")
    assert r.line_count("jobs/store.py") == 41


def test_redact_blanks_credentials():
    text = 'token = "abcdef123456"\nkey=AKIAABCDEFGHIJKLMNOP\npassword: "p@ssw0rd!!"\nname = "fine"'
    out = redact(text)
    assert "abcdef123456" not in out and "AKIA" not in out and "p@ssw0rd" not in out and 'name = "fine"' in out


def test_sources(tmp_path):
    proj = make_project(tmp_path / "proj")
    assert resolve_source(str(proj), tmp_path / "data") == (proj.resolve(), "proj")
    for bad in ("", str(tmp_path / "missing"), "https://example.com/a/b", "git@github.com:a/b.git", "https://github.com/a"):
        with pytest.raises(ProjectError):
            resolve_source(bad, tmp_path / "data")


def test_a_local_git_history_is_included(tmp_path):
    proj = make_project(tmp_path / "proj")
    git = ["git", "-c", "user.name=T", "-c", "user.email=t@example.com"]
    subprocess.run(["git", "init", "-q"], cwd=proj, check=True)
    subprocess.run(["git", "add", "-A"], cwd=proj, check=True)
    subprocess.run([*git, "commit", "-qm", "Add the worker loop"], cwd=proj, check=True)
    assert "Add the worker loop" in ProjectReader(proj).digest()


# ---- planning ------------------------------------------------------------------------

BRIEF = ("# Your project: job runner\n## What I understood\nA worker that pulls jobs from a queue (jobs/worker.py).\n"
         "## How it works\nSix stages.\n## Tips\n- Say what you built\n")


def pq(stage, text, refs=None):
    return {"stage": stage, "question": text, "strong_answer": ["the code does X", "a builder would know Y"],
            "follow_ups": ["Why that way?"], **({"refs": refs} if refs is not None else {})}


QS = [
    pq("pitch", "Give me the two-minute version of what this job runner does and what you built."),
    pq("architecture", "Walk me through how a job gets from the queue to being handled."),
    pq("decisions", "Why poll the queue every second instead of blocking on it?", [{"path": "jobs/worker.py", "start": 12, "end": 16}]),
    pq("walkthrough", "fetch_jobs calls requests.get: what happens if that server hangs?", [{"path": "jobs/worker.py", "start": 7, "end": 9}]),
    pq("walkthrough", "Tell me about the run loop and what stops it.", [{"path": "jobs/worker.py", "start": 12, "end": 16}]),
    pq("failure", "A job raises inside handle(). What happens to the worker and the job?"),
    pq("improve", "If you had another week on this, what would you change first and why?"),
]


def plan(questions=QS, **over):
    d = {"title": "Your project: job runner", "summary": "A queue worker; we'll dig into its loop and failure handling.",
         "statement": BRIEF, "questions": questions}
    d.update(over)
    return Completion(json.dumps(d))


def gen(script, tmp_path, **spec):
    proj = make_project(tmp_path / "proj")
    llm = FakeLLM(script)
    g = generate(llm, Spec(round="project", project=str(proj), **spec), tmp_path / "ws", tmp_path / "data")
    return g, llm


def test_project_round_is_in_every_field():
    cat = catalog()
    assert cat["rounds"]["project"]["kind"] == "project" and "project" in cat["workspaces"]
    assert all("project" in f["rounds"] for f in cat["fields"])


def test_generates_a_project_round(tmp_path):
    g, llm = gen([plan()], tmp_path, field_id="security", project_part="the worker loop")
    first = llm.calls[0]["messages"][0].text
    assert llm.calls[0]["system"].startswith("You prepare a mock interview") and "<project>" in first
    assert "the worker loop" in first and "Cybersecurity" in first and "hunter2" not in first
    ch = g.challenge
    assert ch.kind == "project" and ch.project_root == (tmp_path / "proj").resolve() and ch.language is None
    assert "Code: jobs/worker.py:7-9" in ch.answer_diff
    pv = g.preview()
    assert pv["project"]["files"] == 5 and pv["project"]["understood"].startswith("A worker that pulls jobs")
    assert pv["conversation"] and sorted(g.files) == ["PROBLEM.md", "notes.md"]
    assert ch.folder.is_relative_to(tmp_path / "data") and not (tmp_path / "proj" / "mock-interviews" / "notes.md").exists()


def test_plan_with_made_up_code_references_is_sent_back(tmp_path):
    bad = [*QS[:3], pq("walkthrough", "Explain the retry logic in jobs/retry.py please.", [{"path": "jobs/retry.py", "start": 1, "end": 5}]),
           pq("walkthrough", "Explain lines 50 to 60 of the worker for me.", [{"path": "jobs/worker.py", "start": 50, "end": 60}]), *QS[5:]]
    g, llm = gen([plan(bad), plan()], tmp_path)
    assert g.attempts == 2
    feedback = llm.calls[1]["messages"][-1].text
    assert "no readable file 'jobs/retry.py'" in feedback and "lines 50-60 aren't in jobs/worker.py" in feedback


def test_project_plan_checks(tmp_path):
    reader = ProjectReader(make_project(tmp_path / "proj"))
    spec = resolve(Spec(round="project"))
    d = json.loads(plan([QS[0], pq("walkthrough", "Explain the worker module to me in detail.")]).text)
    errs = " ".join(check_project_plan(d, spec, reader))
    assert "needs refs" in errs and "write 7 to 10 questions" in errs and "'architecture'" in errs
    d = json.loads(plan(statement="# x\n## How it works\nhi").text)
    assert "What I understood" in " ".join(check_project_plan(d, spec, reader))
    assert check_project_plan(json.loads(plan().text), spec, reader) == []
    assert understood_section(BRIEF).startswith("A worker that pulls jobs") and understood_section("# x") == ""


def test_bad_source_fails_with_a_clear_message(tmp_path):
    with pytest.raises(GenerationError) as e:
        generate(FakeLLM([]), Spec(round="project", project=str(tmp_path / "nope")), tmp_path / "ws", tmp_path / "data")
    assert "Couldn't find the folder" in str(e.value)


# ---- the interview -------------------------------------------------------------------

class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def card(rubric):
    return {"scores": {d: {"score": 3, "evidence": "e"} for d in rubric}, "overall": 3, "verdict": "ok",
            "strengths": ["knew the loop"], "gaps": [], "next_focus": "timeouts"}


def project_session(tmp_path, script, grader=(), note=""):
    g, _ = gen([plan()], tmp_path)
    events = []
    s = Session(g.challenge, FakeLLM(script, "fake-interviewer"), FakeLLM(list(grader), "fake-grader"), events.append,
                clock=Clock(), data_dir=tmp_path / "data", minutes=45, candidate_note=note)
    return s, events


def test_interviewer_has_project_tools_and_the_plan(tmp_path):
    s, _ = project_session(tmp_path, [Completion("Hi, I read your job runner. Give me the two-minute version.")],
                           note="It's a side project; I built all of it.")
    s.start()
    call = s.interviewer.llm.calls[0]
    names = {t.name for t in call["tools"]}
    assert {"list_project_files", "read_project_file", "search_project", "show_code", "check_claim"} <= names
    assert not names & {"run_tests", "get_diff", "read_answer_key", "list_files"}
    assert "<plan>" in call["system"] and "show_code" in call["system"]
    assert "I built all of it" in call["messages"][0].text
    assert [st["name"] for st in s.state()["stages"]][0] == "Pitch"


def test_show_code_and_claims_reach_the_panel_and_scorecard(tmp_path):
    rubric = get_format("project").rubric
    script = [
        Completion("", [ToolCall("c1", "show_code", {"path": "jobs/worker.py", "start": 7, "end": 9})]),
        Completion("Here's fetch_jobs. What happens if that server hangs?"),
        Completion("", [ToolCall("c2", "read_project_file", {"path": "jobs/worker.py", "start": 7, "end": 9}),
                        ToolCall("c3", "check_claim", {"said": "Every request has a timeout", "verdict": "differs",
                                                       "code_shows": "requests.get(url) has no timeout", "where": "jobs/worker.py:9"})]),
        Completion("I see no timeout on line 9. Walk me through that."),
    ]
    s, events = project_session(tmp_path, script, grader=[Completion(json.dumps(card(rubric)))])
    s.start()
    shown = [e for e in events if e["type"] == "showCode"]
    assert shown and shown[0]["rel"] == "jobs/worker.py" and (shown[0]["start"], shown[0]["end"]) == (7, 9)
    assert shown[0]["path"].endswith("worker.py")
    s.on_message("Every request has a timeout, so it can't hang.")
    tool_results = [m for m in s.interviewer.llm.calls[-1]["messages"] if hasattr(m, "results")]
    assert "    9     return requests.get(url).json()" in tool_results[-1].results[0].content
    assert s.claims[0]["verdict"] == "differs" and s.claims[0]["stage"] == "pitch"
    result = s.end()
    assert result["claims"][0]["said"] == "Every request has a timeout"
    grader_input = s.grader_llm.calls[0]["messages"][0].text
    assert '"claims"' in grader_input and "has no timeout" in grader_input


def test_project_round_saves_and_resumes(tmp_path):
    s, _ = project_session(tmp_path, [Completion("Hi.")], note="I built the worker")
    s.start()
    s.claims.append({"said": "x", "code_shows": "y", "verdict": "matches", "where": "", "stage": "pitch", "at_s": 1})
    s.save_for_later()
    r, _ = restore(tmp_path / "data", FakeLLM([]), FakeLLM([]), lambda e: None, clock=Clock())
    assert r.project is not None and r.project.root == (tmp_path / "proj").resolve()
    assert r.claims and r.candidate_note == "I built the worker" and "show_code" in r.interviewer.tools
