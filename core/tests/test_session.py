"""End-to-end tests with a real git repo and a scripted model. No API calls."""
import json
import subprocess
import textwrap

import pytest

from mockinterviewer.agent.interviewer import trim_history
from mockinterviewer.content.bughunt import load_challenge
from mockinterviewer.formats.debugging import RUBRIC
from mockinterviewer.guards import guard_spoilers
from mockinterviewer.llm.base import AssistantMsg, Completion, ToolCall, ToolResult, ToolResultsMsg, UserMsg
from mockinterviewer.llm.fake import FakeLLM
from mockinterviewer.session import Session

BUGGY = textwrap.dedent('''
    def window_sum(xs, k):
        """Sum of every window of size k."""
        return [sum(xs[i:i + k]) for i in range(len(xs) - k)]
''')
FIXED = BUGGY.replace("range(len(xs) - k)", "range(len(xs) - k + 1)")
TEST = textwrap.dedent('''
    from window import window_sum
    def test_windows():
        assert window_sum([1, 2, 3, 4], 2) == [3, 5, 7]
''')


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "bug-hunt-practice"
    ch = r / "day-01-window"
    ch.mkdir(parents=True)
    (ch / "window.py").write_text(BUGGY)
    (ch / "test_window.py").write_text(TEST)
    (ch / "PROBLEM.md").write_text("window_sum drops the last window. Find and fix the bug.")
    git(r, "init", "-q", "-b", "main")
    git(r, "-c", "user.email=a@b", "-c", "user.name=t", "add", ".")
    git(r, "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qm", "challenge")
    git(r, "checkout", "-qb", "answer-key")
    (ch / "window.py").write_text(FIXED)
    git(r, "-c", "user.email=a@b", "-c", "user.name=t", "commit", "-qam", "fix")
    git(r, "checkout", "-q", "main")
    return r


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def good_card():
    return {
        "scores": {d: {"score": 3, "evidence": f"evidence for {d}"} for d in RUBRIC},
        "overall": 3, "verdict": "Solid.", "strengths": ["ran tests first"],
        "gaps": [{"tag": "off_by_one", "detail": "missed the last window at first", "fix": "trace boundaries"}],
        "next_focus": "boundary conditions",
    }


def make_session(repo, tmp_path, script, grader_script=(), clock=None):
    events = []
    ch = load_challenge(repo, repo / "day-01-window")
    s = Session(ch, FakeLLM(script, "fake-interviewer"), FakeLLM(list(grader_script), "fake-grader"),
                events.append, clock=clock or FakeClock(), data_dir=tmp_path / "data")
    return s, events


def test_answer_key_comes_from_git(repo):
    ch = load_challenge(repo, repo / "day-01-window")
    assert "range(len(xs) - k + 1)" in ch.answer_diff
    assert "drops the last window" in ch.statement


def test_agent_loop_calls_tools_and_feeds_results_back(repo, tmp_path):
    script = [
        Completion("", [ToolCall("c1", "get_session_state", {})]),
        Completion("Welcome. Stage 1: reproduce the failure. Think aloud in the notes."),
    ]
    s, events = make_session(repo, tmp_path, script)
    s.start()
    second_request = s.interviewer.llm.calls[1]["messages"]
    assert isinstance(second_request[-1], ToolResultsMsg)
    assert '"current_stage": "understand"' in second_request[-1].results[0].content
    assert events[-1] == {"type": "message", "text": "Welcome. Stage 1: reproduce the failure. Think aloud in the notes.",
                          "tools": ["get_session_state"]}


def test_words_sent_with_a_tool_call_reach_the_candidate(repo, tmp_path):
    # Found with a real model: "Let me look at your code" plus a get_diff call in one reply used to be dropped.
    script = [
        Completion("Good question, let me check where you are.", [ToolCall("c1", "get_session_state", {})]),
        Completion("You're in stage 1: reproduce the failure."),
    ]
    s, events = make_session(repo, tmp_path, script)
    s.start()
    assert events[-1]["text"] == "Good question, let me check where you are.\n\nYou're in stage 1: reproduce the failure."


