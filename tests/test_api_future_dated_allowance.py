"""An Allowance that has not started yet must be quietly not-due, never a
500.

⚠️ Found in use, not in review. Setting a real base system up on a
Saturday to begin the following Monday gave every Allowance an
`effective_from` two days in the future. `core.allowance_log.remaining`
then raised `ValueError: no version in force` out of
`core.versions.resolve_as_of`, nothing caught it, and `RemainingGauge`
plus the Allowance `StreakPanel` both 500'd -- taking down Today and
every Area page, for every Area, until the start date arrived.

"Not started yet" is the mirror of `archived_from`'s "no longer due", and
both belong in the same filter.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from fastapi.testclient import TestClient

from core.allowances import AllowancePeriod, Direction, create_allowance, has_started_by
from core.units import Unit

TODAY = date(2026, 9, 5)
NEXT_MONDAY = date(2026, 9, 7)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _future_allowance(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area_id(conn), "Fluids", Direction.FLOOR,
        AllowancePeriod.DAY, Unit.FLUID_OUNCES, 100, NEXT_MONDAY,
    )


class TestHasStartedBy:
    def test_false_before_the_start_date_and_true_from_it(self, conn: sqlite3.Connection):
        allowance_id = _future_allowance(conn)
        assert has_started_by(conn, allowance_id, TODAY) is False
        assert has_started_by(conn, allowance_id, NEXT_MONDAY) is True
        assert has_started_by(conn, allowance_id, NEXT_MONDAY + timedelta(days=30)) is True


class TestTheWidgetsSurviveIt:
    def test_remaining_gauge_omits_it_rather_than_500ing(
        self, conn: sqlite3.Connection, client_factory
    ):
        _future_allowance(conn)
        client: TestClient = client_factory(today=TODAY)

        response = client.get("/widgets/remaining-gauge", params={"area_id": _area_id(conn)})

        assert response.status_code == 200
        assert response.json()["items"] == []

    def test_allowance_streak_panel_omits_it_rather_than_500ing(
        self, conn: sqlite3.Connection, client_factory
    ):
        _future_allowance(conn)
        client: TestClient = client_factory(today=TODAY)

        response = client.get(
            "/widgets/streak-panel",
            params={"entity_kind": "allowance", "window": "30d", "area_id": _area_id(conn)},
        )

        assert response.status_code == 200
        assert response.json()["items"] == []

    def test_it_appears_normally_once_the_start_date_arrives(
        self, conn: sqlite3.Connection, client_factory
    ):
        """The filter must be "not yet", not "never" -- the whole point is
        that it starts working on its own on the start date."""
        _future_allowance(conn)
        client: TestClient = client_factory(today=NEXT_MONDAY)

        items = client.get(
            "/widgets/remaining-gauge", params={"area_id": _area_id(conn)}
        ).json()["items"]

        assert [i["name"] for i in items] == ["Fluids"]
        assert items[0]["remaining"] == 100
        assert items[0]["bound"] == 100

    def test_a_started_allowance_is_unaffected_by_the_filter(
        self, conn: sqlite3.Connection, client_factory
    ):
        create_allowance(
            conn, _area_id(conn), "Calories", Direction.CAP,
            AllowancePeriod.DAY, Unit.CALORIES, 2500, date(2026, 9, 1),
        )
        _future_allowance(conn)
        client: TestClient = client_factory(today=TODAY)

        items = client.get(
            "/widgets/remaining-gauge", params={"area_id": _area_id(conn)}
        ).json()["items"]

        assert [i["name"] for i in items] == ["Calories"]
