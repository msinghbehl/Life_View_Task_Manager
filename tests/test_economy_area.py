"""`core.economy_area.area_share` -- windowed per-Area XP share, and the
computed top rival, with no historical Area copy anywhere (ticket 26;
LVTM-0026)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from core.areas import create_area
from core.economy_area import area_share
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _weekday_habit(conn: sqlite3.Connection, area_id: int, start: date, weekdays: frozenset[int]) -> int:
    return create_habit(conn, area_id, "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=weekdays)


class TestAreaShare:
    def test_a_lone_area_earns_a_full_share(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        fitness_id = _area_id(conn, "Fitness")
        habit_id = _weekday_habit(conn, fitness_id, start, frozenset({0}))
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        today = start + timedelta(days=1)

        result = area_share(conn, fitness_id, start, start, today)
        assert result.share == Fraction(1, 1)
        assert result.top_rival_area_id is None
        assert result.top_rival_share == Fraction(0, 1)

    def test_two_areas_split_share_and_rival_is_computed(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        fitness_id = _area_id(conn, "Fitness")
        career_id = _area_id(conn, "Career")
        fitness_habit = _weekday_habit(conn, fitness_id, start, frozenset({0}))
        career_habit = _weekday_habit(conn, career_id, start, frozenset({0, 1}))
        log_completion(conn, fitness_habit, start, start, source=Source.SCRIPT)
        log_completion(conn, career_habit, start, start, source=Source.SCRIPT)
        log_completion(conn, career_habit, start + timedelta(days=1), start + timedelta(days=1), source=Source.SCRIPT)
        today = start + timedelta(days=2)

        fitness_result = area_share(conn, fitness_id, start, start + timedelta(days=1), today)
        # ⚠️ LVTM-0030: Fitness's one completion prices at `streak_entered
        # = 0` (consistency x1 -> 10). Career's two completions are two
        # separate daily periods (Mon then Tue) for a weekday-set Habit,
        # so the second one prices at `streak_entered = 1`
        # (consistency x1.01 -> 10.1) -- not a flat 10+10=20.
        fitness_xp = Fraction(10)
        career_xp = Fraction(10) + Fraction(10) * Fraction(101, 100)
        grand_total = fitness_xp + career_xp
        assert fitness_result.share == fitness_xp / grand_total
        assert fitness_result.top_rival_area_id == career_id
        assert fitness_result.top_rival_share == career_xp / grand_total

    def test_empty_window_yields_zero_share_not_an_error(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        result = area_share(conn, fitness_id, date(2026, 1, 1), date(2026, 1, 31), date(2026, 2, 1))
        assert result.share == Fraction(0, 1)
        assert result.top_rival_area_id is None

    def test_re_filing_an_area_moves_its_historical_xp(self, conn: sqlite3.Connection):
        """⚠️ Re-file a Habit's Area and assert its historical XP moves
        with it, with no historical copy left behind on the old Area."""
        start = date(2026, 8, 3)
        fitness_id = _area_id(conn, "Fitness")
        career_id = _area_id(conn, "Career")
        habit_id = _weekday_habit(conn, fitness_id, start, frozenset({0}))
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        today = start + timedelta(days=1)

        before = area_share(conn, fitness_id, start, start, today)
        assert before.share == Fraction(1, 1)

        conn.execute("UPDATE habit SET area_id = ? WHERE id = ?", (career_id, habit_id))
        conn.commit()

        after_fitness = area_share(conn, fitness_id, start, start, today)
        after_career = area_share(conn, career_id, start, start, today)
        assert after_fitness.share == Fraction(0, 1)
        assert after_career.share == Fraction(1, 1)

    def test_new_area_created_after_the_fact_can_still_be_a_rival(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        new_area_id = create_area(conn, "Side Project", "A brand new area")
        start = date(2026, 8, 3)
        fitness_habit = _weekday_habit(conn, fitness_id, start, frozenset({0}))
        new_area_habit = _weekday_habit(conn, new_area_id, start, frozenset({0}))
        log_completion(conn, fitness_habit, start, start, source=Source.SCRIPT)
        log_completion(conn, new_area_habit, start, start, source=Source.SCRIPT)
        today = start + timedelta(days=1)

        result = area_share(conn, fitness_id, start, start, today)
        assert result.top_rival_area_id == new_area_id
