"""Session clock: stages with time budgets.

Time is always passed in (`now`) instead of read from the system clock. That
one choice makes everything here testable: a test can jump 11 minutes ahead
without sleeping.

Stages are never ended by the clock. Going over budget is recorded and shown,
and the session keeps going: practising every stage matters more than
finishing on time, and the overrun goes into the feedback.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Stage:
    id: str
    name: str
    budget_s: int
    goal: str  # what "done" looks like for this stage; the interviewer sees it


@dataclass
class StageRecord:
    stage: Stage
    started_at: float
    ended_at: float | None = None

    def elapsed(self, now: float) -> float:
        return (self.ended_at if self.ended_at is not None else now) - self.started_at

    def overrun(self, now: float) -> float:
        return max(0.0, self.elapsed(now) - self.stage.budget_s)


@dataclass
class SessionClock:
    stages: list[Stage]
    started_at: float
    records: list[StageRecord] = field(default_factory=list)

    def __post_init__(self):
        if not self.records:
            self.records.append(StageRecord(self.stages[0], self.started_at))

    @property
    def current(self) -> StageRecord:
        return self.records[-1]

    @property
    def is_last_stage(self) -> bool:
        return len(self.records) == len(self.stages)

    def advance(self, now: float) -> Stage | None:
        """Move to the next stage. Returns it, or None if this was the last one."""
        self.current.ended_at = now
        if self.is_last_stage:
            return None
        nxt = self.stages[len(self.records)]
        self.records.append(StageRecord(nxt, now))
        return nxt

    def total_elapsed(self, now: float) -> float:
        return now - self.started_at

    def snapshot(self, now: float) -> dict:
        """A plain-dict view for the UI, the agent's get_session_state tool, and the grader."""
        return {
            "current_stage": self.current.stage.id,
            "total_elapsed_s": round(self.total_elapsed(now)),
            "total_budget_s": sum(s.budget_s for s in self.stages),
            "stages": [
                {
                    "id": s.id,
                    "name": s.name,
                    "budget_s": s.budget_s,
                    "elapsed_s": round(r.elapsed(now)) if (r := self._record(s.id)) else None,
                    "overrun_s": round(r.overrun(now)) if r else None,
                    "status": "done" if r and r.ended_at is not None else ("active" if r else "upcoming"),
                }
                for s in self.stages
            ],
        }

    def _record(self, stage_id: str) -> StageRecord | None:
        return next((r for r in self.records if r.stage.id == stage_id), None)
