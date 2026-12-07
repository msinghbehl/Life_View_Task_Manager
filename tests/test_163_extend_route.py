"""Ticket 163 D4: `POST /goals/{id}/extend` and core's past-date guard."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.goal_extensions import extend_goal, slip_count
from core.goals import GoalKind, create_goal, get_goal, mark_missed

TODAY = date(2026, 12, 14)
DUE = date(2026, 12, 7)


def _goal(conn: sqlite3.Connection) -> int:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    return create_goal(conn, area, "Run a race", GoalKind.DATED, target_date=DUE)


def _post(client_factory, goal_id: int, body: dict):
    return client_factory(today=TODAY).post(f"/goals/{goal_id}/extend", json=body)


def test_extend_moves_the_date_records_the_reason_and_counts_a_slip(conn, client_factory):
    gid = _goal(conn)
    r = _post(client_factory, gid, {"target_date": "2026-12-28", "reason": "  sick week "})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "target_date": "2026-12-28", "slip_count": 1, "max": 3}
    assert get_goal(conn, gid)["target_date"] == "2026-12-28"
    row = conn.execute("SELECT reason, old_target_date FROM goal_extension WHERE goal_id = ?", (gid,)).fetchone()
    assert (row["reason"], row["old_target_date"]) == ("sick week", "2026-12-07")


@pytest.mark.parametrize(
    "body",
    [
        {"target_date": "2026-12-13", "reason": "past"},       # before today
        {"target_date": "2026-12-07", "reason": "same date"},  # not after current
        {"target_date": "2026-12-28", "reason": "   "},        # empty reason
        {"target_date": "not-a-date", "reason": "x"},
        {"target_date": 5, "reason": "x"},
        {"target_date": "2026-12-28"},
        {"target_date": "2026-12-28", "reason": "x", "extra": 1},
    ],
)
def test_refusals_are_422_and_write_nothing(conn, client_factory, body):
    gid = _goal(conn)
    assert _post(client_factory, gid, body).status_code == 422
    assert slip_count(conn, gid) == 0
    assert get_goal(conn, gid)["target_date"] == "2026-12-07"


def test_a_fourth_extension_is_409(conn, client_factory):
    gid = _goal(conn)
    for i in range(3):
        extend_goal(conn, gid, date(2026, 12, 20 + i), f"r{i}", TODAY)
    r = _post(client_factory, gid, {"target_date": "2027-02-01", "reason": "again"})
    assert r.status_code == 409
    assert slip_count(conn, gid) == 3


def test_a_closed_goal_is_409(conn, client_factory):
    gid = _goal(conn)
    mark_missed(conn, gid, TODAY)
    r = _post(client_factory, gid, {"target_date": "2026-12-28", "reason": "late"})
    assert r.status_code == 409


def test_an_open_ended_goal_is_409(conn, client_factory):
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    gid = create_goal(conn, area, "Read more", GoalKind.OPEN_ENDED)
    assert _post(client_factory, gid, {"target_date": "2026-12-28", "reason": "x"}).status_code == 409


def test_a_missing_goal_is_404(client_factory):
    assert _post(client_factory, 999, {"target_date": "2026-12-28", "reason": "x"}).status_code == 404


def test_core_refuses_a_past_date(conn):
    gid = _goal(conn)
    with pytest.raises(ValueError, match="past"):
        extend_goal(conn, gid, date(2026, 12, 10), "late", TODAY)
    assert slip_count(conn, gid) == 0


def test_core_allows_today(conn):
    gid = _goal(conn)
    extend_goal(conn, gid, TODAY, "now", TODAY)
    assert slip_count(conn, gid) == 1
