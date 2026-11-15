"""Ticket 139 -- a calibration session settles the weight, never jumps from zero.

The user's first Session had every `prescribed_set.load = 0` ("pick your
weight"). The fold added the jump to that frozen 0, so the next Session opened
at 40 lb on a leg curl they lifted 140 on. Each exercise now has a two-week
calibration window (from its first finished Session in the Program) in which the
fold settles the weight and never jumps; double progression runs after it.

Barbell increments are 50 (5 lb, LVTM-0007); RIR 1 earns +1 increment.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.sources import Source
from core.training.calibration import calibrated_verdict
from core.training.prescription import next_prescription
from core.training.programs import create_card, create_program
from core.training.progression import deload_candidate, progress_for_slot, session_progression, stall
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot, edit_slot, get_slot_or_raise

_DAY0 = date(2026, 1, 1)
_TODAY = date(2030, 1, 1)
_slug_counter = 0


def _day(n: int) -> date:
    return _DAY0 + timedelta(days=n)


def _area_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, equipment: str | None = "barbell") -> int:
    global _slug_counter
    _slug_counter += 1
    slug = f"ticket139_exercise_{_slug_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    conn.commit()
    return cursor.lastrowid


def _program(conn: sqlite3.Connection, *, load: int = 0, rep_lo: int = 8, rep_hi: int = 10):
    """`(program_id, card_id, slot_id)` -- one card, one barbell slot, 2 sets."""
    program_id = create_program(conn, _area_id(conn), "Test Program", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    slot_id = create_slot(conn, card_id, _make_exercise(conn), 2, rep_lo, rep_hi, load)
    return program_id, card_id, slot_id


def _run(
    conn: sqlite3.Connection,
    program_id: int,
    on: date,
    sets: list[tuple[int, int]],
    *,
    rir: int | None = None,
    finish: bool = True,
) -> int:
    """Opens a Session on `on`, logs `(reps, load)` sets on its first line."""
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    for reps, load in sets:
        log_set(conn, session_id, ps["id"], reps, load, source=Source.SCRIPT, rir=rir)
    if finish:
        finish_session(conn, session_id, today=_TODAY)
    return session_id


def _opens_at(conn: sqlite3.Connection, program_id: int, on: date) -> int:
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    return session_detail(conn, session_id)["exercises"][0]["prescribed_set"]["load"]


# The user's first real session: (name, rep_lo, rep_hi, sets as (reps, load),
# expected next load). Loads are scaled ints (27.5 lb is 275).
_LIVE_SESSION = [
    ("Goblet Squat", 8, 10, [(12, 1200), (8, 350)], 350),
    ("Lying Leg Curls", 8, 10, [(12, 1200), (12, 1400)], 1400),
    ("Dumbbell Bench Press", 8, 10, [(14, 275), (12, 350)], 350),
    ("Arnold Dumbbell Press", 8, 10, [(12, 125), (12, 175)], 175),
    ("Seated Cable Rows", 8, 10, [(20, 600), (12, 1000)], 1000),
    ("Lat Pulldown", 8, 10, [(13, 700), (9, 1000)], 1000),
    ("Triceps Pushdown", 12, 15, [(15, 400), (9, 500)], 400),
    ("Standing Calf Raises", 12, 15, [(20, 0), (21, 0)], 0),
    ("Hanging Leg Raise", 10, 15, [(8, 0), (7, 0)], 0),
]


def test_the_first_session_settles_every_exercise_at_the_weight_the_user_lifted(
    conn: sqlite3.Connection,
):
    """Mutant (a): add the jump to `prescribed_set.load` again -> the legs-curl
    slot opens at 5 lb, not 140. Mutant (c): the last set's load in place of
    the heaviest in-range one -> the pushdown opens at 50, not 40."""
    program_id = create_program(conn, _area_id(conn), "Calibration", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    slot_ids = [
        create_slot(conn, card_id, _make_exercise(conn), 2, lo, hi, 0)
        for _, lo, hi, _, _ in _LIVE_SESSION
    ]
    session_id = open_session(conn, program_id, _day(0), source=Source.SCRIPT)
    for line, (_, _, _, sets, _) in zip(session_detail(conn, session_id)["exercises"], _LIVE_SESSION):
        for reps, load in sets:
            log_set(conn, session_id, line["prescribed_set"]["id"], reps, load, source=Source.SCRIPT)
    finish_session(conn, session_id, today=_TODAY)

    opens = [next_prescription(conn, get_slot_or_raise(conn, s))["load"] for s in slot_ids]

    assert opens == [expected for *_, expected in _LIVE_SESSION]


def test_a_calibration_session_never_asks_for_a_jump(conn: sqlite3.Connection):
    program_id, _, slot_id = _program(conn)
    _run(conn, program_id, _day(0), [(10, 1400), (10, 1400)], rir=3)

    verdict = progress_for_slot(conn, slot_id)

    assert verdict["status"] == "calibrating"
    assert verdict["reason"] == "in_range"
    assert verdict["increments"] == 0
    assert verdict["next_load"] == 1400
    assert (verdict["next_rep_lo"], verdict["next_rep_hi"]) == (8, 10)
    assert verdict["calibrating_until"] == _day(14).isoformat()


@pytest.mark.parametrize(
    ("logged", "reason", "load"),
    [
        ([(8, 300), (9, 350), (10, 330)], "in_range", 350),
        ([(12, 400), (14, 500)], "above_range", 500),
        ([(5, 500), (6, 300)], "below_range", 300),
        ([(12, 600), (9, 350)], "in_range", 350),
        ([], "no_data", 777),
    ],
)
def test_calibrated_verdict_settles_one_weight_by_the_range_it_hit(logged, reason, load):
    verdict = calibrated_verdict(rep_lo=8, rep_hi=10, load=777, logged_sets=logged)

    assert (verdict["status"], verdict["reason"], verdict["next_load"]) == (
        "calibrating", reason, load,
    )
    assert verdict["increments"] == 0


def test_the_window_is_fourteen_days_from_the_first_finished_session(conn: sqlite3.Connection):
    """Mutant (b): `<=` for `<` at the boundary -> day 14 reads as calibrating."""
    program_id, _, _ = _program(conn)
    _run(conn, program_id, _day(0), [(10, 1400), (10, 1400)])
    inside = open_session(conn, program_id, _day(13), source=Source.SCRIPT)
    outside = open_session(conn, program_id, _day(14), source=Source.SCRIPT)

    day13 = session_progression(conn, inside)["exercises"][0]
    day14 = session_progression(conn, outside)["exercises"][0]

    assert day13["status"] == "calibrating"
    assert day13["calibrating_until"] == _day(14).isoformat()
    assert day14["status"] != "calibrating"
    assert day14["calibrating_until"] is None


def test_a_session_still_being_logged_labels_its_own_window(conn: sqlite3.Connection):
    """The open Session is not finished, so it starts nothing; its label asks
    whether it would sit inside a window that began on its own date."""
    program_id, _, _ = _program(conn)
    session_id = open_session(conn, program_id, _day(3), source=Source.SCRIPT)

    exercise = session_progression(conn, session_id)["exercises"][0]

    assert exercise["status"] == "calibrating"
    assert exercise["calibrating_until"] == _day(17).isoformat()


def test_after_the_window_double_progression_jumps_from_the_settled_weight(
    conn: sqlite3.Connection,
):
    program_id, _, slot_id = _program(conn)
    _run(conn, program_id, _day(0), [(10, 1400), (10, 1400)])
    assert _opens_at(conn, program_id, _day(14)) == 1400
    session_id = open_session(conn, program_id, _day(14), source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    for _ in range(2):
        log_set(conn, session_id, ps["id"], 10, 1400, source=Source.SCRIPT, rir=1)
    finish_session(conn, session_id, today=_TODAY)

    verdict = progress_for_slot(conn, slot_id)

    assert verdict["status"] == "progress"
    assert verdict["next_load"] == 1450
    assert verdict["calibrating_until"] is None


def test_outside_the_window_a_prescription_of_zero_settles_instead_of_jumping(
    conn: sqlite3.Connection,
):
    """The invariant the bug broke: never jump from a load nobody lifted."""
    program_id, _, slot_id = _program(conn)
    _run(conn, program_id, _day(0), [(10, 1400), (10, 1400)])
    edit_slot(conn, slot_id, load=0)
    _run(conn, program_id, _day(30), [(10, 1000), (10, 1000)], rir=3)

    verdict = progress_for_slot(conn, slot_id)

    assert verdict["status"] == "calibrating"
    assert verdict["next_load"] == 1000
    assert verdict["calibrating_until"] is None
    assert _opens_at(conn, program_id, _day(37)) == 1000


def test_two_calibration_sessions_in_a_row_are_not_a_stall(conn: sqlite3.Connection):
    """Mutant (d): count a `calibrating` Session in `stall` -> this fails.
    147a (LVTM-0039) made a Stall read Gains; the calibration exemption
    stands, since a lifter still finding a weight is not stuck."""
    program_id, _, slot_id = _program(conn)
    _run(conn, program_id, _day(0), [(8, 1400), (8, 1400)])
    _run(conn, program_id, _day(7), [(8, 1400), (8, 1400)])
    assert stall(conn, slot_id) is False
    assert deload_candidate(conn, program_id) is False


def test_a_gain_in_calibration_is_not_a_stall_either(conn: sqlite3.Connection):
    gaining_program, _, gaining_slot = _program(conn)
    _run(conn, gaining_program, _day(0), [(8, 1400), (8, 1400)])
    _run(conn, gaining_program, _day(7), [(9, 1400), (8, 1400)])
    assert stall(conn, gaining_slot) is False


def test_the_window_is_the_exercise_across_cards_not_the_card(conn: sqlite3.Connection):
    program_id = create_program(conn, _area_id(conn), "Two Cards", today=date(2020, 1, 1))
    exercise_id = _make_exercise(conn)
    card_a = create_card(conn, program_id, "Card A")
    card_b = create_card(conn, program_id, "Card B")
    create_slot(conn, card_a, exercise_id, 2, 8, 10, 0)
    slot_b = create_slot(conn, card_b, exercise_id, 2, 8, 10, 1400)
    _run(conn, program_id, _day(0), [(10, 1400), (10, 1400)])
    _run(conn, program_id, _day(7), [(10, 1400), (10, 1400)])

    in_shared_window = progress_for_slot(conn, slot_b)
    _run(conn, program_id, _day(14), [(10, 1400), (10, 1400)])
    _run(conn, program_id, _day(15), [(10, 1400), (10, 1400)], rir=1)
    past_shared_window = progress_for_slot(conn, slot_b)

    assert in_shared_window["status"] == "calibrating"
    assert in_shared_window["calibrating_until"] == _day(14).isoformat()
    assert past_shared_window["status"] == "progress"
    assert past_shared_window["next_load"] == 1450


def test_a_hand_edit_after_a_calibration_session_still_wins(conn: sqlite3.Connection):
    program_id, _, slot_id = _program(conn)
    _run(conn, program_id, _day(0), [(10, 1400), (10, 1400)])
    assert _opens_at(conn, program_id, _day(3)) == 1400
    edit_slot(conn, slot_id, load=1200)

    assert next_prescription(conn, get_slot_or_raise(conn, slot_id))["load"] == 1200


def test_the_progression_route_carries_calibrating_until(conn: sqlite3.Connection, client_factory):
    program_id, _, _ = _program(conn)
    session_id = _run(conn, program_id, _day(0), [(10, 1400), (10, 1400)])
    client = client_factory(today=_day(1))

    exercise = client.get(f"/sessions/{session_id}/progression").json()["exercises"][0]

    assert exercise["status"] == "calibrating"
    assert exercise["calibrating_until"] == _day(14).isoformat()
    assert exercise["next_load"] == 1400
