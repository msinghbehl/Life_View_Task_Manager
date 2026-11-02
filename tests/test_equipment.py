"""`core.training.equipment` -- the inventory table and its exercise filter
(ticket 112a; migration `0032_equipment_inventory.sql`)."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.training.equipment import (
    DEFAULT_AVAILABLE,
    available_equipment,
    available_exercises,
    filter_available,
    is_available,
    list_inventory,
    set_available,
)
from core.training.exercises import EQUIPMENT
from core.habits import ScheduleKind, create_habit
from core.training.programs import create_program
from core.training.sessions import open_session
from core.training.slots import create_slot
from core.sources import Source


def _make_exercise(conn: sqlite3.Connection, slug: str, equipment: str | None) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    conn.commit()
    return cursor.lastrowid


class TestDefaults:
    def test_migration_seeds_all_twelve_classes(self, conn: sqlite3.Connection):
        rows = list_inventory(conn)
        assert {r["equipment"] for r in rows} == set(EQUIPMENT)
        assert len(rows) == 12

    def test_barbell_is_off_by_default(self, conn: sqlite3.Connection):
        assert is_available(conn, "barbell") is False

    def test_apartment_gym_defaults_match_declared_constant(self, conn: sqlite3.Connection):
        assert available_equipment(conn) == DEFAULT_AVAILABLE

    def test_dumbbell_machine_cable_body_only_other_kettlebells_are_on(
        self, conn: sqlite3.Connection
    ):
        for equipment in ("dumbbell", "machine", "cable", "body only", "other", "kettlebells"):
            assert is_available(conn, equipment) is True


class TestToggle:
    def test_turning_barbell_on_changes_the_available_set(self, conn: sqlite3.Connection):
        before = available_equipment(conn)
        set_available(conn, "barbell", True)
        after = available_equipment(conn)
        assert "barbell" not in before
        assert "barbell" in after

    def test_toggling_to_the_same_value_is_refused(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="already marked"):
            set_available(conn, "dumbbell", True)

    def test_unknown_equipment_is_refused(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="is not one of"):
            set_available(conn, "resistance_laser", True)


class TestFilterAvailable:
    def test_barbell_exercise_excluded_until_turned_on(self, conn: sqlite3.Connection):
        barbell_squat = _make_exercise(conn, "Barbell_Back_Squat", "barbell")
        dumbbell_squat = _make_exercise(conn, "Dumbbell_Squat", "dumbbell")
        rows = conn.execute(
            "SELECT * FROM exercise_live WHERE id IN (?, ?)", (barbell_squat, dumbbell_squat)
        ).fetchall()

        before = {r["id"] for r in filter_available(conn, rows)}
        assert before == {dumbbell_squat}

        set_available(conn, "barbell", True)
        after = {r["id"] for r in filter_available(conn, rows)}
        assert after == {barbell_squat, dumbbell_squat}

    def test_null_equipment_always_passes(self, conn: sqlite3.Connection):
        bodyweight = _make_exercise(conn, "Plank_Test", None)
        rows = conn.execute("SELECT * FROM exercise_live WHERE id = ?", (bodyweight,)).fetchall()
        assert {r["id"] for r in filter_available(conn, rows)} == {bodyweight}

    def test_available_exercises_composes_list_and_filter(self, conn: sqlite3.Connection):
        _make_exercise(conn, "Barbell_Row_Test", "barbell")
        dumbbell_row = _make_exercise(conn, "Dumbbell_Row_Test", "dumbbell")
        visible = {r["id"] for r in available_exercises(conn)}
        assert dumbbell_row in visible
        barbell_id = conn.execute(
            "SELECT id FROM exercise WHERE slug = 'Barbell_Row_Test'"
        ).fetchone()["id"]
        assert barbell_id not in visible


class TestUnavailableNeverTouchesFrozenHistory:
    def test_marking_equipment_unavailable_leaves_prescribed_set_untouched(
        self, conn: sqlite3.Connection
    ):
        """A Session already froze its own `prescribed_set` row naming a
        dumbbell exercise (migration `0030`'s freeze). Marking `dumbbell`
        unavailable afterward must not retroactively change, hide or
        delete what that row names -- ticket 112's test 7."""
        exercise_id = _make_exercise(conn, "Dumbbell_Bench_Test", "dumbbell")
        area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
        habit_id = create_habit(
            conn, area_id, "Gym Test", ScheduleKind.N_PER_WEEK, date(2025, 1, 1), n_per_week=3
        )
        program_id = create_program(conn, area_id, "Test Program", today=date(2025, 1, 1), habit_id=habit_id)
        from core.training.programs import create_card

        card_id = create_card(conn, program_id, "Card A")
        create_slot(conn, card_id, exercise_id, 3, 8, 10, load=0)

        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        prescribed_before = conn.execute(
            "SELECT exercise_id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchall()
        assert [r["exercise_id"] for r in prescribed_before] == [exercise_id]

        set_available(conn, "dumbbell", False)

        prescribed_after = conn.execute(
            "SELECT exercise_id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchall()
        assert [r["exercise_id"] for r in prescribed_after] == [exercise_id]
