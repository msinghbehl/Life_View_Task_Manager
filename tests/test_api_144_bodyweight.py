"""Ticket 144 (D3) -- the API says which load 0 means: `bodyweight` rides every
prescribed set (`GET /sessions/{id}`, the today preview's slots) and every
progression row, so the client never works it out for itself."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

_TODAY = date(2026, 3, 1)


def _program(conn: sqlite3.Connection, equipment: str) -> tuple[int, int]:
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program_id = create_program(conn, area_id, "PPL", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES ('ticket144_api', 'Calf Raise', ?, 'beginner', '[]', '[]')",
        (equipment,),
    )
    conn.commit()
    create_slot(conn, card_id, cursor.lastrowid, 2, 12, 15, 0)
    return program_id, cursor.lastrowid


def _finished_session(conn: sqlite3.Connection, program_id: int, load: int) -> int:
    session_id = open_session(conn, program_id, date(2026, 2, 1), source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    log_set(conn, session_id, ps["id"], 20, load, source=Source.SCRIPT)
    finish_session(conn, session_id, today=_TODAY)
    return session_id


def test_the_preview_slot_says_bodyweight_after_an_all_zero_session(conn, client_factory):
    program_id, _ = _program(conn, "machine")
    client = client_factory(today=_TODAY)

    before = client.get(f"/sessions/today?program_id={program_id}").json()
    _finished_session(conn, program_id, 0)
    after = client.get(f"/sessions/today?program_id={program_id}").json()

    assert [s["bodyweight"] for s in before["slots"]] == [False]
    assert [s["bodyweight"] for s in after["slots"]] == [True]


def test_the_session_detail_and_progression_say_bodyweight(conn, client_factory):
    program_id, _ = _program(conn, "body only")
    client = client_factory(today=_TODAY)
    session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]

    detail = client.get(f"/sessions/{session_id}").json()
    progression = client.get(f"/sessions/{session_id}/progression").json()

    assert detail["exercises"][0]["prescribed_set"]["bodyweight"] is True
    assert progression["exercises"][0]["bodyweight"] is True


def test_a_weighted_prescribed_set_is_not_bodyweight(conn, client_factory):
    program_id, _ = _program(conn, "machine")
    _finished_session(conn, program_id, 400)
    client = client_factory(today=_TODAY)
    session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]

    detail = client.get(f"/sessions/{session_id}").json()

    assert detail["exercises"][0]["prescribed_set"]["load"] == 400
    assert detail["exercises"][0]["prescribed_set"]["bodyweight"] is False
