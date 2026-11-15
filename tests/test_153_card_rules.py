"""Ticket 153 D5/D6: one live Slot per exercise per Card, and never an empty
Card, refused in `core.training.slots` itself so every writer gets them."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.sessions import open_session, program_has_open_session
from core.training.slot_rules import SlotConflict
from core.training.slots import create_slot, delete_slot, edit_slot, get_slot_or_raise


def _exercise(conn: sqlite3.Connection, slug: str) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, 'barbell', 'beginner', '[]', '[]')",
        (slug, slug.title()),
    )
    conn.commit()
    return cursor.lastrowid


@pytest.fixture
def gym(conn: sqlite3.Connection) -> dict:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "Full Body", today=date(2026, 1, 1))
    a = create_card(conn, program, "Card A")
    b = create_card(conn, program, "Card B")
    squat, curl, row = (_exercise(conn, s) for s in ("squat", "curl", "row"))
    return {
        "program": program, "a": a, "b": b, "squat": squat, "curl": curl, "row": row,
        "a_squat": create_slot(conn, a, squat, 3, 8, 10, 1000),
        "a_curl": create_slot(conn, a, curl, 2, 12, 15, 250),
    }


def _live(conn: sqlite3.Connection, card_id: int) -> list[tuple[int, int]]:
    return [
        (r["id"], r["exercise_id"])
        for r in conn.execute("SELECT * FROM slot_live WHERE card_id = ? ORDER BY id", (card_id,))
    ]


class TestOneLiveSlotPerExercise:
    def test_create_refuses_an_exercise_the_card_already_has(self, conn, gym):
        before = _live(conn, gym["a"])
        with pytest.raises(SlotConflict, match="already"):
            create_slot(conn, gym["a"], gym["squat"], 2, 8, 10, 0)
        assert _live(conn, gym["a"]) == before

    def test_create_allows_it_on_another_card(self, conn, gym):
        slot_id = create_slot(conn, gym["b"], gym["squat"], 2, 8, 10, 0)
        assert get_slot_or_raise(conn, slot_id)["card_id"] == gym["b"]

    def test_create_allows_it_once_the_old_slot_is_removed(self, conn, gym):
        delete_slot(conn, gym["a_squat"])
        slot_id = create_slot(conn, gym["a"], gym["squat"], 2, 8, 10, 0)
        assert get_slot_or_raise(conn, slot_id)["deleted_at"] is None

    def test_edit_refuses_an_exercise_another_slot_on_the_card_has(self, conn, gym):
        with pytest.raises(SlotConflict, match="already"):
            edit_slot(conn, gym["a_curl"], exercise_id=gym["squat"])
        assert get_slot_or_raise(conn, gym["a_curl"])["exercise_id"] == gym["curl"]

    def test_edit_naming_its_own_exercise_is_not_a_second_slot(self, conn, gym):
        edit_slot(conn, gym["a_curl"], exercise_id=gym["curl"], rep_lo=10, rep_hi=12)
        assert get_slot_or_raise(conn, gym["a_curl"])["rep_lo"] == 10

    def test_edit_to_a_new_exercise_still_works(self, conn, gym):
        edit_slot(conn, gym["a_curl"], exercise_id=gym["row"])
        assert get_slot_or_raise(conn, gym["a_curl"])["exercise_id"] == gym["row"]

    def test_the_conflict_is_a_value_error_for_older_callers(self):
        assert issubclass(SlotConflict, ValueError)


class TestNeverAnEmptyCard:
    def test_removing_the_last_live_slot_is_refused(self, conn, gym):
        delete_slot(conn, gym["a_curl"])
        with pytest.raises(SlotConflict, match="last"):
            delete_slot(conn, gym["a_squat"])
        assert get_slot_or_raise(conn, gym["a_squat"])["deleted_at"] is None

    def test_removing_one_of_two_is_a_soft_delete(self, conn, gym):
        delete_slot(conn, gym["a_curl"])
        assert get_slot_or_raise(conn, gym["a_curl"])["deleted_at"] is not None
        assert _live(conn, gym["a"]) == [(gym["a_squat"], gym["squat"])]

    def test_another_cards_slots_do_not_count(self, conn, gym):
        create_slot(conn, gym["b"], gym["row"], 2, 8, 10, 0)
        delete_slot(conn, gym["a_curl"])
        with pytest.raises(SlotConflict):
            delete_slot(conn, gym["a_squat"])


class TestProgramHasOpenSession:
    def test_false_until_one_opens(self, conn, gym):
        assert program_has_open_session(conn, gym["program"]) is False
        open_session(conn, gym["program"], date(2026, 1, 5), source=Source.SCRIPT)
        assert program_has_open_session(conn, gym["program"]) is True

    def test_another_programs_session_does_not_count(self, conn, gym):
        open_session(conn, gym["program"], date(2026, 1, 5), source=Source.SCRIPT)
        area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
        other = create_program(conn, area, "Other", today=date(2026, 1, 1))
        assert program_has_open_session(conn, other) is False
