"""`core.economy.level` -- the Level, a fold of the log with no stored peak
behind it (ticket 26; LVTM-0012; rewritten for LVTM-0040, ticket 125).

The old half of this file proved `xp_high_water`'s advance/correction
routing (a Backfill never lowers, a Correction may). That rule is
superseded: the Level is the curve of the positive-earn fold, read fresh,
so every write moves it whichever way the log says."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.economy.level import (
    LEVEL_CURVE_A,
    _all_time_positive_xp,
    level,
    level_curve_floor,
)
from core.economy.price import round_xp
from core.habit_log import log_completion, void_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source


def _fold(conn: sqlite3.Connection, today: date) -> int:
    return round_xp(_all_time_positive_xp(conn, today))


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _weekday_habit(conn: sqlite3.Connection, start: date, weekdays: frozenset[int]) -> int:
    return create_habit(conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=weekdays)


class TestLevelCurve:
    def test_zero_xp_is_level_zero(self):
        assert level_curve_floor(0) == 0

    def test_curve_boundary_at_exactly_a_squared(self):
        # cumulative XP for level 1 is A*1^2 = A
        assert level_curve_floor(LEVEL_CURVE_A) == 1
        assert level_curve_floor(LEVEL_CURVE_A - 1) == 0

    def test_curve_boundary_at_level_two(self):
        assert level_curve_floor(4 * LEVEL_CURVE_A) == 2
        assert level_curve_floor(4 * LEVEL_CURVE_A - 1) == 1

    def test_caps_at_100(self):
        huge = LEVEL_CURVE_A * 100 * 100 * 1000
        assert level_curve_floor(huge) == 100

    def test_rejects_negative_xp(self):
        import pytest

        with pytest.raises(ValueError):
            level_curve_floor(-1)


class TestLevelIsTheFold:
    def test_starts_at_zero(self, conn: sqlite3.Connection):
        assert _fold(conn, date(2026, 1, 1)) == 0
        assert level(conn, date(2026, 1, 1)) == 0

    def test_a_completion_raises_the_fold_and_the_level_is_its_curve(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)

        assert _fold(conn, today) == 5 * 2
        assert level(conn, today) == level_curve_floor(_fold(conn, today))

    def test_voiding_the_completion_that_earned_it_lowers_it(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
        assert _fold(conn, today) == 5 * 2

        void_completion(conn, habit_id, start, today)
        assert _fold(conn, today) == 0
        assert level(conn, today) == 0

    def test_a_stored_xp_high_water_is_never_read(self, conn: sqlite3.Connection):
        """The dead column, set absurdly high by raw SQL, must not move the
        Level. Mutant: reinstate `max(stored, fold)` in `level()` and this
        fails."""
        today = date(2026, 8, 4)
        assert level(conn, today) == 0
        conn.execute("UPDATE economy_state SET xp_high_water = ? WHERE id = 1", (10**9,))
        conn.commit()
        assert level(conn, today) == 0

    def test_level_reflects_a_raw_insert_that_bypasses_every_write_hook(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # a Monday
        habit_id = _weekday_habit(conn, start, frozenset({0, 1, 2}))  # Mon/Tue/Wed
        today = start + timedelta(days=3)
        for offset in range(3):
            conn.execute(
                "INSERT INTO habit_completion (habit_id, completed_on) VALUES (?, ?)",
                (habit_id, (start + timedelta(days=offset)).isoformat()),
            )
        conn.commit()

        expected_xp = 3 * 5 * 2  # 3 completions x base 5 x standard weight 2 = 30 >= A
        assert level(conn, today) == level_curve_floor(expected_xp)
        assert level(conn, today) > 0


class TestConsistencyAndTheFold:
    """LVTM-0030: the fold is inflated by Consistency, so a mid-streak
    void must lower it and a late completion must raise it, at the
    escalated magnitudes and not only the flat pre-ticket-59 ones."""

    def test_voiding_a_day_inside_an_escalated_streak_lowers_the_fold(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 1, 5)
        habit_id = _weekday_habit(conn, start, frozenset(range(7)))  # every day
        days = [start + timedelta(days=i) for i in range(20)]
        for d in days:
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
        today = days[-1] + timedelta(days=1)

        before = _fold(conn, today)
        assert before > 20 * 5 * 2  # Consistency actually inflated it above the flat total

        void_completion(conn, habit_id, days[4], today)
        assert _fold(conn, today) < before
        assert level(conn, today) == level_curve_floor(_fold(conn, today))

    def test_a_late_completion_raises_the_fold(self, conn: sqlite3.Connection):
        start = date(2026, 1, 5)
        habit_id = _weekday_habit(conn, start, frozenset(range(7)))
        days = [start + timedelta(days=i) for i in range(20)]
        for d in days[:-1]:  # leave the last day un-logged
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
        today = days[-1] + timedelta(days=1)
        before = _fold(conn, today)

        log_completion(conn, habit_id, days[-1], today, source=Source.SCRIPT)
        assert _fold(conn, today) > before

    def test_a_backfill_on_another_habit_never_disturbs_the_first_habits_earn(
        self, conn: sqlite3.Connection
    ):
        early_start = date(2026, 8, 3)
        late_start = date(2026, 8, 10)
        big_habit_id = _weekday_habit(conn, early_start, frozenset({0, 1, 2, 3, 4}))
        small_habit_id = _weekday_habit(conn, late_start, frozenset({0}))
        today = date(2026, 8, 20)
        for offset in range(5):
            log_completion(
                conn, big_habit_id, early_start + timedelta(days=offset), today, source=Source.SCRIPT
            )
        big_only = _fold(conn, today)
        assert big_only > 0

        log_completion(conn, small_habit_id, late_start, today, source=Source.SCRIPT)
        assert _fold(conn, today) > big_only


class TestNoPerAreaLevel:
    def test_level_is_a_single_global_function_with_no_area_argument(self):
        import inspect

        params = inspect.signature(level).parameters
        assert "area_id" not in params
        assert list(params) == ["conn", "today"]
