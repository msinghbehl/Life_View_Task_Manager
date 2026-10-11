"""Check-in fact lines: spent Shield, broken streak, Pace, queue
counts, day-ahead."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.items import Kind, create_item
from core.units import Unit
from notifier_ops.facts import (
    allowance_pace_warnings,
    broken_streak_lines,
    day_ahead_line,
    queue_count_lines,
    spent_shield_lines,
)
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _daily_habit(conn: sqlite3.Connection, name: str, start: date) -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.WEEKDAY_SET, start, weekdays=frozenset(range(7))
    )


class TestSpentShield:
    def test_a_shielded_miss_produces_a_fact_line(self, conn: sqlite3.Connection):
        habit_id = _daily_habit(conn, "Gym", date(2026, 8, 1))
        for offset in range(10):
            log_completion(conn, habit_id, date(2026, 8, 1 + offset), date(2026, 8, 11), source=Source.SCRIPT)
        today = date(2026, 8, 12)  # 8/11 never logged -- shielded

        lines = spent_shield_lines(conn, today)

        assert len(lines) == 1
        assert "Gym" in lines[0].text
        # ⚠️ The key that stops it repeating: the closed period's START,
        # never today. Keyed on today it would announce itself again
        # tomorrow, which is the bug ticket 89 fixed.
        assert lines[0].dedupe_period_start != today.isoformat()

    def test_no_shield_spent_is_an_empty_list(self, conn: sqlite3.Connection):
        _daily_habit(conn, "Gym", date(2026, 8, 1))
        assert spent_shield_lines(conn, date(2026, 8, 2)) == []


class TestBrokenStreak:
    def test_a_break_not_asked_about_becomes_a_fact_line(self, conn: sqlite3.Connection):
        habit_id = _daily_habit(conn, "Gym", date(2026, 8, 1))
        log_completion(conn, habit_id, date(2026, 8, 1), date(2026, 8, 2), source=Source.SCRIPT)
        today = date(2026, 8, 3)  # 8/2 never logged -- breaks

        lines = broken_streak_lines(conn, today, asked_today=set())

        assert len(lines) == 1
        assert "Gym" in lines[0].text
        # ⚠️ The key that stops it repeating: the closed period's START,
        # never today. Keyed on today it would announce itself again
        # tomorrow, which is the bug ticket 89 fixed.
        assert lines[0].dedupe_period_start != today.isoformat()

    def test_a_break_already_asked_about_today_is_excluded(self, conn: sqlite3.Connection):
        habit_id = _daily_habit(conn, "Gym", date(2026, 8, 1))
        log_completion(conn, habit_id, date(2026, 8, 1), date(2026, 8, 2), source=Source.SCRIPT)
        today = date(2026, 8, 3)

        lines = broken_streak_lines(conn, today, asked_today={("habit", habit_id)})

        assert lines == []


class TestPace:
    def test_a_cap_allowance_on_track_to_breach_produces_a_warning(self, conn: sqlite3.Connection):
        allowance_id = create_allowance(
            conn, _area_id(conn, "Financial"), "Groceries", Direction.CAP, AllowancePeriod.MONTH,
            Unit.USD, 3000, date(2026, 8, 1),
        )
        # Spend $2000 on day 2 of a 31-day month -- run rate wildly over bound.
        from core.entries import create_entry

        create_entry(conn, 200000, Unit.USD, date(2026, 8, 2), [allowance_id], date(2026, 8, 2), source=Source.SCRIPT)

        warnings = allowance_pace_warnings(conn, date(2026, 8, 2))

        assert len(warnings) == 1
        assert warnings[0].entity_id == allowance_id
        assert warnings[0].dedupe_kind == "pace_allowance"

    def test_a_day_allowance_never_produces_a_pace_warning(self, conn: sqlite3.Connection):
        allowance_id = create_allowance(
            conn, _area_id(conn, "Financial"), "Caffeine", Direction.CAP, AllowancePeriod.DAY,
            Unit.USD, 500, date(2026, 8, 1),
        )
        from core.entries import create_entry

        create_entry(conn, 100000, Unit.USD, date(2026, 8, 1), [allowance_id], date(2026, 8, 1), source=Source.SCRIPT)
        assert allowance_pace_warnings(conn, date(2026, 8, 1)) == []

    def test_on_track_produces_no_warning(self, conn: sqlite3.Connection):
        allowance_id = create_allowance(
            conn, _area_id(conn, "Financial"), "Groceries", Direction.CAP, AllowancePeriod.MONTH,
            Unit.USD, 300000, date(2026, 8, 1),
        )
        from core.entries import create_entry

        create_entry(conn, 5000, Unit.USD, date(2026, 8, 1), [allowance_id], date(2026, 8, 1), source=Source.SCRIPT)
        assert allowance_pace_warnings(conn, date(2026, 8, 1)) == []


class TestQueueCounts:
    def test_no_lines_when_both_queues_are_empty(self, conn: sqlite3.Connection):
        assert queue_count_lines(conn) == []

    def test_unsorted_items_produce_a_line(self, conn: sqlite3.Connection):
        unsorted_row = conn.execute("SELECT id FROM area WHERE is_unsorted = 1").fetchone()
        create_item(conn, Kind.NOTE, "some thought", unsorted_row["id"], allow_unsorted=True, source=Source.SCRIPT)

        lines = queue_count_lines(conn)
        assert len(lines) == 1
        assert "1" in lines[0]


class TestDayAhead:
    def test_a_task_due_today_produces_a_line(self, conn: sqlite3.Connection):
        create_item(conn, Kind.TASK, "File taxes", _area_id(conn), due_date=date(2026, 8, 5), source=Source.SCRIPT)
        line = day_ahead_line(conn, date(2026, 8, 5))
        assert line is not None
        assert "File taxes" in line

    def test_no_tasks_due_today_returns_none(self, conn: sqlite3.Connection):
        assert day_ahead_line(conn, date(2026, 8, 5)) is None
