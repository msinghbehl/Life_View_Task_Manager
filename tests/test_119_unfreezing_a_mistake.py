"""Un-freezing a habit frozen by mistake (ticket 119).

> *"How do I un pause or unfreeze a daily habit that I froze by mistake,
> do we have that functionality?"*

The route existed (`DELETE /habits/{id}/pause/{pause_id}`, ticket 98) and
there was **no way to reach it from the app**: `FreezeButton` rendered a
static `<span>frozen</span>`.

⚠️ That is the same one-way affordance ticket 90 was raised to remove
from the gauge row — *"`+` could add but nothing could take back, so a
mis-tap could only be fixed from a terminal"* — reintroduced by ticket 98
one component over, in the component whose entire subject is a reversible
act.

⚠️ **Three different things pause a period and only one is undoable from
the row.** Offering "un-freeze" while a rest-day rule also covered the
day would void the pause, change nothing visible, and look broken.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.habit_log import ScheduleKind, add_pause
from core.habits import create_habit
from core.pause_visibility import pause_cause_on
from core.rest_days import set_rest_days
from core.sources import Source

TUESDAY = date(2026, 10, 6)
SATURDAY = date(2026, 10, 10)
SATURDAY_WEEKDAY = 5


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


@pytest.fixture
def habit(conn: sqlite3.Connection) -> int:
    return create_habit(
        conn, _area(conn), "AI PM learning", ScheduleKind.WEEKDAY_SET,
        date(2026, 9, 1), weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


class TestItCanBeUndone:
    def test_an_own_pause_is_undoable_from_the_row(self, conn, habit):
        pid = add_pause(conn, habit, TUESDAY, TUESDAY, TUESDAY, "early sleep", source=Source.SCRIPT)
        cause = pause_cause_on(conn, "habit", habit, TUESDAY)
        assert cause.own_pause_id == pid
        assert cause.undoable_here is True

    def test_the_route_actually_unfreezes_it(self, conn, habit, client_factory):
        from core.habit_streak import is_paused_on

        pid = add_pause(conn, habit, TUESDAY, TUESDAY, TUESDAY, None, source=Source.SCRIPT)
        assert is_paused_on(conn, habit, TUESDAY) is True
        r = client_factory(today=TUESDAY).delete(f"/habits/{habit}/pause/{pid}")
        assert r.status_code == 204, r.text
        assert is_paused_on(conn, habit, TUESDAY) is False

    def test_the_widget_tells_the_row_it_can(self, conn, habit, client_factory):
        """⚠️ The whole feature. Without this reaching the payload the
        control cannot know whether to offer itself."""
        pid = add_pause(conn, habit, TUESDAY, TUESDAY, TUESDAY, None, source=Source.SCRIPT)
        row = next(
            i for i in client_factory(today=TUESDAY).get(
                "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today"
            ).json()["items"] if i["name"] == "AI PM learning"
        )
        assert row["paused"] is True
        assert row["pause_id"] == pid
        assert row["pause_undoable_here"] is True


class TestWhatIsNotUndoableHere:
    """⚠️ The half that stops the control from lying."""

    def test_a_rest_day_is_not_undoable_from_a_row(self, conn, habit):
        set_rest_days(conn, {SATURDAY_WEEKDAY}, date(2026, 9, 1), source=Source.SCRIPT)
        cause = pause_cause_on(conn, "habit", habit, SATURDAY)
        assert cause.rest_day is True
        assert cause.own_pause_id is None
        assert cause.undoable_here is False

    def test_a_whole_day_freeze_is_not_undoable_from_a_row(self, conn, habit):
        from core.day_freeze import freeze_day

        freeze_day(conn, TUESDAY, TUESDAY, "travelling", source=Source.SCRIPT)
        cause = pause_cause_on(conn, "habit", habit, TUESDAY)
        assert cause.day_frozen is True
        assert cause.undoable_here is False

    def test_an_own_pause_UNDER_a_rest_day_is_still_not_undoable(self, conn, habit):
        """⚠️ The case that makes this more than a lookup. Voiding the own
        pause would leave the row frozen by the rule — the control would
        do exactly what it said and nothing would change, which CLAUDE.md
        calls worse than offering nothing."""
        set_rest_days(conn, {SATURDAY_WEEKDAY}, date(2026, 9, 1), source=Source.SCRIPT)
        pid = add_pause(conn, habit, SATURDAY, SATURDAY, SATURDAY, None, source=Source.SCRIPT)
        cause = pause_cause_on(conn, "habit", habit, SATURDAY)
        assert cause.own_pause_id == pid
        assert cause.rest_day is True
        assert cause.undoable_here is False

    def test_an_unpaused_day_reports_no_cause(self, conn, habit):
        cause = pause_cause_on(conn, "habit", habit, TUESDAY)
        assert cause.paused is False
        assert cause.undoable_here is False


class TestItWorksForAllowancesToo:
    def test_an_allowance_own_pause_is_undoable(self, conn, client_factory):
        from core.allowance_log import AllowancePeriod, Direction, add_pause as add_allowance_pause
        from core.allowances import create_allowance
        from core.units import Unit

        aid = create_allowance(
            conn, _area(conn), "Fruit servings", Direction.FLOOR, AllowancePeriod.DAY,
            Unit.COUNT, 2, date(2026, 9, 1),
        )
        pid = add_allowance_pause(conn, aid, TUESDAY, TUESDAY, TUESDAY, None, source=Source.SCRIPT)
        row = next(
            i for i in client_factory(today=TUESDAY).get(
                "/widgets/remaining-gauge?all_areas=true"
            ).json()["items"] if i["name"] == "Fruit servings"
        )
        assert row["pause_id"] == pid
        assert row["pause_undoable_here"] is True


class TestTheRefusalsStillHold:
    def test_unfreezing_a_past_day_is_still_refused(self, conn, habit, client_factory):
        """⚠️ Ticket 98's symmetry: without it a day could be frozen today
        and un-frozen next week, re-introducing the retroactive verdict
        change through the back door."""
        pid = add_pause(conn, habit, TUESDAY, TUESDAY, TUESDAY, None, source=Source.SCRIPT)
        later = client_factory(today=date(2026, 10, 20))
        assert later.delete(f"/habits/{habit}/pause/{pid}").status_code == 400

    def test_unfreezing_twice_is_refused(self, conn, habit, client_factory):
        pid = add_pause(conn, habit, TUESDAY, TUESDAY, TUESDAY, None, source=Source.SCRIPT)
        client = client_factory(today=TUESDAY)
        assert client.delete(f"/habits/{habit}/pause/{pid}").status_code == 204
        assert client.delete(f"/habits/{habit}/pause/{pid}").status_code == 400
