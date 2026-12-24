from mockinterviewer.engine.clock import SessionClock, Stage
from mockinterviewer.engine.hints import HintLadder
from mockinterviewer.engine.struggle import StruggleConfig, StruggleDetector

MIN = 60
STAGES = [Stage("a", "A", 5 * MIN, ""), Stage("b", "B", 10 * MIN, "")]


def detector(now=0.0, **cfg):
    return StruggleDetector(StruggleConfig(**cfg), last_progress_at=now)


# ---- clock ------------------------------------------------------------------

def test_clock_records_overrun_but_never_ends_a_stage():
    clock = SessionClock(STAGES, started_at=0)
    snap = clock.snapshot(now=8 * MIN)
    assert snap["current_stage"] == "a"           # still in stage a, 3 min over
    assert snap["stages"][0]["overrun_s"] == 3 * MIN
    assert clock.advance(now=8 * MIN).id == "b"
    assert clock.advance(now=12 * MIN) is None    # last stage
    assert clock.snapshot(now=12 * MIN)["stages"][1]["status"] == "done"


def test_paused_time_is_left_out_of_stage_and_total():
    clock = SessionClock(STAGES, started_at=0)
    assert clock.pause(now=2 * MIN) and not clock.pause(now=3 * MIN)   # second pause is a no-op
    snap = clock.snapshot(now=10 * MIN)
    assert snap["paused"] and snap["stages"][0]["elapsed_s"] == 2 * MIN and snap["total_elapsed_s"] == 2 * MIN
    assert clock.resume(now=10 * MIN) == 8 * MIN
    snap = clock.snapshot(now=13 * MIN)
    assert not snap["paused"] and snap["stages"][0]["elapsed_s"] == 5 * MIN and snap["stages"][0]["overrun_s"] == 0
    assert snap["pauses"] == 1 and snap["paused_total_s"] == 8 * MIN


def test_advancing_ends_a_pause():
    clock = SessionClock(STAGES, started_at=0)
    clock.pause(now=1 * MIN)
    clock.advance(now=4 * MIN)
    assert not clock.paused and clock.snapshot(now=6 * MIN)["stages"][0]["elapsed_s"] == 1 * MIN


def test_formats_scale_to_the_chosen_length():
    from mockinterviewer.formats import KINDS, get
    assert set(KINDS) == {"coding", "algorithms", "debugging", "review", "concepts", "behavioral", "project"}
    for kind in KINDS:
        for minutes in (30, 45, 60):
            total = sum(s.budget_s for s in get(kind, minutes).stages)
            assert abs(total - minutes * 60) <= 3 * 60   # rounded to whole minutes per stage


# ---- struggle detector ------------------------------------------------------

def test_pause_does_not_count_as_being_stuck():
    d = detector(stuck_after_s=10 * MIN)
    d.shift(30 * MIN)               # a 30-minute pause
    assert d.check(39 * MIN, "a", 0) is None

def test_offers_after_stuck_window_with_no_progress():
    d = detector(stuck_after_s=10 * MIN)
    assert d.check(9 * MIN, "a", 0) is None
    offer = d.check(10 * MIN, "a", 0)
    assert offer and offer.reason == "no_progress"


def test_small_edits_do_not_reset_the_stuck_timer_but_real_ones_do():
    d = detector(stuck_after_s=10 * MIN, min_edit_chars=40)
    d.on_edit(5 * MIN, 5)   # fiddling
    assert d.check(10 * MIN, "a", 0) is not None
    d2 = detector(stuck_after_s=10 * MIN, min_edit_chars=40)
    d2.on_edit(5 * MIN, 60)  # a real change
    assert d2.check(10 * MIN, "a", 0) is None


def test_thinking_aloud_counts_as_progress():
    d = detector(stuck_after_s=10 * MIN, min_note_chars=80)
    d.on_notes(6 * MIN, 120)
    assert d.check(10 * MIN, "a", 0) is None


def test_same_failure_three_times_triggers_offer():
    d = detector(repeated_failure_count=3)
    for t in (1, 2, 3):
        d.on_test(t * MIN, passed=2, failure_signature="AssertionError in test_window")
    offer = d.check(3 * MIN, "a", 0)
    assert offer and offer.reason == "repeated_failure"


def test_a_new_kind_of_failure_counts_as_progress():
    d = detector(stuck_after_s=10 * MIN)
    d.on_test(1 * MIN, 2, "IndexError")
    d.on_test(7 * MIN, 2, "AssertionError")   # different error: she changed something real
    assert d.check(12 * MIN, "a", 0) is None


def test_cooldown_after_an_offer():
    d = detector(stuck_after_s=10 * MIN, cooldown_s=5 * MIN)
    assert d.check(10 * MIN, "a", 0)
    d.on_offer_answered(10 * MIN)          # "more time, please"
    assert d.check(13 * MIN, "a", 0) is None
    assert d.check(15 * MIN, "a", 0) is not None


def test_stage_overrun_offered_once_per_stage():
    d = detector()
    assert d.check(1 * MIN, "a", stage_overrun_s=30).reason == "stage_over_budget"
    d._last_offer_at = None  # skip cooldown for the test
    assert d.check(2 * MIN, "a", stage_overrun_s=90) is None


# ---- hint ladder -------------------------------------------------------------

def test_hint_ladder_refuses_skipping_rungs():
    ladder = HintLadder()
    err = ladder.record("specific", "a", 0, "line 12 is wrong")
    assert err and "nudge" in err
    assert ladder.record("nudge", "a", 0, "what happens at the boundary?") is None
    assert ladder.next_level == "concept"
    assert ladder.penalty() == 0.5
