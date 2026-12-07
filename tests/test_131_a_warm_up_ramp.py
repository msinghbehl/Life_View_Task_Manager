"""Warm-up ramp (ticket 131; LVTM-0007).

`core/training/warmup.py`: the pure ramp (tests 1-7) and the Session route
that serves it from the frozen prescription (test 8). Display only; nothing
here is a logged set.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.training.slots import edit_slot
from core.training.warmup import warmup_ramp


def _make_exercise(
    conn: sqlite3.Connection,
    *,
    slug: str,
    mechanic: str | None = "compound",
    equipment: str | None = "dumbbell",
) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, mechanic, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), mechanic, equipment),
    )
    conn.commit()
    return cursor.lastrowid


# --- pure ramp -------------------------------------------------------------


def test_1_compound_dumbbell_50lb_step_5_rounds_down(conn):
    # 50 lb = 500; 50% = 250 -> 25 lb; 75% = 375 -> 37.5 rounds down to 35.
    assert warmup_ramp(load=500, mechanic="compound", equipment="dumbbell", step=None) == [
        {"load": 250, "reps": 8},
        {"load": 350, "reps": 4},
    ]


def test_2_isolation_gets_no_warmup_at_any_load(conn):
    for load in (50, 500, 5000):
        assert warmup_ramp(load=load, mechanic="isolation", equipment="dumbbell", step=None) == []


def test_3_body_only_and_zero_load_compound_get_no_warmup(conn):
    assert warmup_ramp(load=500, mechanic="compound", equipment="body only", step=None) == []
    assert warmup_ramp(load=500, mechanic="compound", equipment="bands", step=None) == []
    assert warmup_ramp(load=0, mechanic="compound", equipment="barbell", step=None) == []
    assert warmup_ramp(load=500, mechanic="compound", equipment=None, step=None) == []


def test_4_machine_with_no_increment_rounds_down_to_5lb(conn):
    # 1000 = 100 lb; 50% = 500; 75% = 750, step 50 -> both exact.
    assert warmup_ramp(load=1003, mechanic="compound", equipment="machine", step=None) == [
        {"load": 500, "reps": 8},
        {"load": 750, "reps": 4},
    ]


def test_5_slot_increment_override_is_the_step_used(conn):
    # 1000 with a 25 lb (250) override: 50% = 500 (exact); 75% = 750 (exact).
    # 1300 with 250: 50% = 650 -> 500; 75% = 975 -> 750.
    assert warmup_ramp(load=1300, mechanic="compound", equipment="barbell", step=250) == [
        {"load": 500, "reps": 8},
        {"load": 750, "reps": 4},
    ]


def test_6_very_light_load_drops_the_repeated_rung(conn):
    # 10 lb = 100: 50% = 50 -> 5 lb; 75% = 75 -> 50 (equal to previous) -> dropped.
    assert warmup_ramp(load=100, mechanic="compound", equipment="dumbbell", step=None) == [
        {"load": 50, "reps": 8},
    ]


@pytest.mark.parametrize("step", [50, 100, 250])
def test_7_no_rung_ever_reaches_the_working_load(conn, step):
    for load in range(50, 5001, 5):
        for rung in warmup_ramp(load=load, mechanic="compound", equipment="barbell", step=step):
            assert 0 < rung["load"] < load, (load, step, rung)


# --- API: warm-ups come from the frozen prescription ------------------------


def _area_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def test_8_session_route_warmups_do_not_move_when_the_slot_load_is_edited(
    conn: sqlite3.Connection, client_factory
):
    client = client_factory(today=date(2026, 1, 1))
    program_id = client.post(
        "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
    ).json()["id"]
    card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
    exercise_id = _make_exercise(conn, slug="goblet_squat", equipment="dumbbell")
    slot_id = client.post(
        f"/cards/{card_id}/slots",
        json={"exercise_id": exercise_id, "target_sets": 3, "rep_lo": 8, "rep_hi": 12, "load": 500},
    ).json()["id"]

    session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
    before = client.get(f"/sessions/{session_id}").json()["exercises"][0]
    assert before["warmups"] == [{"load": 250, "reps": 8}, {"load": 350, "reps": 4}]

    edit_slot(conn, slot_id, load=1000)
    conn.commit()

    after = client.get(f"/sessions/{session_id}").json()["exercises"][0]
    assert after["prescribed_set"]["load"] == 500
    assert after["warmups"] == before["warmups"]
