"""A paused Habit or Allowance says so on the page (ticket 87).

> *"I did the command in Telegram to freeze protein and fruit servings,
> but I feel we also need a UI change to show us that protein and fruit
> servings is frozen today."*

The pause worked; the page said nothing. Same class as ticket 80's cached
`Today` and 83's frozen day: **a state that changes what the numbers mean,
and is invisible**.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowance_log import AllowancePeriod, Direction, add_pause, is_paused_on
from core.allowances import create_allowance
from core.day_freeze import freeze_day
from core.habit_log import ScheduleKind
from core.habit_streak import is_paused_on as habit_is_paused_on
from core.habits import create_habit
from core.units import Unit
from core.sources import Source

TODAY = date(2026, 9, 18)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area LIMIT 1").fetchone()["id"]


def _daily_floor(conn: sqlite3.Connection, name: str = "Protein") -> int:
    return create_allowance(
        conn, area_id=_area(conn), name=name, direction=Direction.FLOOR,
        period=AllowancePeriod.DAY, unit=Unit.GRAMS, bound_amount=150,
        start_date=date(2026, 9, 1),
    )


def _daily_habit(conn: sqlite3.Connection, name: str = "Bath") -> int:
    return create_habit(
        conn, _area(conn), name, ScheduleKind.WEEKDAY_SET, date(2026, 9, 1),
        weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


class TestThePredicate:
    def test_an_unpaused_allowance_is_not_paused(self, conn):
        assert is_paused_on(conn, _daily_floor(conn), TODAY) is False

    def test_its_own_pause_counts(self, conn):
        aid = _daily_floor(conn)
        add_pause(conn, aid, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        assert is_paused_on(conn, aid, TODAY) is True

    def test_the_pause_does_not_leak_to_the_next_day(self, conn):
        """⚠️ The over-correction guard. A one-day pause reported as
        permanent would be worse than reporting nothing."""
        aid = _daily_floor(conn)
        add_pause(conn, aid, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        assert is_paused_on(conn, aid, date(2026, 9, 19)) is False

    def test_a_whole_day_freeze_pauses_everything(self, conn):
        """⚠️ The freeze reaches this through the same pause loader, so
        one rule covers both and they cannot disagree (ticket 83)."""
        aid = _daily_floor(conn)
        hid = _daily_habit(conn)
        freeze_day(conn, TODAY, TODAY, source=Source.SCRIPT)
        assert is_paused_on(conn, aid, TODAY) is True
        assert habit_is_paused_on(conn, hid, TODAY) is True

    def test_a_habit_is_not_paused_merely_because_it_is_unscheduled(self, conn):
        """⚠️ LVTM-0022 keeps *nothing due* distinct from *paused*.
        Reporting an unscheduled weekday as paused would claim a rest day
        the user never declared."""
        hid = create_habit(
            conn, _area(conn), "Gym", ScheduleKind.WEEKDAY_SET, date(2026, 9, 1), weekdays=[0],
        )
        assert habit_is_paused_on(conn, hid, date(2026, 9, 19)) is False  # a Saturday

    def test_it_is_independent_of_being_met(self, conn):
        """⚠️ A paused period satisfied anyway still folds to MET ("met
        wins over paused"), and the row must still be able to say it was
        not owed. The two facts are separate."""
        from core.entries import create_entry

        aid = _daily_floor(conn)
        add_pause(conn, aid, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        create_entry(conn, 200, Unit.GRAMS, TODAY, [aid], TODAY, source=Source.SCRIPT)
        assert is_paused_on(conn, aid, TODAY) is True


class TestTheWidgetsCarryIt:
    def test_the_gauge_reports_paused(self, conn, client_factory):
        aid = _daily_floor(conn)
        add_pause(conn, aid, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        r = client_factory(today=TODAY).get("/widgets/remaining-gauge?all_areas=true")
        row = next(i for i in r.json()["items"] if i["allowance_id"] == aid)
        assert row["paused"] is True

    def test_an_unpaused_gauge_reports_false_not_missing(self, conn, client_factory):
        """A missing key would read as `undefined` in the client and be
        falsy by accident rather than by contract."""
        aid = _daily_floor(conn)
        r = client_factory(today=TODAY).get("/widgets/remaining-gauge?all_areas=true")
        row = next(i for i in r.json()["items"] if i["allowance_id"] == aid)
        assert row["paused"] is False

    def test_the_streak_panel_reports_it_for_a_habit(self, conn, client_factory):
        hid = _daily_habit(conn)
        from core.habit_log import add_pause as add_habit_pause

        add_habit_pause(conn, hid, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        r = client_factory(today=TODAY).get(
            "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today"
        )
        row = next(i for i in r.json()["items"] if i["entity_id"] == hid)
        assert row["paused"] is True

    def test_a_frozen_day_shows_every_row_as_paused(self, conn, client_factory):
        _daily_floor(conn)
        _daily_habit(conn)
        client = client_factory(today=TODAY)
        client.post(f"/days/{TODAY}/freeze")
        gauges = client.get("/widgets/remaining-gauge?all_areas=true").json()["items"]
        assert gauges and all(g["paused"] for g in gauges)
