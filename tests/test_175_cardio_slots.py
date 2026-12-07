"""Ticket 175 D5/D6: cardio Slot writers, the seed rule, the strength Slot a
Card keeps, and `open_session` freezing cardio Slots onto `prescribed_bout`."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source
from core.training.cardio_slots import (
    create_cardio_slot,
    delete_cardio_slot,
    edit_cardio_slot,
    live_cardio_slots_for_card,
    reorder_cardio_slots,
)
from core.training.programs import create_card, create_program
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot, delete_slot

DAY = date(2026, 3, 2)


def _exercise(conn: sqlite3.Connection, slug: str, kind: str = "cardio") -> int:
    eid = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, kind) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.title(), kind),
    ).lastrowid
    conn.commit()
    return eid


@pytest.fixture
def card(conn: sqlite3.Connection) -> tuple[int, int]:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "P", today=date(2020, 1, 1))
    card_id = create_card(conn, program, "A")
    create_slot(conn, card_id, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
    return program, card_id


def _slot(conn, slot_id):
    return conn.execute("SELECT * FROM cardio_slot WHERE id = ?", (slot_id,)).fetchone()


def _seed(conn, slot_id):
    return _slot(conn, slot_id)["seeded_after_session_id"]


class TestCreate:
    def test_writes_the_slot_at_the_next_cardio_position(self, conn, card):
        _, card_id = card
        a = create_cardio_slot(conn, card_id, _exercise(conn, "run"), 25, 35, 2)
        b = create_cardio_slot(
            conn, card_id, _exercise(conn, "row"), 10, 10, 4, increment=0, notes="4x4"
        )
        assert [r["id"] for r in live_cardio_slots_for_card(conn, card_id)] == [a, b]
        row = _slot(conn, b)
        assert (row["position"], row["min_lo"], row["min_hi"], row["zone"]) == (1, 10, 10, 4)
        assert (row["increment"], row["notes"]) == (0, "4x4")
        assert _slot(conn, a)["increment"] is None

    def test_refuses_a_strength_exercise(self, conn, card):
        _, card_id = card
        with pytest.raises(ValueError, match="is strength; it goes in a strength Slot"):
            create_cardio_slot(conn, card_id, _exercise(conn, "squat", "strength"), 5, 10, 2)

    @pytest.mark.parametrize(
        "lo, hi, zone, inc",
        [(0, 10, 2, None), (10, 5, 2, None), (5, 10, 6, None), (5, 10, 0, None),
         (5, 10, 2, -5), (5.0, 10, 2, None), (True, 10, 2, None), (5, 10, 2, 2.5)],
    )
    def test_refuses_bad_values(self, conn, card, lo, hi, zone, inc):
        _, card_id = card
        with pytest.raises(ValueError):
            create_cardio_slot(conn, card_id, _exercise(conn, "run"), lo, hi, zone, increment=inc)

    def test_refuses_a_second_live_slot_of_one_exercise(self, conn, card):
        _, card_id = card
        run = _exercise(conn, "run")
        create_cardio_slot(conn, card_id, run, 5, 10, 2)
        with pytest.raises(ValueError, match="already has"):
            create_cardio_slot(conn, card_id, run, 5, 10, 2)


class TestEditAndTheSeed:
    def _opened_and_finished(self, conn, program):
        session = open_session(conn, program, DAY, source=Source.SCRIPT)
        finish_session(conn, session, today=DAY)
        return session

    @pytest.mark.parametrize(
        "change", [{"min_lo": 20}, {"min_hi": 40}, {"zone": 3}, {"exercise_id": "new"}]
    )
    def test_a_prescription_edit_reseeds(self, conn, card, change):
        program, card_id = card
        slot = create_cardio_slot(conn, card_id, _exercise(conn, "run"), 25, 35, 2)
        assert _seed(conn, slot) == 0
        session = self._opened_and_finished(conn, program)
        if change.get("exercise_id") == "new":
            change = {"exercise_id": _exercise(conn, "bike")}
        edit_cardio_slot(conn, slot, **change)
        assert _seed(conn, slot) == session
        for key, value in change.items():
            assert _slot(conn, slot)[key] == value

    @pytest.mark.parametrize("change", [{"increment": 0}, {"notes": "easy"}])
    def test_an_increment_or_notes_edit_does_not_reseed(self, conn, card, change):
        program, card_id = card
        slot = create_cardio_slot(conn, card_id, _exercise(conn, "run"), 25, 35, 2)
        self._opened_and_finished(conn, program)
        edit_cardio_slot(conn, slot, **change)
        assert _seed(conn, slot) == 0
        for key, value in change.items():
            assert _slot(conn, slot)[key] == value

    def test_clearing_increment_and_notes_is_an_edit(self, conn, card):
        _, card_id = card
        slot = create_cardio_slot(
            conn, card_id, _exercise(conn, "run"), 25, 35, 2, increment=0, notes="x"
        )
        edit_cardio_slot(conn, slot, increment=None, notes=None)
        assert (_slot(conn, slot)["increment"], _slot(conn, slot)["notes"]) == (None, None)

    @pytest.mark.parametrize("change", [{}, {"min_lo": 25}, {"zone": 2}, {"increment": None}])
    def test_a_no_op_edit_is_refused(self, conn, card, change):
        _, card_id = card
        slot = create_cardio_slot(conn, card_id, _exercise(conn, "run"), 25, 35, 2)
        with pytest.raises(ValueError, match="change"):
            edit_cardio_slot(conn, slot, **change)

    def test_edit_refuses_a_strength_exercise_and_a_crossed_range(self, conn, card):
        _, card_id = card
        slot = create_cardio_slot(conn, card_id, _exercise(conn, "run"), 25, 35, 2)
        with pytest.raises(ValueError, match="is strength"):
            edit_cardio_slot(conn, slot, exercise_id=_exercise(conn, "squat", "strength"))
        with pytest.raises(ValueError):
            edit_cardio_slot(conn, slot, min_lo=40)


class TestDeleteAndReorder:
    def test_delete_is_soft_and_reorder_rewrites_positions(self, conn, card):
        _, card_id = card
        a = create_cardio_slot(conn, card_id, _exercise(conn, "run"), 5, 10, 2)
        b = create_cardio_slot(conn, card_id, _exercise(conn, "row"), 5, 10, 2)
        reorder_cardio_slots(conn, card_id, [b, a])
        assert [r["id"] for r in live_cardio_slots_for_card(conn, card_id)] == [b, a]
        with pytest.raises(ValueError):
            reorder_cardio_slots(conn, card_id, [a])
        delete_cardio_slot(conn, a)
        assert _slot(conn, a)["deleted_at"] is not None
        assert [r["id"] for r in live_cardio_slots_for_card(conn, card_id)] == [b]
        with pytest.raises(ValueError):
            delete_cardio_slot(conn, a)

    def test_deleting_the_last_cardio_slot_is_allowed(self, conn, card):
        _, card_id = card
        slot = create_cardio_slot(conn, card_id, _exercise(conn, "run"), 5, 10, 2)
        delete_cardio_slot(conn, slot)

    def test_a_card_keeps_its_last_strength_slot_even_with_cardio(self, conn, card):
        program, card_id = card
        create_cardio_slot(conn, card_id, _exercise(conn, "run"), 5, 10, 2)
        strength = conn.execute(
            "SELECT id FROM slot_live WHERE card_id = ?", (card_id,)
        ).fetchone()["id"]
        with pytest.raises(ValueError, match="last one"):
            delete_slot(conn, strength)
        assert open_session(conn, program, DAY, source=Source.SCRIPT) > 0


class TestOpenSessionFreezesCardio:
    def test_open_session_writes_prescribed_bouts(self, conn, card):
        program, card_id = card
        run = _exercise(conn, "run")
        row = _exercise(conn, "row")
        create_cardio_slot(conn, card_id, run, 25, 35, 2, notes="easy")
        create_cardio_slot(conn, card_id, row, 10, 12, 4)
        session = open_session(conn, program, DAY, source=Source.SCRIPT)
        bouts = conn.execute(
            "SELECT exercise_id, position, min_lo, min_hi, zone, notes FROM prescribed_bout "
            "WHERE session_id = ? ORDER BY position",
            (session,),
        ).fetchall()
        assert [tuple(b) for b in bouts] == [
            (run, 0, 25, 35, 2, "easy"),
            (row, 1, 10, 12, 4, None),
        ]

    def test_a_later_slot_edit_never_reaches_the_frozen_copy(self, conn, card):
        program, card_id = card
        slot = create_cardio_slot(conn, card_id, _exercise(conn, "run"), 25, 35, 2)
        session = open_session(conn, program, DAY, source=Source.SCRIPT)
        edit_cardio_slot(conn, slot, min_lo=30)
        delete_cardio_slot(conn, slot)
        assert conn.execute(
            "SELECT min_lo FROM prescribed_bout WHERE session_id = ?", (session,)
        ).fetchone()[0] == 25

    def test_void_session_keeps_the_frozen_bouts(self, conn, card):
        program, card_id = card
        create_cardio_slot(conn, card_id, _exercise(conn, "run"), 25, 35, 2)
        session = open_session(conn, program, DAY, source=Source.SCRIPT)
        void_session(conn, session, today=DAY)
        assert conn.execute(
            "SELECT COUNT(*) FROM prescribed_bout WHERE session_id = ?", (session,)
        ).fetchone()[0] == 1
