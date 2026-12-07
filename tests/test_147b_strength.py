"""Ticket 147b D4 -- a strength Checkpoint reads the Gain fold (LVTM-0039).

A month is missed as soon as one in-scope exercise goes 2 weeks without a
Gain on any day of it (147a D6), and a later Gain cannot undo that; it is met
once its date passes with no such day. Loads are scaled ints: 100 lb is 1000.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.goal_checkpoint_folds import checkpoint_folds
from core.goal_plan import plan_goal
from core.goals import GoalKind, create_goal
from core.sources import Source
from core.training.checkpoint_strength import missed_on, strength_window
from core.training.program_active import supersede_active
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

DEC1, DEC31 = date(2026, 12, 1), date(2026, 12, 31)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _exercise(conn: sqlite3.Connection, slug: str) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, 'barbell', 'beginner', '[]', '[]')",
        (slug, slug.title()),
    )
    conn.commit()
    return cursor.lastrowid


def _program(conn: sqlite3.Connection, *exercise_ids: int) -> int:
    program_id = create_program(conn, _area(conn), "P147b", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    for i, exercise_id in enumerate(exercise_ids, start=1):
        create_slot(conn, card_id, exercise_id, i, 8, 10, 0)
    return program_id


def _session(conn: sqlite3.Connection, program_id: int, on: date, sets: dict[int, tuple[int, int]]) -> None:
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    for exercise in session_detail(conn, session_id)["exercises"]:
        prescribed = exercise["prescribed_set"]
        if prescribed["exercise_id"] in sets:
            load, reps = sets[prescribed["exercise_id"]]
            log_set(conn, session_id, prescribed["id"], reps, load, source=Source.SCRIPT)
    finish_session(conn, session_id, today=on)


def _log(conn: sqlite3.Connection, program_id: int, exercise_id: int, days: list[tuple[date, int, int]]) -> None:
    for on, load, reps in days:
        _session(conn, program_id, on, {exercise_id: (load, reps)})


# Last Gain Dec 2, so due Dec 16; missed from Dec 17; a Gain on Dec 24.
_MISSED_THEN_GAINED = [
    (date(2026, 11, 20), 1000, 10),
    (date(2026, 12, 2), 1000, 11),
    (date(2026, 12, 9), 1000, 11),
    (date(2026, 12, 20), 1000, 11),
    (date(2026, 12, 24), 1000, 12),
]


@pytest.fixture
def squat(conn: sqlite3.Connection) -> tuple[int, int]:
    exercise_id = _exercise(conn, "squat")
    return _program(conn, exercise_id), exercise_id


def test_one_miss_in_the_month_misses_it_even_though_a_gain_follows(conn, squat) -> None:
    program_id, exercise_id = squat
    _log(conn, program_id, exercise_id, _MISSED_THEN_GAINED)
    month = strength_window(conn, DEC1, DEC31, date(2027, 1, 1))
    assert month["verdict"] == "missed"
    (e,) = month["exercises"]
    assert (e["missed_on"], e["last_gain_on"], e["gain_due_on"], e["missed"]) == (
        ["2026-12-17"], "2026-12-24", "2027-01-07", False,
    )


def test_in_progress_until_the_first_miss_then_missed_before_the_date(conn, squat) -> None:
    program_id, exercise_id = squat
    _log(conn, program_id, exercise_id, _MISSED_THEN_GAINED)
    assert strength_window(conn, DEC1, DEC31, date(2026, 12, 16))["verdict"] == "in_progress"
    assert strength_window(conn, DEC1, DEC31, date(2026, 12, 17))["verdict"] == "missed"


def test_met_once_the_date_passes_with_a_gain_every_two_weeks(conn, squat) -> None:
    program_id, exercise_id = squat
    _log(conn, program_id, exercise_id, [
        (date(2026, 11, 20), 1000, 10),
        (date(2026, 12, 2), 1000, 11),
        (date(2026, 12, 14), 1000, 12),
        (date(2026, 12, 26), 1000, 13),
    ])
    assert strength_window(conn, DEC1, DEC31, DEC31)["verdict"] == "in_progress"
    month = strength_window(conn, DEC1, DEC31, date(2027, 1, 1))
    assert month["verdict"] == "met"
    (e,) = month["exercises"]
    assert (e["missed_on"], e["gain_due_on"], e["next_gain"]) == ([], "2027-01-09", [(1000, 14), (1050, 11), (1100, 10), (1150, 8)])


def test_the_window_ends_on_its_date_and_later_days_do_not_count(conn, squat) -> None:
    program_id, exercise_id = squat
    # Last Gain Dec 20, so due Jan 3: missed only after the window.
    _log(conn, program_id, exercise_id, [(date(2026, 12, 6), 1000, 10), (date(2026, 12, 20), 1000, 11)])
    assert strength_window(conn, DEC1, DEC31, date(2027, 1, 10))["verdict"] == "met"


def _missed(conn, exercise_id: int, today: date) -> list[str]:
    return [d.isoformat() for d in missed_on(conn, exercise_id, DEC1, min(today, DEC31))]


def test_a_lift_overdue_before_the_window_gets_two_fair_weeks_from_its_start(conn, squat) -> None:
    program_id, exercise_id = squat
    # First logged Nov 12 and never gained: 147a has it due Nov 26, before the window.
    _log(conn, program_id, exercise_id, [(date(2026, 11, 12), 1000, 10)])
    assert strength_window(conn, DEC1, DEC31, DEC1)["verdict"] == "in_progress"
    assert strength_window(conn, DEC1, DEC31, date(2026, 12, 15))["verdict"] == "in_progress"
    assert strength_window(conn, DEC1, DEC31, date(2026, 12, 16))["verdict"] == "missed"
    assert _missed(conn, exercise_id, date(2027, 1, 1)) == ["2026-12-16"]
    (lift,) = strength_window(conn, DEC1, DEC31, DEC1)["exercises"]
    assert (lift["gain_due_on"], lift["missed"]) == ("2026-11-26", True)
    assert (lift["window_due_on"], lift["window_missed"]) == ("2026-12-15", False)
    (lift,) = strength_window(conn, DEC1, DEC31, date(2026, 12, 16))["exercises"]
    assert (lift["window_due_on"], lift["window_missed"]) == ("2026-12-15", True)


def test_a_gain_inside_the_window_restarts_the_two_weeks(conn, squat) -> None:
    program_id, exercise_id = squat
    # Overdue since Nov 26 (first log Nov 12, no Gain); a Gain on Dec 11, W + 10.
    _log(conn, program_id, exercise_id, [
        (date(2026, 11, 12), 1000, 10), (date(2026, 11, 25), 1000, 10), (date(2026, 12, 11), 1000, 11),
    ])
    assert strength_window(conn, DEC1, DEC31, date(2026, 12, 25))["verdict"] == "in_progress"
    assert _missed(conn, exercise_id, date(2027, 1, 1)) == ["2026-12-26"]


def test_a_lift_first_logged_mid_window_is_due_two_weeks_after_its_first_log(conn, squat) -> None:
    program_id, exercise_id = squat
    _log(conn, program_id, exercise_id, [(date(2026, 12, 10), 1000, 10)])
    assert strength_window(conn, DEC1, DEC31, date(2026, 12, 24))["verdict"] == "in_progress"
    assert _missed(conn, exercise_id, date(2027, 1, 1)) == ["2026-12-25"]


def test_one_run_of_missed_days_across_a_session_without_a_gain_is_one_date(conn, squat) -> None:
    program_id, exercise_id = squat
    _log(conn, program_id, exercise_id, [
        (date(2026, 11, 20), 1000, 10),
        (date(2026, 12, 10), 1000, 10),
        (date(2026, 12, 15), 1000, 10),
    ])
    # 147a has it due Dec 4; the window gives it until Dec 15.
    assert [d.isoformat() for d in missed_on(conn, exercise_id, DEC1, DEC31)] == ["2026-12-16"]


def test_an_exercise_never_logged_is_never_missed(conn, squat) -> None:
    month = strength_window(conn, DEC1, DEC31, date(2027, 1, 1))
    assert (month["verdict"], [e["missed_on"] for e in month["exercises"]]) == ("met", [[]])


def test_only_a_live_active_programs_exercises_are_in_scope(conn, squat) -> None:
    program_id, exercise_id = squat
    _log(conn, program_id, exercise_id, _MISSED_THEN_GAINED)
    supersede_active(conn, program_id, date(2026, 11, 1), False)
    month = strength_window(conn, DEC1, DEC31, date(2027, 1, 1))
    assert (month["verdict"], month["exercises"]) == ("met", [])


def test_every_exercise_is_judged_and_one_miss_is_enough(conn) -> None:
    squat, bench = _exercise(conn, "squat"), _exercise(conn, "bench")
    program_id = _program(conn, squat, bench)
    for on, reps in [(date(2026, 11, 20), 10), (date(2026, 12, 2), 11), (date(2026, 12, 14), 12), (date(2026, 12, 26), 13)]:
        _session(conn, program_id, on, {squat: (1000, reps), bench: (800, 10)})
    month = strength_window(conn, DEC1, DEC31, date(2027, 1, 1))
    assert month["verdict"] == "missed"
    assert {e["name"]: e["missed_on"] for e in month["exercises"]} == {"Squat": [], "Bench": ["2026-12-16"]}


def test_the_plans_strength_months_chain_and_a_future_month_reads_nothing(conn, squat) -> None:
    program_id, exercise_id = squat
    _log(conn, program_id, exercise_id, _MISSED_THEN_GAINED)
    goal_id = create_goal(conn, _area(conn), "Outcome goal", GoalKind.OPEN_ENDED)
    plan_goal(conn, goal_id, today=DEC1, target_date=date(2027, 2, 28), start_value=2150,
              target_value=2090, weight_targets=[2130, 2110, 2090])
    strength = [c for c in checkpoint_folds(conn, goal_id, date(2027, 1, 1))["checkpoints"] if c["kind"] == "strength"]
    assert [(c["window_start"], c["due_on"], c["verdict"]) for c in strength] == [
        ("2026-12-01", "2026-12-31", "missed"),
        ("2027-01-01", "2027-01-31", "in_progress"),
        ("2027-02-01", "2027-02-28", "in_progress"),
    ]
    assert strength[1]["current"] and strength[1]["exercises"][0]["missed_on"] == []
    assert strength[2]["exercises"] == []
