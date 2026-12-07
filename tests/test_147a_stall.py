"""Ticket 147a -- a Stall is two finished Sessions of a Slot without a Gain
(LVTM-0039), replacing "load held twice". Loads are scaled ints (LVTM-0007).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.progression import deload_candidate, stall
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

_DAY0 = date(2026, 3, 2)
_exercise_counter = 0


def _day(n: int) -> date:
    return _DAY0 + timedelta(days=n)


def _program(conn: sqlite3.Connection, slots: int = 1) -> tuple[int, list[int]]:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program_id = create_program(conn, area, "P147a", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    global _exercise_counter
    slot_ids = []
    for _ in range(slots):
        _exercise_counter += 1
        n = _exercise_counter
        exercise = conn.execute(
            "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
            "VALUES (?, ?, 'barbell', 'beginner', '[]', '[]')",
            (f"t147a_stall_{n}", f"T147a Stall {n}"),
        ).lastrowid
        slot_ids.append(create_slot(conn, card_id, exercise, 2, 8, 10, 1000))
    return program_id, slot_ids


def _session(conn: sqlite3.Connection, program_id: int, on: date, reps: int, load: int = 1000) -> None:
    """Every line of the Session gets two sets of `reps` at `load`."""
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    for exercise in session_detail(conn, session_id)["exercises"]:
        for _ in range(2):
            log_set(conn, session_id, exercise["prescribed_set"]["id"], reps, load,
                    source=Source.SCRIPT, rir=1)
    finish_session(conn, session_id, today=on)


def test_more_reps_at_the_same_load_twice_is_not_a_stall(conn: sqlite3.Connection) -> None:
    """Past the calibration window, 8s then 9s at 100 lb both hold under the
    old rule ("load held twice" read True). Each beats the bar, so no Stall."""
    program_id, (slot_id,) = _program(conn)
    _session(conn, program_id, _day(0), 7)
    _session(conn, program_id, _day(20), 8)
    _session(conn, program_id, _day(23), 9)

    assert stall(conn, slot_id) is False


def test_two_sessions_without_a_gain_is_a_stall(conn: sqlite3.Connection) -> None:
    program_id, (slot_id,) = _program(conn)
    _session(conn, program_id, _day(0), 10)
    _session(conn, program_id, _day(17), 10)  # past calibration (ticket 139)
    _session(conn, program_id, _day(20), 9)

    assert stall(conn, slot_id) is True


def test_a_gain_in_either_of_the_last_two_breaks_the_stall(conn: sqlite3.Connection) -> None:
    program_id, (slot_id,) = _program(conn)
    _session(conn, program_id, _day(0), 10)
    _session(conn, program_id, _day(3), 9)
    _session(conn, program_id, _day(6), 10, load=1050)

    assert stall(conn, slot_id) is False


def test_one_finished_session_is_never_a_stall(conn: sqlite3.Connection) -> None:
    program_id, (slot_id,) = _program(conn)
    _session(conn, program_id, _day(0), 10)

    assert stall(conn, slot_id) is False


def test_a_missed_gym_week_between_them_does_not_change_the_answer(
    conn: sqlite3.Connection,
) -> None:
    stalled_program, (stalled,) = _program(conn)
    _session(conn, stalled_program, _day(0), 10)
    _session(conn, stalled_program, _day(15), 10)  # past calibration (ticket 139)
    _session(conn, stalled_program, _day(25), 9)  # a missed week between them

    gaining_program, (gaining,) = _program(conn)
    _session(conn, gaining_program, _day(0), 8, load=900)
    _session(conn, gaining_program, _day(15), 9, load=900)
    _session(conn, gaining_program, _day(25), 10, load=900)

    assert stall(conn, stalled) is True
    assert stall(conn, gaining) is False


def test_two_stalled_slots_are_a_deload_candidate(conn: sqlite3.Connection) -> None:
    program_id, slot_ids = _program(conn, slots=2)
    _session(conn, program_id, _day(0), 10)
    _session(conn, program_id, _day(17), 10)  # past calibration (ticket 139)
    _session(conn, program_id, _day(20), 10)

    assert all(stall(conn, slot_id) for slot_id in slot_ids)
    assert deload_candidate(conn, program_id) is True


def test_two_gaining_slots_are_not_a_deload_candidate(conn: sqlite3.Connection) -> None:
    program_id, _ = _program(conn, slots=2)
    _session(conn, program_id, _day(0), 8)
    _session(conn, program_id, _day(3), 9)
    _session(conn, program_id, _day(6), 10)

    assert deload_candidate(conn, program_id) is False
