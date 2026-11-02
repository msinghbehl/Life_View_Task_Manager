"""`core.economy_monthly` -- Growth, Lost and Forgone per month, broken
down by Area, reconciling exactly to each month's own figure (ticket 124;
LVTM-0012, LVTM-0026, LVTM-0030)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

import pytest

import core.economy_monthly as economy_monthly
from core.economy_fold import forgone, growth, lost
from core.economy_monthly import _areas_for, apportion, monthly_by_area
from core.economy_price import round_xp
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source

EVERY_DAY = frozenset(range(7))


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _daily_habit(conn: sqlite3.Connection, area_id: int, start: date) -> int:
    return create_habit(conn, area_id, "Habit", ScheduleKind.WEEKDAY_SET, start, weekdays=EVERY_DAY)


def _complete(conn: sqlite3.Connection, habit_id: int, *days: date) -> None:
    for d in days:
        log_completion(conn, habit_id, d, d, source=Source.SCRIPT)


class TestApportion:
    def test_naive_rounding_drifts_and_apportioning_does_not(self):
        parts = {1: Fraction(1, 2), 2: Fraction(1, 2), 3: Fraction(1, 2)}
        total = round_xp(sum(parts.values(), Fraction(0)))
        assert sum(round_xp(v) for v in parts.values()) != total  # the drift is real
        result = apportion(parts)
        assert sum(result.values()) == total

    def test_negative_parts_still_reconcile(self):
        """A net cell goes negative when an Area lost more than it earned."""
        parts = {1: Fraction(-3, 2), 2: Fraction(5, 2), 3: Fraction(7, 10)}
        result = apportion(parts)
        assert sum(result.values()) == round_xp(sum(parts.values(), Fraction(0)))

    def test_each_cell_moves_at_most_one_from_its_exact_value(self):
        parts = {1: Fraction(101, 10), 2: Fraction(2, 3), 3: Fraction(-17, 7), 4: Fraction(9, 4)}
        result = apportion(parts)
        for key, exact in parts.items():
            assert abs(result[key] - exact) < 1

    def test_the_remainder_goes_to_the_cell_closest_to_the_next_whole_xp(self):
        """0.9 and 0.1 floor to 0 + 0 against a total of 1: the 0.9 rounds
        up, not the 0.1 -- "within one XP" alone cannot tell these apart."""
        assert apportion({1: Fraction(9, 10), 2: Fraction(1, 10)}) == {1: 1, 2: 0}
        assert apportion({1: Fraction(1, 10), 2: Fraction(9, 10)}) == {1: 0, 2: 1}

    def test_ties_break_deterministically_by_key(self):
        parts = {2: Fraction(1, 2), 1: Fraction(1, 2)}
        assert apportion(parts) == apportion(dict(reversed(list(parts.items()))))

    def test_whole_numbers_pass_through_untouched(self):
        parts = {1: Fraction(10), 2: Fraction(-4), 3: Fraction(0)}
        assert apportion(parts) == {1: 10, 2: -4, 3: 0}

    def test_empty_is_empty(self):
        assert apportion({}) == {}


class TestMonthlyByArea:
    def test_each_month_equals_the_fold_read_at_that_months_window(self, conn: sqlite3.Connection):
        fitness = _area_id(conn, "Fitness")
        start = date(2026, 8, 28)
        habit = _daily_habit(conn, fitness, start)
        # Aug 28-31 done, Sep 1-2 done, Sep 3 missed (forgone + a streak break), Sep 4 done.
        _complete(conn, habit, *(start + timedelta(days=i) for i in range(6)), date(2026, 9, 4))
        today = date(2026, 9, 6)

        months = monthly_by_area(conn, start, date(2026, 9, 5), today)

        assert [m.month for m in months] == ["2026-08", "2026-09"]
        for m in months:
            assert m.growth_xp == growth(conn, m.since, m.until, today)
            assert m.lost_xp == lost(conn, m.since, m.until, today)
            assert m.forgone_xp == forgone(conn, m.since, m.until, today)
        sep = months[1]
        # A fixture with nothing at stake proves nothing moved.
        assert sep.growth_xp > 0 and sep.lost_xp < 0 and sep.forgone_xp > 0

    def test_area_cells_reconcile_where_naive_rounding_would_not(self, conn: sqlite3.Connection):
        """Three Areas, each a three-day streak: 10 + 10.1 + 10.201 = 30.301
        apiece. Rounded per Area that is 30 x 3 = 90; the month is 91."""
        start = date(2026, 9, 7)
        today = start + timedelta(days=3)
        labels = ("Fitness", "Career", "Work")
        for label in labels:
            h = _daily_habit(conn, _area_id(conn, label), start)
            _complete(conn, h, start, start + timedelta(days=1), start + timedelta(days=2))

        (month,) = monthly_by_area(conn, start, start + timedelta(days=2), today)

        assert month.growth_xp == 91
        assert sum(a.growth_xp for a in month.areas) == month.growth_xp
        assert sum(a.lost_xp for a in month.areas) == month.lost_xp
        assert sum(a.forgone_xp for a in month.areas) == month.forgone_xp
        assert sorted(a.growth_xp for a in month.areas) == [30, 30, 31]

    def test_lost_and_forgone_land_in_the_area_that_owns_them(self, conn: sqlite3.Connection):
        fitness, career = _area_id(conn, "Fitness"), _area_id(conn, "Career")
        start = date(2026, 9, 7)
        slipping = _daily_habit(conn, fitness, start)
        steady = _daily_habit(conn, career, start)
        _complete(conn, slipping, start, start + timedelta(days=1))  # misses day 3
        _complete(conn, steady, *(start + timedelta(days=i) for i in range(3)))
        today = start + timedelta(days=4)

        (month,) = monthly_by_area(conn, start, start + timedelta(days=2), today)
        by_area = {a.area_id: a for a in month.areas}

        assert by_area[fitness].lost_xp < 0
        assert by_area[fitness].forgone_xp > 0
        assert by_area[career].lost_xp == 0
        assert by_area[career].forgone_xp == 0
        assert by_area[career].growth_xp > 0

    def test_months_are_clipped_to_the_window_and_say_so(self, conn: sqlite3.Connection):
        today = date(2026, 10, 25)
        months = monthly_by_area(conn, date(2026, 8, 15), today, today)

        assert [(m.month, m.since, m.until, m.partial) for m in months] == [
            ("2026-08", date(2026, 8, 15), date(2026, 8, 31), True),
            ("2026-09", date(2026, 9, 1), date(2026, 9, 30), False),
            ("2026-10", date(2026, 10, 1), today, True),
        ]

    def test_a_quiet_month_is_present_and_empty_not_missing(self, conn: sqlite3.Connection):
        today = date(2026, 10, 1)
        months = monthly_by_area(conn, date(2026, 9, 1), date(2026, 9, 30), today)
        assert len(months) == 1
        assert (months[0].growth_xp, months[0].lost_xp, months[0].forgone_xp) == (0, 0, 0)
        assert months[0].areas == ()

    def test_an_area_with_nothing_in_a_month_is_left_out(self, conn: sqlite3.Connection):
        fitness, career = _area_id(conn, "Fitness"), _area_id(conn, "Career")
        start = date(2026, 9, 7)
        _complete(conn, _daily_habit(conn, fitness, start), start)
        (month,) = monthly_by_area(conn, start, start, start + timedelta(days=1))
        assert [a.area_id for a in month.areas] == [fitness]
        assert career not in {a.area_id for a in month.areas}

    def test_re_filing_a_habit_re_files_its_monthly_history(self, conn: sqlite3.Connection):
        fitness, career = _area_id(conn, "Fitness"), _area_id(conn, "Career")
        start = date(2026, 9, 7)
        habit = _daily_habit(conn, fitness, start)
        _complete(conn, habit, start)
        today = start + timedelta(days=1)
        conn.execute("UPDATE habit SET area_id = ? WHERE id = ?", (career, habit))
        conn.commit()

        (month,) = monthly_by_area(conn, start, start, today)
        assert [a.area_id for a in month.areas] == [career]

    def test_the_whole_range_is_one_walk_of_the_fold(self, conn: sqlite3.Connection, monkeypatch):
        calls = []
        real = economy_monthly._fold_everything

        def counting(*args, **kwargs):
            calls.append(1)
            return real(*args, **kwargs)

        monkeypatch.setattr(economy_monthly, "_fold_everything", counting)
        start = date(2026, 9, 7)
        _complete(conn, _daily_habit(conn, _area_id(conn, "Fitness"), start), start)
        monthly_by_area(conn, date(2026, 7, 1), date(2026, 10, 25), date(2026, 10, 25))
        assert len(calls) == 1

    @pytest.mark.parametrize(
        ("since", "until", "today"),
        [
            (date(2026, 9, 2), date(2026, 9, 1), date(2026, 9, 3)),
            (date(2026, 9, 1), date(2026, 9, 5), date(2026, 9, 3)),
        ],
    )
    def test_refuses_a_backwards_or_future_window(self, conn, since, until, today):
        with pytest.raises(ValueError):
            monthly_by_area(conn, since, until, today)


def test_an_area_whose_events_net_to_nothing_at_all_is_not_a_row():
    """A zero-XP event (a priced-at-zero slot) still lands an Area in the
    bucket; three zeros would render as a row that says nothing."""
    cells = {1: [Fraction(0)] * 3, 2: [Fraction(5), Fraction(0), Fraction(0)]}
    assert [a.area_id for a in _areas_for(cells, {1: "A", 2: "B"})] == [2]