def test_hint_ladder_is_enforced_through_the_tool(repo, tmp_path):
    script = [
        Completion("", [ToolCall("c1", "give_hint", {"level": "specific", "text": "Line 3 is wrong"})]),
        Completion("", [ToolCall("c2", "give_hint", {"level": "nudge", "text": "What should the last window's start index be?"})]),
        Completion("Take a look at that boundary."),
    ]
    s, events = make_session(repo, tmp_path, script)
    s.accept_hint()
    first_result = s.interviewer.llm.calls[1]["messages"][-1].results[0]
    assert "not allowed" in first_result.content
    hints = [e for e in events if e["type"] == "hint"]
    assert [h["level"] for h in hints] == ["nudge"]


def test_spoiler_guard_redacts_the_fix(repo, tmp_path):
    script = [Completion("Just change it to: return [sum(xs[i:i + k]) for i in range(len(xs) - k + 1)]")]
    s, events = make_session(repo, tmp_path, script)
    s.on_message("can you just tell me")
    assert "range(len(xs) - k + 1)" not in events[-1]["text"]
    assert "[redacted" in events[-1]["text"]
    assert s.redactions == 1


def test_spoiler_guard_allows_it_after_specific_hint():
    text, n = guard_spoilers("use range(len(xs) - k + 1)", "+    return [sum(xs[i:i + k]) for i in range(len(xs) - k + 1)]", 3)
    assert n == 0


def test_sandbox_blocks_reading_outside_the_challenge(repo, tmp_path):
    script = [Completion("", [ToolCall("c1", "read_file", {"path": "../../../etc/passwd"})]), Completion("ok")]
    s, _ = make_session(repo, tmp_path, script)
    s.on_message("hi")
    result = s.interviewer.llm.calls[1]["messages"][-1].results[0]
    assert result.is_error and "outside the challenge folder" in result.content


def test_stage_overrun_offer(repo, tmp_path):
    clock = FakeClock()
    s, events = make_session(repo, tmp_path, [], clock=clock)
    clock.t += 4 * 60
    s.tick()
    clock.t += 2 * 60   # 'understand' has a 5-minute budget
    s.tick()
    assert [e["reason"] for e in events if e["type"] == "offer"] == ["stage_over_budget"]


def test_struggle_offer_after_ten_quiet_minutes(repo, tmp_path):
    clock = FakeClock()
    s, events = make_session(repo, tmp_path, [], clock=clock)
    for _ in range(2):  # jump to the 15-minute 'fix' stage so the budget doesn't fire first
        s.clock.advance(clock.t)
    s.detector.on_stage_change(clock.t)
    clock.t += 9 * 60
    s.tick()
    assert not [e for e in events if e["type"] == "offer"]
    clock.t += 60
    s.tick()
    offers = [e for e in events if e["type"] == "offer"]
    assert offers and offers[0]["reason"] == "no_progress" and offers[0]["next_level"] == "nudge"


def test_editing_the_code_counts_as_progress(repo, tmp_path):
    clock = FakeClock()
    s, events = make_session(repo, tmp_path, [], clock=clock)
    clock.t += 6 * 60
    (repo / "day-01-window" / "window.py").write_text(BUGGY + "\n# trying something: print each window start index here\n")
    s.tick()
    clock.t += 5 * 60
    s.tick()
    assert not [e for e in events if e["type"] == "offer" and e["reason"] == "no_progress"]


def test_end_grades_with_repair_loop_and_saves(repo, tmp_path):
    bad = Completion("Here you go: {\"scores\": {}, \"overall\": 9}")
    good = Completion("```json\n" + json.dumps(good_card()) + "\n```")
    s, events = make_session(repo, tmp_path, [], grader_script=[bad, good])
    card = s.end()
    assert card["overall"] == 3
    repair_prompt = s.grader_llm.calls[1]["messages"][-1].text
    assert "failed validation" in repair_prompt and "missing dimension" in repair_prompt
    saved = next(e for e in events if e["type"] == "scorecard")["path"]
    assert "Overall 3/4" in open(saved).read()
    profile = json.loads((tmp_path / "data" / "gap-profile.json").read_text())
    assert profile["off_by_one"]["count"] == 1


