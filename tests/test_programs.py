"""Program / Card / Slot CRUD, reorder and soft-delete (ticket 107b) --
`core.training.programs`/`core.training.slots`. The template is freely mutable; the freeze
tests proving that mutability can't reach a past Session live in
`tests/test_sessions.py`. `program.active`'s Version side-table
(migration `0031`, H3) has its own dedicated test file,
`tests/test_program_active.py`."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.habits import ScheduleKind, create_habit
from core.training.programs import (
    create_card,
    create_program,
    delete_card,
    delete_program,
    edit_card,
    edit_program,
    get_card,
    get_program,
    live_cards_for_program,
    reorder_cards,
)
from core.training.slots import (
    create_slot,
    delete_slot,
    edit_slot,
    get_slot,
    live_slots_for_card,
    reorder_slots,
)

# Establishment date for test Programs: deliberately earlier than every
# date any test in this file uses, so `resolve_active_as_of` always finds a
# version in force. Tests that care about establishment pass their own.
_ESTABLISHED = date(2020, 1, 1)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_habit(conn: sqlite3.Connection, name: str = "Gym") -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.N_PER_WEEK, date(2026, 1, 1), n_per_week=3
    )


def _make_exercise(conn: sqlite3.Connection, slug: str = "bench_press") -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title()),
    )
    conn.commit()
    return cursor.lastrowid


class TestProgramCrud:
    def test_create_program(self, conn: sqlite3.Connection, today=_ESTABLISHED):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        row = get_program(conn, program_id)
        assert row["name"] == "PPL"
        assert row["active"] == 1
        assert row["deleted_at"] is None

    def test_create_program_rejects_empty_name(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_program(conn, _area_id(conn), "   ", today=_ESTABLISHED)

    def test_create_program_validates_area(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_program(conn, 999_999, "PPL", today=_ESTABLISHED)

    def test_edit_program_updates_only_supplied_fields(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        edit_program(conn, program_id, name="Upper/Lower")
        row = get_program(conn, program_id)
        assert row["name"] == "Upper/Lower"
        assert row["active"] == 1

        edit_program(conn, program_id, active=False, today=date(2026, 1, 10))
        row = get_program(conn, program_id)
        assert row["active"] == 0
        assert row["name"] == "Upper/Lower"  # untouched

    def test_delete_program_is_soft(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        delete_program(conn, program_id)
        row = get_program(conn, program_id)
        assert row["deleted_at"] is not None

    def test_delete_already_deleted_program_raises(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        delete_program(conn, program_id)
        with pytest.raises(ValueError):
            delete_program(conn, program_id)

    def test_create_program_active_false_is_honoured(self, conn: sqlite3.Connection):
        """M8: `create_program(active=False, today=_ESTABLISHED)` was never asserted anywhere
        -- a mutation that ignored the `active` argument and always
        inserted 1 would have survived the whole suite."""
        program_id = create_program(conn, _area_id(conn), "PPL", active=False, today=_ESTABLISHED)
        row = get_program(conn, program_id)
        assert row["active"] == 0

    def test_edit_program_updates_area_id(self, conn: sqlite3.Connection):
        """M8: `edit_program(area_id=...)` had no test at all."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        other_area = _area_id(conn, "Financial")
        edit_program(conn, program_id, area_id=other_area)
        assert get_program(conn, program_id)["area_id"] == other_area

    def test_edit_program_updates_habit_id(self, conn: sqlite3.Connection):
        """M8: `edit_program(habit_id=...)` had no test at all."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        habit_id = _make_habit(conn)
        edit_program(conn, program_id, habit_id=habit_id)
        assert get_program(conn, program_id)["habit_id"] == habit_id

    def test_edit_program_can_clear_habit_id_back_to_none(self, conn: sqlite3.Connection):
        """L2: `habit_id=None` must be distinguishable from "not
        supplied" -- a sentinel default, not `None`, makes that possible."""
        habit_id = _make_habit(conn)
        program_id = create_program(conn, _area_id(conn), "PPL", habit_id=habit_id, today=_ESTABLISHED)
        assert get_program(conn, program_id)["habit_id"] == habit_id

        edit_program(conn, program_id, habit_id=None)
        assert get_program(conn, program_id)["habit_id"] is None

    def test_edit_program_with_no_fields_raises(self, conn: sqlite3.Connection):
        """M10: a write that changes nothing must never answer ok."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        with pytest.raises(ValueError):
            edit_program(conn, program_id)

    def test_edit_program_active_without_today_raises(self, conn: sqlite3.Connection):
        """H3: editing `active` is now a Supersede of
        `program_active_version`, which needs an explicit `today` --
        never the wall clock."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        with pytest.raises(ValueError):
            edit_program(conn, program_id, active=False)


