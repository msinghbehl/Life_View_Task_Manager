"""A shown Best and the Level are folds of the log (LVTM-0040, ticket 125).

The property replaces its opposite. LVTM-0025/0027 promised that only a
Correction could lower a shown peak, and the first version of this file
checked that promise and found it false (a late Entry lowered both). The
user chose truth over the promise: nothing derived is stored, so after
EVERY write

- each Allowance's and each Habit's shown Best equals its pure fold,
  recomputed from scratch from the log, and
- the Level equals the curve of the pure positive-earn fold.

"Pure fold" here is the log folded through `fold_period_outcomes` (and
`_all_time_positive_xp`) with no stored column read. The machine also
POISONS the three dead columns (`habit.best_streak`,
`allowance.best_streak`, `economy_state.xp_high_water`) with absurd values
at random, so a reinstated `max(stored, fold)` or a stored read anywhere
fails at once.

Hypothesis drives one Cap, one Floor and one daily Habit in a fresh
migrated DB through real `core` writes: log an Entry on any of the last 10
days (today or a late Backfill), void an Entry, tick or late-tick the
Habit, void a Completion, `correct_bound`, and days passing.

Mutants this must kill (run 2026-11-30, each verified to fail):
reinstate `max(stored, fold)` in `allowance_log.best_streak`, in
`habit_log.best_streak`, or in `economy.level.level`; make `level` return
a cached or stale figure.

Run:   .venv/bin/python -m pytest tests/formal -q
Skill: .claude/skills/formal-verify-shown-peaks-are-folds/SKILL.md
"""
from __future__ import annotations

import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path

from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from core import allowance_log, habit_log
from core.allowance_log import period_outcomes_for as allowance_outcomes
from core.allowances import (
    AllowancePeriod,
    Direction,
    bound_versions_for,
    correct_bound,
    create_allowance,
)
from core.db import connect, run_migrations
from core.economy.level import _all_time_positive_xp, level, level_curve_floor
from core.economy.price import round_xp
from core.entries import create_entry, void_entry
from core.habit_log import log_completion, void_completion
from core.habit_log import period_outcomes_for as habit_outcomes
from core.habit_streak import settled_open_period_outcome
from core.habits import ScheduleKind, create_habit
from core.period_outcomes import fold_period_outcomes
from core.sources import Source
from core.units import Unit

START = date(2026, 9, 1)
CAP_BOUND = 10
FLOOR_BOUND = 5
FITNESS_AREA_ID = 1
LOOKBACK_DAYS = 10


def pure_allowance_best(conn: sqlite3.Connection, allowance_id: int, today: date) -> int:
    return fold_period_outcomes(allowance_outcomes(conn, allowance_id, today)).best_streak


def pure_habit_best(conn: sqlite3.Connection, habit_id: int, today: date) -> int:
    raw = habit_outcomes(conn, habit_id, today)
    settled = settled_open_period_outcome(conn, habit_id, today)
    if settled is not None:
        raw.append(settled)
    return fold_period_outcomes(raw).best_streak


def pure_level(conn: sqlite3.Connection, today: date) -> int:
    return level_curve_floor(round_xp(_all_time_positive_xp(conn, today)))


