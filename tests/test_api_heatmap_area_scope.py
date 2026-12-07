"""`/widgets/heatmap` honours one Area (U3).

An Area page's "Last 30 days" used to draw everyone's commitments, so a
miss in Fitness painted Finance's page too.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.habits import ScheduleKind, create_habit
from core.units import Unit

DAY = date(2026, 8, 3)  # a Monday
TODAY = date(2026, 8, 10)


def _area(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _state(client, **scope) -> str:
    r = client.get("/widgets/heatmap", params={"since": DAY.isoformat(), "until": DAY.isoformat(), **scope})
    assert r.status_code == 200, r.text
    return r.json()["items"][0]["state"]


def _seed(conn: sqlite3.Connection) -> tuple[int, int, int]:
    fitness, financial, work = (_area(conn, a) for a in ("Fitness", "Financial", "Work"))
    create_habit(conn, fitness, "Gym", ScheduleKind.WEEKDAY_SET, DAY, weekdays=[0])  # missed
    create_allowance(
        conn, financial, "Spend", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2000, DAY
    )  # met by logging nothing
    return fitness, financial, work


def test_an_area_scoped_request_ignores_another_areas_miss(conn, client_factory):
    fitness, financial, work = _seed(conn)
    client = client_factory(today=TODAY)
    assert _state(client, area_id=fitness) == "none_met"
    assert _state(client, area_id=financial) == "all_satisfied"
    assert _state(client, area_id=work) == "nothing_due"


def test_all_areas_is_unchanged_and_blends_both(conn, client_factory):
    fitness, _financial, _work = _seed(conn)
    client = client_factory(today=TODAY)
    blended = _state(client, all_areas="true")
    assert blended not in {"none_met", "all_satisfied", "nothing_due"}
    assert _state(client) == blended


def test_several_areas_are_refused_not_silently_widened(conn, client_factory):
    fitness, financial, _ = _seed(conn)
    client = client_factory(today=TODAY)
    r = client.get(
        "/widgets/heatmap",
        params={"since": DAY.isoformat(), "until": DAY.isoformat(), "area_id": [fitness, financial]},
    )
    assert r.status_code == 400
