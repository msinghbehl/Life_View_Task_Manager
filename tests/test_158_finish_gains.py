"""Ticket 158 D1 -- `POST /sessions/{id}/finish` carries the Session's Gains
(LVTM-0039, via `session_gains`) so the receipt rides the write (LVTM-0015).
Loads are scaled ints (LVTM-0007).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.progression import stall
from core.training.session_log import log_set, session_detail, void_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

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
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program_id = create_program(conn, area, "P158", today=date(2020, 1, 1))
    card = create_card(conn, program_id, "Card A")
    ids = {
        "squat": _exercise(conn, "squat", "barbell"),
        "plank": _exercise(conn, "plank", "body only", force="static"),
        "row": _exercise(conn, "row", "barbell"),
    }
    for exercise_id in ids.values():
        create_slot(conn, card, exercise_id, 1, 8, 10, 0)
    return program_id, ids


def _log(conn, program_id, on, sets, *, finish=True):
    """Logs `sets[exercise_id] = [(load, reps), ...]`; returns the session id
    and every logged set id by exercise."""
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    set_ids: dict[int, list[int]] = {}
    for line in session_detail(conn, session_id)["exercises"]:
        ps = line["prescribed_set"]
        set_ids[ps["exercise_id"]] = [
            log_set(conn, session_id, ps["id"], reps, load, source=Source.SCRIPT)
            for load, reps in sets.get(ps["exercise_id"], [])
        ]
    if finish:
        finish_session(conn, session_id, today=on)
    return session_id, set_ids


def _finish(client_factory, session_id: int, on: date) -> dict:
    response = client_factory(today=on).post(f"/sessions/{session_id}/finish")
    assert response.status_code == 200
    return response.json()


def _baseline(conn, program_id, ids) -> None:
    _log(conn, program_id, _day(0), {
        ids["squat"]: [(1000, 10)], ids["plank"]: [(0, 40)], ids["row"]: [(800, 10)],
    })


def test_finish_returns_the_strongest_gain_per_exercise_in_session_order(
    conn: sqlite3.Connection, client_factory
) -> None:
    program_id, ids = _setup(conn)
    _baseline(conn, program_id, ids)
    # Both squat sets are Gains; the first is the stronger one, so "the last
    # set" or "the first set" would each be wrong for some ordering.
    session_id, _ = _log(conn, program_id, _day(5), {
        ids["squat"]: [(1000, 11), (1050, 9)],
        ids["plank"]: [(0, 45)],
        ids["row"]: [(800, 9)],
    }, finish=False)

    body = _finish(client_factory, session_id, _day(5))

    assert body == {"ok": True, "gains": [
        {"exercise_id": ids["squat"], "name": "Squat", "load": 1000, "reps": 11, "timed": False},
        {"exercise_id": ids["plank"], "name": "Plank", "load": 0, "reps": 45, "timed": True},
    ], "cardio": [], "cardio_gains": []}


def test_a_session_without_a_gain_returns_an_empty_list(
    conn: sqlite3.Connection, client_factory
) -> None:
    program_id, ids = _setup(conn)
    _baseline(conn, program_id, ids)
    session_id, _ = _log(conn, program_id, _day(5), {ids["squat"]: [(1000, 9)]}, finish=False)

    assert _finish(client_factory, session_id, _day(5)) == {"ok": True, "gains": [], "cardio": [], "cardio_gains": []}


def test_the_first_ever_session_has_no_bar_and_so_no_gain(
    conn: sqlite3.Connection, client_factory
) -> None:
    program_id, ids = _setup(conn)
    session_id, _ = _log(conn, program_id, _day(0), {ids["squat"]: [(1000, 10)]}, finish=False)

    assert _finish(client_factory, session_id, _day(0))["gains"] == []


def test_a_voided_gain_set_is_not_returned(conn: sqlite3.Connection, client_factory) -> None:
    program_id, ids = _setup(conn)
    _baseline(conn, program_id, ids)
    session_id, set_ids = _log(conn, program_id, _day(5), {
        ids["squat"]: [(1000, 11), (1200, 5)],
    }, finish=False)
    void_set(conn, session_id, set_ids[ids["squat"]][1], today=_day(5))  # the stronger one

    gains = _finish(client_factory, session_id, _day(5))["gains"]

    assert [(g["load"], g["reps"]) for g in gains] == [(1000, 11)]


def test_the_receipt_and_the_stall_rule_read_one_definition(
    conn: sqlite3.Connection, client_factory
) -> None:
    """A set that is a Gain by `session_gains` is exactly what the receipt
    shows and exactly what keeps the Slot from stalling -- including a set an
    all-time-best (`exercise_pr_e1rm`) reading would not call a new best."""
    program_id, ids = _setup(conn)
    slot_id = conn.execute(
        "SELECT id FROM slot WHERE exercise_id = ?", (ids["squat"],)
    ).fetchone()["id"]
    # An old heavy set, 40 days back: outside the 21-day bar, so a modest set
    # now beats the (empty -> recent) bar even though it is nowhere near all-time.
    _log(conn, program_id, _day(0), {ids["squat"]: [(2000, 10)]})
    _log(conn, program_id, _day(40), {ids["squat"]: [(1000, 10)]})
    session_id, _ = _log(conn, program_id, _day(45), {ids["squat"]: [(1000, 12)]}, finish=False)

    body = _finish(client_factory, session_id, _day(45))

    assert [(g["load"], g["reps"]) for g in body["gains"]] == [(1000, 12)]
    assert stall(conn, slot_id) is False
    # The same fixture with a non-gain: receipt empty and the two-session stall true.
    session_two, _ = _log(conn, program_id, _day(46), {ids["squat"]: [(1000, 8)]}, finish=False)
    assert _finish(client_factory, session_two, _day(46))["gains"] == []
    session_three, _ = _log(conn, program_id, _day(47), {ids["squat"]: [(1000, 8)]}, finish=False)
    assert _finish(client_factory, session_three, _day(47))["gains"] == []
    assert stall(conn, slot_id) is True
