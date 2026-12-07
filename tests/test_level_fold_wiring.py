"""The positive-earn fold behind the Level, across every write path that
can move it (ticket 26/30; rewritten for LVTM-0040, ticket 125).

Before LVTM-0040 these tests read the stored `xp_high_water` and proved
each write path advanced or lowered it. There is no stored peak now: the
Level is the fold of the log, so each test reads the fold itself
(`_xp`) and proves the write moved it -- the same assertions, the same
direction, against the figure the Level is actually computed from.

Also proves the deliberate exclusions: `add_pause`/`void_pause` (Habit
and Allowance) and `mark_missed` never move the fold, because
`fold_habit_economy`/`fold_allowance_economy` skip a PAUSED period before
building any earned event, and `fold_goal_economy` never prices a Missed
Goal as earned."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.allowance_log import add_pause as add_allowance_pause
from core.allowance_log import void_pause as void_allowance_pause
from core.allowances import AllowancePeriod, Direction, correct_bound, create_allowance
from core.economy.level import _all_time_positive_xp
from core.economy.price import round_xp
from core.entries import create_entry, void_entry
from core.goals import GoalKind, create_goal, mark_achieved, mark_missed
from core.habit_log import add_pause as add_habit_pause
from core.habit_log import log_completion
from core.habit_log import void_pause as void_habit_pause
from core.habits import ScheduleKind, correct_schedule, create_habit
from core.items import Kind, complete_task, create_item
from core.units import Unit
from core.sources import Source


def _xp(conn: sqlite3.Connection, today: date) -> int:
    """The all-time positive-earn fold the Level is the curve of."""
    return round_xp(_all_time_positive_xp(conn, today))


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _weekday_habit(conn: sqlite3.Connection, start: date, weekdays: frozenset[int]) -> int:
    return create_habit(conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=weekdays)


def _cap(
    conn: sqlite3.Connection,
    start: date,
    bound: int = 1000,
    period: AllowancePeriod = AllowancePeriod.DAY,
    unit: Unit = Unit.CALORIES,
) -> int:
    return create_allowance(conn, _area_id(conn), "Calories", Direction.CAP, period, unit, bound, start)


class TestAllowanceEntryWiring:
    def test_an_entry_under_the_cap_keeps_the_met_days_earn(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=1000)
        today = date(2026, 8, 2)  # the day-1 period is now closed

        # A Cap day under bound is met by absence, so it earns with no
        # Entry at all; an Entry that stays under bound keeps that earn.
        before = _xp(conn, today)
        assert before > 0
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id], today, source=Source.SCRIPT)
        assert _xp(conn, today) == before

    def test_void_entry_applies_correction_and_may_lower(self, conn: sqlite3.Connection):
        """⚠️ A **Floor**, deliberately, not a Cap. Voiding an Entry
        against a Cap makes that period EASIER to meet (nothing was
        consumed, so the Cap holds), which cannot lower anything -- an
        earlier draft of this test used a Cap and could never have failed
        for the right reason. Only a Floor, where the voided Entry was
        the contribution that met it, turns MET into FAILED and so puts
        real pressure on the Correction hook."""
        start = date(2026, 8, 1)
        allowance_id = create_allowance(
            conn, _area_id(conn), "Protein", Direction.FLOOR,
            AllowancePeriod.DAY, Unit.CALORIES, 1000, start,
        )
        today = date(2026, 8, 2)

        entry_id = create_entry(conn, 1000, Unit.CALORIES, start, [allowance_id], today, source=Source.SCRIPT)
        peak = _xp(conn, today)
        assert peak > 0

        void_entry(conn, entry_id, today)
        assert _xp(conn, today) < peak, (
            "voiding the Entry that met a Floor must let the Level fall "
            "(LVTM-0025/0040) -- it asserts the past was different"
        )


class TestAllowanceBoundCorrectionWiring:
    def test_correct_bound_can_lower_the_fold(self, conn: sqlite3.Connection):
        """Tightening a bound Correction below what was actually consumed
        flips a MET period to FAILED, removing the earned event
        entirely -- the Correction hook must catch that fall."""
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=1000)
        today = date(2026, 8, 2)
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id], today, source=Source.SCRIPT)
        peak = _xp(conn, today)
        assert peak > 0

        from core.allowances import bound_versions_for

        version_id = bound_versions_for(conn, allowance_id)[0]["id"]
        correct_bound(conn, allowance_id, version_id, 100, today)  # now below the 500 consumed

        # ⚠️ Asserts the FALL, not a specific zero. The still-open day
        # (`_fold_everything` folds through `today + 1`) legitimately
        # earns its own MET period against the corrected Cap, since
        # nothing was consumed on it -- an earlier draft asserted `== 0`
        # and failed on that unrelated, correct event rather than on the
        # behaviour under test.
        assert _xp(conn, today) < peak, (
            "correcting a bound below what was already consumed flips MET "
            "to FAILED, and the fold, and so the Level, must fall with it"
        )


class TestHabitScheduleCorrectionWiring:
    def test_correct_schedule_can_lower_the_fold(self, conn: sqlite3.Connection):
        """Removing the only scheduled weekday a live Completion falls on
        drops that period (and its earned event) from the fold entirely."""
        start = date(2026, 8, 3)  # a Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))  # Monday only
        today = start + timedelta_days(1)
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
        peak = _xp(conn, today)
        assert peak > 0

        from core.habits import schedule_versions_for

        version_id = schedule_versions_for(conn, habit_id)[0]["id"]
        correct_schedule(conn, habit_id, version_id, today, weekdays={1})  # Tuesday only now

        assert _xp(conn, today) == 0


def timedelta_days(n: int):
    from datetime import timedelta

    return timedelta(days=n)


class TestTaskCompletionWiring:
    def test_complete_task_raises_the_fold(self, conn: sqlite3.Connection):
        today = date(2026, 12, 15)
        task_id = create_item(
            conn, Kind.TASK, "renew passport", _area_id(conn),
            due_date=date(2026, 8, 15), due_date_set_at=date(2026, 8, 1), source=Source.SCRIPT,
        )
        assert _xp(conn, today) == 0
        complete_task(conn, task_id, completed_on=date(2026, 8, 10))
        assert _xp(conn, today) > 0

    def test_a_task_that_never_earns_does_not_move_the_fold(self, conn: sqlite3.Connection):
        """Same-day due-date-set-and-complete earns nothing (LVTM-0013
        D5) -- the fold finds no earned event and correctly stays put."""
        today = date(2026, 12, 15)
        task_id = create_item(
            conn, Kind.TASK, "call dentist", _area_id(conn),
            due_date=date(2026, 8, 10), due_date_set_at=date(2026, 8, 10), source=Source.SCRIPT,
        )
        complete_task(conn, task_id, completed_on=date(2026, 8, 10))
        assert _xp(conn, today) == 0


class TestGoalAchievedWiring:
    def test_mark_achieved_raises_the_fold(self, conn: sqlite3.Connection):
        today = date(2026, 12, 15)
        goal_id = create_goal(
            conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=date(2027, 1, 1)
        )
        assert _xp(conn, today) == 0
        mark_achieved(conn, goal_id, date(2026, 12, 1))
        assert _xp(conn, today) > 0


class TestGoalMissedNeverMovesTheFold:
    def test_mark_missed_never_moves_the_fold(self, conn: sqlite3.Connection):
        """A Missed Goal is Forgone-only (`fold_goal_economy` never
        builds an earned event for it) -- the fold must stay exactly where it was."""
        today = date(2026, 12, 15)
        goal_id = create_goal(
            conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=date(2026, 1, 1)
        )
        before = _xp(conn, today)
        mark_missed(conn, goal_id, date(2026, 6, 15))
        assert _xp(conn, today) == before == 0

    def test_mark_missed_on_an_open_ended_goal_is_refused_and_moves_nothing(
        self, conn: sqlite3.Connection
    ):
        """Ticket 161: only a dated Goal is closed, so an Open-ended Goal
        (no `target_date` to price a Forgone unit at) is refused up front."""
        today = date(2026, 12, 15)
        goal_id = create_goal(conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED)
        with pytest.raises(ValueError, match="open-ended"):
            mark_missed(conn, goal_id, date(2026, 6, 15))
        assert _xp(conn, today) == 0


class TestPauseNeverMovesTheFold:
    """`add_pause`/`void_pause`, Habit and Allowance alike, are
    deliberately not a fold mover (see
    `core.repair_hooks.on_pause_change`'s docstring): a PAUSED period is
    `continue`d past before either economy fold ever builds an earned
    event, so pausing (or un-pausing) cannot move `_all_time_positive_xp`
    even in principle."""

    def test_habit_add_pause_and_void_pause_never_move_it(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta_days(8)
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
        peak = _xp(conn, today)

        pause_id = add_habit_pause(conn, habit_id, start + timedelta_days(7), None, today, source=Source.SCRIPT)
        assert _xp(conn, today) == peak

        void_habit_pause(conn, habit_id, pause_id, today)
        assert _xp(conn, today) == peak

    def test_allowance_add_pause_and_void_pause_never_move_it(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=1000)
        today = date(2026, 8, 5)
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id], today, source=Source.SCRIPT)
        peak = _xp(conn, today)

        pause_id = add_allowance_pause(conn, allowance_id, date(2026, 8, 3), None, today, source=Source.SCRIPT)
        assert _xp(conn, today) == peak

        void_allowance_pause(conn, allowance_id, pause_id, today)
        assert _xp(conn, today) == peak
