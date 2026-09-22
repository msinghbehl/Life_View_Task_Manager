"""`core.economy_level.advance_xp_high_water`/`apply_correction_xp_high_water`
wiring across every write path that can move `_all_time_positive_xp`
(ticket 26/30's second gap: the audit found only 3 of many real call
sites wired, all at the `bot_ops` layer, and `mark_achieved`/`mark_missed`
with no caller anywhere outside `core`). Each hook now lives inside the
`core` write function itself (`core.repair_hooks`), so these tests call
`core` functions directly rather than going through `bot_ops`.

Also proves the deliberate exclusions: `add_pause`/`void_pause` (Habit
and Allowance) and `mark_missed` never move `xp_high_water`, because
`fold_habit_economy`/`fold_allowance_economy` skip a PAUSED period before
building any earned event, and `fold_goal_economy` never prices a Missed
Goal as earned."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowance_log import add_pause as add_allowance_pause
from core.allowance_log import void_pause as void_allowance_pause
from core.allowances import AllowancePeriod, Direction, correct_bound, create_allowance
from core.economy_level import xp_high_water
from core.entries import create_entry, void_entry
from core.goals import GoalKind, create_goal, mark_achieved, mark_missed
from core.habit_log import add_pause as add_habit_pause
from core.habit_log import log_completion
from core.habit_log import void_pause as void_habit_pause
from core.habits import ScheduleKind, correct_schedule, create_habit
from core.items import Kind, complete_task, create_item
from core.units import Unit
from core.sources import Source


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
    def test_create_entry_advances_when_the_period_becomes_met(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=1000)
        today = date(2026, 8, 2)  # the day-1 period is now closed

        assert xp_high_water(conn) == 0
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id], today, source=Source.SCRIPT)
        assert xp_high_water(conn) > 0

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
        peak = xp_high_water(conn)
        assert peak > 0

        void_entry(conn, entry_id, today)
        assert xp_high_water(conn) < peak, (
            "voiding the Entry that met a Floor must let the Level fall "
            "(LVTM-0025/0027) -- it asserts the past was different"
        )


class TestAllowanceBoundCorrectionWiring:
    def test_correct_bound_can_lower_xp_high_water(self, conn: sqlite3.Connection):
        """Tightening a bound Correction below what was actually consumed
        flips a MET period to FAILED, removing the earned event
        entirely -- the Correction hook must catch that fall."""
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=1000)
        today = date(2026, 8, 2)
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id], today, source=Source.SCRIPT)
        peak = xp_high_water(conn)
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
        assert xp_high_water(conn) < peak, (
            "correcting a bound below what was already consumed flips MET "
            "to FAILED, and the Level must be allowed to fall with it"
        )


class TestHabitScheduleCorrectionWiring:
    def test_correct_schedule_can_lower_xp_high_water(self, conn: sqlite3.Connection):
        """Removing the only scheduled weekday a live Completion falls on
        drops that period (and its earned event) from the fold entirely."""
        start = date(2026, 8, 3)  # a Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))  # Monday only
        today = start + timedelta_days(1)
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
        peak = xp_high_water(conn)
        assert peak > 0

        from core.habits import schedule_versions_for

        version_id = schedule_versions_for(conn, habit_id)[0]["id"]
        correct_schedule(conn, habit_id, version_id, today, weekdays={1})  # Tuesday only now

        assert xp_high_water(conn) == 0


def timedelta_days(n: int):
    from datetime import timedelta

    return timedelta(days=n)


class TestTaskCompletionWiring:
    def test_complete_task_advances_xp_high_water(self, conn: sqlite3.Connection):
        task_id = create_item(
            conn, Kind.TASK, "renew passport", _area_id(conn),
            due_date=date(2026, 8, 15), due_date_set_at=date(2026, 8, 1), source=Source.SCRIPT,
        )
        assert xp_high_water(conn) == 0
        complete_task(conn, task_id, completed_on=date(2026, 8, 10))
        assert xp_high_water(conn) > 0

    def test_a_task_that_never_earns_does_not_move_xp_high_water(self, conn: sqlite3.Connection):
        """Same-day due-date-set-and-complete earns nothing (LVTM-0013
        D5) -- `on_backfill` still fires, but the fold it re-reads finds
        no new earned event, so the stored peak correctly stays put."""
        task_id = create_item(
            conn, Kind.TASK, "call dentist", _area_id(conn),
            due_date=date(2026, 8, 10), due_date_set_at=date(2026, 8, 10), source=Source.SCRIPT,
        )
        complete_task(conn, task_id, completed_on=date(2026, 8, 10))
        assert xp_high_water(conn) == 0


class TestGoalAchievedWiring:
    def test_mark_achieved_advances_xp_high_water(self, conn: sqlite3.Connection):
        goal_id = create_goal(
            conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=date(2027, 1, 1)
        )
        assert xp_high_water(conn) == 0
        mark_achieved(conn, goal_id, date(2026, 12, 1))
        assert xp_high_water(conn) > 0


class TestGoalMissedNeverMovesXpHighWater:
    def test_mark_missed_never_advances_or_lowers_xp_high_water(self, conn: sqlite3.Connection):
        """A Missed Goal is Forgone-only (`fold_goal_economy` never
        builds an earned event for it) -- `xp_high_water` must stay
        exactly where it was."""
        goal_id = create_goal(
            conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=date(2026, 1, 1)
        )
        before = xp_high_water(conn)
        mark_missed(conn, goal_id, date(2026, 6, 15))
        assert xp_high_water(conn) == before == 0

    def test_mark_missed_on_an_open_ended_goal_does_not_raise(self, conn: sqlite3.Connection):
        """`mark_missed` has no GoalKind gate; an Open-ended Goal has no
        `target_date` at all, so the wiring must not crash reading it."""
        goal_id = create_goal(conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED)
        mark_missed(conn, goal_id, date(2026, 6, 15))
        assert xp_high_water(conn) == 0


class TestPauseNeverMovesXpHighWater:
    """`add_pause`/`void_pause`, Habit and Allowance alike, are
    deliberately excluded from the xp_high_water hooks (see
    `core.repair_hooks.on_pause_change`'s docstring): a PAUSED period is
    `continue`d past before either economy fold ever builds an earned
    event, so pausing (or un-pausing) cannot move `_all_time_positive_xp`
    even in principle."""

    def test_habit_add_pause_and_void_pause_never_move_it(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta_days(8)
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
        peak = xp_high_water(conn)

        pause_id = add_habit_pause(conn, habit_id, start + timedelta_days(7), None, today, source=Source.SCRIPT)
        assert xp_high_water(conn) == peak

        void_habit_pause(conn, habit_id, pause_id, today)
        assert xp_high_water(conn) == peak

    def test_allowance_add_pause_and_void_pause_never_move_it(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=1000)
        today = date(2026, 8, 5)
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id], today, source=Source.SCRIPT)
        peak = xp_high_water(conn)

        pause_id = add_allowance_pause(conn, allowance_id, date(2026, 8, 3), None, today, source=Source.SCRIPT)
        assert xp_high_water(conn) == peak

        void_allowance_pause(conn, allowance_id, pause_id, today)
        assert xp_high_water(conn) == peak
