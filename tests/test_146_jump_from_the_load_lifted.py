"""Ticket 146: past the calibration window, the next weight is built on the
load actually lifted, never on a frozen prescription nobody lifted that day.

Found by 143's P1b: prescribed 140 lb, lifted 10, 10 at 120 lb, and the next
Session opened at 145 lb. The user's decision (2026-11-10): jump from the
weight used on every set, so 120 -> 125, and 150, 150 -> 155.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.progression import progress_for_slot
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

pytestmark = pytest.mark.usefixtures("no_calibration_window")

_DAY0 = date(2026, 1, 1)
_TODAY = date(2030, 1, 1)


def _program(conn: sqlite3.Connection) -> tuple[int, int]:
    """`(program_id, slot_id)`: one barbell Slot, 2 x 8-10 at 140 lb (5 lb step)."""
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES ('t146_press', 'T146 Press', 'barbell', 'beginner', '[]', '[]')"
    ).lastrowid
    program_id = create_program(conn, area_id, "Test Program", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    return program_id, create_slot(conn, card_id, exercise_id, 2, 8, 10, 1400)


def _verdict_after(conn: sqlite3.Connection, sets: list[tuple[int, int]]) -> dict:
    program_id, slot_id = _program(conn)
    session_id = open_session(conn, program_id, _DAY0 + timedelta(days=30), source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    assert ps["load"] == 1400
    for reps, load in sets:
        log_set(conn, session_id, ps["id"], reps, load, source=Source.SCRIPT, rir=1)
    finish_session(conn, session_id, today=_TODAY)
    return progress_for_slot(conn, slot_id)


@pytest.mark.parametrize(
    ("sets", "status", "next_load"),
    [
        pytest.param([(10, 1400), (10, 1400)], "progress", 1450, id="at-the-plan"),
        pytest.param([(10, 1200), (10, 1200)], "progress", 1250, id="lighter-than-planned"),
        pytest.param([(10, 1500), (10, 1500)], "progress", 1550, id="heavier-than-planned"),
        pytest.param([(10, 1400), (10, 1200)], "progress", 1250, id="mixed-builds-on-the-lightest"),
        pytest.param([(10, 1400), (10, 0)], "progress", 1450, id="a-stray-zero-is-not-the-base"),
        pytest.param([(10, 1200), (8, 1200)], "hold", 1200, id="a-hold-keeps-what-was-lifted"),
    ],
)
def test_the_next_weight_builds_on_the_load_every_set_was_lifted_at(
    conn: sqlite3.Connection, sets: list[tuple[int, int]], status: str, next_load: int
) -> None:
    verdict = _verdict_after(conn, sets)

    assert (verdict["status"], verdict["next_load"]) == (status, next_load)
