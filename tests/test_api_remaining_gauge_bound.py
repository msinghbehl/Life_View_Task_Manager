"""`RemainingGauge`'s `bound` field -- added so the web UI's fill bar can
compute `remaining / bound` for real instead of guessing (it used to
fall back to a fixed 50% whenever `pace` was `None`, which is *every*
`day`-period Allowance, always -- `core.allowance_log.pace`'s own
docstring)."""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.units import Unit
from core.sources import Source

TODAY = date(2024, 6, 15)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_untouched_daily_allowance_is_fully_remaining_against_its_bound(
    conn: sqlite3.Connection, client_factory
):
    area_id = _area_id(conn, "Fitness")
    create_allowance(
        conn, area_id, "Calories", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2600, TODAY
    )
    client: TestClient = client_factory(today=TODAY)

    item = client.get("/widgets/remaining-gauge", params={"area_id": area_id}).json()["items"][0]
    assert item["bound"] == 2600
    assert item["remaining"] == 2600
    # The bug this closes: a `day`-period Allowance's `pace` is always
    # `None`, so a fill fraction derived from `pace` alone could never
    # tell "untouched" (should read 100% full) apart from "half spent".
    assert item["pace"] is None


def test_bound_reflects_consumption_within_the_period(conn: sqlite3.Connection, client_factory):
    area_id = _area_id(conn, "Fitness")
    allowance_id = create_allowance(
        conn, area_id, "Calories", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2600, TODAY
    )
    create_entry(conn, 1300, Unit.CALORIES, TODAY, [allowance_id], today=TODAY, source=Source.SCRIPT)

    client: TestClient = client_factory(today=TODAY)
    item = client.get("/widgets/remaining-gauge", params={"area_id": area_id}).json()["items"][0]
    assert item["bound"] == 2600
    assert item["remaining"] == 1300
