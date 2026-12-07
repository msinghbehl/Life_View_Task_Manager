"""Ticket 175: cardio moves no strength number.

Two databases replay the same strength history. The second also carries
cardio Slots, a Session's Bouts and a standalone Bout. Every strength read
must come out equal: `audit_program` Coverage, logged Coverage and
`next_prescription` for every Slot.

Ticket 177 D6: Completeness, and so the economy's `growth`, now grades a
cardio Slot as one unit, so the cardio replay is meant to move them. On the
strength-only replay every day's Completeness must still equal the formula
it had before 177, `min(1, logged_sets / prescribed_sets)`."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from core.db import connect, run_migrations
from core.economy.fold import growth
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training.bouts import log_bout, log_standalone_bout
from core.training.cardio_slots import create_cardio_slot
from core.training.completeness import habit_day_completeness
from core.training.coverage import audit_program
from core.training.coverage_logged import logged_coverage
from core.training.prescription import next_prescription
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

START = date(2026, 2, 2)
TODAY = START + timedelta(days=20)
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


def _replay(with_cardio: bool) -> tuple[sqlite3.Connection, int, int]:
    conn = connect(":memory:")
    run_migrations(conn)
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    habit = create_habit(conn, area, "Gym", ScheduleKind.N_PER_WEEK, date(2020, 1, 1),
                         n_per_week=3)
    program = create_program(conn, area, "P", today=date(2020, 1, 1), habit_id=habit)
    cards = [create_card(conn, program, name) for name in ("A", "B")]
    for card in cards:
        for slug, muscle, load in LIFTS:
            create_slot(conn, card, _exercise(conn, f"{slug}{card}", muscle, "strength"),
                        3, 5, 8, load)
    run = _exercise(conn, "run", "quadriceps", "cardio")
    if with_cardio:
        for card in cards:
            create_cardio_slot(conn, card, run, 20, 30, 2)
    for n in range(7):
        day = START + timedelta(days=2 * n)
        session = open_session(conn, program, day, source=Source.SCRIPT)
        for entry in session_detail(conn, session)["exercises"]:
            ps = entry["prescribed_set"]
            for _ in range(ps["target_sets"] - n % 2):
                log_set(conn, session, ps["id"], ps["rep_hi"], ps["load"], source=Source.WEB,
                        rir=n % 4)
        if with_cardio:
            for pb in conn.execute(
                "SELECT id FROM prescribed_bout WHERE session_id = ?", (session,)
            ).fetchall():
                log_bout(conn, session, pb["id"], 1500 + 60 * n, 2, distance_m=4000,
                         source=Source.WEB)
            log_standalone_bout(conn, run, day + timedelta(days=1), 2400, 3,
                                source=Source.WEB, today=TODAY)
        if n < 6:
            finish_session(conn, session, today=TODAY)
            log_completion(conn, habit, day, TODAY, source=Source.WEB)
    return conn, program, habit


def _snapshot(conn: sqlite3.Connection, program: int, habit: int) -> dict:
    slots = conn.execute("SELECT * FROM slot_live ORDER BY id").fetchall()
    return {
        "audit": audit_program(conn, program, today=TODAY),
        "logged": [logged_coverage(conn, program, today=TODAY, window=w) for w in ("7d", "30d")],
        "next": [next_prescription(conn, slot) for slot in slots],
        "completeness": [
            habit_day_completeness(conn, habit, START + timedelta(days=d)) for d in range(21)
        ],
        "growth": growth(conn, START, TODAY, TODAY),
    }


_STRENGTH = ("audit", "logged", "next")


def test_cardio_moves_no_strength_number():
    plain, program, habit = _replay(with_cardio=False)
    cardio, program_c, habit_c = _replay(with_cardio=True)
    assert cardio.execute("SELECT COUNT(*) FROM bout_live").fetchone()[0] == 14
    before = _snapshot(plain, program, habit)
    after = _snapshot(cardio, program_c, habit_c)
    assert any(v["weekly_sets"] for v in before["audit"].values())
    assert {k: after[k] for k in _STRENGTH} == {k: before[k] for k in _STRENGTH}
    assert after["completeness"] != before["completeness"]


def _pre_177_completeness(conn: sqlite3.Connection, program: int, day: date) -> Fraction:
    """Ticket 109's formula as it stood before 177, read straight off the log."""
    row = conn.execute(
        "SELECT id FROM session_live WHERE program_id = ? AND occurred_on = ?",
        (program, day.isoformat()),
    ).fetchone()
    if row is None:
        return Fraction(0)
    detail = session_detail(conn, row["id"])
    return min(Fraction(1), Fraction(detail["logged_sets"], detail["prescribed_sets"]))


def test_a_strength_only_history_grades_as_it_did_before_177():
    plain, program, habit = _replay(with_cardio=False)
    days = [START + timedelta(days=d) for d in range(21)]
    graded = _snapshot(plain, program, habit)["completeness"]
    assert graded == [_pre_177_completeness(plain, program, d) for d in days]
    assert _snapshot(plain, program, habit)["growth"] != 0
    assert len({g for g in graded if 0 < g < 1}) > 0
