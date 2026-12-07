"""Ticket 179: cardio lines re-shape cardio through the Change set gate. A
create states its seed; an edit never states a range (it is the fold's), and a
swap or a Zone change re-seeds and says so. The set ends with each touched
Program's planned cardio minutes before → after."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.standing_facts import add_fact
from core.training.bouts import log_bout
from core.training.cardio_progression import next_cardio_prescription
from core.training.cardio_slots import create_cardio_slot, live_cardio_slots_for_card
from core.training.programs import create_card, create_program
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot
from tests.test_172_program_lines import FITNESS, apply_set, exercise, line, refusal

RANGE_REFUSED = "the range comes from your Bouts; to start over, retire this Slot and create one"


def cardio(conn: sqlite3.Connection, name: str, equipment: str | None = "machine") -> int:
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json, kind) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]', 'cardio')",
        (name.lower().replace(" ", "_"), name, equipment),
    ).lastrowid
    conn.commit()
    return exercise_id


def slot_row(conn: sqlite3.Connection, slot_id: int) -> sqlite3.Row:
    return conn.execute("SELECT * FROM cardio_slot WHERE id = ?", (slot_id,)).fetchone()


def opens_at(conn: sqlite3.Connection, slot_id: int) -> dict:
    return next_cardio_prescription(conn, slot_row(conn, slot_id))


@pytest.fixture
def hybrid(conn: sqlite3.Connection) -> dict[str, int]:
    """A 3x/week Program of three Cards, so each runs once a week, planning
    75 cardio minutes. Push day: Bench Press, Elliptical 20–30 and Stationary
    Bike 25–35, both Zone 2. Leg day: Squat and Treadmill 30–40, Zone 2.
    Pull day: Lat Pulldown only."""
    habit = create_habit(conn, FITNESS, "Gym", ScheduleKind.N_PER_WEEK, date(2026, 11, 1), n_per_week=3)
    program = create_program(conn, FITNESS, "Gym", today=date(2026, 11, 1), habit_id=habit)
    push, legs, pull = (create_card(conn, program, name) for name in ("Push day", "Leg day", "Pull day"))
    create_slot(conn, push, exercise(conn, "Bench Press", primary=("chest",)), 3, 8, 12, 1350)
    create_slot(conn, legs, exercise(conn, "Goblet Squat", primary=("quadriceps",)), 3, 8, 12, 500)
    create_slot(conn, pull, exercise(conn, "Lat Pulldown", "cable", primary=("lats",)), 3, 8, 12, 900)
    elliptical, bike, treadmill = cardio(conn, "Elliptical"), cardio(conn, "Stationary Bike"), cardio(conn, "Treadmill")
    return {
        "program": program, "push": push, "legs": legs, "pull": pull,
        "elliptical": elliptical, "bike": bike, "treadmill": treadmill, "rower": cardio(conn, "Rowing Machine"),
        "elliptical_slot": create_cardio_slot(conn, push, elliptical, 20, 30, 2),
        "bike_slot": create_cardio_slot(conn, push, bike, 25, 35, 2),
        "treadmill_slot": create_cardio_slot(conn, legs, treadmill, 30, 40, 2),
    }


def ride_to_the_top(conn: sqlite3.Connection, hybrid: dict[str, int]) -> None:
    """One finished Push day whose 35-minute Zone 2 ride reached the Bike's
    top, so its next range is 30–40."""
    day = date(2026, 12, 1)
    session = open_session(conn, hybrid["program"], day, source=Source.SCRIPT)
    prescribed = conn.execute(
        "SELECT id FROM prescribed_bout WHERE session_id = ? AND exercise_id = ?", (session, hybrid["bike"]),
    ).fetchone()["id"]
    log_bout(conn, session, prescribed, 35 * 60, 2, source=Source.WEB)
    finish_session(conn, session, today=day)


def test_each_kind_applies_and_the_last_line_carries_the_cardio_coverage(conn, hybrid):
    shown = apply_set(conn, [
        line("cardio_exercise_add", {"name": "Assault Bike", "equipment": "other"}),
        line("cardio_slot_create", {"card_id": hybrid["pull"], "exercise_id": {"line": 1},
                                    "min_lo": 10, "min_hi": 15, "zone": 4, "increment": 0, "notes": "sprints"}),
        line("cardio_slot_edit", {"cardio_slot_id": hybrid["bike_slot"], "increment": 10, "notes": "seat 5"}),
        line("cardio_slot_retire", {"cardio_slot_id": hybrid["treadmill_slot"]}),
        line("cardio_slot_reorder", {"card_id": hybrid["push"],
                                     "cardio_slot_ids": [hybrid["bike_slot"], hybrid["elliptical_slot"]]}),
    ])

    assert shown == [
        'New cardio Exercise "Assault Bike" (other).',
        "Pull day: + Assault Bike 10–15 min, Zone 4, an interval that never grows "
        "(the seed: your Bouts move it from here).",
        "Push day: Stationary Bike: step 5 min → 10 min; notes none → seat 5.",
        "Leg day: − Treadmill 30–40 min, Zone 2.",
        "Push day cardio order: Stationary Bike → Elliptical.\n"
        "Cardio: 75 → 65 planned min/week (band 150–300).",
    ]
    assault = conn.execute("SELECT * FROM exercise WHERE name = 'Assault Bike'").fetchone()
    assert (assault["kind"], assault["added_by"], assault["equipment"]) == ("cardio", "user", "other")
    [new] = live_cardio_slots_for_card(conn, hybrid["pull"])
    assert (new["exercise_id"], new["min_lo"], new["min_hi"], new["zone"], new["increment"], new["notes"]) == (
        assault["id"], 10, 15, 4, 0, "sprints")
    bike = slot_row(conn, hybrid["bike_slot"])
    assert (bike["increment"], bike["notes"], bike["min_lo"], bike["min_hi"]) == (10, "seat 5", 25, 35)
    assert slot_row(conn, hybrid["treadmill_slot"])["deleted_at"] is not None
    assert [s["id"] for s in live_cardio_slots_for_card(conn, hybrid["push"])] == [
        hybrid["bike_slot"], hybrid["elliptical_slot"]]


def test_a_cardio_exercise_add_is_what_a_later_slot_create_references(conn, hybrid):
    shown = apply_set(conn, [
        line("cardio_exercise_add", {"name": "Banded Sprints", "equipment": "bands"}),
        line("cardio_slot_create", {"card_id": hybrid["pull"], "exercise_id": {"line": 1},
                                    "min_lo": 12, "min_hi": 12, "zone": 3}),
    ])
    assert shown[0] == (
        'New cardio Exercise "Banded Sprints" (bands). ⚠️ needs bands, which you have not marked available.'
    )
    assert shown[1].startswith(
        "Pull day: + Banded Sprints 12 min, Zone 3, steps 5 min (the seed: your Bouts move it from here). "
        "⚠️ needs bands"
    )
    [new] = live_cardio_slots_for_card(conn, hybrid["pull"])
    assert conn.execute("SELECT name FROM exercise WHERE id = ?", (new["exercise_id"],)).fetchone()[0] == (
        "Banded Sprints")


def test_a_cardio_slot_create_may_reference_only_an_exercise_line(conn, hybrid):
    wrong = refusal(conn, [
        line("card_create", {"program_id": hybrid["program"], "name": "Extra"}),
        line("cardio_slot_create", {"card_id": hybrid["pull"], "exercise_id": {"line": 1},
                                    "min_lo": 10, "min_hi": 15, "zone": 2}),
    ])
    assert (wrong.position, wrong.message) == (
        2, "field 'exercise_id': line 1 is not an earlier exercise_create line")


@pytest.mark.parametrize("field", ["min_lo", "min_hi"])
@pytest.mark.parametrize("value", [30, "30"])  # 30 is a range the core would accept
def test_a_range_edit_is_refused_whatever_its_type(conn, hybrid, field, value):
    refused = refusal(conn, [
        line("cardio_slot_edit", {"cardio_slot_id": hybrid["bike_slot"], "zone": 3, field: value}),
    ])
    assert (refused.position, refused.message) == (1, f"field {field!r}: {RANGE_REFUSED}")
    bike = slot_row(conn, hybrid["bike_slot"])
    assert (bike["min_lo"], bike["min_hi"], bike["zone"]) == (25, 35, 2)


def test_a_zone_edit_reseeds_and_says_so(conn, hybrid):
    ride_to_the_top(conn, hybrid)
    assert opens_at(conn, hybrid["bike_slot"]) == {"min_lo": 30, "min_hi": 40, "zone": 2}

    [shown] = apply_set(conn, [line("cardio_slot_edit", {"cardio_slot_id": hybrid["bike_slot"], "zone": 3})])

    assert shown == (
        "Push day: Stationary Bike: Zone 2 → 3; the range resets to the stated seed 25–35 min "
        "(from 30–40 min).\nCoverage: unchanged."
    )
    assert opens_at(conn, hybrid["bike_slot"]) == {"min_lo": 25, "min_hi": 35, "zone": 3}


def test_a_swap_reseeds_and_an_increment_edit_does_not(conn, hybrid):
    ride_to_the_top(conn, hybrid)
    [step] = apply_set(conn, [line("cardio_slot_edit", {"cardio_slot_id": hybrid["bike_slot"], "increment": 10})])
    # The fold reads the new step against the last Session: 25–35 + 10, no re-seed.
    assert step == (
        "Push day: Stationary Bike: step 5 min → 10 min; next opens at 35–45 min (was 30–40 min).\n"
        "Coverage: unchanged."
    )
    assert opens_at(conn, hybrid["bike_slot"]) == {"min_lo": 35, "min_hi": 45, "zone": 2}

    [swap] = apply_set(conn, [line("cardio_slot_edit", {"cardio_slot_id": hybrid["bike_slot"],
                                                        "exercise_id": hybrid["rower"]})])
    assert swap == (
        "Push day: Stationary Bike → Rowing Machine; the range resets to the stated seed 25–35 min "
        "(from 35–45 min).\nCoverage: unchanged."
    )
    assert opens_at(conn, hybrid["bike_slot"]) == {"min_lo": 25, "min_hi": 35, "zone": 2}


def test_a_strength_exercise_in_a_cardio_line_is_refused_by_the_core(conn, hybrid):
    bench = conn.execute("SELECT id FROM exercise WHERE name = 'Bench Press'").fetchone()["id"]
    refused = refusal(conn, [
        line("cardio_slot_create", {"card_id": hybrid["pull"], "exercise_id": bench,
                                    "min_lo": 10, "min_hi": 15, "zone": 2}),
    ])
    assert (refused.position, refused.message) == (1, "Bench Press is strength; it goes in a strength Slot")
    swap = refusal(conn, [
        line("cardio_slot_edit", {"cardio_slot_id": hybrid["bike_slot"], "exercise_id": bench}),
    ])
    assert swap.message == "Bench Press is strength; it goes in a strength Slot"


def test_hybrid_coverage_shows_muscles_and_cardio_before_and_after(conn, hybrid):
    incline = exercise(conn, "Incline Press", primary=("chest",))
    shown = apply_set(conn, [
        line("slot_create", {"card_id": hybrid["pull"], "exercise_id": incline,
                             "target_sets": 3, "rep_lo": 8, "rep_hi": 12}),
        line("cardio_slot_create", {"card_id": hybrid["pull"], "exercise_id": hybrid["rower"],
                                    "min_lo": 45, "min_hi": 60, "zone": 4}),
    ])
    assert shown[0].count("\n") == 0
    assert shown[1].split("\n")[1:] == [
        "Coverage: chest 3 → 6 (below MEV → below MEV).",
        "Cardio: 75 → 165 planned min/week (band 150–300).",
    ]


def test_a_set_that_moves_no_cardio_minute_has_no_cardio_line(conn, hybrid):
    [shown] = apply_set(conn, [
        line("cardio_slot_edit", {"cardio_slot_id": hybrid["bike_slot"], "notes": "seat 5"}),
    ])
    assert shown == "Push day: Stationary Bike: notes none → seat 5.\nCoverage: unchanged."


def test_a_reorder_that_keeps_the_order_is_refused(conn, hybrid):
    refused = refusal(conn, [
        line("cardio_slot_reorder", {"card_id": hybrid["push"],
                                     "cardio_slot_ids": [hybrid["elliptical_slot"], hybrid["bike_slot"]]}),
    ])
    assert (refused.position, refused.message) == (1, "this cardio_slot_reorder changes nothing")


@pytest.mark.parametrize("kind,payload", [
    ("cardio_exercise_add", {"name": "Jump Rope", "equipment": "other"}),
    ("cardio_slot_create", {"card_id": 1, "exercise_id": 1, "min_lo": 10, "min_hi": 15, "zone": 2}),
    ("cardio_slot_edit", {"cardio_slot_id": 1, "zone": 3}),
    ("cardio_slot_retire", {"cardio_slot_id": 1}),
    ("cardio_slot_reorder", {"card_id": 1, "cardio_slot_ids": [1]}),
])
def test_a_standing_fact_cannot_be_a_cardio_lines_reason(conn, kind, payload):
    fact = add_fact(conn, "Prefers the bike", "the bike, always", date(2026, 11, 1), None)
    refused = refusal(conn, [line(kind, payload, "standing_fact", reason_fact_id=fact)])
    assert (refused.position, refused.message) == (
        1, "a Program line is your choice: reason_source must be 'chat' or 'log'")
