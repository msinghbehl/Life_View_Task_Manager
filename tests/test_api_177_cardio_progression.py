"""Ticket 177 D5: the finish receipt carries each cardio verdict, and the
next-Session preview shows the range the next Session will freeze."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source
from core.training.bouts import log_bout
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
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "P", today=date(2020, 1, 1))
    card = create_card(conn, program, "A")
    create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
    bike = _exercise(conn, "stationary-bike", "cardio")
    slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
    session = open_session(conn, program, TODAY, source=Source.SCRIPT)
    prescribed = conn.execute("SELECT id FROM prescribed_bout WHERE session_id = ?", (session,)).fetchone()["id"]
    return {"client": client_factory(today=TODAY), "conn": conn, "program": program,
            "session": session, "prescribed": prescribed, "bike": bike, "slot": slot}


def _finish(gym: dict) -> dict:
    response = gym["client"].post(f"/sessions/{gym['session']}/finish")
    assert response.status_code == 200
    return response.json()


def test_the_receipt_says_the_top_was_reached_and_the_next_range(gym):
    log_bout(gym["conn"], gym["session"], gym["prescribed"], 35 * 60, 2, source=Source.WEB)
    assert _finish(gym)["cardio"] == [
        {"exercise_id": gym["bike"], "exercise_name": "Stationary Bike", "status": "progress",
         "interval": False, "min_lo": 30, "min_hi": 40, "zone": 2},
    ]


def test_the_receipt_says_held_above_the_zone(gym):
    log_bout(gym["conn"], gym["session"], gym["prescribed"], 40 * 60, 3, source=Source.WEB)
    [verdict] = _finish(gym)["cardio"]
    assert (verdict["status"], verdict["min_lo"], verdict["min_hi"]) == ("above_zone", 25, 35)


def test_a_strength_only_session_has_no_cardio_lines(conn, client_factory):
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "Q", today=date(2020, 1, 1))
    card = create_card(conn, program, "A")
    create_slot(conn, card, _exercise(conn, "squat", "strength"), 3, 8, 12, 1350)
    session = open_session(conn, program, TODAY, source=Source.SCRIPT)
    response = client_factory(today=TODAY).post(f"/sessions/{session}/finish")
    assert response.json() == {"ok": True, "gains": [], "cardio": [], "cardio_gains": []}


def test_the_preview_and_the_editor_both_show_the_progressed_range(gym):
    """Ticket 178 (carried from 177): the Card editor shows a cardio Slot at
    the range the next Session opens at, as it does a strength Slot."""
    log_bout(gym["conn"], gym["session"], gym["prescribed"], 35 * 60, 2, source=Source.WEB)
    _finish(gym)
    preview = gym["client"].get(f"/sessions/today?program_id={gym['program']}").json()
    [slot] = preview["cardio_slots"]
    assert (slot["id"], slot["min_lo"], slot["min_hi"], slot["zone"]) == (gym["slot"], 30, 40, 2)
    editor = gym["client"].get(f"/programs/{gym['program']}/next").json()
    [own] = editor["cards"][0]["cardio_slots"]
    assert (own["id"], own["min_lo"], own["min_hi"], own["zone"]) == (gym["slot"], 30, 40, 2)
