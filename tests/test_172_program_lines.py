"""Ticket 172: Program lines re-structure a Program through the Change set
gate and never carry a load. A new Slot opens at pick-your-weight; a swap
starts the Slot over at load 0; the set ends with each touched Program's
Coverage before → after."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.change_sets.approve import Applied, approve_change_set
from core.change_sets.store import ChangeSetRefused, ProposedLine, get_change_set, propose_change_set
from core.sources import Source
from core.standing_facts import add_fact
from core.training.equipment import set_available
from core.training.exercise_availability import mark_unavailable
from core.training.prescription import next_prescription
from core.training.programs import create_card, create_program, get_program, live_cards_for_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot, get_slot, live_slots_for_card

TODAY = date(2026, 12, 6)
FITNESS = 1


def exercise(conn: sqlite3.Connection, name: str, equipment: str | None = "dumbbell",
             primary: tuple[str, ...] = (), secondary: tuple[str, ...] = ()) -> int:
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (name.lower().replace(" ", "_"), name, equipment),
    ).lastrowid
    conn.executemany(
        "INSERT INTO exercise_muscle (exercise_id, muscle, role) VALUES (?, ?, ?)",
        [(exercise_id, m, "primary") for m in primary] + [(exercise_id, m, "secondary") for m in secondary],
    )
    conn.commit()
    return exercise_id


def line(kind: str, payload: dict, source: str = "chat", **kw) -> ProposedLine:
    return ProposedLine(kind, payload, "you chose it: 'calf raises, please'", source, **kw)


def apply_set(conn: sqlite3.Connection, lines: list[ProposedLine]) -> list[str]:
    set_id = propose_change_set(conn, "Program", lines, TODAY)
    shown = [stored.shown_impact for stored in get_change_set(conn, set_id).lines]
    assert approve_change_set(conn, set_id, TODAY, Source.BOT) == Applied(tuple(range(1, len(lines) + 1)))
    return shown


def refusal(conn: sqlite3.Connection, lines: list[ProposedLine]) -> ChangeSetRefused:
    with pytest.raises(ChangeSetRefused) as refused:
        propose_change_set(conn, "Program", lines, TODAY)
    assert conn.execute("SELECT COUNT(*) FROM change_set").fetchone()[0] == 0
    return refused.value


@pytest.fixture
def gym(conn: sqlite3.Connection) -> dict[str, int]:
    """A Program with one Card, "Push day": Bench Press 9 × 8–12 at 135 lb with
    a 5 lb jump, and Leg Extension 3 × 10–15 at 90 lb."""
    bench = exercise(conn, "Bench Press", primary=("chest",), secondary=("triceps",))
    extension = exercise(conn, "Leg Extension", "machine", primary=("quadriceps",))
    program = create_program(conn, FITNESS, "Gym", today=date(2026, 11, 1))
    card = create_card(conn, program, "Push day")
    return {
        "program": program, "card": card, "bench": bench, "extension": extension,
        "bench_slot": create_slot(conn, card, bench, 9, 8, 12, 1350, increment=50),
        "extension_slot": create_slot(conn, card, extension, 3, 10, 15, 900),
    }


def test_a_whole_program_by_references_applies_with_its_coverage_on_the_last_line(conn):
    bench = exercise(conn, "Bench Press", primary=("chest",), secondary=("triceps",))
    press = exercise(conn, "Overhead Press", primary=("shoulders",), secondary=("triceps",))
    squat = exercise(conn, "Goblet Squat", primary=("quadriceps",), secondary=("glutes",))
    rdl = exercise(conn, "Romanian Deadlift", primary=("hamstrings",), secondary=("glutes", "lower back"))
    calf = exercise(conn, "Standing Calf Raise", "machine", primary=("calves",))

    def slot(card_line: int, exercise_id: int, sets: int, lo: int, hi: int) -> ProposedLine:
        return line("slot_create", {"card_id": {"line": card_line}, "exercise_id": exercise_id,
                                    "target_sets": sets, "rep_lo": lo, "rep_hi": hi})

    shown = apply_set(conn, [
        line("program_create", {"area_id": FITNESS, "name": "Upper/Lower"}),
        line("card_create", {"program_id": {"line": 1}, "name": "Upper"}),
        line("card_create", {"program_id": {"line": 1}, "name": "Lower"}),
        slot(2, bench, 3, 8, 12), slot(2, press, 3, 8, 12),
        slot(3, squat, 4, 6, 10), slot(3, rdl, 3, 8, 12), slot(3, calf, 3, 10, 15),
    ])

    assert shown[0] == 'New Program "Upper/Lower" in Fitness.'
    assert shown[1] == 'New Card "Upper" in "Upper/Lower".'
    assert shown[3] == "Upper: + Bench Press 3 × 8–12 (opens at pick-your-weight, calibrates 14 days)."
    assert shown[7] == (
        "Lower: + Standing Calf Raise 3 × 10–15 (opens at pick-your-weight, calibrates 14 days).\n"
        "Coverage: calves 0 → 3 (below MEV → below MEV), chest 0 → 3 (below MEV → below MEV), "
        "glutes 0 → 3.5 (below MEV → below MEV), hamstrings 0 → 3 (below MEV → below MEV), "
        "lower back 0 → 1.5 (unbanded), quadriceps 0 → 4 (below MEV → below MEV), "
        "shoulders 0 → 3 (below MEV → below MEV), triceps 0 → 3 (below MEV → below MEV)."
    )
    assert all("Coverage" not in text for text in shown[:7])

    program = conn.execute("SELECT id FROM program_live WHERE name = 'Upper/Lower'").fetchone()["id"]
    cards = live_cards_for_program(conn, program)
    assert [card["name"] for card in cards] == ["Upper", "Lower"]
    slots = [s for card in cards for s in live_slots_for_card(conn, card["id"])]
    assert [s["exercise_id"] for s in slots] == [bench, press, squat, rdl, calf]
    assert {s["load"] for s in slots} == {0}


def test_one_coverage_impact_per_touched_program(conn, gym):
    other = create_program(conn, FITNESS, "Home", today=date(2026, 11, 1))
    home_card = create_card(conn, other, "Home day")
    shown = apply_set(conn, [
        line("slot_edit", {"slot_id": gym["bench_slot"], "target_sets": 12}),
        line("card_create", {"program_id": other, "name": "Extra"}),
        line("slot_create", {"card_id": home_card, "exercise_id": gym["extension"],
                             "target_sets": 3, "rep_lo": 10, "rep_hi": 15}),
    ])
    assert shown[0] == (
        "Bench Press: 9 → 12 sets.\n"
        "Coverage: chest 9 → 12 (below MEV → in band), triceps 4.5 → 6 (below MEV → below MEV)."
    )
    assert "Coverage" not in shown[1]
    assert shown[2].endswith("\nCoverage: quadriceps 0 → 3 (below MEV → below MEV).")


def test_slot_create_writes_load_zero(conn, gym):
    calf = exercise(conn, "Standing Calf Raise", "machine", primary=("calves",))
    apply_set(conn, [line("slot_create", {"card_id": gym["card"], "exercise_id": calf,
                                          "target_sets": 3, "rep_lo": 10, "rep_hi": 15})])
    row = conn.execute("SELECT * FROM slot_live WHERE exercise_id = ?", (calf,)).fetchone()
    assert (row["load"], row["target_sets"], row["rep_lo"], row["rep_hi"]) == (0, 3, 10, 15)
    assert next_prescription(conn, row)["load"] == 0


@pytest.mark.parametrize("kind, payload", [
    ("slot_create", {"card_id": 1, "exercise_id": 1, "target_sets": 3, "rep_lo": 8, "rep_hi": 12,
                     "load": 1350}),
    ("slot_edit", {"slot_id": 1, "load": 1400}),
    ("program_create", {"area_id": FITNESS, "name": "Gym", "load": 0}),
    ("card_edit", {"card_id": 1, "name": "Push", "load": 0}),
])
def test_a_load_key_anywhere_is_refused(conn, gym, kind, payload):
    refused = refusal(conn, [line(kind, payload)])
    assert refused.position == 1
    assert "loads come from the training log" in refused.message
    assert get_slot(conn, gym["bench_slot"])["load"] == 1350


def test_slot_edit_leaves_load_unchanged_unless_the_exercise_changes(conn, gym):
    shown = apply_set(conn, [line("slot_edit", {"slot_id": gym["bench_slot"], "rep_lo": 6, "rep_hi": 10,
                                                "increment": 25})])
    assert shown[0].startswith("Bench Press: 8–12 → 6–10 reps; jump 5 lb → 2.5 lb.")
    slot = get_slot(conn, gym["bench_slot"])
    assert (slot["load"], slot["rep_lo"], slot["rep_hi"], slot["increment"]) == (1350, 6, 10, 25)


def test_a_swap_opens_at_load_zero(conn, gym):
    press = exercise(conn, "Dumbbell Press", primary=("chest",))
    shown = apply_set(conn, [line("slot_edit", {"slot_id": gym["bench_slot"], "exercise_id": press})])
    assert shown[0].startswith("Bench Press → Dumbbell Press (opens at pick-your-weight).")
    slot = get_slot(conn, gym["bench_slot"])
    assert (slot["exercise_id"], slot["load"], slot["increment"]) == (press, 0, None)
    assert next_prescription(conn, slot)["load"] == 0


def test_a_new_slot_for_an_exercise_logged_here_settles_in_its_first_session(conn, gym):
    session = open_session(conn, gym["program"], date(2026, 11, 2), source=Source.SCRIPT)
    first = session_detail(conn, session)["exercises"][0]["prescribed_set"]
    log_set(conn, session, first["id"], 10, 1350, source=Source.SCRIPT)
    finish_session(conn, session, today=date(2026, 11, 2))
    second = create_card(conn, gym["program"], "Pull day")
    create_slot(conn, second, gym["extension"], 1, 8, 12, 500)

    shown = apply_set(conn, [line("slot_create", {"card_id": second, "exercise_id": gym["bench"],
                                                  "target_sets": 3, "rep_lo": 8, "rep_hi": 12})])
    assert shown[0].startswith(
        "Pull day: + Bench Press 3 × 8–12 (opens at pick-your-weight; its first Session settles the weight)."
    )


def test_an_exercise_you_cannot_do_here_warns_but_is_not_refused(conn, gym):
    barbell = exercise(conn, "Barbell Squat", "barbell", primary=("quadriceps",))
    sissy = exercise(conn, "Sissy Squat", "body only", primary=("quadriceps",))
    mark_unavailable(conn, sissy, today=TODAY)
    shown = apply_set(conn, [
        line("slot_create", {"card_id": gym["card"], "exercise_id": barbell,
                             "target_sets": 3, "rep_lo": 5, "rep_hi": 8}),
        line("slot_edit", {"slot_id": gym["extension_slot"], "exercise_id": sissy}),
    ])
    assert "⚠️ needs barbell, which you have not marked available." in shown[0]
    assert "⚠️ you marked Sissy Squat unavailable." in shown[1]
    other = create_card(conn, gym["program"], "Leg day")
    set_available(conn, "barbell", True)
    set_id = propose_change_set(conn, "again", [line("slot_create", {
        "card_id": other, "exercise_id": barbell, "target_sets": 3, "rep_lo": 5, "rep_hi": 8})], TODAY)
    assert "⚠️" not in get_change_set(conn, set_id).lines[0].shown_impact


def test_card_and_slot_kinds_apply(conn, gym):
    pull = create_card(conn, gym["program"], "Pull day")
    create_slot(conn, pull, gym["extension"], 2, 10, 15, 900)
    shown = apply_set(conn, [
        line("card_edit", {"card_id": gym["card"], "name": "Push"}),
        line("card_reorder", {"program_id": gym["program"], "card_ids": [pull, gym["card"]]}),
        line("slot_reorder", {"card_id": gym["card"], "slot_ids": [gym["extension_slot"], gym["bench_slot"]]}),
        line("slot_retire", {"slot_id": gym["extension_slot"]}),
        line("card_retire", {"card_id": pull}),
    ])
    assert shown[0] == 'Card "Push day" → "Push".'
    assert shown[1] == "Card order: Pull day → Push."
    assert shown[2] == "Push order: Leg Extension → Bench Press."
    assert shown[3].startswith("Push: − Leg Extension.")
    assert shown[4].startswith('− Card "Pull day" (1 Slot).')
    assert [c["id"] for c in live_cards_for_program(conn, gym["program"])] == [gym["card"]]
    assert [s["id"] for s in live_slots_for_card(conn, gym["card"])] == [gym["bench_slot"]]


def test_program_kinds_apply(conn, gym):
    shown = apply_set(conn, [
        line("program_edit", {"program_id": gym["program"], "name": "Strength", "active": False}),
        line("program_retire", {"program_id": gym["program"]}),
    ])
    assert shown[0] == 'Program "Gym": name Gym → Strength; active yes → no from 2026-12-07.'
    assert shown[1].startswith('Retires Program "Strength"; past Sessions keep what they froze.')
    program = get_program(conn, gym["program"])
    assert (program["name"], program["active"]) == ("Strength", 0)
    assert program["deleted_at"] is not None


def test_a_program_line_citing_a_standing_fact_is_refused(conn, gym):
    fact = add_fact(conn, "likes calves", "I want bigger calves", TODAY, None)
    refused = refusal(conn, [line("card_edit", {"card_id": gym["card"], "name": "Push"},
                                  "standing_fact", reason_fact_id=fact)])
    assert refused.message == "a Program line is your choice: reason_source must be 'chat' or 'log'"


def test_a_program_line_from_the_log_is_accepted(conn, gym):
    shown = apply_set(conn, [line("card_edit", {"card_id": gym["card"], "name": "Push"}, "log")])
    assert shown == ['Card "Push day" → "Push".\nCoverage: unchanged.']
