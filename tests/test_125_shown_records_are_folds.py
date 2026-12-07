"""Ticket 125 / LVTM-0040: a shown Best and the Level are folds of the log.

125's finding -- a late Entry lowers a Best and an XP peak you were already
shown -- stopped being a bug and became the rule. Each test here is the
Acceptance item it names, with the mutant that must make it fail:

1. the ticket's reproduction (Best 4 and the lower XP after the late Entry).
   Mutant: `max(stored, ...)` reinstated in `allowance_log.best_streak` or
   `economy.level.level`.
2. same-day truth: logged over a Cap this evening takes back this morning.
3. a Habit's Best rises on a Backfill and falls on a void, both by the fold.
5. the bot receipt says `Level N (was M).` when a write lowers the Level
   (the three-way receipt cases live in `tests/test_125_level_receipt.py`).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.allowance_log import best_streak as allowance_best
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.economy.level import _all_time_positive_xp, level, level_curve_floor
from core.economy.price import round_xp
from core.entries import create_entry
from core.habit_log import best_streak as habit_best
from core.habit_log import log_completion, void_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.units import Unit

START = date(2026, 9, 1)
FITNESS = 1


def _xp(conn: sqlite3.Connection, today: date) -> int:
    return round_xp(_all_time_positive_xp(conn, today))


def _snacks_cap(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, FITNESS, "Snacks", Direction.CAP, AllowancePeriod.DAY, Unit.COUNT, 10, START
    )


def _log(conn: sqlite3.Connection, cap_id: int, amount: int, on: date, today: date) -> int:
    return create_entry(conn, amount, Unit.COUNT, on, [cap_id], today, source=Source.SCRIPT)


class TestTheTicketsReproduction:
    def test_a_late_entry_that_breaches_a_closed_day_lowers_best_and_xp(self, conn):
        """3 Snacks a day for five days (Cap 10/day), then the forgotten 8
        for day five. Morning of day six: Best 5, XP 62. After: Best 4,
        XP 51 -- the truth of the log, not this morning's figure."""
        cap = _snacks_cap(conn)
        for i in range(5):
            day = START + timedelta(days=i)
            _log(conn, cap, 3, day, day)
        morning = START + timedelta(days=5)
        assert allowance_best(conn, cap, morning) == 5
        assert _xp(conn, morning) == 62

        _log(conn, cap, 8, START + timedelta(days=4), morning)

        assert allowance_best(conn, cap, morning) == 4
        assert _xp(conn, morning) == 51
        assert level(conn, morning) == level_curve_floor(51)

    def test_a_dead_stored_peak_never_props_either_figure_up(self, conn):
        """Mutant guard: with the three dead columns set absurdly high by
        raw SQL, the shown Best and Level are still the fold."""
        cap = _snacks_cap(conn)
        for i in range(5):
            day = START + timedelta(days=i)
            _log(conn, cap, 3, day, day)
        morning = START + timedelta(days=5)
        _log(conn, cap, 8, START + timedelta(days=4), morning)
        conn.execute("UPDATE allowance SET best_streak = 99")
        conn.execute("UPDATE economy_state SET xp_high_water = ? WHERE id = 1", (10**9,))
        conn.commit()

        assert allowance_best(conn, cap, morning) == 4
        assert level(conn, morning) == level_curve_floor(51)


class TestSameDayTruth:
    def test_a_cap_day_logged_over_bound_this_evening_drops_the_level_at_once(self, conn):
        """Two closed met days and an open day under bound (nothing logged
        yet): the open day's provisional earn is shown, Level 1. Logging 11
        that same day takes it back, Level 0, with no day passing."""
        cap = _snacks_cap(conn)
        today = START + timedelta(days=2)
        assert _xp(conn, today) == 30
        assert level(conn, today) == 1

        _log(conn, cap, 11, today, today)

        assert _xp(conn, today) == 20
        assert level(conn, today) == 0

    def test_a_habit_ticked_this_morning_and_unticked_this_evening_drops_best(self, conn):
        """A Habit's Best includes the settled open period, so today's tick
        shows at once and un-ticking takes it back at once."""
        habit = create_habit(
            conn, FITNESS, "Walk", ScheduleKind.WEEKDAY_SET, START, weekdays=set(range(7))
        )
        today = START + timedelta(days=2)
        for i in range(2):
            day = START + timedelta(days=i)
            log_completion(conn, habit, day, day, source=Source.SCRIPT)
        assert habit_best(conn, habit, today) == 2

        log_completion(conn, habit, today, today, source=Source.SCRIPT)
        assert habit_best(conn, habit, today) == 3

        void_completion(conn, habit, today, today)
        assert habit_best(conn, habit, today) == 2


class TestAHabitBestIsTheFold:
    def test_it_rises_on_a_backfill_and_falls_on_a_void(self, conn):
        habit = create_habit(
            conn, FITNESS, "Walk", ScheduleKind.WEEKDAY_SET, START, weekdays=set(range(7))
        )
        today = START + timedelta(days=11)
        for offset in (*range(5), *range(6, 10)):  # a run of 5, a gap on day 5, a run of 4
            day = START + timedelta(days=offset)
            log_completion(conn, habit, day, today, source=Source.SCRIPT)
        assert habit_best(conn, habit, today) == 5

        gap = START + timedelta(days=5)
        log_completion(conn, habit, gap, today, source=Source.SCRIPT)  # a Backfill
        assert habit_best(conn, habit, today) == 10  # the runs join

        void_completion(conn, habit, gap, today)
        assert habit_best(conn, habit, today) == 5  # and split again

    def test_a_dead_stored_best_never_props_it_up(self, conn):
        habit = create_habit(
            conn, FITNESS, "Walk", ScheduleKind.WEEKDAY_SET, START, weekdays=set(range(7))
        )
        today = START + timedelta(days=4)
        for offset in range(3):
            day = START + timedelta(days=offset)
            log_completion(conn, habit, day, today, source=Source.SCRIPT)
        conn.execute("UPDATE habit SET best_streak = 99")
        conn.commit()
        assert habit_best(conn, habit, today) == 3
