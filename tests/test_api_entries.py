"""`POST /entries` -- closes `web/src/lib/entriesApi.ts`'s `entryApi.log` gap
(`LogEntrySheet` had no route to save to)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from fastapi.testclient import TestClient

from core.allowance_log import remaining
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.units import Unit

TODAY_2026 = date(2026, 9, 5)

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_allowance(conn: sqlite3.Connection, name: str, bound: int, unit: Unit = Unit.USD) -> int:
    area_id = _area_id(conn, "Financial")
    return create_allowance(
        conn, area_id, name, Direction.CAP, AllowancePeriod.WEEK, unit, bound, TODAY
    )


def test_log_entry_against_multiple_allowances_moves_remaining(
    conn: sqlite3.Connection, client_factory
):
    a1 = _make_allowance(conn, "Takeout", 5000)
    a2 = _make_allowance(conn, "Caffeine", 3000)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entries",
        json={
            "allowance_ids": [a1, a2],
            "amount": "12.50",
            "occurred_on": TODAY.isoformat(),
        },
    )
    assert response.status_code == 201
    assert isinstance(response.json()["id"], int)

    assert remaining(conn, a1, TODAY) == 5000 - 1250
    assert remaining(conn, a2, TODAY) == 3000 - 1250


def test_log_entry_zero_allowance_ids_is_400(conn: sqlite3.Connection, client_factory):
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entries",
        json={"allowance_ids": [], "amount": "12.50", "occurred_on": TODAY.isoformat()},
    )
    assert response.status_code == 400
    assert conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"] == 0


def test_log_entry_decimal_amount_scales_correctly(conn: sqlite3.Connection, client_factory):
    a1 = _make_allowance(conn, "Takeout", 5000)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entries",
        json={"allowance_ids": [a1], "amount": "12.50", "occurred_on": TODAY.isoformat()},
    )
    assert response.status_code == 201
    entry_id = response.json()["id"]

    row = conn.execute("SELECT amount, unit FROM entry WHERE id = ?", (entry_id,)).fetchone()
    assert row["amount"] == 1250
    assert row["unit"] == "USD"


def test_log_entry_future_date_is_400(conn: sqlite3.Connection, client_factory):
    a1 = _make_allowance(conn, "Takeout", 5000)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entries",
        json={
            "allowance_ids": [a1],
            "amount": "12.50",
            "occurred_on": (TODAY + timedelta(days=1)).isoformat(),
        },
    )
    assert response.status_code == 400
    assert conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"] == 0


def test_log_entry_backdated_is_allowed(conn: sqlite3.Connection, client_factory):
    a1 = _make_allowance(conn, "Takeout", 5000)
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entries",
        json={
            "allowance_ids": [a1],
            "amount": "5.00",
            "occurred_on": (TODAY - timedelta(days=1)).isoformat(),
        },
    )
    assert response.status_code == 201


def test_log_entry_unknown_allowance_is_400(conn: sqlite3.Connection, client_factory):
    client: TestClient = client_factory(today=TODAY)

    response = client.post(
        "/entries",
        json={"allowance_ids": [999999], "amount": "5.00", "occurred_on": TODAY.isoformat()},
    )
    assert response.status_code == 400
    assert conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"] == 0


def test_a_negative_amount_is_refused_and_cannot_inflate_remaining(
    conn: sqlite3.Connection, client_factory
):
    """⚠️ Proven hole before this guard: a $50.00 Cap with $20.00 spent
    read `remaining = 3000`, and a `-30.00` Entry pushed it to 6000 --
    ABOVE the bound. Since Remaining, Breach, the streak and the XP
    economy are all folds over this log, one minus sign silently defeated
    every Cap in the system."""
    area_id = _area_id(conn, "Financial")
    allowance_id = create_allowance(
        conn, area_id, "Takeout", Direction.CAP,
        AllowancePeriod.WEEK, Unit.USD, 5000, date(2026, 9, 1),
    )
    client: TestClient = client_factory(today=TODAY_2026)

    ok = client.post("/entries", json={
        "allowance_ids": [allowance_id], "amount": "20.00",
        "occurred_on": TODAY_2026.isoformat(),
    })
    assert ok.status_code == 201
    assert remaining(conn, allowance_id, TODAY_2026) == 3000

    bad = client.post("/entries", json={
        "allowance_ids": [allowance_id], "amount": "-30.00",
        "occurred_on": TODAY_2026.isoformat(),
    })
    assert bad.status_code == 400
    # Unchanged, and never above the 5000 bound.
    assert remaining(conn, allowance_id, TODAY_2026) == 3000
