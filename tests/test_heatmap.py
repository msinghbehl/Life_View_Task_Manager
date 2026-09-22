"""`core.heatmap.mark_for_day` -- the six-state Mark (ticket 26;
LVTM-0022). ⚠️ `NOTHING_DUE` vs `NONE_MET` is "the single most important
assertion in this phase"."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.allowance_log import add_pause as add_allowance_pause
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.habit_log import add_pause as add_habit_pause
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.heatmap import MarkState, mark_for_day
from core.items import Kind, complete_task, create_item
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _weekday_habit(conn: sqlite3.Connection, start: date, weekdays: frozenset[int]) -> int:
    return create_habit(conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=weekdays)


def _daily_cap(conn: sqlite3.Connection, start: date, bound: int = 2000) -> int:
    return create_allowance(
        conn, _area_id(conn, "Financial"), "Calories", Direction.CAP, AllowancePeriod.DAY,
        Unit.CALORIES, bound, start,
    )


class TestNothingDueVsNoneMet:
    def test_a_day_with_nothing_scheduled_is_nothing_due(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        _weekday_habit(conn, start, frozenset({0}))  # Monday only
        # Tuesday: not scheduled at all.
        assert mark_for_day(conn, start + timedelta(days=1)) == MarkState.NOTHING_DUE

    def test_a_day_with_a_missed_scheduled_habit_is_none_met(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        _weekday_habit(conn, start, frozenset({0}))
        assert mark_for_day(conn, start) == MarkState.NONE_MET

    def test_a_truly_empty_database_reads_nothing_due_not_none_met(self, conn: sqlite3.Connection):
        assert mark_for_day(conn, date(2026, 8, 3)) == MarkState.NOTHING_DUE


class TestAllSatisfiedAndPartial:
    def test_a_fully_met_day_is_all_satisfied(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        assert mark_for_day(conn, start) == MarkState.ALL_SATISFIED

    def test_one_met_one_missed_is_partial(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        allowance_id = _daily_cap(conn, start)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)  # met
        create_entry(conn, 2500, Unit.CALORIES, start, [allowance_id], start, source=Source.SCRIPT)  # breached

        assert mark_for_day(conn, start) == MarkState.PARTIAL

    def test_a_dated_task_due_today_counts_toward_required(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        task_id = create_item(conn, Kind.TASK, "renew passport", _area_id(conn), due_date=start, source=Source.SCRIPT)
        assert mark_for_day(conn, start) == MarkState.NONE_MET
        complete_task(conn, task_id, completed_on=start)
        assert mark_for_day(conn, start) == MarkState.ALL_SATISFIED

    def test_a_dateless_task_completion_never_produces_a_mark(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        task_id = create_item(conn, Kind.TASK, "no due date", _area_id(conn), source=Source.SCRIPT)
        complete_task(conn, task_id, completed_on=start)
        assert mark_for_day(conn, start) == MarkState.NOTHING_DUE


class TestShieldedAndPausedMarks:
    def test_a_pure_shielded_day_is_its_own_mark(self, conn: sqlite3.Connection):
        start = date(2026, 1, 5)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        d = start
        met = 0
        while met < 10:
            if d.weekday() == 0:
                log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
                met += 1
                last = d
            d += timedelta(days=1)
        next_monday = last + timedelta(days=7)  # miss it -- shield absorbs

        assert mark_for_day(conn, next_monday) == MarkState.SHIELDED

    def test_a_fully_paused_day_is_its_own_mark(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        add_habit_pause(conn, habit_id, start, start, start, source=Source.SCRIPT)
        assert mark_for_day(conn, start) == MarkState.PAUSED

    def test_a_partly_paused_day_reads_by_the_non_paused_remainder(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        allowance_id = _daily_cap(conn, start)
        add_habit_pause(conn, habit_id, start, start, start, source=Source.SCRIPT)
        create_entry(conn, 1500, Unit.CALORIES, start, [allowance_id], start, source=Source.SCRIPT)  # met, not paused

        assert mark_for_day(conn, start) == MarkState.ALL_SATISFIED  # only the non-paused item counts


class TestAllSixStatesAreReachable:
    def test_every_mark_state_has_a_constructed_scenario(self, conn: sqlite3.Connection):
        """One assembled scenario touching all six states across six
        different days, so the full vocabulary is provably reachable."""
        start = date(2026, 1, 5)  # Monday

        habit_id = _weekday_habit(conn, start, frozenset({0}))

        # Bank a 10-Monday streak for the shield.
        d = start
        met = 0
        while met < 10:
            if d.weekday() == 0:
                log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
                met += 1
                last_met_monday = d
            d += timedelta(days=1)
        shielded_monday = last_met_monday + timedelta(days=7)  # missed -- shield absorbs
        none_met_monday = shielded_monday + timedelta(days=7)  # missed -- no shield left
        all_satisfied_monday = none_met_monday + timedelta(days=7)

        # Created only now, so its first period starts here -- it must
        # not also close (and so contribute a second required item) on
        # any of the earlier Habit-only days above.
        allowance_id = _daily_cap(conn, all_satisfied_monday)
        log_completion(conn, habit_id, all_satisfied_monday, all_satisfied_monday, source=Source.SCRIPT)
        create_entry(conn, 1500, Unit.CALORIES, all_satisfied_monday, [allowance_id], all_satisfied_monday, source=Source.SCRIPT)

        paused_tuesday = all_satisfied_monday + timedelta(days=1)
        # Tuesday is not scheduled for this Habit at all (Mondays only),
        # so the day's only required item is the daily Allowance. A Cap
        # with nothing logged reads MET regardless of a pause ("met wins
        # over paused, always") -- so a breaching entry is needed to make
        # the pause the deciding factor.
        add_allowance_pause(conn, allowance_id, paused_tuesday, paused_tuesday, paused_tuesday, source=Source.SCRIPT)
        create_entry(conn, 2500, Unit.CALORIES, paused_tuesday, [allowance_id], paused_tuesday, source=Source.SCRIPT)

        partial_wednesday = paused_tuesday + timedelta(days=1)
        create_entry(conn, 1500, Unit.CALORIES, partial_wednesday, [allowance_id], partial_wednesday, source=Source.SCRIPT)
        create_item(conn, Kind.TASK, "overdue thing", _area_id(conn), due_date=partial_wednesday, source=Source.SCRIPT)
        # Task left incomplete -> Allowance met + Task unmet = PARTIAL.

        # Archive the Allowance so it stops being due at all beyond this
        # point -- otherwise a Cap with nothing logged reads MET forever
        # and no future date could ever read NOTHING_DUE.
        from core.allowances import archive_allowance

        archive_allowance(conn, allowance_id, partial_wednesday + timedelta(days=1))
        far_future_nothing_due = date(2030, 1, 1)

        assert mark_for_day(conn, shielded_monday) == MarkState.SHIELDED
        assert mark_for_day(conn, none_met_monday) == MarkState.NONE_MET
        assert mark_for_day(conn, all_satisfied_monday) == MarkState.ALL_SATISFIED
        assert mark_for_day(conn, paused_tuesday) == MarkState.PAUSED
        assert mark_for_day(conn, partial_wednesday) == MarkState.PARTIAL
        assert mark_for_day(conn, far_future_nothing_due) == MarkState.NOTHING_DUE
