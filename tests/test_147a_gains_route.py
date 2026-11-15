"""Ticket 147a (D6, D8) -- `GET /programs/{id}/gains`: per exercise on the
Program's live Slots, its bar, last Gain, when the next is due, whether that
passed, and the next Gain as numbers. Loads are scaled ints (LVTM-0007).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.sources import Source
from core.training.gain import program_gains
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot, delete_slot

_DAY0 = date(2026, 3, 2)


def _day(n: int) -> date:
    return _DAY0 + timedelta(days=n)


def _exercise(conn: sqlite3.Connection, slug: str, equipment: str, force: str | None = None) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, force, level, cues_json, images_json) "
        "VALUES (?, ?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.title(), equipment, force),
    )
    conn.commit()
    return cursor.lastrowid


def _setup(conn: sqlite3.Connection) -> tuple[int, dict[str, int]]:
    """A Program with a barbell lift, a bodyweight move and a hold on Card A,
    and the barbell lift again on Card B with a 10 lb override."""
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program_id = create_program(conn, area, "P147a", today=date(2020, 1, 1))
    card_a = create_card(conn, program_id, "Card A")
    card_b = create_card(conn, program_id, "Card B")
    ids = {
        "squat": _exercise(conn, "squat", "barbell"),
        "pullup": _exercise(conn, "pullup", "body only"),
        "plank": _exercise(conn, "plank", "body only", force="static"),
    }
    slots = {name: create_slot(conn, card_a, ex, 1, 8, 10, 0) for name, ex in ids.items()}
    create_slot(conn, card_b, ids["squat"], 1, 8, 10, 0, increment=100)
    return program_id, {**ids, **{f"{k}_slot": v for k, v in slots.items()}}


def _log(conn: sqlite3.Connection, program_id: int, on: date, sets: dict[int, tuple[int, int]]) -> None:
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    for line in session_detail(conn, session_id)["exercises"]:
        ps = line["prescribed_set"]
        if ps["exercise_id"] in sets:
            load, reps = sets[ps["exercise_id"]]
            log_set(conn, session_id, ps["id"], reps, load, source=Source.SCRIPT)
    finish_session(conn, session_id, today=on)


def _by_name(rows: list[dict]) -> dict[str, dict]:
    return {row["name"]: row for row in rows}


def test_each_exercise_reads_its_bar_last_gain_and_next_numbers(conn: sqlite3.Connection) -> None:
    program_id, ids = _setup(conn)
    _log(conn, program_id, _day(0), {ids["squat"]: (1000, 10), ids["pullup"]: (0, 6),
                                     ids["plank"]: (0, 40)})
    _log(conn, program_id, _day(2), {ids["squat"]: (1000, 9)})
    _log(conn, program_id, _day(4), {ids["squat"]: (1000, 11), ids["pullup"]: (0, 7),
                                     ids["plank"]: (0, 40)})

    rows = _by_name(program_gains(conn, program_id, _day(5)))

    assert list(rows) == ["Squat", "Pullup", "Plank"]
    assert rows["Squat"] == {
        "exercise_id": ids["squat"], "name": "Squat", "kind": "weighted",
        "bar": {"load": 1000, "reps": 11, "on": _day(4).isoformat()},
        "last_gain_on": _day(4).isoformat(), "gain_due_on": _day(18).isoformat(),
        "missed": False, "next_gain": [(1000, 12), (1050, 10), (1100, 8), (1150, 6)],
    }
    assert rows["Pullup"]["kind"] == "bodyweight"
    assert rows["Pullup"]["next_gain"] == [(0, 8)]
    assert rows["Plank"]["kind"] == "timed"
    assert rows["Plank"]["last_gain_on"] is None
    assert rows["Plank"]["gain_due_on"] == _day(14).isoformat()
    assert rows["Plank"]["next_gain"] == [(0, 41)]


def test_a_window_with_no_gain_is_missed_the_day_after_it_is_due(conn: sqlite3.Connection) -> None:
    program_id, ids = _setup(conn)
    _log(conn, program_id, _day(0), {ids["squat"]: (1000, 10)})

    assert _by_name(program_gains(conn, program_id, _day(14)))["Squat"]["missed"] is False
    assert _by_name(program_gains(conn, program_id, _day(15)))["Squat"]["missed"] is True


def test_an_exercise_never_logged_has_no_window(conn: sqlite3.Connection) -> None:
    program_id, _ = _setup(conn)

    squat = _by_name(program_gains(conn, program_id, _day(0)))["Squat"]

    assert squat["bar"] is None
    assert squat["gain_due_on"] is None
    assert squat["missed"] is False
    assert squat["next_gain"] == []


def test_a_removed_slots_exercise_drops_out(conn: sqlite3.Connection) -> None:
    program_id, ids = _setup(conn)
    delete_slot(conn, ids["pullup_slot"])

    assert "Pullup" not in _by_name(program_gains(conn, program_id, _day(0)))


def test_the_route_reads_today_from_the_query_or_pacific(
    conn: sqlite3.Connection, client_factory
) -> None:
    program_id, ids = _setup(conn)
    _log(conn, program_id, _day(0), {ids["squat"]: (1000, 10)})
    client = client_factory(today=_day(30))

    asked = client.get(f"/programs/{program_id}/gains", params={"today": _day(1).isoformat()})
    default = client.get(f"/programs/{program_id}/gains")

    assert asked.status_code == 200
    assert asked.json()["today"] == _day(1).isoformat()
    assert _by_name(asked.json()["exercises"])["Squat"]["bar"]["reps"] == 10
    assert default.json()["today"] == _day(30).isoformat()
    assert _by_name(default.json()["exercises"])["Squat"]["missed"] is True
    assert client.get("/programs/9999/gains").status_code == 404
