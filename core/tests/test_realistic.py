"""Real interview mode: the short problem, hidden details, the enforced clock, nudges, part 2 and the hire decision."""
import json

import pytest

from mockinterviewer.content.generator import Spec, build_prompt, check_shape, generate, resolve
from mockinterviewer.formats import realistic
from mockinterviewer.llm.base import Completion, ToolCall
from mockinterviewer.llm.fake import FakeLLM
from mockinterviewer.saved import restore
from mockinterviewer.session import Session
from test_generator import SOLVED, STUB, draft

REAL = {
    "prompt": "You have bookings for one room. Return the times when the room is busy.",
    "follow_up": "Bookings now arrive one at a time. Give the busy times after each one.",
    "details": [
        {"name": "Order of the bookings", "answer": "They can come in any order.", "why": "It decides your first step."},
        {"name": "Back-to-back bookings", "answer": "Treat them as one block.", "why": "Easy to get wrong."},
        {"name": "Empty input", "answer": "Return an empty list.", "why": "An edge case."},
        {"name": "Size of the input", "answer": "Up to 100,000 bookings.", "why": "Rules out comparing every pair."},
    ],
}


def real_draft(**over):
    return Completion(json.dumps({**json.loads(draft().text), **REAL, **over}))


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def card(overall=3):
    scores = {k: {"score": 3, "evidence": "seen"} for k in realistic.RUBRIC}
    return Completion(json.dumps({"scores": scores, "overall": overall, "verdict": "Solid.", "gaps": [], "next_focus": "x"}))


def say(text="ok"):
    return Completion(text)


def use(name, **args):
    return Completion("", [ToolCall("c", name, args)])


def make(tmp_path, script, grader=None, run_code=False, minutes=45):
    g = generate(FakeLLM([real_draft()]), Spec(kind="algorithms", mode="real", run_code=run_code, minutes=minutes),
                 tmp_path / "ws", tmp_path / "data")
    events, clock, llm = [], Clock(), FakeLLM(script)
    s = Session(g.challenge, llm, FakeLLM(grader or [card()]), events.append, clock=clock, data_dir=tmp_path / "data",
                minutes=minutes)
    return s, events, clock, llm


def of(events, kind):
    return [e for e in events if e["type"] == kind]


def test_the_workspace_gives_nothing_away(tmp_path):
    g = generate(FakeLLM([real_draft()]), Spec(kind="algorithms", mode="real"), tmp_path / "ws", tmp_path / "data")
    assert sorted(p.name for p in g.challenge.folder.iterdir()) == ["intervals.py"]
    pv = g.preview()
    assert pv["mode"] == "real" and pv["summary"] == "" and pv["runCode"] is False
    assert pv["files"] == ["intervals.py"]


def test_only_algorithms_and_practical_coding_can_be_real():
    assert resolve(Spec(round="algorithms", mode="real")).mode == "real"
    assert resolve(Spec(round="coding", mode="real")).mode == "real"
    for r in ("debugging", "ml_coding", "review", "concepts"):
        assert resolve(Spec(round=r, mode="real")).mode == "practice"


def test_practice_prompt_is_unchanged_and_real_adds_the_brief():
    assert "REAL INTERVIEW" not in build_prompt(Spec(kind="coding"))
    p = build_prompt(Spec(kind="coding", mode="real", minutes=45))
    assert "REAL INTERVIEW" in p and "Coding 35 min" in p


@pytest.mark.parametrize("over,want", [
    ({"prompt": ""}, "'prompt' must be"),
    ({"prompt": "x" * 500}, "too long"),
    ({"details": REAL["details"][:2]}, "4 to 6"),
    ({"details": [REAL["details"][0]] * 4}, "two details are called"),
    ({"follow_up": None}, "'follow_up'"),
    ({"starter_files": {"intervals.py": '"""They can come in any order."""\n' + STUB, "test_intervals.py": "x"}}, "given away"),
])
def test_bad_real_drafts_are_rejected(over, want):
    errs = check_shape(json.loads(real_draft(**over).text), Spec(kind="algorithms", mode="real"))
    assert want in " ".join(errs)


def test_introductions_then_the_short_problem(tmp_path):
    s, ev, _, llm = make(tmp_path, [say("Hi, tell me about yourself."), use("start_problem"), say("Here's the problem.")])
    s.start()
    page = s.challenge.folder / "PROBLEM.md"
    assert not page.exists() and s.state()["current_stage"] == "intro"
    system = llm.calls[0]["system"]
    assert "any order" not in system and "Order of the bookings" in system      # topics, not answers
    assert "## Constraints" not in system
    s.on_message("I'm a developer.")
    assert s.state()["current_stage"] == "coding" and of(ev, "problem")
    assert REAL["prompt"] in page.read_text() and "any order" not in page.read_text()
    assert s.snapshot.diff() == "(no changes yet)"                              # the page isn't the candidate's change
    tools = {t.name for t in llm.calls[0]["tools"]}
    assert "give_hint" not in tools and "run_tests" not in tools and "share_detail" in tools


def test_details_are_pinned_when_asked(tmp_path):
    s, ev, _, _ = make(tmp_path, [say(), use("share_detail", id="d4"), say("Up to 100,000."), use("share_detail", id="nope"), say()])
    s.start(); s.start_problem()
    s.on_message("How many bookings?")
    page = (s.challenge.folder / "PROBLEM.md").read_text()
    assert "Size of the input" in page and "100,000" in page and "any order" not in page
    s.on_message("Anything else?")
    assert s.details_found == ["d4"]
    assert s.state()["details_shared"] == ["Size of the input"]


