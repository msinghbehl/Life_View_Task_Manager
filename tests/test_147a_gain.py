"""Ticket 147a -- the Gain (LVTM-0039).

A Gain beats the exercise's bar, its strongest live set in the 21 days before
the Session: at least as heavy, 3+ reps, and a higher Epley estimate. Holds
compare seconds and bodyweight moves compare reps. Loads are scaled ints
(LVTM-0007): 100 lb is 1000.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.sources import Source
from core.training.gain import (
    Lift,
    bar_as_of,
    bar_before,
    gain_due_on,
    is_gain,
    last_gain_on,
    next_gain,
    session_gains,
    window_start,
)
from core.training.progression_e1rm import epley_e1rm, epley_strength
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail, void_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

_DAY0 = date(2026, 3, 2)
_slug_counter = 0


def _day(n: int) -> date:
    return _DAY0 + timedelta(days=n)


def _make_exercise(conn: sqlite3.Connection, equipment: str = "barbell", force: str | None = None) -> int:
    global _slug_counter
    _slug_counter += 1
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, force, level, cues_json, images_json) "
        "VALUES (?, ?, ?, ?, 'beginner', '[]', '[]')",
        (f"t147a_{_slug_counter}", f"T147a {_slug_counter}", equipment, force),
    )
    conn.commit()
    return cursor.lastrowid


def _program(conn: sqlite3.Connection, exercise_id: int, *, increment: int | None = None) -> int:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program_id = create_program(conn, area, "P147a", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    create_slot(conn, card_id, exercise_id, 1, 8, 10, 0, increment=increment)
    return program_id


def _session(
    conn: sqlite3.Connection, program_id: int, on: date, sets: list[tuple[int, int]],
    *, finish: bool = True,
) -> tuple[int, list[int]]:
    """Opens a Session on `on` and logs `(load, reps)` sets; returns its id and set ids."""
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    ids = [log_set(conn, session_id, ps["id"], reps, load, source=Source.SCRIPT) for load, reps in sets]
    if finish:
        finish_session(conn, session_id, today=on)
    return session_id, ids


# D4's table against a bar of 100 x 10, verbatim from the user.
_BAR = Lift(load=1000, reps=10)
_TABLE = [
    (1000, 11, True),
    (1050, 9, True),
    (1050, 8, False),
    (1100, 7, True),
    (1150, 5, True),
    (1200, 4, True),
    (1300, 3, True),
    (1400, 1, False),
    (900, 15, False),
]


@pytest.mark.parametrize(("load", "reps", "gain"), _TABLE)
def test_the_users_table_against_100_by_10(load: int, reps: int, gain: bool) -> None:
    assert is_gain(Lift(load, reps), _BAR, timed=False) is gain


def test_no_bar_is_never_a_gain() -> None:
    assert is_gain(Lift(2000, 10), None, timed=False) is False


def test_bodyweight_compares_reps_alone() -> None:
    bar = Lift(0, 12)
    assert is_gain(Lift(0, 13), bar, timed=False) is True
    assert is_gain(Lift(0, 12), bar, timed=False) is False
    assert is_gain(Lift(0, 2), Lift(0, 1), timed=False) is True


def test_timed_compares_seconds_alone() -> None:
    bar = Lift(0, 43)
    assert is_gain(Lift(0, 44), bar, timed=True) is True
    assert is_gain(Lift(0, 43), bar, timed=True) is False
    assert is_gain(Lift(200, 40), Lift(0, 43), timed=True) is False


def test_a_tie_on_the_estimate_is_not_a_gain() -> None:
    """125 x 2 and 100 x 10 estimate the same (1000 * 40 == 1250 * 32)."""
    assert epley_strength(1250, 2) == epley_strength(1000, 10)
    assert is_gain(Lift(1250, 3), Lift(1250, 2), timed=False) is True
    assert is_gain(Lift(1000, 10), _BAR, timed=False) is False


def test_epley_strength_is_exact_and_uncapped() -> None:
    assert epley_strength(1000, 15) * 2 == 3000
    assert epley_e1rm(1000, 15) is None
    with pytest.raises(ValueError):
        epley_strength(-1, 5)


def test_the_window_is_21_days_and_day_minus_22_is_out(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    _session(conn, program, _day(0), [(1000, 10)])

    assert bar_before(conn, exercise, _day(21)).lift == Lift(1000, 10)
    assert bar_before(conn, exercise, _day(22)) is None


def test_a_session_is_never_its_own_bar(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    _session(conn, program, _day(0), [(1000, 10)])
    first, _ = _session(conn, program, _day(7), [(1000, 11), (1000, 12)])

    assert bar_before(conn, exercise, _day(7)).lift == Lift(1000, 10)
    assert session_gains(conn, first, exercise) == [Lift(1000, 11), Lift(1000, 12)]


def test_the_first_session_sets_the_bar_and_has_no_gain(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    first, _ = _session(conn, program, _day(0), [(1000, 10), (1000, 12)])

    assert session_gains(conn, first, exercise) == []


def test_the_bar_is_the_strongest_set_not_the_last_session(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    _session(conn, program, _day(0), [(1200, 10)])
    _session(conn, program, _day(3), [(1000, 10)])
    third, _ = _session(conn, program, _day(6), [(1000, 11)])

    assert bar_before(conn, exercise, _day(6)).lift == Lift(1200, 10)
    assert session_gains(conn, third, exercise) == []


def test_ties_go_to_the_heavier_set(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    _session(conn, program, _day(0), [(1000, 10), (1250, 2)])
    third, _ = _session(conn, program, _day(3), [(1000, 11)])

    assert bar_before(conn, exercise, _day(3)).lift == Lift(1250, 2)
    assert session_gains(conn, third, exercise) == []


def test_a_loaded_set_outranks_a_bodyweight_one(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn, "body only")
    program = _program(conn, exercise)
    """1 lb x 3 estimates 1.1 lb, under the 20 reps' raw number: rank, not size."""
    _session(conn, program, _day(0), [(0, 20), (10, 3)])

    assert bar_before(conn, exercise, _day(1)).lift == Lift(10, 3)