class TestCardCrud:
    def test_create_card_appends_position_by_default(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_a = create_card(conn, program_id, "Push")
        card_b = create_card(conn, program_id, "Pull")
        cards = live_cards_for_program(conn, program_id)
        assert [c["id"] for c in cards] == [card_a, card_b]
        assert [c["position"] for c in cards] == [0, 1]

    def test_edit_card_name(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        edit_card(conn, card_id, name="Push Day")
        assert get_card(conn, card_id)["name"] == "Push Day"

    def test_edit_card_with_no_fields_raises(self, conn: sqlite3.Connection):
        """M10: a write that changes nothing must never answer ok."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        with pytest.raises(ValueError):
            edit_card(conn, card_id)

    def test_create_card_rejects_a_deleted_program(self, conn: sqlite3.Connection):
        """M8: `create_card`'s live-Program guard had no test."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        delete_program(conn, program_id)
        with pytest.raises(ValueError):
            create_card(conn, program_id, "Push")

    def test_create_card_rejects_a_float_position(self, conn: sqlite3.Connection):
        """M9: `position` must be an int, never a float."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        with pytest.raises(ValueError):
            create_card(conn, program_id, "Push", position=2.5)  # type: ignore[arg-type]

    def test_create_card_default_position_ignores_soft_deleted_siblings(
        self, conn: sqlite3.Connection
    ):
        """M8: the default-position calculation must count only LIVE
        Cards -- if it counted a soft-deleted one too, a new Card would
        never reuse the gap it left behind."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_a = create_card(conn, program_id, "A")
        card_b = create_card(conn, program_id, "B")
        assert get_card(conn, card_b)["position"] == 1
        delete_card(conn, card_b)

        card_c = create_card(conn, program_id, "C")
        assert get_card(conn, card_c)["position"] == 1  # reuses the gap, not 2
        assert get_card(conn, card_a)["position"] == 0  # untouched

    def test_delete_card_is_soft_and_vanishes_from_live_listing(
        self, conn: sqlite3.Connection
    ):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        delete_card(conn, card_id)
        assert get_card(conn, card_id)["deleted_at"] is not None
        assert live_cards_for_program(conn, program_id) == []

    def test_reorder_cards(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_a = create_card(conn, program_id, "A")
        card_b = create_card(conn, program_id, "B")
        card_c = create_card(conn, program_id, "C")
        reorder_cards(conn, program_id, [card_c, card_a, card_b])
        cards = live_cards_for_program(conn, program_id)
        assert [c["id"] for c in cards] == [card_c, card_a, card_b]

    def test_reorder_cards_rejects_a_partial_set(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_a = create_card(conn, program_id, "A")
        create_card(conn, program_id, "B")
        with pytest.raises(ValueError):
            reorder_cards(conn, program_id, [card_a])


class TestSlotCrud:
    def test_create_slot_appends_position_by_default(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_a = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        slot_b = create_slot(conn, card_id, _make_exercise(conn, "row"), 4, 6, 10, 225)
        slots = live_slots_for_card(conn, card_id)
        assert [s["id"] for s in slots] == [slot_a, slot_b]
        assert [s["position"] for s in slots] == [0, 1]

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"target_sets": 0},
            {"rep_lo": 0},
            {"rep_hi": 5, "rep_lo": 10},
            {"load": -1},
        ],
    )
    def test_create_slot_rejects_bad_prescriptions(
        self, conn: sqlite3.Connection, kwargs: dict
    ):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        base = {"target_sets": 3, "rep_lo": 8, "rep_hi": 12, "load": 135}
        base.update(kwargs)
        with pytest.raises(ValueError):
            create_slot(conn, card_id, exercise_id, **base)

    def test_create_slot_rejects_a_deleted_card(self, conn: sqlite3.Connection):
        """M8: `create_slot`'s live-Card guard had no test."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        delete_card(conn, card_id)
        with pytest.raises(ValueError):
            create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)

    def test_create_slot_rejects_a_float_position(self, conn: sqlite3.Connection):
        """M9: `position` must be an int, never a float, here too."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        with pytest.raises(ValueError):
            create_slot(conn, card_id, exercise_id, 3, 8, 12, 135, position=2.5)  # type: ignore[arg-type]

    def test_create_slot_default_position_ignores_soft_deleted_siblings(
        self, conn: sqlite3.Connection
    ):
        """M8: mirrors the Card-level test above for Slot's own default
        position calculation."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_a = create_slot(conn, card_id, exercise_id, 3, 8, 12, 100)
        slot_b = create_slot(conn, card_id, _make_exercise(conn, "row"), 3, 8, 12, 100)
        assert get_slot(conn, slot_b)["position"] == 1
        delete_slot(conn, slot_b)

        slot_c = create_slot(conn, card_id, _make_exercise(conn, "curl"), 3, 8, 12, 100)
        assert get_slot(conn, slot_c)["position"] == 1  # reuses the gap, not 2
        assert get_slot(conn, slot_a)["position"] == 0  # untouched

    def test_reorder_slots_rejects_a_deleted_card(self, conn: sqlite3.Connection):
        """M8: `reorder_slots`' live-Card guard had no test."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        delete_card(conn, card_id)
        with pytest.raises(ValueError):
            reorder_slots(conn, card_id, [slot_id])

    def test_create_slot_rejects_a_deleted_exercise(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        conn.execute(
            "UPDATE exercise SET deleted_at = '2026-01-01T00:00:00.000000Z' WHERE id = ?",
            (exercise_id,),
        )
        conn.commit()
        with pytest.raises(ValueError):
            create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)

    def test_edit_slot_partial_update_keeps_other_fields(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        edit_slot(conn, slot_id, load=225)
        row = get_slot(conn, slot_id)
        assert row["load"] == 225
        assert row["target_sets"] == 3
        assert row["rep_lo"] == 8
        assert row["rep_hi"] == 12

    def test_edit_slot_validates_the_resulting_rep_range(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        # Editing rep_hi alone to below the STORED rep_lo must be caught.
        with pytest.raises(ValueError):
            edit_slot(conn, slot_id, rep_hi=5)

    def test_edit_slot_updates_exercise_id(self, conn: sqlite3.Connection):
        """M8: `edit_slot(exercise_id=...)` had no test."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn, "bench_press")
        other_exercise_id = _make_exercise(conn, "overhead_press")
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        edit_slot(conn, slot_id, exercise_id=other_exercise_id)
        assert get_slot(conn, slot_id)["exercise_id"] == other_exercise_id

    def test_edit_slot_updates_rep_lo(self, conn: sqlite3.Connection):
        """M8: `edit_slot(rep_lo=...)` had no test."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        edit_slot(conn, slot_id, rep_lo=5)
        assert get_slot(conn, slot_id)["rep_lo"] == 5

    def test_edit_slot_updates_rep_hi(self, conn: sqlite3.Connection):
        """M8: `edit_slot(rep_hi=...)` had no test."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        edit_slot(conn, slot_id, rep_hi=15)
        assert get_slot(conn, slot_id)["rep_hi"] == 15

    def test_edit_slot_with_no_fields_raises(self, conn: sqlite3.Connection):
        """M10: a write that changes nothing must never answer ok."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        with pytest.raises(ValueError):
            edit_slot(conn, slot_id)

    def test_delete_slot_is_soft_and_vanishes_from_live_listing(
        self, conn: sqlite3.Connection
    ):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        kept = create_slot(conn, card_id, _make_exercise(conn, "row"), 3, 8, 12, 135)  # 153 D6
        delete_slot(conn, slot_id)
        assert get_slot(conn, slot_id)["deleted_at"] is not None
        assert [s["id"] for s in live_slots_for_card(conn, card_id)] == [kept]

    def test_reorder_slots(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_a = create_slot(conn, card_id, exercise_id, 3, 8, 12, 100)
        slot_b = create_slot(conn, card_id, _make_exercise(conn, "row"), 3, 8, 12, 200)
        reorder_slots(conn, card_id, [slot_b, slot_a])
        slots = live_slots_for_card(conn, card_id)
        assert [s["id"] for s in slots] == [slot_b, slot_a]


class TestSlotIncrement:
    """Ticket 108's follow-up: a per-Slot `increment` override (migration
    `0033_slot_increment.sql`). `core/training/slots.py`'s own guard is exercised
    here, mirroring `_validate_prescription`'s existing float/bool
    coverage in `TestLoadIsNeverAFloat` below."""

    def test_create_slot_default_increment_is_none(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        assert get_slot(conn, slot_id)["increment"] is None

    def test_create_slot_accepts_and_round_trips_increment(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135, increment=25)
        row = get_slot(conn, slot_id)
        assert row["increment"] == 25
        assert isinstance(row["increment"], int)

    def test_create_slot_rejects_a_float_increment(self, conn: sqlite3.Connection):
        """LVTM-0007: 2.5 lb must be sent scaled (25), never 2.5."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        with pytest.raises(ValueError):
            create_slot(conn, card_id, exercise_id, 3, 8, 12, 135, increment=2.5)

    def test_create_slot_rejects_a_boolean_increment(self, conn: sqlite3.Connection):
        """`isinstance(True, int)` is `True` in Python -- a JSON `true`
        must not silently become the int `1`."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        with pytest.raises(ValueError):
            create_slot(conn, card_id, exercise_id, 3, 8, 12, 135, increment=True)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad_increment", [0, -5])
    def test_create_slot_rejects_non_positive_increment(
        self, conn: sqlite3.Connection, bad_increment: int
    ):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        with pytest.raises(ValueError):
            create_slot(conn, card_id, exercise_id, 3, 8, 12, 135, increment=bad_increment)

    def test_edit_slot_sets_increment(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        edit_slot(conn, slot_id, increment=50)
        assert get_slot(conn, slot_id)["increment"] == 50

    def test_edit_slot_increment_alone_counts_as_a_change(self, conn: sqlite3.Connection):
        """M10's refusal (`edit_slot requires at least one field`) must
        not fire when `increment` is the only field supplied -- a plain
        `all(v is None for v in (...))` check over the OTHER fields,
        without also consulting the `increment` sentinel, would wrongly
        refuse this call."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        edit_slot(conn, slot_id, increment=50)  # must not raise
        assert get_slot(conn, slot_id)["increment"] == 50

    def test_edit_slot_clears_increment_to_none(self, conn: sqlite3.Connection):
        """`increment=None` is a LEGAL explicit value (clear the override,
        fall back to the equipment class) -- distinguished from "not
        mentioned" by `core.training.slots.edit_slot`'s own `_UNSET` sentinel
        default, mirroring `core.training.programs.edit_program`'s `habit_id`."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135, increment=50)
        edit_slot(conn, slot_id, increment=None)
        assert get_slot(conn, slot_id)["increment"] is None

    def test_edit_slot_omitting_increment_leaves_it_untouched(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135, increment=50)
        edit_slot(conn, slot_id, load=225)  # increment not mentioned
        assert get_slot(conn, slot_id)["increment"] == 50

    def test_edit_slot_rejects_a_float_increment(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        with pytest.raises(ValueError):
            edit_slot(conn, slot_id, increment=2.5)
        assert get_slot(conn, slot_id)["increment"] is None  # untouched

    def test_edit_slot_rejects_a_boolean_increment(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        with pytest.raises(ValueError):
            edit_slot(conn, slot_id, increment=True)  # type: ignore[arg-type]

    def test_edit_slot_rejects_a_non_positive_increment(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        with pytest.raises(ValueError):
            edit_slot(conn, slot_id, increment=0)


class TestMigration0033DoesNotDisturbExistingSlots:
    """`increment` is a plain `ALTER TABLE ... ADD COLUMN`, nullable, with
    no DEFAULT other than SQL's own implicit NULL -- every Slot that
    existed before this migration (and every Slot seeded afterward with
    no explicit `increment`) must read NULL and behave exactly as before.
    Asserted here against the real seeded Program (`core.training.program_seed`,
    ticket 112a's live 27-Slot "Full Body A/B/C"), on a fresh DB built by
    the ordinary migration runner (`conn` fixture) -- never against the
    real `lifeview.db`. Setup mirrors `tests/test_program_seed.py`'s own
    `seeded_db` fixture: the real vendored Exercise library plus a `Gym`
    Habit are both prerequisites `seed_full_body_program` resolves by name
    before writing anything."""

    def test_all_27_seeded_slots_have_no_increment_override(self, conn: sqlite3.Connection):
        import json
        from pathlib import Path

        from core.training.exercises_import import import_exercises
        from core.habits import ScheduleKind, create_habit
        from core.training.program_seed import seed_full_body_program

        dataset_path = Path(__file__).resolve().parent.parent / "data" / "exercises.json"
        with open(dataset_path) as handle:
            rows = json.load(handle)
        import_exercises(conn, rows)
        create_habit(
            conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK, date(2025, 1, 1), n_per_week=3
        )

        seed_full_body_program(conn, today=_ESTABLISHED)
        slot_rows = conn.execute("SELECT increment FROM slot").fetchall()
        assert len(slot_rows) == 27
        assert all(row["increment"] is None for row in slot_rows)


class TestLoadIsNeverAFloat:
    def test_load_round_trips_as_a_scaled_int_on_slot(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 225)  # 22.5 lb
        row = get_slot(conn, slot_id)
        assert row["load"] == 225
        assert isinstance(row["load"], int)

    @pytest.mark.parametrize("table", ["slot", "prescribed_set", "logged_set"])
    def test_load_column_has_integer_affinity(self, conn: sqlite3.Connection, table: str):
        columns = {r["name"]: r["type"] for r in conn.execute(f"PRAGMA table_info({table})")}
        assert columns["load"].upper() == "INTEGER", (
            f"{table}.load must be declared INTEGER, got {columns['load']!r}"
        )

    def test_create_slot_rejects_a_float_load(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        with pytest.raises(ValueError):
            # A caller that forgot to scale (22.5 instead of 225) must be
            # refused, not silently truncated or stored as REAL.
            create_slot(conn, card_id, exercise_id, 3, 8, 12, 22.5)

    def test_edit_slot_rejects_a_float_load(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        exercise_id = _make_exercise(conn)
        slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        with pytest.raises(ValueError):
            edit_slot(conn, slot_id, load=22.5)