def test_clock_moves_the_round_and_locks_the_code(tmp_path):
    s, ev, clock, _ = make(tmp_path, [say(), say("Problem."), say("Time's up.")], [card(4)])
    code = s.challenge.folder / "intervals.py"
    s.start()
    clock.t += 5 * 60 + 1; s.tick()
    assert s.state()["current_stage"] == "coding"
    code.write_text(SOLVED); s.tick()
    clock.t = 1000 + 40 * 60; s.tick()
    assert s.state()["current_stage"] == "questions" and s.state()["locked"]
    code.write_text("broken after time")                                         # too late to count, for good or bad
    clock.t = 1000 + 45 * 60; s.tick()
    c = of(ev, "scorecard")[0]["card"]
    assert c["decision"] == "Hire" and c["real"]["ended_by_clock"] and c["hidden_tests"]["passed"] == 4
    s.tick()
    assert len(of(ev, "scorecard")) == 1
    asked = s.grader_llm.calls[0]
    assert "hiring" in asked["system"] and "broken after time" not in asked["messages"][0].text


def test_moving_on_early_leaves_more_time_to_code(tmp_path):
    s, _, clock, _ = make(tmp_path, [say()] * 5)
    s.start(); clock.t += 60; s.start_problem()
    clock.t = 1000 + 39 * 60; s.detector.on_stage_change(clock.t); s.tick()
    assert s.state()["current_stage"] == "coding" and s.state()["left_s"] == 6 * 60


def test_a_break_stops_the_clock_and_is_not_held_against_you(tmp_path):
    s, ev, clock, _ = make(tmp_path, [say()] * 3)
    s.start(); s.start_problem()
    s.pause(); clock.t += 3600; s.tick(); s.resume()
    assert s.state()["left_s"] == 45 * 60 and s.state()["current_stage"] == "coding"
    s.end()
    c = of(ev, "scorecard")[0]
    assert c["card"]["real"]["breaks"] == 1
    assert "not counted against you" in open(c["path"], encoding="utf-8").read()


def test_nudges_instead_of_hints(tmp_path):
    s, ev, clock, _ = make(tmp_path, [say(), say("Where are you?")])
    s.start(); s.start_problem()
    s.accept_hint(); s.next_stage()
    assert s.state()["current_stage"] == "coding" and not of(ev, "hint")
    clock.t += 4 * 60 + 1; s.tick()
    assert [e["text"] for e in of(ev, "message") if e.get("nudge")] == ["Where are you?"]
    assert not of(ev, "offer") and s.nudges == 1
    clock.t += 60; s.tick()                                                      # not again straight away
    assert s.nudges == 1


def test_part_two_keeps_part_one_for_grading(tmp_path):
    s, ev, clock, _ = make(tmp_path, [say()])
    s.start(); s.start_problem()
    code = s.challenge.folder / "intervals.py"
    code.write_text(SOLVED)
    assert "Part 2" in s.start_follow_up()
    assert REAL["follow_up"] in (s.challenge.folder / "PROBLEM.md").read_text()
    code.write_text("class Stream:\n    pass\n")                                 # part 2 changed the interface
    s.end()
    c = of(ev, "scorecard")[0]["card"]
    assert c["hidden_tests"]["passed"] == 4 and c["real"]["follow_up"]


def test_no_part_two_without_time(tmp_path):
    s, _, clock, _ = make(tmp_path, [say()])
    s.start(); s.start_problem(); clock.t += 36 * 60
    assert "isn't enough" in s.start_follow_up() and not s.follow_up


def test_running_code(tmp_path):
    s, ev, _, _ = make(tmp_path, [say()])
    s.start(); s.start_problem()
    assert s.run_tests() is None and not of(ev, "run")                            # off by default
    s, ev, _, _ = make(tmp_path, [say()], run_code=True)
    s.start(); s.start_problem()
    code = s.challenge.folder / "intervals.py"
    code.write_text(SOLVED + "print(merge([[1, 2], [2, 3]]))\n"); s.run_tests()
    assert "[[1, 3]]" in of(ev, "run")[-1]["output"] and of(ev, "run")[-1]["ok"]
    (s.challenge.folder / "test_mine.py").write_text(
        "import unittest\nfrom intervals import merge\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(merge([]), [1])\n")
    s.run_tests()
    assert not of(ev, "run")[-1]["ok"] and "1 failing" in s.test_runs[-1]["summary"]


def test_save_and_finish_later(tmp_path):
    s, _, clock, _ = make(tmp_path, [say(), use("share_detail", id="d1"), say()])
    s.start(); s.start_problem(); s.on_message("Sorted?")
    s.start_follow_up(); s.save_for_later()
    later = Clock(); later.t = clock.t + 99999
    s2, data = restore(tmp_path / "data", FakeLLM([]), FakeLLM([card()]), lambda e: None, clock=later)
    st = s2.state()
    assert st["real"] and st["paused"] and st["left_s"] == 45 * 60 and st["follow_up"]
    assert s2.details_found == ["d1"] and s2.snapshot.diff() == "(no changes yet)"


def test_report_lists_asked_and_missed(tmp_path):
    s, ev, _, _ = make(tmp_path, [say()], [card(2)])
    s.start(); s.start_problem(); s.share_detail("d2"); s.end()
    text = open(of(ev, "scorecard")[0]["path"], encoding="utf-8").read()
    assert "**Leaning no hire.**" in text and "You asked about 1 of 4" in text
    assert "**Asked: Back-to-back bookings.**" in text and "**Missed: Empty input.**" in text and "Hints:" not in text
