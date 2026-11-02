"""Regression tests for ticket 35 — soft-deleted commitments should not
fold forever. Tests that a commitment is in force on day `d` iff
`deleted_at IS NULL OR pacific_date(deleted_at) > d`.

⚠️ Each test must prove it can fail by reintroducing the bug. Procedure:
  a. Write the test.
  b. Temporarily revert the fix (make in_force_on always return True).
  c. Run the test — it must FAIL.
  d. Restore the fix.
  e. Run the test — it must PASS.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.economy.fold import forgone, growth, lost
from core.entries import create_entry
from core.goals import GoalKind, create_goal, mark_achieved
from core.economy.heatmap import MarkState, mark_for_day
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.economy.heatmap import _dated_tasks_due_on
from core.items import Kind, create_item
from core.periods import PACIFIC
from core.units import Unit
from datetime import datetime
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _daily_habit(conn: sqlite3.Connection, start: date) -> int:
    return create_habit(
        conn, _area_id(conn), "Daily Task", ScheduleKind.WEEKDAY_SET, start, weekdays=frozenset(range(7))
    )


def _daily_cap(conn: sqlite3.Connection, start: date, bound: int = 2000) -> int:
    return create_allowance(
        conn, _area_id(conn, "Financial"), "Calories", Direction.CAP, AllowancePeriod.DAY,
        Unit.CALORIES, bound, start,
    )


def _deleted_at_on(d: date, hour: int = 10) -> str:
    """A `deleted_at` string whose Pacific calendar date is `d` -- built
    the same way the shipped tests in this file build one."""
    return datetime(d.year, d.month, d.day, hour, 0, 0, tzinfo=PACIFIC).isoformat()


class TestHeatmapMarkAfterDeletion:
    """Test 1: The reported bug. Daily Habit, completed daily. Soft-delete it.
    Assert a day **after** the deletion no longer counts it — specifically that
    a day on which every *other* commitment was met now marks `ALL_SATISFIED`
    where it previously marked `PARTIAL`."""

    def test_deleted_habit_does_not_count_after_deletion_day(self, conn: sqlite3.Connection):
        """After deleting a daily completed Habit, a future day should mark
        ALL_SATISFIED instead of PARTIAL (since the deleted Habit no longer
        counts as required)."""
        start = date(2026, 8, 3)  # Monday
        habit_id = _daily_habit(conn, start)

        # Complete it every day for a week.
        for i in range(7):
            d = start + timedelta(days=i)
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)

        # On day 0, it should be ALL_SATISFIED.
        assert mark_for_day(conn, start) == MarkState.ALL_SATISFIED

        # Soft-delete the Habit on day 7 (next Monday).
        conn.execute("UPDATE habit SET deleted_at = ? WHERE id = ?",
                     (datetime(2026, 8, 10, 10, 0, 0, tzinfo=PACIFIC).isoformat().replace("+00:00", "Z"), habit_id))
        conn.commit()

        # Day 8 is after the deletion. The Habit should no longer count, so
        # with nothing else due, the day should be NOTHING_DUE (or ALL_SATISFIED
        # if there are no other requirements). Let's check that at least the
        # count changes.
        day_after_deletion = start + timedelta(days=8)

        # Before the fix, this would still include the deleted Habit in the
        # required count and mark PARTIAL. After the fix, it should not count it.
        assert mark_for_day(conn, day_after_deletion) == MarkState.NOTHING_DUE


class TestHistoryPreserved:
    """Test 2: History is preserved. Same fixture: assert a day **before** the
    deletion has the identical mark before and after the delete. This catches
    a careless `deleted_at IS NULL` fix that erases history."""

    def test_deleted_habit_still_counts_before_deletion_day(self, conn: sqlite3.Connection):
        """A day before the deletion should have the same Mark whether or not
        the Habit is later soft-deleted."""
        start = date(2026, 8, 3)  # Monday
        habit_id = _daily_habit(conn, start)

        # Complete it for a week.
        for i in range(7):
            d = start + timedelta(days=i)
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)

        # Get the mark for day 0 before deletion.
        mark_before = mark_for_day(conn, start)

        # Soft-delete on day 7.
        conn.execute("UPDATE habit SET deleted_at = ? WHERE id = ?",
                     (datetime(2026, 8, 10, 10, 0, 0, tzinfo=PACIFIC).isoformat().replace("+00:00", "Z"), habit_id))
        conn.commit()

        # Get the mark for day 0 after deletion.
        mark_after = mark_for_day(conn, start)

        # They should be identical.
        assert mark_before == mark_after == MarkState.ALL_SATISFIED


class TestDeletionDayBoundary:
    """Test 3: The deletion day itself is not in force (D1's boundary).
    Deleting a Habit you have not done today must not manufacture a miss."""

    def test_deletion_day_itself_is_not_in_force(self, conn: sqlite3.Connection):
        """On the day a Habit is deleted, it should not count (even if completed
        on that day previously). The deletion day is the boundary."""
        start = date(2026, 8, 3)  # Monday
        habit_id = _daily_habit(conn, start)

        # Complete it on day 0.
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        assert mark_for_day(conn, start) == MarkState.ALL_SATISFIED

        # Soft-delete it ON day 0 itself (later in the day).
        conn.execute("UPDATE habit SET deleted_at = ? WHERE id = ?",
                     (datetime(2026, 8, 3, 10, 0, 0, tzinfo=PACIFIC).isoformat().replace("+00:00", "Z"), habit_id))
        conn.commit()

        # Day 0 should now be NOTHING_DUE, not ALL_SATISFIED, since on the deletion
        # day itself the Habit is not in force.
        assert mark_for_day(conn, start) == MarkState.NOTHING_DUE


class TestPacificConversion:
    """Test 4: The Pacific conversion. Set `deleted_at` to a UTC timestamp
    whose Pacific date is the **previous** day (e.g. `'2026-09-06T05:56:01Z'`)
    and assert the boundary falls on 09-05, not 09-06.

    ⚠️ This test MUST fail against a `deleted_at[:10]` implementation."""

    def test_utc_midnight_to_5am_maps_to_previous_pacific_day(self, conn: sqlite3.Connection):
        """A UTC timestamp at 2026-09-06T05:56:01Z is 2026-09-05 22:56 Pacific.
        The deletion date should be read as 2026-09-05, not 2026-09-06.

        This test must fail against a naive `deleted_at[:10]` implementation."""
        start = date(2026, 9, 1)
        habit_id = _daily_habit(conn, start)

        # Complete the habit on multiple days before deletion.
        day_before_before = date(2026, 9, 4)
        day_before = date(2026, 9, 5)
        log_completion(conn, habit_id, day_before_before, day_before_before, source=Source.SCRIPT)
        log_completion(conn, habit_id, day_before, day_before, source=Source.SCRIPT)

        mark_before_before = mark_for_day(conn, day_before_before)
        mark_before = mark_for_day(conn, day_before)
        assert mark_before_before == MarkState.ALL_SATISFIED
        assert mark_before == MarkState.ALL_SATISFIED

        # Set deleted_at to 2026-09-06T05:56:01.483Z (UTC).
        # In Pacific time, this is 2026-09-05 22:56.
        # So the deletion date is 2026-09-05, and:
        #  - 2026-09-04: in_force_on returns True (pacific_date > day)
        #  - 2026-09-05: in_force_on returns False (pacific_date == day, not >)
        #  - 2026-09-06: in_force_on returns False (pacific_date < day, not >)
        conn.execute("UPDATE habit SET deleted_at = ? WHERE id = ?",
                     ("2026-09-06T05:56:01.483Z", habit_id))
        conn.commit()

        # Day 2026-09-05 should now be NOT in force (pacific_date == day).
        mark_after = mark_for_day(conn, day_before)
        assert mark_after == MarkState.NOTHING_DUE

        # Day 2026-09-04 should STILL be in force (pacific_date > day).
        assert mark_for_day(conn, day_before_before) == MarkState.ALL_SATISFIED

        # A naive [:10] string comparison would split on '2026-09-06',
        # incorrectly treating 2026-09-05 as still in force and 2026-09-06 as
        # the first day not in force. This test proves the correct UTC->Pacific
        # conversion is in place.


class TestEconomyForgoneStops:
    """Test 5: Economy: forgone stops accruing after deletion, and **earned XP
    before deletion is unchanged**."""

    def test_forgone_stops_accruing_after_deletion(self, conn: sqlite3.Connection):
        """Forgone XP should stop accruing after a Habit is deleted."""
        start = date(2026, 9, 1)
        habit_id = _daily_habit(conn, start)

        # Soft-delete on day 2.
        deletion_day = start + timedelta(days=2)
        conn.execute("UPDATE habit SET deleted_at = ? WHERE id = ?",
                     (datetime(2026, 9, 3, 10, 0, 0, tzinfo=PACIFIC).isoformat().replace("+00:00", "Z"), habit_id))
        conn.commit()

        # Compute forgone XP range.
        after_day = start + timedelta(days=30)

        # The incremental forgone XP from the deletion day onward should be zero,
        # since the Habit is no longer in force.
        forgone_after_deletion = forgone(conn, deletion_day + timedelta(days=1), after_day, after_day)
        assert forgone_after_deletion == 0

    def test_earned_xp_before_deletion_is_unchanged(self, conn: sqlite3.Connection):
        """Earned XP on days before the deletion should not change when the
        Habit is later soft-deleted."""
        start = date(2026, 9, 1)
        habit_id = _daily_habit(conn, start)

        # Complete the habit on day 0 and day 1.
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        log_completion(conn, habit_id, start + timedelta(days=1), start + timedelta(days=1), source=Source.SCRIPT)

        # Measure growth before deletion.
        growth_before = growth(conn, start, start + timedelta(days=1), start + timedelta(days=1))

        # Soft-delete on day 7.
        conn.execute("UPDATE habit SET deleted_at = ? WHERE id = ?",
                     (datetime(2026, 9, 8, 10, 0, 0, tzinfo=PACIFIC).isoformat().replace("+00:00", "Z"), habit_id))
        conn.commit()

        # Measure growth after deletion (same window).
        growth_after = growth(conn, start, start + timedelta(days=1), start + timedelta(days=1))

        # They should be identical.
        assert growth_before == growth_after


class TestDeletedDatetask:
    """Test 6: A deleted dated Task stops being counted by `_dated_tasks_due_on`."""

    def test_deleted_dated_task_not_counted(self, conn: sqlite3.Connection):
        """A soft-deleted Task is not counted on a day it is due AFTER its
        deletion, and is still counted on a day it was due BEFORE.

        ⚠️ The Task being asked about MUST be due on the very day under
        test. An earlier version of this test deleted a Task due on 09-01
        and then asserted it was absent on 09-04 -- which passes with the
        bug fully reintroduced, because `resolve_due_date_as_of` already
        excludes a Task from every day that is not its due date. The
        deletion was doing no work at all (CLAUDE.md: "a test that cannot
        fail is not coverage").
        """
        deleted_at = "2026-09-05T12:00:00.000Z"  # midday Pacific on 09-05

        # Due AFTER the deletion -- must not be counted.
        create_item(conn, Kind.TASK, "task due later", _area_id(conn), due_date=date(2026, 9, 10), source=Source.SCRIPT)
        # Due BEFORE the deletion -- history must be preserved.
        create_item(conn, Kind.TASK, "task due earlier", _area_id(conn), due_date=date(2026, 9, 2), source=Source.SCRIPT)
        conn.execute("UPDATE item SET deleted_at = ?", (deleted_at,))
        conn.commit()

        # The day the deleted Task is due, after its deletion: gone.
        assert _dated_tasks_due_on(conn, date(2026, 9, 10)) == []
        # The day the other Task was due, before the deletion: still there.
        assert len(_dated_tasks_due_on(conn, date(2026, 9, 2))) == 1


class TestAllowanceLiveness:
    """The shipped tests 1/2 only exercise the Habit path of D5. Every
    call site (`_habit_verdicts_closing_on`, `_allowance_verdicts_closing_on`,
    `_dated_tasks_due_on`) applies the identical `in_force_on` check, but
    only the Habit and Task sites had a test. Proven gap: deleting the
    `in_force_on` check from `_allowance_verdicts_closing_on` entirely
    left all 7 shipped tests green. These two tests close that gap for
    Allowances, mirroring TestHeatmapMarkAfterDeletion / TestHistoryPreserved."""

    def test_deleted_allowance_does_not_count_after_deletion_day(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        allowance_id = _daily_cap(conn, start)

        for i in range(7):
            d = start + timedelta(days=i)
            create_entry(conn, 1500, Unit.CALORIES, d, [allowance_id], d, source=Source.SCRIPT)  # under the cap: met

        assert mark_for_day(conn, start) == MarkState.ALL_SATISFIED

        # Soft-delete the Allowance on day 7 (next Monday).
        conn.execute(
            "UPDATE allowance SET deleted_at = ? WHERE id = ?",
            (_deleted_at_on(start + timedelta(days=7)), allowance_id),
        )
        conn.commit()

        day_after_deletion = start + timedelta(days=8)
        assert mark_for_day(conn, day_after_deletion) == MarkState.NOTHING_DUE

    def test_deleted_allowance_still_counts_before_deletion_day(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        allowance_id = _daily_cap(conn, start)

        for i in range(7):
            d = start + timedelta(days=i)
            create_entry(conn, 1500, Unit.CALORIES, d, [allowance_id], d, source=Source.SCRIPT)

        mark_before = mark_for_day(conn, start)

        conn.execute(
            "UPDATE allowance SET deleted_at = ? WHERE id = ?",
            (_deleted_at_on(start + timedelta(days=7)), allowance_id),
        )
        conn.commit()

        mark_after = mark_for_day(conn, start)
        assert mark_before == mark_after == MarkState.ALL_SATISFIED


class TestGoalLiveness:
    """The shipped tests never exercise the Goal branch of D4's
    `_TABLE_FOR` mapping (`EconomyEntityKind.GOAL -> "goal"`) at all.
    Proven gap: remapping `EconomyEntityKind.GOAL` to the wrong table
    ("allowance") left all 7 shipped tests green -- with no Allowance
    ever created in this fixture file, that mutation makes every Goal
    event's `in_force_on` lookup find no row and silently drop it,
    which these tests would have caught."""

    def _dated_goal(self, conn: sqlite3.Connection, target_date: date) -> int:
        return create_goal(conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=target_date)

    def test_goal_earned_xp_is_preserved_after_deletion(self, conn: sqlite3.Connection):
        achieved_day = date(2026, 9, 1)
        goal_id = self._dated_goal(conn, date(2027, 1, 1))
        mark_achieved(conn, goal_id, achieved_day)

        today = achieved_day + timedelta(days=60)
        growth_before = growth(conn, achieved_day, achieved_day, today)
        assert growth_before > 0  # sanity: mark_achieved actually earned something

        # Soft-delete the Goal well after it was achieved.
        conn.execute(
            "UPDATE goal SET deleted_at = ? WHERE id = ?",
            (_deleted_at_on(achieved_day + timedelta(days=30)), goal_id),
        )
        conn.commit()

        growth_after = growth(conn, achieved_day, achieved_day, today)
        assert growth_after == growth_before

    def test_goal_earned_event_on_its_own_deletion_day_is_excluded(self, conn: sqlite3.Connection):
        achieved_day = date(2026, 9, 1)
        goal_id = self._dated_goal(conn, date(2027, 1, 1))
        mark_achieved(conn, goal_id, achieved_day)

        # Soft-delete the Goal later the SAME Pacific day it was achieved.
        conn.execute(
            "UPDATE goal SET deleted_at = ? WHERE id = ?",
            (_deleted_at_on(achieved_day, hour=20), goal_id),
        )
        conn.commit()

        today = achieved_day + timedelta(days=60)
        # D1's boundary: the deletion day itself is not in force, so the
        # earned event dated on that same day must not be counted.
        assert growth(conn, achieved_day, achieved_day, today) == 0


class TestBreaksLiveness:
    """`_fold_everything` filters `earned`, `forgone` AND `breaks` (D4),
    but no shipped test ever exercises the `breaks` list. Proven gap:
    deleting the `breaks = [b for b in breaks if _in_force(b)]` line
    entirely (so streak-break losses are never filtered) left all 7
    shipped tests green."""

    def test_streak_break_loss_before_deletion_preserved_after_deletion_stopped(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 9, 1)  # Tuesday
        habit_id = _daily_habit(conn, start)

        # Bank XP for 4 days, then miss day 4 -- a real streak-break loss,
        # dated at that period's end (day 4).
        for i in range(4):
            d = start + timedelta(days=i)
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
        first_break_day = start + timedelta(days=4)

        today = start + timedelta(days=60)
        lost_from_first_break = lost(conn, first_break_day, first_break_day, today)
        assert lost_from_first_break < 0  # sanity: a real loss was recorded

        # Bank again (days 5-8), so day 9's miss produces a second,
        # independent break -- this is the one that must be filtered.
        for i in range(5, 9):
            d = start + timedelta(days=i)
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
        second_break_day = start + timedelta(days=9)

        # Soft-delete the Habit ON the second break's own day.
        conn.execute(
            "UPDATE habit SET deleted_at = ? WHERE id = ?",
            (_deleted_at_on(second_break_day), habit_id),
        )
        conn.commit()

        # The first break, entirely before deletion, is unchanged.
        assert lost(conn, first_break_day, first_break_day, today) == lost_from_first_break
        # The second break, dated on the deletion day itself, is gone.
        assert lost(conn, second_break_day, second_break_day, today) == 0
