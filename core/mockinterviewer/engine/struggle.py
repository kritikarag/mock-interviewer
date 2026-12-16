"""Struggle detector: decides WHEN the interviewer should check in.

This is plain code on purpose. If you let the LLM decide when to interrupt,
you have to call it constantly ("is she stuck yet?"), which is slow and
costly, and its decisions can't be unit-tested. Here, cheap signals go in and a
yes/no with a reason comes out. The LLM is only called once this says yes and
you accept a hint.

Signals:
- progress: a test result improves, a new kind of failure appears (you're
  moving), enough code changes, or enough think-aloud notes
- repeated failure: the same failing test with the same error N times in a row
- stage over budget: offered once per stage

After any offer, a cooldown stops it nagging you.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class StruggleConfig:
    stuck_after_s: float = 10 * 60
    repeated_failure_count: int = 3
    cooldown_s: float = 5 * 60
    min_edit_chars: int = 40       # code changed since the last progress mark that counts as progress
    min_note_chars: int = 80       # think-aloud text that counts as progress (thinking is work)


@dataclass
class Offer:
    reason: str   # "no_progress" | "repeated_failure" | "stage_over_budget"
    detail: str


@dataclass
class StruggleDetector:
    config: StruggleConfig
    last_progress_at: float
    _edit_chars: int = 0
    _note_chars: int = 0
    _best_passed: int = -1
    _last_failure: str | None = None
    _failure_streak: int = 0
    _last_offer_at: float | None = None
    _offered_overrun_for: set[str] = field(default_factory=set)

    # ---- events in ----------------------------------------------------------
    def on_edit(self, now: float, chars: int) -> None:
        self._edit_chars += chars
        if self._edit_chars >= self.config.min_edit_chars:
            self._mark_progress(now)

    def on_notes(self, now: float, added_chars: int) -> None:
        self._note_chars += max(0, added_chars)
        if self._note_chars >= self.config.min_note_chars:
            self._mark_progress(now)

    def on_test(self, now: float, passed: int, failure_signature: str | None) -> None:
        if passed > self._best_passed:
            self._best_passed = passed
            self._mark_progress(now)
        if failure_signature is None:
            self._last_failure, self._failure_streak = None, 0
            return
        if failure_signature == self._last_failure:
            self._failure_streak += 1
        else:
            # A different error means you changed something that mattered.
            if self._last_failure is not None:
                self._mark_progress(now)
            self._last_failure, self._failure_streak = failure_signature, 1

    def on_stage_change(self, now: float) -> None:
        self._mark_progress(now)

    def shift(self, seconds: float) -> None:
        """Move the timers forward after a pause, so paused time never counts as being stuck."""
        self.last_progress_at += seconds
        if self._last_offer_at is not None:
            self._last_offer_at += seconds

    def on_offer_answered(self, now: float) -> None:
        """Called whether you took the hint or asked for more time."""
        self._last_offer_at = now

    # ---- decision out -------------------------------------------------------
    def check(self, now: float, stage_id: str, stage_overrun_s: float) -> Offer | None:
        if self._last_offer_at is not None and now - self._last_offer_at < self.config.cooldown_s:
            return None

        if self._failure_streak >= self.config.repeated_failure_count:
            self._failure_streak = 0  # don't fire again on the same streak
            return self._offer(now, "repeated_failure",
                               f"same failure {self.config.repeated_failure_count} runs in a row: {self._last_failure}")

        idle = now - self.last_progress_at
        if idle >= self.config.stuck_after_s:
            return self._offer(now, "no_progress", f"no meaningful progress for {int(idle // 60)} min")

        if stage_overrun_s > 0 and stage_id not in self._offered_overrun_for:
            self._offered_overrun_for.add(stage_id)
            return self._offer(now, "stage_over_budget", f"stage '{stage_id}' is over its time budget")

        return None

    # ---- internals ----------------------------------------------------------
    def _mark_progress(self, now: float) -> None:
        self.last_progress_at = now
        self._edit_chars = 0
        self._note_chars = 0

    def _offer(self, now: float, reason: str, detail: str) -> Offer:
        self._last_offer_at = now
        return Offer(reason, detail)
