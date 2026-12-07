"""Ticket 178 over HTTP: the finish receipt's cardio Gains, the Recent cardio
row's Gain flag and the Coverage cardio row."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.sources import Source
from core.training.bouts import log_bout, log_standalone_bout
from core.training.cardio_coverage import reset_cardio_band
from core.training.cardio_slots import create_cardio_slot
from core.training.programs import create_card, create_program
from core.training.sessions import open_session
from core.training.slots import create_slot

TODAY = date(2026, 3, 2)


def _exercise(conn: sqlite3.Connection, slug: str, kind: str) -> int:
    eid = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, kind) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.replace("-", " ").title(), kind),
    ).lastrowid
    conn.commit()
    return eid


@pytest.fixture
def gym(conn: sqlite3.Connection, client_factory) -> dict:
    reset_cardio_band()
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "P", today=date(2020, 1, 1))
    card = create_card(conn, program, "A")
    create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
    bike = _exercise(conn, "stationary-bike", "cardio")
    create_cardio_slot(conn, card, bike, 25, 35, 2)
    return {"client": client_factory(today=TODAY), "conn": conn, "program": program, "bike": bike}


def test_the_finish_receipt_carries_a_cardio_gain(gym):
    conn = gym["conn"]
    log_standalone_bout(conn, gym["bike"], TODAY - timedelta(days=2), 1800, 2,
                        source=Source.WEB, today=TODAY)
    session = open_session(conn, gym["program"], TODAY, source=Source.SCRIPT)
    pb = conn.execute("SELECT id FROM prescribed_bout WHERE session_id = ?", (session,)).fetchone()["id"]
    log_bout(conn, session, pb, 2100, 2, distance_m=9000, source=Source.WEB)
    body = gym["client"].post(f"/sessions/{session}/finish").json()
    assert body["cardio_gains"] == [{
        "exercise_id": gym["bike"], "name": "Stationary Bike",
        "duration_s": 2100, "distance_m": 9000, "zone": 2,
    }]
    assert body["gains"] == []


def test_recent_cardio_says_which_bout_was_a_gain(gym):
    for days_ago, seconds in ((3, 1800), (1, 2400)):
        log_standalone_bout(gym["conn"], gym["bike"], TODAY - timedelta(days=days_ago), seconds, 2,
                            source=Source.WEB, today=TODAY)
    rows = gym["client"].get(f"/bouts?since={(TODAY - timedelta(days=14)).isoformat()}").json()
    assert [(r["duration_s"], r["gain"]) for r in rows] == [(2400, True), (1800, False)]


def test_coverage_carries_one_cardio_row_in_weekly_minutes(gym):
    log_standalone_bout(gym["conn"], gym["bike"], TODAY, 40 * 60, 4, source=Source.WEB, today=TODAY)
    body = gym["client"].get(f"/coverage?program_id={gym['program']}&window=7d").json()
    assert body["cardio"] == {
        "weekly_minutes": 80.0, "status": "below_mv", "band": {"mv": 150, "mev": 150, "mav": 300},
        "source": "WHO 2020: 150–300 min moderate a week; vigorous counts double", "days_since": 0,
    }
    assert all(item["muscle"] != "cardio" for item in body["items"])