def test_a_voided_set_is_never_a_bar_nor_a_gain(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    first, ids = _session(conn, program, _day(0), [(1000, 10), (1500, 10)])
    void_set(conn, first, ids[1], today=_day(0))
    second, ids = _session(conn, program, _day(3), [(1000, 9), (1000, 12)], finish=False)
    void_set(conn, second, ids[1], today=_day(3))

    assert bar_before(conn, exercise, _day(3)).lift == Lift(1000, 10)
    assert session_gains(conn, second, exercise) == []


def test_an_open_sessions_sets_count(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    _session(conn, program, _day(0), [(1000, 10)], finish=False)
    later, _ = _session(conn, program, _day(3), [(1000, 11)], finish=False)

    assert bar_before(conn, exercise, _day(3)).lift == Lift(1000, 10)
    assert session_gains(conn, later, exercise) == [Lift(1000, 11)]


def test_a_three_week_gap_means_no_bar_and_no_gain(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    _session(conn, program, _day(0), [(1000, 10)])
    back, _ = _session(conn, program, _day(22), [(1000, 11)])

    assert bar_before(conn, exercise, _day(22)) is None
    assert session_gains(conn, back, exercise) == []


def test_the_bar_is_read_across_programs(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    _session(conn, _program(conn, exercise), _day(0), [(1000, 10)])
    other, _ = _session(conn, _program(conn, exercise), _day(2), [(1000, 11)])

    assert session_gains(conn, other, exercise) == [Lift(1000, 11)]


def test_next_gain_for_100_by_10_with_a_5_lb_step() -> None:
    assert next_gain(Lift(1000, 10), timed=False, step=50) == [
        (1000, 11), (1050, 9), (1100, 7), (1150, 5)
    ]


def test_next_gain_never_asks_for_under_3_reps() -> None:
    assert next_gain(Lift(1000, 3), timed=False, step=500) == [
        (1000, 4), (1500, 3), (2000, 3), (2500, 3)
    ]


def test_next_gain_without_a_known_step_names_the_bars_load_only() -> None:
    assert next_gain(Lift(2200, 13), timed=False, step=None) == [(2200, 14)]


def test_next_gain_for_bodyweight_and_timed_is_one_more() -> None:
    assert next_gain(Lift(0, 8), timed=False, step=50) == [(0, 9)]
    assert next_gain(Lift(0, 43), timed=True, step=None) == [(0, 44)]


def test_bar_as_of_today_includes_today(conn: sqlite3.Connection) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    _session(conn, program, _day(0), [(1000, 10)])
    _session(conn, program, _day(5), [(1100, 10)], finish=False)

    assert bar_as_of(conn, exercise, _day(5)).lift == Lift(1100, 10)
    assert bar_as_of(conn, exercise, _day(21)).lift == Lift(1100, 10)
    assert bar_as_of(conn, exercise, _day(27)) is None


def test_the_two_week_window_opens_at_the_first_log_then_the_last_gain(
    conn: sqlite3.Connection,
) -> None:
    exercise = _make_exercise(conn)
    program = _program(conn, exercise)
    assert window_start(conn, exercise, _day(0)) is None
    assert gain_due_on(conn, exercise, _day(0)) is None

    _session(conn, program, _day(0), [(1000, 10)])
    _session(conn, program, _day(4), [(1000, 10)])
    assert last_gain_on(conn, exercise, _day(4)) is None
    assert window_start(conn, exercise, _day(4)) == _day(0)
    assert gain_due_on(conn, exercise, _day(4)) == _day(14)

    _session(conn, program, _day(9), [(1000, 11)])
    _session(conn, program, _day(12), [(900, 10)])
    assert last_gain_on(conn, exercise, _day(12)) == _day(9)
    assert last_gain_on(conn, exercise, _day(8)) is None
    assert gain_due_on(conn, exercise, _day(12)) == _day(23)


def test_the_gain_module_cannot_reach_a_model() -> None:
    """D1 (LVTM-0033): the estimate judges a Gain; no model ever does. A
    `core` function can only call a model it imports or is handed."""
    import ast
    import inspect

    import core.training.gain as gain

    tree = ast.parse(inspect.getsource(gain))
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not {m for m in imported if m.split(".")[0] in {"clients", "httpx"}
                or m == "core.model_caller"}
