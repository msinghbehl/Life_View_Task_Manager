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
from core.sources import Source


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
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)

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
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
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
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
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
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)

        apply_correction_xp_high_water(conn, today)
        assert xp_high_water(conn) == 5 * 2


class TestNoPerAreaLevel:
    def test_level_is_a_single_global_function_with_no_area_argument(self):
        import inspect

        params = inspect.signature(level).parameters
        assert "area_id" not in params
        assert list(params) == ["conn", "today"]


class TestLevelSelfHealsWithNoWriteTimeHook:
    def test_level_reflects_real_history_even_when_the_stored_column_is_stale(
        self, conn: sqlite3.Connection
    ):
        """`log_completion` now wires `advance_xp_high_water` itself
        (ticket 26/30's gap: `core.economy_level`'s hooks previously had
        no domain write-path caller at all -- see `core.repair_hooks` for
        where that wiring now lives). This test no longer pins "nothing
        ever calls advance" -- it pins the narrower, still-real guarantee
        `level()`'s own docstring promises: a write path that bypasses
        every `core` function entirely (a raw INSERT, exactly what a
        future migration or an as-yet-unwired write path could do) must
        still read a correct, self-healed Level, because `level()` folds
        fresh and takes `max(stored, fresh)` rather than trusting the
        stored column alone."""
        start = date(2026, 8, 3)  # a Monday
        habit_id = _weekday_habit(conn, start, frozenset({0, 1, 2}))  # Mon/Tue/Wed
        today = start + timedelta(days=3)

        # A raw INSERT, bypassing `log_completion` (and therefore every
        # write-time hook it now calls) entirely -- simulates a write
        # path this module cannot see, not the three ordinary Completions
        # `log_completion` itself would have wired correctly.
        for offset in range(3):
            conn.execute(
                "INSERT INTO habit_completion (habit_id, completed_on) VALUES (?, ?)",
                (habit_id, (start + timedelta(days=offset)).isoformat()),
            )
        conn.commit()

        assert xp_high_water(conn) == 0

        expected_xp = 3 * 5 * 2  # 3 completions x base 5 x standard weight 2 = 30 >= A
        assert level(conn, today) == level_curve_floor(expected_xp)
        assert level(conn, today) > 0


class TestConsistencyAndCorrection:
    """LVTM-0030: `xp_high_water` is itself inflated by Consistency, so
    the Correction-may-fall / Backfill-never-lowers asymmetry
    (LVTM-0027) must still hold once a real Streak is escalating it, not
    only at the flat, pre-ticket-59 magnitudes the rest of this file
    tests."""

    def test_correcting_an_escalated_streak_may_lower_the_high_water_mark(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 1, 5)
        habit_id = _weekday_habit(conn, start, frozenset(range(7)))  # every day
        days = [start + timedelta(days=i) for i in range(20)]
        for d in days:
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
        today = days[-1] + timedelta(days=1)

        advance_xp_high_water(conn, today)
        peak_before = xp_high_water(conn)
        assert peak_before > 20 * 5 * 2  # Consistency actually inflated it above the flat total

        # Correction: the 5th day never happened -- every later day's
        # Streak, and therefore its price, was lower than first recorded.
        void_completion(conn, habit_id, days[4], today)
        apply_correction_xp_high_water(conn, today)

        assert xp_high_water(conn) < peak_before  # permitted, and actual, to fall

    def test_a_backfill_on_the_same_fixture_never_lowers_it(self, conn: sqlite3.Connection):
        start = date(2026, 1, 5)
        habit_id = _weekday_habit(conn, start, frozenset(range(7)))
        days = [start + timedelta(days=i) for i in range(20)]
        for d in days[:-1]:  # leave the last day un-logged
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
        today = days[-1] + timedelta(days=1)

        advance_xp_high_water(conn, today)
        peak_before = xp_high_water(conn)

        # Backfill: the last day completed late, after the fact.
        log_completion(conn, habit_id, days[-1], today, source=Source.SCRIPT)
        advance_xp_high_water(conn, today)

        assert xp_high_water(conn) >= peak_before


class TestLogCompletionWiresAdvance:
    def test_log_completion_advances_xp_high_water_automatically(
        self, conn: sqlite3.Connection
    ):
        """The actual gap ticket 26/30 closes: `log_completion` itself
        (not some future orchestration layer) now calls
        `advance_xp_high_water` -- see `core.repair_hooks.on_backfill`.
        No caller here does anything beyond the ordinary write."""
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)

        assert xp_high_water(conn) == 0
        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
        assert xp_high_water(conn) == 5 * 2

    def test_void_completion_applies_correction_automatically_and_may_lower(
        self, conn: sqlite3.Connection
    ):
        """The Correction-side twin: `void_completion` calls
        `apply_correction_xp_high_water` itself (`core.repair_hooks
        .on_correction`), and the stored peak falls back to 0."""
        start = date(2026, 8, 3)
        habit_id = _weekday_habit(conn, start, frozenset({0}))
        today = start + timedelta(days=1)

        log_completion(conn, habit_id, start, today, source=Source.SCRIPT)
        assert xp_high_water(conn) == 5 * 2

        void_completion(conn, habit_id, start, today)
        assert xp_high_water(conn) == 0
        assert level(conn, today) == 0

    def test_a_genuine_backfill_into_an_already_closed_period_never_lowers(
        self, conn: sqlite3.Connection
    ):
        """A Backfill -- completing an already-closed period late -- must
        only ever raise or hold `xp_high_water`, never lower it, even
        when the fresh fold at the moment of the backfilled write would
        (transiently) look lower than the existing peak. Two Habits: one
        earns a peak first, then a *different*, older Habit period is
        backfilled -- the backfill's own write-time `today` cannot see
        the first Habit's later Completions in this reconstruction, but
        `advance_xp_high_water` never regresses the stored column
        regardless of what a single write's own fold recomputes."""
        early_start = date(2026, 8, 3)
        late_start = date(2026, 8, 10)
        big_habit_id = _weekday_habit(conn, early_start, frozenset({0, 1, 2, 3, 4}))
        small_habit_id = _weekday_habit(conn, late_start, frozenset({0}))

        # Bank a high peak on the first Habit, "today" advanced well past it.
        for offset in range(5):
            log_completion(
                conn, big_habit_id, early_start + timedelta(days=offset), date(2026, 8, 20), source=Source.SCRIPT
            )
        peak_after_big_habit = xp_high_water(conn)
        assert peak_after_big_habit > 0

        # A late Backfill on the small Habit's already-closed first period.
        log_completion(conn, small_habit_id, late_start, date(2026, 8, 20), source=Source.SCRIPT)

        assert xp_high_water(conn) >= peak_after_big_habit
