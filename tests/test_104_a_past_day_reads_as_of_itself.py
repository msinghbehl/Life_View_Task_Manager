"""Viewing a past day (ticket 104).

> *"I want to see how i did and what i did on sept 20th."*

⚠️ **The whole risk of this feature is one confusion**: `as_of` (which
day am I looking at) and `today` (how far real history has run) are
different parameters, and every fold in this codebase already depends on
telling them apart.

Conflating them has bitten this project once already, one layer down:
comparing economy folds across database backups with a single shared
`today` reported a `forgone` of 70–80 XP against a true 50, because every
in-progress day was judged as a closed, entirely-unmet one. The number
looked completely plausible.

So these tests pin the distinction before the routes use it.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from api_routes.as_of import resolve_as_of
from core.allowance_log import AllowancePeriod, Direction
from core.allowances import create_allowance
from core.entries import create_entry
from core.habit_log import ScheduleKind, log_completion
from core.habits import create_habit
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 9, 27)
PAST = date(2026, 9, 20)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


class TestTheHelper:
    def test_absent_means_today(self):
        assert resolve_as_of(None, TODAY) == TODAY

    def test_a_past_date_is_taken_as_given(self):
        assert resolve_as_of("2026-09-20", TODAY) == PAST

    def test_today_itself_is_allowed(self):
        assert resolve_as_of(TODAY.isoformat(), TODAY) == TODAY

    def test_a_future_date_is_refused_not_clamped(self):
        """⚠️ Clamping would answer a question about tomorrow with
        today's figures and look entirely plausible — the false success
        CLAUDE.md rules out."""
        with pytest.raises(HTTPException) as exc:
            resolve_as_of("2026-09-28", TODAY)
        assert exc.value.status_code == 400
        assert "future" in exc.value.detail

    def test_garbage_is_refused(self):
        with pytest.raises(HTTPException) as exc:
            resolve_as_of("last tuesday", TODAY)
        assert exc.value.status_code == 400


class TestTheStreakPanelReportsTheDayItWasAsked(object):
    @pytest.fixture
    def habit(self, conn: sqlite3.Connection) -> int:
        h = create_habit(
            conn, _area(conn), "Log weight", ScheduleKind.WEEKDAY_SET, date(2026, 9, 1),
            weekdays=[0, 1, 2, 3, 4, 5, 6],
        )
        # A clean run ending ON the past day, then a gap, so today and
        # that day cannot possibly report the same streak.
        d = date(2026, 9, 14)
        while d <= PAST:
            log_completion(conn, h, d, TODAY, source=Source.SCRIPT)
            d += timedelta(days=1)
        return h

    def _row(self, client, as_of: str | None = None):
        url = "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today"
        if as_of:
            url += f"&as_of={as_of}"
        r = client.get(url)
        assert r.status_code == 200, r.text
        return next(i for i in r.json()["items"] if i["name"] == "Log weight")

    def test_without_as_of_it_reports_today(self, conn, habit, client_factory):
        assert self._row(client_factory(today=TODAY))["done_today"] is False

    def test_with_as_of_it_reports_that_day(self, conn, habit, client_factory):
        """⚠️ The feature in one assertion."""
        assert self._row(client_factory(today=TODAY), "2026-09-20")["done_today"] is True

    def test_the_streak_is_the_streak_as_of_that_day(self, conn, habit, client_factory):
        """⚠️ The trap. Today's streak is 0 (a week of misses since);
        on 09-20 it was 7. A route that passed `today` to the streak fold
        would return 0 here and look perfectly reasonable."""
        client = client_factory(today=TODAY)
        assert self._row(client)["current_streak"] == 0
        assert self._row(client, "2026-09-20")["current_streak"] == 7

    def test_a_future_as_of_is_refused(self, conn, habit, client_factory):
        r = client_factory(today=TODAY).get(
            "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today&as_of=2026-09-28"
        )
        assert r.status_code == 400


class TestTheGaugeReportsTheDayItWasAsked:
    @pytest.fixture
    def cap(self, conn: sqlite3.Connection) -> int:
        a = create_allowance(
            conn, _area(conn), "Calories", Direction.CAP, AllowancePeriod.DAY,
            Unit.CALORIES, 2500, date(2026, 9, 1),
        )
        create_entry(conn, 2000, Unit.CALORIES, PAST, (a,), TODAY, source=Source.SCRIPT)
        create_entry(conn, 100, Unit.CALORIES, TODAY, (a,), TODAY, source=Source.SCRIPT)
        return a

    def _row(self, client, as_of: str | None = None):
        url = "/widgets/remaining-gauge?all_areas=true"
        if as_of:
            url += f"&as_of={as_of}"
        r = client.get(url)
        assert r.status_code == 200, r.text
        return next(i for i in r.json()["items"] if i["name"] == "Calories")

    def test_today_shows_todays_consumption(self, conn, cap, client_factory):
        assert self._row(client_factory(today=TODAY))["remaining"] == 2400

    def test_as_of_shows_that_days_consumption(self, conn, cap, client_factory):
        """A day-period Allowance folds per day, so the two never mix."""
        assert self._row(client_factory(today=TODAY), "2026-09-20")["remaining"] == 500


class TestWhatMustKeepUsingTheRealToday:
    """⚠️ The other half of the distinction. Some folds need real
    `today` precisely so an unfinished period is not judged."""

    def test_the_heatmap_still_refuses_a_future_until(self, conn, client_factory):
        r = client_factory(today=TODAY).get(
            "/widgets/heatmap?since=2026-09-01&until=2026-09-28"
        )
        assert r.status_code == 400

    def test_a_past_day_read_does_not_price_it_as_closed_twice(self, conn, client_factory):
        """Reading a past day must not change any economy figure — a
        read is a fold, and folds have no side effects (LVTM-0006)."""
        before = client_factory(today=TODAY).get(
            "/widgets/lost-forgone?since=2026-09-01&until=2026-09-27"
        ).json()
        client_factory(today=TODAY).get(
            "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today&as_of=2026-09-20"
        )
        after = client_factory(today=TODAY).get(
            "/widgets/lost-forgone?since=2026-09-01&until=2026-09-27"
        ).json()
        assert before == after


class TestBothWindowsAgreeOnWhichDay:
    """⚠️ `window=today` and `window=30d` render on the same page. If one
    honoured `as_of` and the other silently used the real today, the page
    would describe two different days and look coherent doing it."""

    @pytest.fixture
    def habit(self, conn: sqlite3.Connection) -> int:
        h = create_habit(
            conn, _area(conn), "Read a few pages", ScheduleKind.WEEKDAY_SET,
            date(2026, 9, 1), weekdays=[0, 1, 2, 3, 4, 5, 6],
        )
        log_completion(conn, h, PAST, TODAY, source=Source.SCRIPT)
        return h

    def _outcomes(self, client, as_of: str | None = None) -> list[str]:
        url = "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=30d"
        if as_of:
            url += f"&as_of={as_of}"
        r = client.get(url)
        assert r.status_code == 200, r.text
        row = next(i for i in r.json()["items"] if i["name"] == "Read a few pages")
        return row["period_outcomes"]

    def test_the_30d_window_ends_at_the_viewed_day(self, conn, habit, client_factory):
        client = client_factory(today=TODAY)
        assert len(self._outcomes(client)) > len(self._outcomes(client, "2026-09-20"))

    def test_the_viewed_days_own_period_is_the_last_closed_one(self, conn, habit, client_factory):
        """Folded as of 09-21, the last CLOSED period is 09-20 — the day
        that was actually completed."""
        assert self._outcomes(client_factory(today=TODAY), "2026-09-21")[-1] == "met"
