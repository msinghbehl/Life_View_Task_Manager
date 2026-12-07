"""A Habit whose schedule starts in the future is "nothing due", not a 500
(ticket 79).

⚠️ Found while archive-and-recreating an Allowance as two Habits starting
the next day — the ordinary, documented migration for a field that cannot
be edited ("archive and create anew"). Creating the Habits with tomorrow's
`start_date` made `GET /widgets/streak-panel` raise
`ValueError: no version in force as of <today>` and return an unhandled
500, so `Today`'s entire habit section would have been gone until the
start date arrived.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.habit_log import ScheduleKind, current_streak
from core.habit_streak import current_period_progress, is_open_period_settled
from core.habits import create_habit


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


def _future_daily_habit(conn: sqlite3.Connection, name: str = "Brush (evening)") -> int:
    """Every day of the week, starting tomorrow — exactly the shape the
    Teeth migration needed."""
    return create_habit(
        conn,
        _area(conn),
        name,
        ScheduleKind.WEEKDAY_SET,
        date(2026, 9, 14),
        weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


TODAY = date(2026, 9, 13)


class TestTheFoldDoesNotRaise:
    def test_progress_reports_nothing_due_rather_than_raising(self, conn):
        """⚠️ `required = 0` is the answer this module already uses for an
        unscheduled weekday, and LVTM-0022 keeps it deliberately distinct
        from due-and-unmet. A Habit that has not started is the same
        thing: nothing is owed, so nothing may be drawn as outstanding."""
        hid = _future_daily_habit(conn)
        cadence, done, required = current_period_progress(conn, hid, TODAY)
        assert (done, required) == (0, 0)
        assert cadence == "day"

    def test_the_open_period_is_not_settled(self, conn):
        hid = _future_daily_habit(conn)
        assert is_open_period_settled(conn, hid, TODAY) is False

    def test_the_streak_reads_zero(self, conn):
        hid = _future_daily_habit(conn)
        assert current_streak(conn, hid, TODAY) == 0

    def test_an_n_per_week_habit_keeps_its_own_cadence(self, conn):
        """The cadence still comes from the real schedule, so the UI
        groups the row under the heading it will actually live in rather
        than defaulting everything to `day`."""
        hid = create_habit(
            conn, _area(conn), "Gym", ScheduleKind.N_PER_WEEK, date(2026, 9, 14), n_per_week=3
        )
        cadence, done, required = current_period_progress(conn, hid, TODAY)
        assert (cadence, done, required) == ("week", 0, 0)


class TestItStartsWorkingOnItsStartDate:
    """⚠️ The other half. A guard that returned "nothing due" *forever*
    would silence the Habit permanently — the over-correction, and a far
    worse bug than the 500 it replaces."""

    def test_on_the_start_date_it_becomes_due(self, conn):
        hid = _future_daily_habit(conn)
        cadence, done, required = current_period_progress(conn, hid, date(2026, 9, 14))
        assert (cadence, done, required) == ("day", 0, 1)

    def test_the_day_before_and_the_day_of_disagree(self, conn):
        """Pins the boundary itself, not just the two sides in isolation."""
        hid = _future_daily_habit(conn)
        assert current_period_progress(conn, hid, date(2026, 9, 13))[2] == 0
        assert current_period_progress(conn, hid, date(2026, 9, 14))[2] == 1

    def test_a_habit_starting_today_is_due_today(self, conn):
        """The ordinary case, which must not regress: `start_date` is
        inclusive."""
        hid = create_habit(
            conn,
            _area(conn),
            "Read",
            ScheduleKind.WEEKDAY_SET,
            TODAY,
            weekdays=[0, 1, 2, 3, 4, 5, 6],
        )
        assert current_period_progress(conn, hid, TODAY)[2] == 1


class TestTheWidgetThatActuallyBroke:
    def test_the_streak_panel_serves_200_not_500(self, conn, client_factory):
        """⚠️ The real failure, at the layer it was seen. The `core`
        assertions above all pass against a fix that only guards one of
        the three call sites; this is what proves the route survives."""
        _future_daily_habit(conn)
        r = client_factory(today=TODAY).get(
            "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today"
        )
        assert r.status_code == 200, r.text
        row = next(i for i in r.json()["items"] if i["name"] == "Brush (evening)")
        assert row["period_required"] == 0

    def test_today_still_renders_every_other_habit(self, conn, client_factory):
        """One not-yet-started Habit must not take its neighbours down
        with it — which is exactly what the 500 did."""
        create_habit(
            conn, _area(conn), "Already running", ScheduleKind.WEEKDAY_SET, date(2026, 9, 7),
            weekdays=[0, 1, 2, 3, 4, 5, 6],
        )
        _future_daily_habit(conn)
        r = client_factory(today=TODAY).get(
            "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today"
        )
        assert r.status_code == 200
        names = [i["name"] for i in r.json()["items"]]
        assert "Already running" in names and "Brush (evening)" in names

    @pytest.mark.parametrize("window", ["today", "30d"])
    def test_both_windows_survive(self, conn, client_factory, window):
        """LVTM-0018: the two windows return different shapes through
        different code paths, so one passing says nothing about the
        other."""
        _future_daily_habit(conn)
        r = client_factory(today=TODAY).get(
            f"/widgets/streak-panel?all_areas=true&entity_kind=habit&window={window}"
        )
        assert r.status_code == 200, r.text