def test_trim_never_orphans_a_tool_result():
    history = [UserMsg("start")]
    for i in range(30):
        history += [UserMsg(f"q{i}"), AssistantMsg("", [ToolCall(f"c{i}", "get_diff", {})]),
                    ToolResultsMsg([ToolResult(f"c{i}", "diff")])]
    trimmed = trim_history(history, max_len=40)
    assert len(trimmed) <= 41
    assert isinstance(trimmed[1], UserMsg)


def test_interviewer_is_primed_with_past_gaps(repo, tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "gap-profile.json").write_text(json.dumps({
        "no_hypotheses": {"count": 3, "last_seen": "2026-12-15", "last_detail": "jumped to a fix without listing causes"},
        "off_by_one": {"count": 1, "last_seen": "2026-12-10", "last_detail": "missed last window"},
    }))
    s, _ = make_session(repo, tmp_path, [Completion("Hi.")])
    s.start()
    system = s.interviewer.llm.calls[0]["system"]
    assert system.index("no_hypotheses (seen 3x") < system.index("off_by_one (seen 1x")
    assert "jumped to a fix" in system


def test_pause_stops_the_clock_and_the_nudges(repo, tmp_path):
    clock = FakeClock()
    s, events = make_session(repo, tmp_path, [], clock=clock)
    clock.t += 60
    s.pause()
    clock.t += 30 * 60            # a long break
    s.tick()                      # ticks while paused do nothing
    assert not [e for e in events if e["type"] == "offer"]
    s.resume()
    state = s.state()
    assert state["total_elapsed_s"] == 60 and not state["paused"] and state["pauses"] == 1
    clock.t += 3 * 60
    s.tick()                      # 4 minutes of real work: under the 5-minute budget, no offer
    assert not [e for e in events if e["type"] == "offer"]


def test_save_for_later_and_resume_keeps_everything_and_skips_the_gap(repo, tmp_path):
    from mockinterviewer.saved import restore, summary
    clock = FakeClock()
    s, events = make_session(repo, tmp_path, [Completion("Hi, run the tests first.")], clock=clock)
    s.start()
    clock.t += 3 * 60
    s.on_notes("I think the range stops one window early.")
    s.run_tests()
    s.next_stage()                                   # into 'hypothesize' (scripted model has no reply left: logged as error)
    clock.t += 60
    saved = s.save_for_later()
    assert saved["title"] == "day-01-window" and saved["elapsed_s"] == 4 * 60 and saved["stage"] == "hypothesize"

    clock.t += 3 * 24 * 3600                         # three days later
    s2, data = restore(tmp_path / "data", FakeLLM([], "i"), FakeLLM([], "g"), events.append, clock=clock)
    st = s2.state()
    assert st["paused"] and st["current_stage"] == "hypothesize" and st["total_elapsed_s"] == 4 * 60
    assert s2.notes.startswith("I think") and len(s2.test_runs) == 1
    assert [type(m).__name__ for m in s2.interviewer.history][:2] == ["UserMsg", "AssistantMsg"]
    s2.resume()
    clock.t += 30
    assert s2.state()["stages"][1]["elapsed_s"] == 90 and not s2.state()["paused"]
    assert s2.snapshot.diff() == "(no changes yet)"   # still diffed against the starter files


def test_finishing_a_saved_interview_deletes_the_save(repo, tmp_path):
    from mockinterviewer.saved import summary
    s, _ = make_session(repo, tmp_path, [], grader_script=[Completion(json.dumps(good_card()))])
    s.pause()                                        # every pause is a save point
    assert summary(tmp_path / "data") is not None
    s.resume()
    s.end()
    assert summary(tmp_path / "data") is None
