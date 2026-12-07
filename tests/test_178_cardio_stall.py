"""Ticket 178 D2: a cardio Stall is two finished Sessions of a cardio Slot
with no cardio Gain, mirroring `progression.stall`. `deload_candidate` never
reads it: there is no load to lower."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.sources import Source
from core.training.block_review import _build_prompt
from core.training.bouts import log_bout
from core.training.cardio_gain import cardio_stall, program_cardio_stalls
from core.training.cardio_slots import create_cardio_slot, edit_cardio_slot
from core.training.programs import create_card, create_program
from core.training.progression import deload_candidate
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot

DAY = date(2026, 3, 2)


def _exercise(conn: sqlite3.Connection, slug: str, kind: str = "cardio") -> int:
    eid = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, kind) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.title(), kind),
    ).lastrowid
    conn.commit()
    return eid


def _gym(conn: sqlite3.Connection, cardio: tuple[str, ...] = ("bike",)) -> tuple[int, list[int]]:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "P", today=date(2020, 1, 1))
    card = create_card(conn, program, "A")
    create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
    return program, [create_cardio_slot(conn, card, _exercise(conn, s), 20, 30, 2) for s in cardio]


def _session(conn, program, n, seconds, *, finish=True):
    """Day `n`: every cardio prescription gets one Bout of `seconds` in Zone 2."""
    on = DAY + timedelta(days=n)
    session = open_session(conn, program, on, source=Source.SCRIPT)
    for pb in conn.execute("SELECT id FROM prescribed_bout WHERE session_id = ?", (session,)):
        log_bout(conn, session, pb["id"], seconds, 2, source=Source.WEB)
    if finish:
        finish_session(conn, session, today=on)
    return session


def test_two_sessions_without_a_gain_is_a_stall(conn):
    program, (slot,) = _gym(conn)
    _session(conn, program, 0, 1800)
    _session(conn, program, 2, 1800)
    _session(conn, program, 4, 1700)
    assert cardio_stall(conn, slot) is True


def test_a_gain_in_either_of_the_last_two_is_no_stall(conn):
    program, (slot,) = _gym(conn)
    _session(conn, program, 0, 1800)
    _session(conn, program, 2, 1900)
    _session(conn, program, 4, 1800)
    assert cardio_stall(conn, slot) is False


def test_fewer_than_two_finished_sessions_is_no_stall(conn):
    program, (slot,) = _gym(conn)
    _session(conn, program, 0, 1800)
    _session(conn, program, 2, 1700, finish=False)
    assert cardio_stall(conn, slot) is False


def test_a_voided_session_is_not_one_of_the_two(conn):
    program, (slot,) = _gym(conn)
    _session(conn, program, 0, 1800)
    _session(conn, program, 2, 1900)
    void_session(conn, _session(conn, program, 4, 1800), today=DAY + timedelta(days=4))
    _session(conn, program, 6, 1800)
    assert cardio_stall(conn, slot) is False


def test_a_hand_edit_reseeds_the_stall(conn):
    program, (slot,) = _gym(conn)
    for n in (0, 2, 4):
        _session(conn, program, n, 1800)
    assert cardio_stall(conn, slot) is True
    edit_cardio_slot(conn, slot, min_lo=25, min_hi=35)
    _session(conn, program, 6, 1700)
    assert cardio_stall(conn, slot) is False


def test_two_cardio_stalls_never_make_a_deload_candidate(conn):
    program, slots = _gym(conn, ("bike", "rower"))
    for n in (0, 2, 4):
        _session(conn, program, n, 1800)
    assert all(cardio_stall(conn, s) for s in slots)
    assert program_cardio_stalls(conn, program) == ["Bike", "Rower"]
    assert deload_candidate(conn, program) is False


def test_the_block_review_reports_a_cardio_stall_beside_the_deload_flag(conn):
    program, _ = _gym(conn, ("bike", "rower"))
    for n in (0, 2, 4):
        _session(conn, program, n, 1800)
    prompt = _build_prompt(conn, program, DAY, DAY + timedelta(days=4), [])
    assert "Deload candidate (more than one Slot stalled this Block): False." in prompt
    assert "Cardio with no Gain in its last two Sessions (never a deload reason): Bike, Rower." in prompt


def test_a_program_with_no_cardio_stall_reads_as_it_did(conn):
    program, _ = _gym(conn, ())
    assert "Cardio" not in _build_prompt(conn, program, DAY, DAY, [])
