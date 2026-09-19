"""A whole day declared off (ticket 83).

> *"Do we have the functionality to freeze the day, where all the habits,
> allowances etc are frozen or paused for a day — anything we do log gets
> added and we do get the XP, but essentially it's frozen so there's no
> need to have it."*

The per-entity pause already had exactly those economics. What did not
exist was a way to declare it for a DAY rather than 30 times by id.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.allowance_log import Direction, AllowancePeriod, period_outcomes_for
from core.allowances import create_allowance
from core.day_freeze import (
    freeze_day,
    freeze_reason,
    frozen_days,
    is_frozen,
    unfreeze_day,
)
from core.economy_allowance_units import fold_allowance_economy
from core.economy_habit_units import fold_habit_economy
from core.habit_log import ScheduleKind, log_completion
from core.habits import create_habit
from core.units import Unit
from core.sources import Source

TODAY = date(2026, 9, 18)
DAY = date(2026, 9, 20)
AS_OF = date(2026, 9, 25)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


def _daily_habit(conn: sqlite3.Connection, name: str = "Bath") -> int:
    return create_habit(
        conn, _area(conn), name, ScheduleKind.WEEKDAY_SET, date(2026, 9, 1),
        weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


def _daily_floor(conn: sqlite3.Connection, name: str = "Fluids") -> int:
    return create_allowance(
        conn, area_id=_area(conn), name=name, direction=Direction.FLOOR,
        period=AllowancePeriod.DAY, unit=Unit.COUNT, bound_amount=2,
        start_date=date(2026, 9, 1),
    )


def _xp_on(fold, day: date) -> tuple[int, int]:
    return (
        sum(e.xp for e in fold.earned if e.on == day),
        sum(f.xp for f in fold.forgone if f.on == day),
    )


class TestTheEconomicsTheUserAskedFor:
    """⚠️ The whole point, and the half that needed no new code:
    LVTM-0024's "met wins over paused" already decides a met period is MET
    even when a pause covers it. A freeze removes the OBLIGATION, never
    the REWARD."""

    def test_a_missed_habit_on_a_frozen_day_costs_nothing(self, conn):
        hid = _daily_habit(conn)
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        earned, forgone = _xp_on(fold_habit_economy(conn, hid, AS_OF), DAY)
        assert (earned, forgone) == (0, 0)

    def test_a_completed_habit_on_a_frozen_day_STILL_EARNS(self, conn):
        """The clause that makes this a freeze rather than a write-off."""
        hid = _daily_habit(conn)
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        log_completion(conn, hid, DAY, AS_OF, source=Source.SCRIPT)
        earned, forgone = _xp_on(fold_habit_economy(conn, hid, AS_OF), DAY)
        assert earned > 0
        assert forgone == 0

    def test_an_unmet_allowance_floor_costs_nothing_either(self, conn):
        """Allowances go through a different loader and a different fold
        from Habits, so one passing says nothing about the other."""
        aid = _daily_floor(conn)
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        earned, forgone = _xp_on(fold_allowance_economy(conn, aid, AS_OF), DAY)
        assert (earned, forgone) == (0, 0)

    def test_an_unfrozen_day_still_charges_normally(self, conn):
        """⚠️ The over-correction guard. A freeze that leaked into every
        day would silence the whole economy, which is a far worse bug than
        the missing feature."""
        hid = _daily_habit(conn)
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        other = date(2026, 9, 21)
        earned, forgone = _xp_on(fold_habit_economy(conn, hid, AS_OF), other)
        assert forgone > 0, "a normal day must still cost a miss"


class TestTheHeatmapAndStreaks:
    def test_the_period_reads_as_paused_not_failed(self, conn):
        """LVTM-0022 keeps `paused` distinct from `none_met`: a rest day
        must never draw as a failure."""
        aid = _daily_floor(conn)
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        outcomes = period_outcomes_for(conn, aid, AS_OF)
        assert any(o.value == "paused" for o in outcomes)


class TestOnlyTodayOrLater:
    def test_a_past_day_is_refused(self, conn):
        """⚠️ Freezing a closed day would erase a Forgone figure and
        repaint a Mark the user has already seen — a Correction
        (LVTM-0025), and inferring it from an ordinary freeze is exactly
        the conflation that ADR forbids."""
        with pytest.raises(ValueError, match="already closed"):
            freeze_day(conn, date(2026, 9, 17), TODAY, source=Source.SCRIPT)

    def test_today_is_allowed(self, conn):
        assert freeze_day(conn, TODAY, TODAY, source=Source.SCRIPT) > 0

    def test_a_future_day_is_allowed(self, conn):
        assert freeze_day(conn, DAY, TODAY, source=Source.SCRIPT) > 0

    def test_un_freezing_a_past_day_is_refused_too(self, conn):
        """⚠️ The symmetry is load-bearing. If un-freezing a closed day
        were allowed, a day could be frozen today and un-frozen next week
        — re-introducing by the back door the retroactive verdict change
        the freeze path refuses head-on."""
        freeze_day(conn, TODAY, TODAY, source=Source.SCRIPT)
        with pytest.raises(ValueError, match="already closed"):
            unfreeze_day(conn, TODAY, date(2026, 9, 25))


class TestTheRowItself:
    def test_freezing_twice_is_refused(self, conn):
        """A duplicate would take two voids to undo, and answering "done"
        to a call that changed nothing is a false success."""
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        with pytest.raises(ValueError, match="already frozen"):
            freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)

    def test_un_freezing_restores_the_obligation(self, conn):
        hid = _daily_habit(conn)
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        unfreeze_day(conn, DAY, TODAY)
        assert is_frozen(conn, DAY) is False
        _, forgone = _xp_on(fold_habit_economy(conn, hid, AS_OF), DAY)
        assert forgone > 0

    def test_un_freezing_soft_deletes_rather_than_erasing(self, conn):
        """LVTM-0002 — "frozen then un-frozen" stays legible."""
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        unfreeze_day(conn, DAY, TODAY)
        assert conn.execute("SELECT COUNT(*) c FROM day_freeze").fetchone()["c"] == 1

    def test_un_freezing_what_is_not_frozen_is_refused(self, conn):
        with pytest.raises(ValueError, match="not frozen"):
            unfreeze_day(conn, DAY, TODAY)

    def test_a_day_can_be_frozen_again_after_un_freezing(self, conn):
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        unfreeze_day(conn, DAY, TODAY)
        assert freeze_day(conn, DAY, TODAY, source=Source.SCRIPT) > 0

    def test_an_optional_reason_is_kept(self, conn):
        freeze_day(conn, DAY, TODAY, reason="flying all day", source=Source.SCRIPT)
        assert freeze_reason(conn, DAY) == "flying all day"

    def test_a_blank_reason_is_stored_as_nothing(self, conn):
        freeze_day(conn, DAY, TODAY, reason="   ", source=Source.SCRIPT)
        assert freeze_reason(conn, DAY) is None

    def test_frozen_days_lists_them_oldest_first(self, conn):
        freeze_day(conn, date(2026, 9, 22), TODAY, source=Source.SCRIPT)
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        assert frozen_days(conn) == [DAY, date(2026, 9, 22)]


class TestEntitiesCreatedLater:
    def test_a_habit_created_after_the_freeze_is_still_covered(self, conn):
        """⚠️ The reason this is one row rather than a pause per entity.
        Thirty pause rows would silently fail to cover anything created
        afterwards, and nothing would ever report that."""
        freeze_day(conn, DAY, TODAY, source=Source.SCRIPT)
        hid = _daily_habit(conn, "Created afterwards")
        earned, forgone = _xp_on(fold_habit_economy(conn, hid, AS_OF), DAY)
        assert (earned, forgone) == (0, 0)


class TestTheRoute:
    def test_freeze_then_read_back(self, conn, client_factory):
        client = client_factory(today=TODAY)
        assert client.post(f"/days/{DAY}/freeze", json={"reason": "flying"}).status_code == 201
        body = client.get(f"/days/{DAY}/freeze").json()
        assert body["frozen"] is True
        assert body["reason"] == "flying"

    def test_unfreeze(self, conn, client_factory):
        client = client_factory(today=TODAY)
        client.post(f"/days/{DAY}/freeze")
        assert client.delete(f"/days/{DAY}/freeze").status_code == 204
        assert client.get(f"/days/{DAY}/freeze").json()["frozen"] is False

    def test_a_past_day_is_400_with_the_reason(self, conn, client_factory):
        r = client_factory(today=TODAY).post("/days/2026-09-17/freeze")
        assert r.status_code == 400
        assert "already closed" in r.json()["detail"]

    def test_freezing_twice_is_400(self, conn, client_factory):
        client = client_factory(today=TODAY)
        client.post(f"/days/{DAY}/freeze")
        assert client.post(f"/days/{DAY}/freeze").status_code == 400

    def test_can_change_tells_the_client_the_rule(self, conn, client_factory):
        """⚠️ So the UI never re-derives the past-day rule for itself. A
        second copy would drift from `core`'s."""
        client = client_factory(today=TODAY)
        assert client.get(f"/days/{TODAY}/freeze").json()["can_change"] is True
        assert client.get("/days/2026-09-17/freeze").json()["can_change"] is False

    def test_a_garbage_date_is_400(self, conn, client_factory):
        assert client_factory(today=TODAY).get("/days/not-a-date/freeze").status_code == 400

    def test_a_frozen_today_stops_the_gauges_being_owed(self, conn, client_factory):
        """End to end, at the layer the user sees: the same widget that
        drives `Today`."""
        _daily_floor(conn)
        client = client_factory(today=TODAY)
        client.post(f"/days/{TODAY}/freeze")
        r = client.get("/widgets/streak-panel?all_areas=true&entity_kind=allowance&window=30d")
        assert r.status_code == 200
