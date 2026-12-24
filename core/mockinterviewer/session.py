"""Session: wires the deterministic core, the agent and the grader together.

The session never talks to a UI directly. It calls `emit(event)` and the host
(the VS Code bridge or the terminal CLI) decides how to show it. That keeps
the agent testable and lets two very different front ends share all of it.

Events emitted: state, message, hint, offer, tests, scorecard, error.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from datetime import date
from pathlib import Path
from typing import Callable

from .agent.grader import grade, to_markdown
from .agent.interviewer import Interviewer
from .agent.prompts import interviewer_system
from .agent.tools import build_tools
from .content import hidden
from .content.bughunt import Challenge
from .engine.clock import SessionClock
from .engine.hints import HintLadder
from .engine.struggle import StruggleConfig, StruggleDetector
from .content.project import ProjectReader
from .formats import CONVERSATION, Format, get as get_format, realistic
from .guards import guard_spoilers
from .llm.base import LLMClient
from .workspace.sandbox import Sandbox
from .workspace.snapshot import Snapshot
from .workspace.run import run_candidate
from .workspace.tests import TestRun, run_tests

Emit = Callable[[dict], None]
DATA_DIR = Path.home() / ".mock-interviewer"


class Session:
    def __init__(
        self,
        challenge: Challenge,
        interviewer_llm: LLMClient,
        grader_llm: LLMClient,
        emit: Emit,
        *,
        test_command: str | None = None,
        style: str = "strict",
        stuck_minutes: float = 10,
        clock: Callable[[], float] = time.time,
        data_dir: Path = DATA_DIR,
        minutes: int | None = None,
        candidate_note: str = "",
    ):
        self.challenge = challenge
        self.grader_llm = grader_llm
        self.emit = emit
        self.test_command = test_command or challenge.test_command or None
        self.real = challenge.real
        self.format: Format = (realistic.get_real if self.real else get_format)(challenge.kind, minutes)
        self.now = clock
        self.data_dir = data_dir
        self.minutes, self.style, self.stuck_minutes = minutes, style, stuck_minutes
        # Project rounds: read-only access to the candidate's own code, and what they said about it vs what it shows.
        self.project = ProjectReader(challenge.project_root, challenge.project_name or "") if challenge.project_root else None
        self.claims: list[dict] = []
        self.candidate_note = candidate_note.strip()[:2000]

        t0 = self.now()
        self.clock = SessionClock(self.format.stages, started_at=t0)
        stuck = min(stuck_minutes, realistic.NUDGE_AFTER_MIN) if self.real else stuck_minutes
        self.detector = StruggleDetector(StruggleConfig(stuck_after_s=stuck * 60), last_progress_at=t0)
        self.hints = HintLadder()
        self.sandbox = Sandbox(challenge.folder)
        self.snapshot = Snapshot(self.sandbox)
        self.notes = ""
        self.test_runs: list[dict] = []
        self.observations: list[dict] = []
        self.chat: list[dict] = []
        self.redactions = 0
        self.ended = False
        self.details_found: list[str] = []   # real interview: ids of the details asked about, in order
        self.follow_up = False
        self.nudges = 0
        self.ended_by_clock = False
        self._last_changed_chars = 0
        self._lock = threading.RLock()       # short state updates
        self._turn_lock = threading.Lock()   # one agent turn at a time
        self._end_lock = threading.Lock()    # one grading at a time

        self.interviewer = Interviewer(interviewer_llm, interviewer_system(challenge, style, self._load_profile(), self.format), build_tools(self),
                                       # project rounds read a lot of code with tools: keep more turns so the pitch isn't forgotten
                                       max_history=100 if self.project is not None else 40)
        self.interviewer_label = interviewer_llm.label

    # ---- helpers the tools use ----------------------------------------------
    def elapsed(self) -> float:
        return self.clock.total_elapsed(self.now())

    def state(self) -> dict:
        with self._lock:
            now = self.now()
            snap = self.clock.snapshot(now)
            snap.update({
                "challenge": self.challenge.title,
                "format": self.format.kind,
                "uses_tests": self.format.uses_tests and bool(self.test_command),
                "hints_used": [h.level for h in self.hints.used],
                "next_hint_level": self.hints.next_level,
                "recent_test_runs": self.test_runs[-3:],
                "notes_tail": self.notes[-1500:],
                "minutes_since_progress": round((now - self.detector.last_progress_at) / 60, 1),
                "hidden_tests": len(self.challenge.hidden_tests or []),
            })
            if self.real:
                left = max(0, self._total_s - self.elapsed())
                snap.update({
                    "real": True, "left_s": round(left), "run_code": self.real["run_code"], "nudges": self.nudges,
                    "follow_up": self.follow_up, "locked": self.clock.current.stage.id == "questions",
                    "details_shared": [d["name"] for d in self.real["details"] if d["id"] in self.details_found],
                })
                for key in ("hints_used", "next_hint_level", "hidden_tests"):
                    snap.pop(key)
            return snap

    def run_tests(self, source: str = "candidate") -> TestRun | None:
        if self.real:
            return self._run_real()
        run = run_tests(self.challenge.folder, self.test_command)
        with self._lock:
            self.detector.on_test(self.now(), run.passed, run.failure_signature)
            self.test_runs.append({"at_s": round(self.elapsed()), "by": source, "summary": run.summary(),
                                   "failure": run.failure_signature})
        self.emit({"type": "tests", "by": source, "summary": run.summary(), "output": run.output_tail, "ok": run.ok,
                   "passed": run.passed, "failed": run.failed})
        return run

    def give_hint(self, level: str, text: str) -> str | None:
        with self._lock:
            err = self.hints.record(level, self.clock.current.stage.id, self.elapsed(), text)
        if err is None:
            safe, n = guard_spoilers(text, self.challenge.answer_diff, self.hints.max_level_used)
            self.redactions += n
            self.emit({"type": "hint", "level": level, "text": safe})
            self.chat.append({"at_s": round(self.elapsed()), "who": "hint", "level": level, "text": safe})
            self.emit({"type": "state", "state": self.state()})  # so the panel's hint counter updates now
        return err

    # ---- host actions -------------------------------------------------------
    def start(self) -> None:
        self.emit({"type": "state", "state": self.state(), "model": self.interviewer_label})
        if self.real:
            shutil.rmtree(self._copy_dir("final").parent, ignore_errors=True)
            self._agent_turn("The interview has started. Greet the candidate and ask them to introduce themselves. "
                             "Don't mention the problem yet.")
            return
        if self.format.kind == "project":
            note = (f" Before starting, the candidate corrected your summary of their project: \"{self.candidate_note}\". "
                    "Take that into account.") if self.candidate_note else ""
            self._agent_turn(
                "The session has started. Greet the candidate in one line, say you've read their project and this round "
                "is about it, then open the first stage with its question. Keep it short and natural." + note
            )
            return
        if self.format.kind in CONVERSATION:
            self._agent_turn(
                "The session has started. Greet the candidate in one line, say what kind of round this is and roughly "
                "how long it takes, then open the first stage with its question. Keep it short and natural."
            )
            return
        self._agent_turn(
            "The session has started. Greet the candidate in one line, state the round and the first stage's "
            "goal and time budget, and ask them to think aloud in the notes box as they work."
        )

    def pause(self) -> None:
        with self._lock:
            if self.ended or not self.clock.pause(self.now()):
                return
            # Every pause is also a save point, so closing VS Code while paused loses nothing.
            from .saved import save
            try:
                save(self)
            except OSError as e:
                self.emit({"type": "error", "text": f"Couldn't save the session: {e}"})
        self.emit({"type": "state", "state": self.state()})

    def save_for_later(self) -> dict:
        """Pause, write everything to disk, and stop this session. `saved.restore` brings it back."""
        from .saved import save, summary
        with self._lock:
            self.clock.pause(self.now())
            path = save(self)
            self.ended = True
        return {"path": str(path), **summary(self.data_dir)}

    def resume(self) -> None:
        with self._lock:
            length = self.clock.resume(self.now())
            self.detector.shift(length)
        self.emit({"type": "state", "state": self.state()})

    @property
    def paused(self) -> bool:
        return self.clock.paused

    def tick(self) -> None:
        """Called by the host every ~15 seconds. Cheap: no model call."""
        if self.ended or self.paused:
            return
        with self._lock:
            now = self.now()
            changed = self.snapshot.changed_chars()
            if changed != self._last_changed_chars:
                self.detector.on_edit(now, abs(changed - self._last_changed_chars))
                self._last_changed_chars = changed
            rec = self.clock.current
            if self.real:
                due = self._due(now)
            offer = None if self.real else self.detector.check(now, rec.stage.id, rec.overrun(now))
        if self.real:
            return self._real_tick(due)
        self.emit({"type": "state", "state": self.state()})
        if offer:
            self.emit({"type": "offer", "reason": offer.reason, "detail": offer.detail,
                       "next_level": self.hints.next_level})

    def on_notes(self, text: str) -> None:
        with self._lock:
            added = len(text) - len(self.notes)
            self.notes = text
            self.detector.on_notes(self.now(), added)

    def on_message(self, text: str) -> None:
        if self.paused:
            self.resume()
        self.chat.append({"at_s": round(self.elapsed()), "who": "candidate", "text": text})
        if self.format.kind in CONVERSATION or self.real:
            with self._lock:  # in a conversation round, answering IS the work
                self.detector.on_notes(self.now(), len(text))
        self._agent_turn(f"[{self._stamp()}] The candidate says: {text}")

    def accept_hint(self) -> None:
        if self.real:
            return  # no hints in a real interview: the interviewer nudges instead
        if self.paused:
            self.resume()
        with self._lock:
            self.detector.on_offer_answered(self.now())
            level = self.hints.next_level
        if level is None:
            self.emit({"type": "message", "text": "You've used every hint level. Talk me through where you are."})
            return
        look = "the conversation and their notes" if self.format.kind in CONVERSATION else "their diff and notes"
        self._agent_turn(f"[{self._stamp()}] The candidate accepted a hint. Look at {look} first, "
                         f"then call give_hint with level '{level}'. Keep it to that level.")

    def decline_offer(self) -> None:
        with self._lock:
            self.detector.on_offer_answered(self.now())

    def next_stage(self) -> None:
        if self.real:
            return  # the interviewer and the clock move a real interview along
        if self.paused:
            self.resume()
        with self._lock:
            prev = self.clock.current.stage
            nxt = self.clock.advance(self.now())
            self.detector.on_stage_change(self.now())
        if nxt is None:
            self.emit({"type": "message", "text": "That was the last stage. End the session when you're ready to be graded."})
            return
        self.emit({"type": "state", "state": self.state()})
        if self.format.kind in CONVERSATION:
            self._agent_turn(f"[{self._stamp()}] The candidate chose to move from '{prev.name}' to '{nxt.name}'. If a "
                             f"question was left unanswered, don't repeat it; open the new stage with its question.")
            return
        self._agent_turn(f"[{self._stamp()}] The candidate finished '{prev.name}' and moved to '{nxt.name}'. "
                         f"Briefly react to how '{prev.name}' went (check notes and diff), then open the new stage.")

    def end(self) -> dict | None:
        """Grade the session. The clock and the candidate can both ask for this at once: only the first one grades."""
        if not self._end_lock.acquire(blocking=False):
            return None
        try:
            return self._end()
        finally:
            self._end_lock.release()

    def _end(self) -> dict:
        with self._lock:
            self.ended = True
            self.clock.resume(self.now())
            if self.clock.current.ended_at is None:
                self.clock.current.ended_at = self.now()
        hidden_results = self.run_hidden_tests()
        self.emit({"type": "message", "text": "Grading the session..."})
        evidence = self._evidence()
        if hidden_results is not None:
            evidence["hidden_tests"] = hidden_results
        if self.project is not None:
            evidence["claims"] = self.claims
        card = grade(self.grader_llm, evidence, self.format.rubric, notes=realistic.GRADER_NOTES if self.real else "")
        if self.real:
            card["decision"] = realistic.DECISIONS[card["overall"]]
            card["real"] = self._real_summary()
        if hidden_results is not None:
            card["hidden_tests"] = hidden_results
        if self.project is not None:
            card["claims"] = self.claims
        path = self._save(card, evidence)
        from .saved import discard
        discard(self.data_dir)  # a finished interview can't be resumed
        self.emit({"type": "scorecard", "card": card, "path": str(path)})
        return card

    def run_hidden_tests(self) -> dict | None:
        """Run the question's hidden grading tests against the candidate's code (content/hidden.py)."""
        tests = self.challenge.hidden_tests
        if not tests or not hidden.supported(self.challenge.language) or not self.test_command:
            return None
        self.emit({"type": "message", "text": "Running your code..." if self.real else f"Running the {len(tests)} hidden tests..."})
        from .content.generator import LANGUAGES
        scaffold = LANGUAGES.get(self.challenge.language or "", {}).get("scaffold") or {}
        # A real interview often ends with a slow first attempt. Nothing to compile means seconds are plenty, so a
        # brute force that never finishes a large input doesn't hold up the scorecard for minutes.
        quick = {"timeout_s": 20} if self.real and self.challenge.language in ("Python", "JavaScript", "TypeScript") else {}

        def run(folder: Path) -> dict:
            return hidden.run_hidden(folder, tests, self.challenge.language, self.test_command, scaffold, **quick)

        try:
            result = run(self._code_folder())
            part1 = self._copy_dir("part1")
            if self.real and result["passed"] < result["total"] and part1.is_dir():
                # Part 2 may have changed the interface these tests use: part 1 counts as it was when it was finished.
                earlier = run(part1)
                if earlier["passed"] > result["passed"]:
                    return earlier
            return result
        except Exception as e:  # never lose the grade over this
            self.emit({"type": "error", "text": f"Couldn't run the hidden tests: {type(e).__name__}: {e}"})
            return None

    # ---- real interview mode (formats/realistic.py) ----------------------------
    @property
    def _total_s(self) -> int:
        return sum(s.budget_s for s in self.format.stages)

    def _due(self, now: float) -> str | None:
        """What the clock says must happen now. Moving on early leaves more time for coding, so this goes by the
        time left in the round, not by how long the stage has run."""
        left, stage = self._total_s - self.clock.total_elapsed(now), self.clock.current.stage.id
        if left <= 0:
            return "end"
        if stage != "questions" and left <= realistic.QUESTIONS_S:
            return "questions"
        if stage == "intro" and self.clock.current.overrun(now) > 0:
            return "problem"
        if stage == "coding" and not self._turn_lock.locked() and self.detector.check(now, stage, 0):
            return "nudge"
        return None

    def _real_tick(self, due: str | None) -> None:
        if due == "end":
            with self._lock:
                if self.ended:
                    return
                self.ended = self.ended_by_clock = True
            self.emit({"type": "state", "state": self.state()})
            self.emit({"type": "message", "text": "That's our time. Thanks for coming in."})
            try:
                self.end()
            except Exception as e:  # nobody pressed a button, so nobody else will report this
                self.emit({"type": "error", "text": f"Grading failed: {type(e).__name__}: {e}. End the interview to try again."})
            return
        if due == "questions":
            self.start_questions()
            self._agent_turn(f"[{self._stamp()}] Coding time is over and the code is locked. Say so kindly, wherever they "
                             "had got to, and ask what they'd like to ask you.")
        elif due == "problem":
            self.start_problem()
            self._agent_turn(f"[{self._stamp()}] Time for introductions is up and the problem page is open. Give them the "
                             "problem and ask what they'd like to know before they start.")
        elif due == "nudge":
            with self._lock:
                self.nudges += 1
            quiet = round((self.now() - self.detector.last_progress_at) / 60)
            self._agent_turn(f"[{self._stamp()}] The candidate has made no visible progress for about {quiet} minutes. Look at "
                             "their code, then give one small nudge or ask where they are.", nudge=True)
        self.emit({"type": "state", "state": self.state()})

    def start_problem(self) -> str:
        with self._lock:
            if self.clock.current.stage.id != "intro":
                return "The coding part has already started."
            self.clock.advance(self.now())
            self.detector.on_stage_change(self.now())
            self._write_problem()
        self.emit({"type": "problem"})
        self.emit({"type": "state", "state": self.state()})
        return "The coding part is open. Give them the prompt in your own words and ask what they'd like to know."

    def share_detail(self, detail_id: str) -> None:
        with self._lock:
            if detail_id in self.details_found:
                return
            self.details_found.append(detail_id)
            if self.clock.current.stage.id != "intro":
                self._write_problem()
        self.emit({"type": "state", "state": self.state()})

    def start_follow_up(self) -> str:
        with self._lock:
            if self.clock.current.stage.id != "coding":
                return "Part 2 can only start during the coding part."
            if self.follow_up:
                return f"Part 2 has already started: {self.real['follow_up']}"
            left = self._total_s - self.elapsed() - realistic.QUESTIONS_S
            if left < realistic.FOLLOW_UP_MIN_LEFT_S:
                return "There isn't enough coding time left for part 2. Call start_questions instead."
            self.follow_up = True
            self._keep_copy("part1")
            self._write_problem()
            self.detector.on_stage_change(self.now())
        self.emit({"type": "state", "state": self.state()})
        return f"Part 2 is on their problem page. Give it to them in your own words: {self.real['follow_up']}"

    def start_questions(self) -> str:
        with self._lock:
            if self.clock.current.stage.id == "questions":
                return "You're already in the last part."
            if self.clock.current.stage.id == "intro":
                self.clock.advance(self.now())
                self._write_problem()
            self.clock.advance(self.now())
            self._keep_copy("final")
        self.emit({"type": "state", "state": self.state()})
        return "Coding is over and their code is locked. Invite their questions."

    def _write_problem(self) -> None:
        page = realistic.problem_page(self.challenge.title, self.real, self.details_found, self.follow_up)
        (self.challenge.folder / "PROBLEM.md").write_text(page, encoding="utf-8", newline="\n")
        self.snapshot.files["PROBLEM.md"] = page  # the interviewer's page, not something the candidate changed

    def _copy_dir(self, name: str) -> Path:
        return self.data_dir / "kept" / self.challenge.folder.name / name

    def _keep_copy(self, name: str) -> None:
        """Keep the code as it is now, so edits after time is up don't count."""
        dest = self._copy_dir(name)
        shutil.rmtree(dest, ignore_errors=True)
        dest.mkdir(parents=True)
        hidden._copy_tree(self.challenge.folder, dest)

    def _code_folder(self) -> Path:
        final = self._copy_dir("final")
        return final if self.real and final.is_dir() else self.challenge.folder

    def _run_real(self) -> TestRun | None:
        if not self.real["run_code"] or self.clock.current.stage.id != "coding":
            return None
        run = run_candidate(self.challenge.folder, self.challenge.language, self.test_command)
        said = run.summary() if run.passed + run.failed else ("ran without an error" if run.ok else f"stopped with an error (exit {run.exit_code})")
        with self._lock:
            self.test_runs.append({"at_s": round(self.elapsed()), "by": "candidate", "summary": f"{run.command}: {said}",
                                   "failure": run.failure_signature})
        self.emit({"type": "run", "command": run.command, "output": run.output_tail, "ok": run.ok})
        return run

    def _real_summary(self) -> dict:
        return {"details": [{"name": d["name"], "answer": d["answer"], "why": d["why"], "asked": d["id"] in self.details_found}
                            for d in self.real["details"]],
                "follow_up": self.follow_up, "nudges": self.nudges, "breaks": len(self.clock.pauses),
                "ended_by_clock": self.ended_by_clock, "run_code": self.real["run_code"]}

    # ---- internals ----------------------------------------------------------
    def _agent_turn(self, trigger: str, nudge: bool = False) -> None:
        with self._turn_lock:
            if self.ended:
                return  # a turn queued behind the last one, after the candidate finished: don't call the model
            try:
                result = self.interviewer.turn(f"{trigger}\n\n(Session clock: {self._stamp()})")
            except Exception as e:
                self.emit({"type": "error", "text": f"Interviewer failed: {type(e).__name__}: {e}"})
                return
            if self.ended:
                return  # the candidate finished while the model was still replying: don't talk over the scorecard
            safe, n = guard_spoilers(result.text, self.challenge.answer_diff, self.hints.max_level_used)
            self.redactions += n
            if safe:
                extra = {"nudge": True} if nudge else {}
                self.chat.append({"at_s": round(self.elapsed()), "who": "interviewer", "text": safe, **extra})
                self.emit({"type": "message", "text": safe, "tools": result.tool_calls, **extra})

    def _stamp(self) -> str:
        s = self.state()
        cur = next(x for x in s["stages"] if x["id"] == s["current_stage"])
        if self.real:
            coding_left = max(0, s["left_s"] - realistic.QUESTIONS_S)
            return (f"stage '{cur['name']}', {s['left_s'] // 60}:{s['left_s'] % 60:02d} left in the round"
                    + (f", {coding_left // 60}:{coding_left % 60:02d} of it for coding" if cur["id"] == "coding" else ""))
        return (f"total {s['total_elapsed_s'] // 60}:{s['total_elapsed_s'] % 60:02d}, "
                f"stage '{cur['name']}' {cur['elapsed_s'] // 60}:{cur['elapsed_s'] % 60:02d} of {cur['budget_s'] // 60}:00")

    def _evidence(self) -> dict:
        ev = self._base_evidence()
        if self.real:
            summary = self._real_summary()
            for key in ("hints", "hint_penalty", "previous_gap_profile"):
                ev.pop(key)
            ev["breaks"] = ev.pop("pauses")
            ev["chat"] = self.chat[-200:]  # the whole conversation: what they asked is part of the grade
            ev["final_diff"] = Snapshot.of(Sandbox(self._code_folder()), self.snapshot.files).diff()
            ev.update(prompt_given=self.real["prompt"], hidden_details=summary["details"], follow_up=self.real["follow_up"],
                      follow_up_reached=self.follow_up, nudges=self.nudges, code_running=self.real["run_code"],
                      ended_by_clock=self.ended_by_clock)
        return ev

    def _base_evidence(self) -> dict:
        return {
            "challenge": {"title": self.challenge.title, "format": self.format.kind,
                          "language": self.challenge.language, "statement": self.challenge.statement[:3000]},
            "pauses": [{"stage": p["stage"], "seconds": round(p["seconds"])} for p in self.clock.pauses],
            "timeline": self.clock.snapshot(self.now()),
            "hints": [h.__dict__ for h in self.hints.used],
            "hint_penalty": self.hints.penalty(),
            "test_runs": self.test_runs,
            "final_diff": self.snapshot.diff(),
            "answer_key": self.challenge.answer_diff or "(none)",
            "notes": self.notes[-6000:],
            "chat": self.chat[-60:],
            "interviewer_observations": self.observations,
            "previous_gap_profile": self._load_profile(),
        }

    def _load_profile(self) -> dict:
        p = self.data_dir / "gap-profile.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def _save(self, card: dict, evidence: dict) -> Path:
        sessions = self.data_dir / "sessions"
        sessions.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^A-Za-z0-9._-]+", "-", self.challenge.title).strip("-")[:60] or "session"
        stem = f"{date.today().isoformat()}-{slug}"
        total = evidence["timeline"]["total_elapsed_s"]
        meta = {"title": self.challenge.title, "date": date.today().isoformat(), "format": self.format.label,
                "model": f"{self.interviewer_label} / grader {self.grader_llm.label}",
                "total": f"{total // 60}:{total % 60:02d}", "hints": len(self.hints.used)}
        (sessions / f"{stem}.md").write_text(to_markdown(card, meta), encoding="utf-8")
        (sessions / f"{stem}.json").write_text(json.dumps({"meta": meta, "card": card, "evidence": evidence}, indent=1), encoding="utf-8")

        # The gap profile is the agent's long-term memory: what keeps going wrong, across sessions.
        profile = self._load_profile()
        for g in card.get("gaps", []):
            tag = g.get("tag") or "untagged"
            entry = profile.setdefault(tag, {"count": 0})
            entry.update(count=entry["count"] + 1, last_seen=meta["date"], last_detail=g.get("detail"), fix=g.get("fix"))
        (self.data_dir / "gap-profile.json").write_text(json.dumps(profile, indent=1), encoding="utf-8")
        return sessions / f"{stem}.md"
