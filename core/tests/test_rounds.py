"""Interview types: the catalogue, conversation rounds (concepts, behavioural) and field-specific code rounds.
Scripted model, no API calls."""
import json

import pytest

from mockinterviewer.content.generator import GenerationError, Spec, build_prompt, check_plan, generate, resolve
from mockinterviewer.formats import CONVERSATION, KINDS, get as get_format
from mockinterviewer.formats.catalog import catalog
from mockinterviewer.llm.base import Completion
from mockinterviewer.llm.fake import FakeLLM
from mockinterviewer.saved import restore
from mockinterviewer.session import Session

BRIEF = ("# Machine learning fundamentals\n## What this round covers\n- Model evaluation\n- Regularisation\n"
         "## How it works\nOne question at a time.\n## Tips\n- Use examples\n")


def q(stage, text, n=3):
    return {"stage": stage, "question": text, "strong_answer": [f"point {i} about {text[:10]}" for i in range(n)],
            "follow_ups": ["Why does that happen?"]}


CONCEPT_QS = [
    q("core", "How would you explain the bias-variance trade-off to a new teammate?"),
    q("core", "Your classifier has 99% accuracy but users say it is useless. What is going on?"),
    q("core", "How do L1 and L2 regularisation differ in what they do to the weights?"),
    q("deep_dive", "Why can gradient boosting overfit, and which settings control that?"),
    q("scenario", "Your fraud model's precision dropped by half overnight. Walk me through what you check."),
]
BEHAV_QS = [q("story_1", "Tell me about a time you took ownership of a problem nobody wanted."),
            q("story_2", "Describe a disagreement with a teammate and how it ended."),
            q("story_3", "Tell me about a project that failed and what you learned from it.")]


def plan(questions=CONCEPT_QS, **over):
    d = {"title": "ML fundamentals", "summary": "Evaluation, regularisation and a real-world scenario.",
         "statement": BRIEF, "questions": questions}
    d.update(over)
    return Completion(json.dumps(d))


def gen(script, tmp_path, **spec):
    llm = FakeLLM(script)
    steps = []
    g = generate(llm, Spec(**spec), tmp_path / "ws", tmp_path / "data", lambda *a: steps.append(a))
    return g, llm, steps


# ---- the catalogue ---------------------------------------------------------------

def test_catalogue_is_consistent():
    c = catalog()
    ids = [f["id"] for f in c["fields"]]
    assert len(ids) == len(set(ids)) and {"ml", "security", "data_eng", "system_design", "other"} <= set(ids)
    for f in c["fields"]:
        assert f["rounds"], f["id"]
        assert any(not c["rounds"][r].get("soon") for r in f["rounds"]), f"{f['id']} has nothing to pick yet"
        for r in f["rounds"]:
            assert r in c["rounds"]
    for rid, r in c["rounds"].items():
        assert r["workspace"] in c["workspaces"], rid
        assert r.get("soon") or r.get("kind") in KINDS, rid


def test_soon_rounds_cannot_be_generated(tmp_path):
    with pytest.raises(GenerationError, match="aren't available yet"):
        gen([], tmp_path, round="system_design", field_id="system_design")


def test_rounds_pick_the_format_and_allowed_language():
    s = resolve(Spec(round="ml_coding", field_id="ml", language="Go"))
    assert s.kind == "coding" and s.language == "Python"
    s = resolve(Spec(round="coding", field_id="frontend", language="Python"))
    assert s.language == "JavaScript"
    s = resolve(Spec(kind="debugging"))            # old callers send only a kind
    assert s.round == "debugging" and s.kind == "debugging"


def test_code_round_prompt_carries_the_field_and_round_brief():
    p = build_prompt(resolve(Spec(round="secure_review", field_id="security", topics=["Auth and sessions"])))
    assert "security review" in p and "Cybersecurity interview" in p
    p = build_prompt(resolve(Spec(round="coding", field_id="other", role="game QA engineer")))
    assert "game QA engineer" in p
    assert "practising for" not in build_prompt(resolve(Spec(round="coding", field_id="swe")))


# ---- conversation rounds: generation ------------------------------------------------

def test_generates_a_concepts_round(tmp_path):
    g, llm, steps = gen([plan()], tmp_path, round="concepts", field_id="ml", topics=["Evaluation"], difficulty="hard")
    folder = g.challenge.folder
    assert sorted(p.name for p in folder.iterdir()) == ["PROBLEM.md", "notes.md"]
    assert (folder / "PROBLEM.md").read_text().startswith("# Machine learning fundamentals")
    assert g.challenge.kind == "concepts" and g.challenge.test_command is None and g.challenge.language is None
    assert "Q5 [scenario]: Your fraud model" in g.challenge.answer_diff
    assert "+ point 0 about How would" in g.challenge.answer_diff
    prompt = llm.calls[0]["messages"][0].text
    assert "Machine learning / AI" in prompt and "Evaluation" in prompt and "Senior level" in prompt
    assert "JSON" in llm.calls[0]["system"] and "no code" in llm.calls[0]["system"]
    pv = g.preview()
    assert pv["conversation"] and pv["language"] is None
    assert pv["tags"][:2] == ["Concepts deep dive", "Machine learning / AI"] and "Python" not in pv["tags"]
    assert [s for s in steps if s[1] == "done"][-1][0] == 3


