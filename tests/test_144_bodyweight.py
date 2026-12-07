"""Ticket 144 -- bodyweight is a load, not an unknown.

Load 0 meant "unknown" even after the lifter logged sets at 0, and a 0 lb
Standing Calf Raises (equipment `machine`, but the user is not on the machine)
whose sets all reached `rep_hi` asked for the machine's smallest jump. A
`prescribed_set` is **bodyweight** iff its load is 0 and either the exercise is
`body only` or the lifter's latest logged sets for it were all at 0 -- a fold
over the log, never a stored flag.

Loads are scaled ints (LVTM-0007): 20 lb is 200.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.sources import Source
from core.training.bodyweight import is_bodyweight
from core.training.programs import create_card, create_program
from core.training.progression import progress_for_slot, session_progression
from core.training.session_log import log_set, session_detail, void_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

_DAY0 = date(2026, 1, 1)
_TODAY = date(2030, 1, 1)
_slug_counter = 0


def _day(n: int) -> date:
    return _DAY0 + timedelta(days=n)


def _exercise(conn: sqlite3.Connection, equipment: str | None) -> int:
    global _slug_counter
    _slug_counter += 1
    slug = f"ticket144_exercise_{_slug_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug, equipment),
    )
    conn.commit()
    return cursor.lastrowid


def _program(conn: sqlite3.Connection, equipment: str | None, *, load: int = 0):
    """`(program_id, exercise_id, slot_id)`: one card, one slot of 2 x 12-15."""
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program_id = create_program(conn, area_id, "Test Program", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    exercise_id = _exercise(conn, equipment)
    return program_id, exercise_id, create_slot(conn, card_id, exercise_id, 2, 12, 15, load)


def _run(
    conn: sqlite3.Connection,
    program_id: int,
    on: date,
    sets: list[tuple[int, int]],
    *,
    finish: bool = True,
) -> int:
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    for reps, load in sets:
        log_set(conn, session_id, ps["id"], reps, load, source=Source.SCRIPT)
    if finish:
        finish_session(conn, session_id, today=_TODAY)
    return session_id


def _bodyweight(conn: sqlite3.Connection, program_id: int, exercise_id: int, load: int = 0, **kw):
    return is_bodyweight(conn, program_id=program_id, exercise_id=exercise_id, load=load, **kw)


def test_a_body_only_exercise_at_zero_is_bodyweight_before_anything_is_logged(conn):
    program_id, exercise_id, _ = _program(conn, "body only")

    assert _bodyweight(conn, program_id, exercise_id) is True


def test_a_machine_exercise_at_zero_with_no_history_is_still_unknown(conn):
    program_id, exercise_id, _ = _program(conn, "machine")

    assert _bodyweight(conn, program_id, exercise_id) is False


def test_a_machine_exercise_whose_last_session_was_all_zero_is_bodyweight(conn):
    program_id, exercise_id, _ = _program(conn, "machine")
    _run(conn, program_id, _day(0), [(20, 0), (21, 0)])

    assert _bodyweight(conn, program_id, exercise_id) is True


def test_one_set_above_zero_in_the_last_session_is_not_bodyweight(conn):
    """Mutant: "any set at 0" in place of "every set at 0" calls this one
    bodyweight, and the next Session would open as if no weight were ever added."""
    program_id, exercise_id, _ = _program(conn, "machine")
    _run(conn, program_id, _day(0), [(20, 0), (12, 200)])

    assert _bodyweight(conn, program_id, exercise_id) is False


def test_only_the_most_recent_session_with_logged_sets_speaks(conn):
    program_id, exercise_id, _ = _program(conn, "machine")
    _run(conn, program_id, _day(0), [(12, 0)])
    _run(conn, program_id, _day(3), [(12, 200)])

    assert _bodyweight(conn, program_id, exercise_id) is False


def test_a_voided_set_is_not_history(conn):
    program_id, exercise_id, _ = _program(conn, "machine")
    session_id = _run(conn, program_id, _day(0), [(20, 0), (12, 200)], finish=False)
    heavy = conn.execute(
        "SELECT id FROM logged_set WHERE session_id = ? AND load = 200", (session_id,)
    ).fetchone()["id"]
    void_set(conn, session_id, heavy, today=_TODAY)
    finish_session(conn, session_id, today=_TODAY)

    assert _bodyweight(conn, program_id, exercise_id) is True


def test_a_weighted_exercise_is_never_bodyweight_even_when_body_only(conn):
    program_id, exercise_id, _ = _program(conn, "body only")

    assert _bodyweight(conn, program_id, exercise_id, load=100) is False


def test_the_open_session_speaks_before_older_history(conn):
    """Sets logged today at 0 make today bodyweight; a weight added mid-session
    ends it, whatever last week said."""
    program_id, exercise_id, _ = _program(conn, "machine")
    _run(conn, program_id, _day(0), [(20, 0)])
    today_id = open_session(conn, program_id, _day(20), source=Source.SCRIPT)
    ps = session_detail(conn, today_id)["exercises"][0]["prescribed_set"]

    log_set(conn, today_id, ps["id"], 12, 200, source=Source.SCRIPT)

    assert _bodyweight(conn, program_id, exercise_id, session_id=today_id) is False


def test_the_live_calf_raise_asks_for_reps_after_the_window_never_an_increment(conn):
    """Mutant: drop the bodyweight equipment override and the `machine` class
    answers `needs_increment` again, asking for a machine's smallest jump."""
    program_id, exercise_id, slot_id = _program(conn, "machine")
    _run(conn, program_id, _day(0), [(20, 0), (21, 0)])
    _run(conn, program_id, _day(20), [(20, 0), (21, 0)])

    verdict = progress_for_slot(conn, slot_id)

    assert verdict["status"] == "progress"
    assert verdict["reason"] == "reps"
    assert verdict["next_load"] == 0
    assert verdict["next_rep_hi"] == 16
    assert verdict["bodyweight"] is True


def test_inside_the_window_a_bodyweight_session_still_calibrates(conn):
    program_id, exercise_id, slot_id = _program(conn, "machine")
    _run(conn, program_id, _day(0), [(20, 0), (21, 0)])

    verdict = progress_for_slot(conn, slot_id)

    assert verdict["status"] == "calibrating"
    assert verdict["next_load"] == 0
    assert verdict["bodyweight"] is True


def test_adding_weight_later_is_the_139_rule_not_a_new_one(conn):
    program_id, exercise_id, slot_id = _program(conn, "machine")
    _run(conn, program_id, _day(0), [(20, 0), (21, 0)])
    _run(conn, program_id, _day(20), [(15, 100), (15, 100)])

    verdict = progress_for_slot(conn, slot_id)

    assert verdict["status"] == "calibrating"
    assert verdict["next_load"] == 100
    assert verdict["bodyweight"] is False


def test_the_progression_rows_carry_bodyweight(conn):
    program_id, exercise_id, _ = _program(conn, "machine")
    session_id = _run(conn, program_id, _day(0), [(20, 0), (21, 0)])

    (row,) = session_progression(conn, session_id)["exercises"]

    assert row["bodyweight"] is True


def test_a_hanging_leg_raise_with_nothing_logged_reads_bodyweight_in_the_verdict(conn):
    program_id, _, slot_id = _program(conn, "body only")

    assert progress_for_slot(conn, slot_id)["bodyweight"] is True
