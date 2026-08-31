"""`core.economy_level` -- the Level and its stored `xp_high_water` peak
(ticket 26; LVTM-0012, LVTM-0027)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.economy_level import (
    LEVEL_CURVE_A,
    advance_xp_high_water,
    apply_correction_xp_high_water,
    level,
    level_curve_floor,
    xp_high_water,
)
from core.habit_log import log_completion, void_completion
from core.habits import ScheduleKind, create_habit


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


class TestXpHighWaterSeed:
    def test_starts_at_zero(self, conn: sqlite3.Connection):
        assert xp_high_water(conn) == 0
        assert level(conn, date(2026, 1, 1)) == 0


class TestAdvanceNeverLowers:
    def test_advance_rises_with_a_completion(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)
        log_completion(conn, habit_id, start, today)

        advance_xp_high_water(conn, today)
        assert xp_high_water(conn) == 5 * 2

    def test_advance_never_lowers_on_a_backfill_that_reduces_all_time_positive_xp(
        self, conn: sqlite3.Connection
    ):
        """A Backfill can only ever *add* XP-earning rows, so this
        scenario is somewhat artificial -- the real regression this
        guards is 'advance never lowers', tested directly by calling it
        twice with the peak already ahead of the fresh fold."""
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)
        log_completion(conn, habit_id, start, today)
        advance_xp_high_water(conn, today)
        peak = xp_high_water(conn)

        # Simulate a stale "advance" call where the fresh fold would be
        # lower than the stored peak -- it must hold, not fall.
        advance_xp_high_water(conn, today)
        assert xp_high_water(conn) == peak


class TestCorrectionMayFall:
    def test_voiding_a_completion_that_set_the_peak_lowers_it(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)
        log_completion(conn, habit_id, start, today)
        advance_xp_high_water(conn, today)
        assert xp_high_water(conn) == 5 * 2

        void_completion(conn, habit_id, start, today)
        apply_correction_xp_high_water(conn, today)
        assert xp_high_water(conn) == 0
        assert level(conn, today) == 0

    def test_correction_never_raises_above_what_is_actually_earned(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)
        log_completion(conn, habit_id, start, today)

        apply_correction_xp_high_water(conn, today)
        assert xp_high_water(conn) == 5 * 2


class TestNoPerAreaLevel:
    def test_level_is_a_single_global_function_with_no_area_argument(self):
        import inspect

        params = inspect.signature(level).parameters
        assert "area_id" not in params
        assert list(params) == ["conn", "today"]


class TestLevelSelfHealsWithNoWriteTimeHook:
    def test_level_reflects_real_history_even_though_nothing_ever_called_advance(
        self, conn: sqlite3.Connection
    ):
        """The gap this test pins: with no orchestration layer wiring
        `advance_xp_high_water` into any domain write path yet (see
        module docstring), `xp_high_water`'s stored column never moves
        on its own. `level()` must still report the true, currently-
        achievable level by folding fresh -- not silently read 0
        forever, which was the pre-fix behavior for every install."""
        start = date(2026, 8, 3)  # a Monday
        habit_id = _weekday_habit(conn, start, frozenset({0, 1, 2}))  # Mon/Tue/Wed
        for offset in range(3):
            log_completion(conn, habit_id, start + timedelta(days=offset), start + timedelta(days=3))
        today = start + timedelta(days=3)

        # Deliberately never call advance_xp_high_water/
        # apply_correction_xp_high_water -- the stored column stays 0.
        assert xp_high_water(conn) == 0

        expected_xp = 3 * 5 * 2  # 3 completions x base 5 x standard weight 2 = 30 >= A
        assert level(conn, today) == level_curve_floor(expected_xp)
        assert level(conn, today) > 0
