"""Ticket 178: cardio Gains, Stalls and Coverage move no strength number.

Two databases replay one strength history. The second also carries cardio
Slots on both Cards (one at Zone 4), with one Session Gain and one
standalone Gain, after which no Bout grows, so every cardio Slot stalls. Every strength read must
come out equal: Coverage (audit and logged), next prescriptions, Gains on
each receipt, the Program's Gains, each Slot's Stall, the deload flag and
the strength Checkpoint. Exactly one strength Slot stalls, so two cardio
Stalls read by `deload_candidate` would flip it."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.db import connect, run_migrations
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training.bouts import log_bout, log_standalone_bout
from core.training.cardio_coverage import audit_cardio, logged_cardio_minutes
from core.training.cardio_gain import finished_cardio_gains, program_cardio_stalls
from core.training.cardio_slots import create_cardio_slot
from core.training.checkpoint_strength import strength_window
from core.training.coverage import audit_program
from core.training.coverage_logged import audit_coverage
from core.training.gain import finished_gains, program_gains
from core.training.prescription import next_prescription
from core.training.programs import create_card, create_program
from core.training.progression import deload_candidate, stall
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

START = date(2026, 2, 2)
TODAY = START + timedelta(days=40)
LIFTS = [("squat", "quadriceps", 2250), ("bench", "chest", 1350), ("row", "lats", 1150)]


def _exercise(conn: sqlite3.Connection, slug: str, muscle: str | None, kind: str) -> int:
    eid = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json, kind) "
        "VALUES (?, ?, 'barbell', 'beginner', '[]', '[]', ?)",
        (slug, slug.title(), kind),
    ).lastrowid
    if muscle is not None:
        conn.execute(
            "INSERT INTO exercise_muscle (exercise_id, muscle, role) VALUES (?, ?, 'primary')",
            (eid, muscle),
        )
    conn.commit()
    return eid


def _replay(with_cardio: bool) -> tuple[sqlite3.Connection, int, list[int]]:
    conn = connect(":memory:")
    run_migrations(conn)
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    habit = create_habit(conn, area, "Gym", ScheduleKind.N_PER_WEEK, date(2020, 1, 1), n_per_week=3)
    program = create_program(conn, area, "P", today=date(2020, 1, 1), habit_id=habit)
    cards = [create_card(conn, program, name) for name in ("A", "B")]
    for card in cards:
        for slug, muscle, load in LIFTS:
            create_slot(conn, card, _exercise(conn, f"{slug}{card}", muscle, "strength"),
                        3, 5, 8, load)
    stuck_id = conn.execute("SELECT id FROM exercise WHERE slug = ?", (f"squat{cards[0]}",)).fetchone()["id"]
    run = _exercise(conn, "run", "quadriceps", "cardio")
    if with_cardio:
        for card, zone in zip(cards, (2, 4)):
            create_cardio_slot(conn, card, run, 20, 30, zone)
    sessions = []
    for n in range(12):
        day = START + timedelta(days=3 * n)
        session = open_session(conn, program, day, source=Source.SCRIPT)
        sessions.append(session)
        for entry in session_detail(conn, session)["exercises"]:
            ps = entry["prescribed_set"]
            stuck = ps["exercise_id"] == stuck_id
            reps = ps["rep_lo"] if stuck else ps["rep_lo"] + n
            for _ in range(ps["target_sets"] - n % 2):
                log_set(conn, session, ps["id"], reps, ps["load"], source=Source.WEB, rir=n % 4)
        if with_cardio:
            for pb in conn.execute("SELECT id, zone FROM prescribed_bout WHERE session_id = ?",
                                   (session,)).fetchall():
                log_bout(conn, session, pb["id"], 1860 if n == 2 else 1800, pb["zone"], distance_m=5000,
                         source=Source.WEB)
            if n == 5:
                log_standalone_bout(conn, run, day + timedelta(days=1), 2700, 2,
                                    source=Source.WEB, today=TODAY)
        if n < 11:
            finish_session(conn, session, today=TODAY)
    return conn, program, sessions


def _snapshot(conn: sqlite3.Connection, program: int, sessions: list[int]) -> dict:
    slots = conn.execute("SELECT * FROM slot_live ORDER BY id").fetchall()
    return {
        "audit": audit_program(conn, program, today=TODAY),
        "logged": [audit_coverage(conn, program, window=w, today=TODAY) for w in ("7d", "30d")],
        "next": [next_prescription(conn, slot) for slot in slots],
        "receipt_gains": [finished_gains(conn, s) for s in sessions],
        "program_gains": program_gains(conn, program, TODAY),
        "stall": [stall(conn, slot["id"]) for slot in slots],
        "deload": deload_candidate(conn, program),
        "checkpoint": strength_window(conn, START, START + timedelta(days=30), TODAY),
    }


def test_cardio_gains_stalls_and_coverage_move_no_strength_number():
    plain, program, sessions = _replay(with_cardio=False)
    cardio, program_c, sessions_c = _replay(with_cardio=True)
    before = _snapshot(plain, program, sessions)
    after = _snapshot(cardio, program_c, sessions_c)

    assert any(before["receipt_gains"]) and sum(before["stall"]) == 1 and before["deload"] is False
    assert program_cardio_stalls(cardio, program_c) == ["Run", "Run"]
    assert any(finished_cardio_gains(cardio, s) for s in sessions_c)
    assert logged_cardio_minutes(cardio, program_c, window="30d", today=TODAY) > 0
    assert audit_cardio(cardio, program_c, today=TODAY)["weekly_minutes"] > 0
    assert after == before
