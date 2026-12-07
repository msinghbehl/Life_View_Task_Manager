"""A widget never multiplies for a time horizon (LVTM-0018, ticket 27).

Two proofs, matching both the ADR's literal wording and the task's own
gate phrasing:

1. The identical Allowance is reachable as a `RemainingGauge` (always "as
   of today") AND, separately, as a `StreakPanel` -- two different widget
   TYPES for one entity, never a doubled `RemainingGaugeToday`/
   `RemainingGauge30Day` pair.
2. `StreakPanel` itself -- ONE endpoint -- returns a differently-shaped
   response for `window=today` vs. `window=30d`, for that same entity id,
   proving the window is a per-request parameter rather than a second
   widget.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.allowance_log import period_outcomes_for
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.units import Unit
from core.sources import Source

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_allowance(conn: sqlite3.Connection) -> int:
    area_id = _area_id(conn, "Financial")
    allowance_id = create_allowance(
        conn, area_id, "Eating out", Direction.CAP, AllowancePeriod.DAY,
        Unit.USD, 2000, date(2024, 1, 1),
    )
    create_entry(conn, 500, Unit.USD, date(2024, 1, 1), [allowance_id], today=date(2024, 1, 1), source=Source.SCRIPT)
    return allowance_id


def test_same_allowance_reachable_via_two_different_widget_types(
    conn: sqlite3.Connection, client_factory
):
    allowance_id = _make_allowance(conn)
    client: TestClient = client_factory(today=TODAY)

    gauge = client.get(
        "/widgets/remaining-gauge", params={"area_id": _area_id(conn, "Financial")}
    ).json()
    streak = client.get(
        "/widgets/streak-panel",
        params={"area_id": _area_id(conn, "Financial"), "entity_kind": "allowance", "window": "30d"},
    ).json()

    gauge_ids = {item["allowance_id"] for item in gauge["items"]}
    streak_ids = {item["entity_id"] for item in streak["items"]}
    assert allowance_id in gauge_ids
    assert allowance_id in streak_ids
    # Two different shapes for the same underlying entity, not a doubled kit.
    assert "remaining" in gauge["items"][0]
    assert "period_outcomes" in streak["items"][0]


def test_streak_panel_same_endpoint_two_window_values_two_shapes(
    conn: sqlite3.Connection, client_factory
):
    allowance_id = _make_allowance(conn)
    area_id = _area_id(conn, "Financial")
    client: TestClient = client_factory(today=TODAY)

    today_response = client.get(
        "/widgets/streak-panel",
        params={"area_id": area_id, "entity_kind": "allowance", "window": "today"},
    ).json()
    thirty_day_response = client.get(
        "/widgets/streak-panel",
        params={"area_id": area_id, "entity_kind": "allowance", "window": "30d"},
    ).json()

    today_entry = next(i for i in today_response["items"] if i["entity_id"] == allowance_id)
    thirty_entry = next(i for i in thirty_day_response["items"] if i["entity_id"] == allowance_id)

    assert "current_streak" in today_entry
    assert "period_outcomes" not in today_entry
    assert "period_outcomes" in thirty_entry
    assert "current_streak" not in thirty_entry

    # The 30d shape genuinely reflects the fold, not a stub.
    raw = period_outcomes_for(conn, allowance_id, TODAY)
    from core.period_outcomes import fold_period_outcomes

    expected = [o.value for o in fold_period_outcomes(raw).outcomes[-30:]]
    assert thirty_entry["period_outcomes"] == expected


def test_unknown_window_value_is_rejected(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Financial")
    client: TestClient = client_factory(today=TODAY)
    response = client.get(
        "/widgets/streak-panel",
        params={"area_id": area_id, "entity_kind": "allowance", "window": "yesterday"},
    )
    assert response.status_code == 400
