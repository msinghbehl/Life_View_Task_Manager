"""Ticket 158 D2 -- days since each muscle was last trained, on `GET /coverage`.

A fold over the set log (LVTM-0006): primary role only, the same finished /
live Session / live set the coverage fold reads, never bounded by `window`.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.sources import Source
from core.training.coverage_logged import days_since
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, void_set
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot

TODAY = date(2026, 6, 1)


def _ago(n: int) -> date:
    return TODAY - timedelta(days=n)


def _setup(conn: sqlite3.Connection) -> tuple[int, int]:
    """A Program with one Card and one exercise: chest primary, triceps secondary."""
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program_id = create_program(conn, area, "P158b", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Only Card")
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES ('t158_press', 'T158 Press', 'beginner', '[]', '[]')"
    ).lastrowid
    for muscle, role in (("chest", "primary"), ("triceps", "secondary")):
        conn.execute(
            "INSERT INTO exercise_muscle (exercise_id, muscle, role) VALUES (?, ?, ?)",
            (exercise_id, muscle, role),
        )
    conn.commit()
    create_slot(conn, card_id, exercise_id, 3, 8, 12, 0)
    return program_id, exercise_id


def _session(conn, program_id, on, *, sets=2, finish=True, void_all=False) -> int:
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    ps = conn.execute("SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)).fetchone()["id"]
    ids = [log_set(conn, session_id, ps, 10, 0, source=Source.SCRIPT) for _ in range(sets)]
    if void_all:
        for set_id in ids:
            void_set(conn, session_id, set_id, today=on)
    if finish:
        finish_session(conn, session_id, today=on)
    return session_id


def test_a_muscle_never_trained_is_absent_and_reads_null_on_the_wire(
    conn: sqlite3.Connection, client_factory
) -> None:
    program_id, _ = _setup(conn)

    assert days_since(conn, program_id, today=TODAY) == {}
    items = client_factory(today=TODAY).get(f"/coverage?program_id={program_id}").json()["items"]
    assert {i["muscle"]: i["days_since"] for i in items}["chest"] is None


def test_it_counts_primary_only_and_takes_the_latest_day(conn: sqlite3.Connection) -> None:
    program_id, _ = _setup(conn)
    _session(conn, program_id, _ago(9))
    _session(conn, program_id, _ago(3))

    assert days_since(conn, program_id, today=TODAY) == {"chest": 3}  # triceps: secondary only


def test_today_reads_zero(conn: sqlite3.Connection) -> None:
    program_id, _ = _setup(conn)
    _session(conn, program_id, TODAY)

    assert days_since(conn, program_id, today=TODAY) == {"chest": 0}


def test_unfinished_voided_session_and_voided_sets_are_ignored(conn: sqlite3.Connection) -> None:
    program_id, _ = _setup(conn)
    _session(conn, program_id, _ago(20))
    _session(conn, program_id, _ago(1), finish=False)
    voided = _session(conn, program_id, _ago(2))
    void_session(conn, voided, today=_ago(2))
    _session(conn, program_id, _ago(4), void_all=True)

    assert days_since(conn, program_id, today=TODAY) == {"chest": 20}


def test_it_is_not_bounded_by_the_window(conn: sqlite3.Connection, client_factory) -> None:
    program_id, _ = _setup(conn)
    _session(conn, program_id, _ago(45))
    client = client_factory(today=TODAY)

    for window in ("7d", "30d"):
        items = client.get(f"/coverage?program_id={program_id}&window={window}").json()["items"]
        row = {i["muscle"]: i for i in items}["chest"]
        assert row["weekly_sets"] == 0  # the window bounds volume ...
        assert row["days_since"] == 45  # ... never recency
