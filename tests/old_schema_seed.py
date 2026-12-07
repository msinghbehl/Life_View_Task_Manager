"""Seed a Session into a database migrated only part-way, in raw SQL.

A migration test builds a database at an old version, writes rows, then
applies the next migration. The writers in `core.training` assume the
current schema (since 0049 they read `exercise.kind` and `cardio_slot`),
so they cannot seed an old one. This writes the same rows by hand, using
only columns that exist from 0030 on."""
from __future__ import annotations

import sqlite3


def seed_session(db: sqlite3.Connection, *, day: str = "2026-03-02") -> tuple[int, int]:
    """`(session_id, prescribed_set_id)`: one open Session of one 5x8-12@135 line."""
    area_id = db.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()[0]
    exercise_id = db.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES ('press', 'Press', 'beginner', '[]', '[]')"
    ).lastrowid
    program_id = db.execute(
        "INSERT INTO program (area_id, name) VALUES (?, 'PPL')", (area_id,)
    ).lastrowid
    card_id = db.execute(
        "INSERT INTO card (program_id, name, position) VALUES (?, 'Push', 0)", (program_id,)
    ).lastrowid
    db.execute(
        "INSERT INTO slot (card_id, exercise_id, position, target_sets, rep_lo, rep_hi, load) "
        "VALUES (?, ?, 0, 5, 8, 12, 135)",
        (card_id, exercise_id),
    )
    session_id = db.execute(
        "INSERT INTO session (program_id, card_id, occurred_on, source) "
        "VALUES (?, ?, ?, 'script')",
        (program_id, card_id, day),
    ).lastrowid
    ps_id = db.execute(
        "INSERT INTO prescribed_set (session_id, exercise_id, position, target_sets, rep_lo, "
        "rep_hi, load) VALUES (?, ?, 0, 5, 8, 12, 135)",
        (session_id, exercise_id),
    ).lastrowid
    db.commit()
    return session_id, ps_id