def test_generates_a_behavioural_round_for_any_role(tmp_path):
    g, llm, _ = gen([plan(BEHAV_QS, statement=BRIEF.replace("Machine learning fundamentals", "Behavioural"))], tmp_path,
                    round="behavioral", field_id="other", role="Salesforce developer")
    assert "Salesforce developer" in llm.calls[0]["messages"][0].text
    assert "Salesforce developer" in g.preview()["tags"]
    assert g.challenge.kind == "behavioral"


def test_plan_that_leaks_a_question_is_sent_back(tmp_path):
    leaky = plan(statement=BRIEF + "\nYou'll be asked: how would you explain the bias-variance trade-off to a new teammate?\n")
    g, llm, _ = gen([leaky, plan()], tmp_path, round="concepts", field_id="ml")
    assert g.attempts == 2
    assert "gives away question 1" in llm.calls[1]["messages"][-1].text


def test_plan_checks():
    spec = resolve(Spec(round="concepts", field_id="security"))
    d = json.loads(plan(CONCEPT_QS[:2]).text)
    errs = " ".join(check_plan(d, spec))
    assert "write 5 to 7 questions" in errs and "scenario" in errs
    d = json.loads(plan([{**CONCEPT_QS[0], "stage": "nope", "strong_answer": ["one"]}] + CONCEPT_QS[1:]).text)
    errs = " ".join(check_plan(d, spec))
    assert "stage 'nope'" in errs and "strong_answer" in errs
    bspec = resolve(Spec(round="behavioral"))
    assert "one each for stages" in " ".join(check_plan(json.loads(plan(BEHAV_QS[:2]).text), bspec))
    assert check_plan(json.loads(plan(BEHAV_QS).text), bspec) == []


def test_gives_up_with_a_message_that_has_no_attempt_counts(tmp_path):
    with pytest.raises(GenerationError) as e:
        gen([Completion("not json")] * 3, tmp_path, round="concepts")
    assert "attempt" not in str(e.value).lower() and "question plan" in str(e.value)


# ---- conversation rounds: the interview ----------------------------------------------

class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def concepts_session(tmp_path, script, grader=()):
    g, _, _ = gen([plan()], tmp_path, round="concepts", field_id="ml")
    events, clock = [], Clock()
    s = Session(g.challenge, FakeLLM(script, "fake-interviewer"), FakeLLM(list(grader), "fake-grader"),
                events.append, clock=clock, data_dir=tmp_path / "data", minutes=45)
    return s, events, clock


def test_interviewer_gets_the_plan_and_no_tests_button(tmp_path):
    s, events, _ = concepts_session(tmp_path, [Completion("Hi! Tell me briefly what ML work you've done.")])
    s.start()
    system = s.interviewer.llm.calls[0]["system"]
    assert "<plan>" in system and "Your fraud model's precision" in system and "ONE at a time" in system
    assert "Greet the candidate" in s.interviewer.llm.calls[0]["messages"][0].text
    state = s.state()
    assert state["format"] == "concepts" and state["uses_tests"] is False
    assert "run_tests" not in s.interviewer.tools and "Never reveal the fix" not in system
    assert [st["name"] for st in state["stages"]][0] == "Warm-up"


def test_strong_answer_points_are_never_read_out(tmp_path):
    s, events, _ = concepts_session(tmp_path, [Completion("A good answer: point 1 about How would. Next question.")])
    s.start()
    assert "point 1 about How would" not in events[-1]["text"] and "redacted" in events[-1]["text"]


def test_answering_counts_as_progress(tmp_path):
    s, events, clock = concepts_session(tmp_path, [Completion("Hi."), Completion("Good. Next one.")])
    s.start()
    clock.t += 9 * 60
    s.on_message("Bias is error from wrong assumptions; variance is sensitivity to the training set, for example a deep tree.")
    clock.t += 5 * 60
    s.tick()
    offers = [e["reason"] for e in events if e["type"] == "offer"]
    assert "no_progress" not in offers   # 14 minutes in, but they've been answering


def test_concepts_round_saves_and_resumes(tmp_path):
    s, events, clock = concepts_session(tmp_path, [Completion("Hi.")])
    s.start()
    s.pause()
    s.save_for_later()
    r, data = restore(tmp_path / "data", FakeLLM([]), FakeLLM([]), lambda e: None, clock=clock)
    assert r.format.kind == "concepts" and "<plan>" in r.interviewer.system
    assert r.challenge.language is None and r.test_command is None


def test_conversation_formats_have_full_rubrics():
    for kind in CONVERSATION:
        f = get_format(kind, 45)
        assert f.uses_tests is False and 5 <= len(f.stages) <= 6 and {"independence", "time"} <= set(f.rubric)
        assert abs(sum(s.budget_s for s in f.stages) - 45 * 60) <= 3 * 60