class ShownRecordsAreFolds(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self._dir = tempfile.TemporaryDirectory()
        self.conn: sqlite3.Connection = connect(Path(self._dir.name) / "formal.db")
        run_migrations(self.conn)
        self.today = START
        self.cap_id = create_allowance(
            self.conn, FITNESS_AREA_ID, "Snacks", Direction.CAP, AllowancePeriod.DAY,
            Unit.COUNT, CAP_BOUND, START,
        )
        self.floor_id = create_allowance(
            self.conn, FITNESS_AREA_ID, "Reps", Direction.FLOOR, AllowancePeriod.DAY,
            Unit.COUNT, FLOOR_BOUND, START,
        )
        self.habit_id = create_habit(
            self.conn, FITNESS_AREA_ID, "Walk", ScheduleKind.WEEKDAY_SET, START,
            weekdays=set(range(7)),
        )
        self.entries: list[int] = []
        self.ticked: set[date] = set()
        self.history: list[str] = []

    def teardown(self) -> None:
        self.conn.close()
        self._dir.cleanup()

    def note(self, step: str) -> None:
        self.history.append(f"[today {self.today}] {step}")

    @invariant()
    def shown_records_equal_the_pure_folds(self) -> None:
        steps = "Steps:\n  " + "\n  ".join(self.history)
        for name, allowance_id in (("Cap", self.cap_id), ("Floor", self.floor_id)):
            shown = allowance_log.best_streak(self.conn, allowance_id, self.today)
            pure = pure_allowance_best(self.conn, allowance_id, self.today)
            assert shown == pure, f"{name} Best shown {shown}, fold {pure}.\n{steps}"
        shown_habit = habit_log.best_streak(self.conn, self.habit_id, self.today)
        pure_habit = pure_habit_best(self.conn, self.habit_id, self.today)
        assert shown_habit == pure_habit, f"Habit Best shown {shown_habit}, fold {pure_habit}.\n{steps}"
        assert level(self.conn, self.today) == pure_level(self.conn, self.today), (
            f"Level shown {level(self.conn, self.today)}, fold {pure_level(self.conn, self.today)}.\n{steps}"
        )

    @rule(days=st.integers(min_value=1, max_value=3))
    def days_pass(self, days: int) -> None:
        self.today += timedelta(days=days)
        self.note(f"{days} day(s) pass, nothing logged")

    @rule(back=st.integers(min_value=0, max_value=LOOKBACK_DAYS),
          amount=st.integers(min_value=1, max_value=2 * CAP_BOUND),
          floor=st.booleans())
    def log_entry(self, back: int, amount: int, floor: bool) -> None:
        day = max(START, self.today - timedelta(days=back))
        target = self.floor_id if floor else self.cap_id
        self.entries.append(
            create_entry(self.conn, amount, Unit.COUNT, day, [target], self.today, source=Source.SCRIPT)
        )
        self.note(f"log {amount} on the {'Floor' if floor else 'Cap'} for {day}")

    @precondition(lambda self: bool(self.entries))
    @rule(data=st.data())
    def void_an_entry(self, data: st.DataObject) -> None:
        entry_id = data.draw(st.sampled_from(self.entries))
        void_entry(self.conn, entry_id, self.today)
        self.entries.remove(entry_id)
        self.note(f"void entry {entry_id}")

    @rule(back=st.integers(min_value=0, max_value=LOOKBACK_DAYS))
    def tick_habit(self, back: int) -> None:
        day = max(START, self.today - timedelta(days=back))
        if day in self.ticked:
            return
        log_completion(self.conn, self.habit_id, day, self.today, source=Source.SCRIPT)
        self.ticked.add(day)
        self.note(f"tick the Habit for {day}")

    @precondition(lambda self: bool(self.ticked))
    @rule(data=st.data())
    def void_a_tick(self, data: st.DataObject) -> None:
        day = data.draw(st.sampled_from(sorted(self.ticked)))
        void_completion(self.conn, self.habit_id, day, self.today)
        self.ticked.remove(day)
        self.note(f"void the Habit tick for {day}")

    @rule(new_bound=st.integers(min_value=1, max_value=15), floor=st.booleans())
    def correct_a_bound(self, new_bound: int, floor: bool) -> None:
        target = self.floor_id if floor else self.cap_id
        version = bound_versions_for(self.conn, target)[0]
        correct_bound(self.conn, target, version["id"], new_bound, self.today)
        self.note(f"correct the {'Floor' if floor else 'Cap'} bound to {new_bound}")

    @rule(value=st.integers(min_value=50, max_value=10**9))
    def poison_the_dead_columns(self, value: int) -> None:
        """The three dead columns hold absurd values: nothing may read them."""
        self.conn.execute("UPDATE habit SET best_streak = ?", (value,))
        self.conn.execute("UPDATE allowance SET best_streak = ?", (value,))
        self.conn.execute("UPDATE economy_state SET xp_high_water = ? WHERE id = 1", (value * 100,))
        self.conn.commit()
        self.note(f"poison the dead columns with {value}")


ShownRecordsAreFolds.TestCase.settings = settings(
    max_examples=300,
    stateful_step_count=30,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)

TestShownRecordsAreFolds = ShownRecordsAreFolds.TestCase
