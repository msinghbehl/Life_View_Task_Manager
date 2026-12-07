"""The Exercise reference library (ticket 107, "The Exercise library"
section only). Covers the ticket's tests 6/7/8 plus the nullable-column
regression the migration's header comment calls out by name, plus the
phase-107a fix-pass regressions (H2-H5, M-a through M-f, L-b, L-d)."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest

from core.training.exercises import (
    EQUIPMENT,
    FORCES,
    LEVELS,
    MECHANICS,
    MUSCLES,
    delete_exercise,
    get_exercise,
    get_exercise_by_slug,
    list_live_exercises,
    muscles_for,
)
from core.training.exercises_import import ImportSummary, import_exercises

DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "exercises.json"


@pytest.fixture(scope="module")
def dataset() -> list[dict]:
    with open(DATASET_PATH) as handle:
        return json.load(handle)


def _sqlite_sequence(conn: sqlite3.Connection, table: str) -> int | None:
    row = conn.execute(
        "SELECT seq FROM sqlite_sequence WHERE name = ?", (table,)
    ).fetchone()
    return row["seq"] if row else None


def _row_count(conn: sqlite3.Connection, table: str) -> int:
    return conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]


def _minimal_strength_row(**overrides) -> dict:
    row = {
        "id": "Test_Exercise",
        "name": "Test Exercise",
        "force": "push",
        "level": "beginner",
        "mechanic": "compound",
        "equipment": "barbell",
        "primaryMuscles": ["chest"],
        "secondaryMuscles": [],
        "instructions": ["Do the thing."],
        "category": "strength",
        "images": ["Test_Exercise/0.jpg"],
    }
    row.update(overrides)
    return row


# ---------------------------------------------------------------------------
# Ticket test 8: category filter
# ---------------------------------------------------------------------------
class TestCategoryFilter:
    def test_only_strength_and_cardio_rows_land(
        self, conn: sqlite3.Connection, dataset: list[dict]
    ):
        summary = import_exercises(conn, dataset)
        assert isinstance(summary, ImportSummary)
        assert summary.added == 598  # 584 strength + 14 cardio (ticket 175)
        assert _row_count(conn, "exercise") == 598

    def test_a_known_stretching_exercise_is_absent(
        self, conn: sqlite3.Connection, dataset: list[dict]
    ):
        import_exercises(conn, dataset)
        # "90_90_Hamstring" is category == "stretching" in the vendored file.
        assert get_exercise_by_slug(conn, "90_90_Hamstring") is None


# ---------------------------------------------------------------------------
# Ticket test 6: idempotent import
# ---------------------------------------------------------------------------
class TestImportIsIdempotent:
    def test_row_counts_and_sqlite_sequence_unchanged_on_rerun(
        self, conn: sqlite3.Connection, dataset: list[dict]
    ):
        import_exercises(conn, dataset)
        exercise_count_1 = _row_count(conn, "exercise")
        muscle_count_1 = _row_count(conn, "exercise_muscle")
        exercise_seq_1 = _sqlite_sequence(conn, "exercise")
        muscle_seq_1 = _sqlite_sequence(conn, "exercise_muscle")

        summary_2 = import_exercises(conn, dataset)

        assert summary_2.added == 0
        assert summary_2.unchanged == 598
        assert _row_count(conn, "exercise") == exercise_count_1
        assert _row_count(conn, "exercise_muscle") == muscle_count_1
        assert _sqlite_sequence(conn, "exercise") == exercise_seq_1
        assert _sqlite_sequence(conn, "exercise_muscle") == muscle_seq_1

    def test_no_duplicate_slugs(self, conn: sqlite3.Connection, dataset: list[dict]):
        import_exercises(conn, dataset)
        import_exercises(conn, dataset)
        rows = conn.execute(
            "SELECT slug, COUNT(*) AS n FROM exercise GROUP BY slug HAVING n > 1"
        ).fetchall()
        assert rows == []


# ---------------------------------------------------------------------------
# Ticket test 7: off-list enum values are refused, and refused wholesale
# ---------------------------------------------------------------------------
class TestOffListValuesAreRefused:
    def test_off_list_muscle_raises_and_writes_nothing(self, conn: sqlite3.Connection):
        rows = [
            _minimal_strength_row(id="Good_One"),
            _minimal_strength_row(id="Bad_Muscle", primaryMuscles=["pecs"]),
        ]
        with pytest.raises(ValueError, match="pecs"):
            import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0
        assert _row_count(conn, "exercise_muscle") == 0

    def test_off_list_equipment_raises_and_writes_nothing(self, conn: sqlite3.Connection):
        rows = [
            _minimal_strength_row(id="Good_One"),
            _minimal_strength_row(id="Bad_Equipment", equipment="laser sword"),
        ]
        with pytest.raises(ValueError, match="laser sword"):
            import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0
        assert _row_count(conn, "exercise_muscle") == 0


# ---------------------------------------------------------------------------
# The nullable-column regression (force/equipment/mechanic all nullable)
# ---------------------------------------------------------------------------
class TestNullableColumnsLand:
    def test_null_force_row_lands(self, conn: sqlite3.Connection, dataset: list[dict]):
        import_exercises(conn, dataset)
        row = get_exercise_by_slug(conn, "Balance_Board")
        assert row is not None
        assert row["force"] is None

    def test_null_equipment_row_lands(self, conn: sqlite3.Connection, dataset: list[dict]):
        import_exercises(conn, dataset)
        row = get_exercise_by_slug(conn, "Bodyweight_Walking_Lunge")
        assert row is not None
        assert row["equipment"] is None

    def test_null_mechanic_row_lands(self, conn: sqlite3.Connection, dataset: list[dict]):
        import_exercises(conn, dataset)
        row = get_exercise_by_slug(conn, "Double_Kettlebell_Windmill")
        assert row is not None
        assert row["mechanic"] is None

    def test_empty_instructions_row_lands(self, conn: sqlite3.Connection, dataset: list[dict]):
        import_exercises(conn, dataset)
        row = get_exercise_by_slug(conn, "Iron_Cross")
        assert row is not None
        assert json.loads(row["cues_json"]) == []

    def test_empty_images_row_lands(self, conn: sqlite3.Connection, dataset: list[dict]):
        import_exercises(conn, dataset)
        row = get_exercise_by_slug(conn, "Kettlebell_Halo")
        assert row is not None
        assert json.loads(row["images_json"]) == []


# ---------------------------------------------------------------------------
# Primary/secondary muscle round-trip
# ---------------------------------------------------------------------------
class TestMuscleRoles:
    def test_primary_and_secondary_round_trip(self, conn: sqlite3.Connection, dataset: list[dict]):
        import_exercises(conn, dataset)
        row = get_exercise_by_slug(conn, "Ab_Roller")
        assert row is not None
        muscles = muscles_for(conn, row["id"])
        assert muscles["primary"] == ["abdominals"]
        assert muscles["secondary"] == ["shoulders"]


# ---------------------------------------------------------------------------
# Soft delete
# ---------------------------------------------------------------------------
class TestSoftDelete:
    def test_deleted_exercise_disappears_from_live_view_and_listing(
        self, conn: sqlite3.Connection
    ):
        rows = [_minimal_strength_row(id="Retire_Me")]
        import_exercises(conn, rows)
        row = get_exercise_by_slug(conn, "Retire_Me")
        exercise_id = row["id"]

        delete_exercise(conn, exercise_id)

        live_row = conn.execute(
            "SELECT * FROM exercise_live WHERE id = ?", (exercise_id,)
        ).fetchone()
        assert live_row is None

        listing = list_live_exercises(conn)
        assert all(r["id"] != exercise_id for r in listing)

        # The row itself still exists (soft-delete, LVTM-0002).
        raw = get_exercise(conn, exercise_id)
        assert raw is not None
        assert raw["deleted_at"] is not None


# ---------------------------------------------------------------------------
# list_live_exercises filters
# ---------------------------------------------------------------------------
class TestListFilters:
    def test_filter_by_muscle_matches_primary_or_secondary(self, conn: sqlite3.Connection):
        rows = [
            _minimal_strength_row(id="Chest_Primary", primaryMuscles=["chest"], secondaryMuscles=[]),
            _minimal_strength_row(id="Chest_Secondary", primaryMuscles=["triceps"], secondaryMuscles=["chest"]),
            _minimal_strength_row(id="No_Chest", primaryMuscles=["calves"], secondaryMuscles=[]),
        ]
        import_exercises(conn, rows)
        matches = {r["slug"] for r in list_live_exercises(conn, muscle="chest")}
        assert matches == {"Chest_Primary", "Chest_Secondary"}

    def test_filter_by_equipment(self, conn: sqlite3.Connection):
        rows = [
            _minimal_strength_row(id="Uses_Barbell", equipment="barbell"),
            _minimal_strength_row(id="Uses_Dumbbell", equipment="dumbbell"),
        ]
        import_exercises(conn, rows)
        matches = {r["slug"] for r in list_live_exercises(conn, equipment="dumbbell")}
        assert matches == {"Uses_Dumbbell"}


# ---------------------------------------------------------------------------
# L-b: an off-list filter is a refusal, not a silent empty result
# ---------------------------------------------------------------------------
class TestOffListFiltersAreRefused:
    def test_off_list_muscle_filter_raises(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="chets"):
            list_live_exercises(conn, muscle="chets")

    def test_off_list_equipment_filter_raises(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError, match="unobtainium"):
            list_live_exercises(conn, equipment="unobtainium")


# ---------------------------------------------------------------------------
# H2/H3: a muscle-only re-tag is a real write, not "unchanged" — and the
# stored set after it is exactly the new set, not the union of old and new
# ---------------------------------------------------------------------------
class TestMuscleSetDiffOnReimport:
    def test_reimport_with_different_muscles_replaces_the_set_and_reports_updated(
        self, conn: sqlite3.Connection
    ):
        rows = [
            _minimal_strength_row(
                id="Reimport_Me", primaryMuscles=["chest"], secondaryMuscles=["triceps"]
            )
        ]
        import_exercises(conn, rows)
        exercise_id = get_exercise_by_slug(conn, "Reimport_Me")["id"]

        changed_rows = [
            _minimal_strength_row(
                id="Reimport_Me", primaryMuscles=["calves"], secondaryMuscles=[]
            )
        ]
        summary = import_exercises(conn, changed_rows)

        assert summary.updated == 1
        assert summary.unchanged == 0

        muscles = muscles_for(conn, exercise_id)
        # Exactly the new set — proves removal happened, not just addition.
        assert muscles["primary"] == ["calves"]
        assert muscles["secondary"] == []


# ---------------------------------------------------------------------------
# H4: the importer never hard-deletes a slug absent from a later file
# ---------------------------------------------------------------------------
class TestImporterNeverHardDeletes:
    def test_slug_missing_from_a_later_file_is_left_untouched(self, conn: sqlite3.Connection):
        rows = [_minimal_strength_row(id="Keep_Me"), _minimal_strength_row(id="Also_Keep_Me")]
        import_exercises(conn, rows)

        narrower_rows = [_minimal_strength_row(id="Keep_Me")]
        import_exercises(conn, narrower_rows)

        for slug in ("Keep_Me", "Also_Keep_Me"):
            row = get_exercise_by_slug(conn, slug)
            assert row is not None
            assert row["deleted_at"] is None


# ---------------------------------------------------------------------------
# H5: a re-import never resurrects a soft-deleted exercise
# ---------------------------------------------------------------------------
class TestImporterNeverResurrects:
    def test_reimporting_a_soft_deleted_slug_keeps_it_deleted(self, conn: sqlite3.Connection):
        rows = [_minimal_strength_row(id="Retire_Then_Reimport")]
        import_exercises(conn, rows)
        exercise_id = get_exercise_by_slug(conn, "Retire_Then_Reimport")["id"]
        delete_exercise(conn, exercise_id)

        import_exercises(conn, rows)

        after = get_exercise_by_slug(conn, "Retire_Then_Reimport")
        assert after["deleted_at"] is not None
        live_row = conn.execute(
            "SELECT * FROM exercise_live WHERE id = ?", (exercise_id,)
        ).fetchone()
        assert live_row is None


# ---------------------------------------------------------------------------
# M-a: validation happens fully before any write — a rejection must not
# touch a transaction the caller already had pending
# ---------------------------------------------------------------------------
class TestValidationHappensBeforeAnyWrite:
    def test_rejection_does_not_roll_back_callers_uncommitted_transaction(
        self, conn: sqlite3.Connection
    ):
        conn.execute("INSERT INTO area (label, description) VALUES ('Scratch M-a', 'test')")

        rows = [
            _minimal_strength_row(id="Good_One"),
            _minimal_strength_row(id="Bad_One", primaryMuscles=["pecs"]),
        ]
        with pytest.raises(ValueError):
            import_exercises(conn, rows)

        count = conn.execute(
            "SELECT COUNT(*) AS n FROM area WHERE label = 'Scratch M-a'"
        ).fetchone()["n"]
        assert count == 1


# ---------------------------------------------------------------------------
# M-b: force/mechanic/level are refused at validation, same as muscle/
# equipment already were
# ---------------------------------------------------------------------------
class TestOffListScalarEnumsAreRefusedAtValidation:
    def test_off_list_force_raises_and_writes_nothing(self, conn: sqlite3.Connection):
        rows = [
            _minimal_strength_row(id="Good_One"),
            _minimal_strength_row(id="Bad_Force", force="pushpull"),
        ]
        with pytest.raises(ValueError, match="pushpull"):
            import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0

    def test_off_list_mechanic_raises_and_writes_nothing(self, conn: sqlite3.Connection):
        rows = [
            _minimal_strength_row(id="Good_One"),
            _minimal_strength_row(id="Bad_Mechanic", mechanic="hybrid"),
        ]
        with pytest.raises(ValueError, match="hybrid"):
            import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0

    def test_off_list_level_raises_and_writes_nothing(self, conn: sqlite3.Connection):
        rows = [
            _minimal_strength_row(id="Good_One"),
            _minimal_strength_row(id="Bad_Level", level="master"),
        ]
        with pytest.raises(ValueError, match="master"):
            import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0


# ---------------------------------------------------------------------------
# M-c: a falsy-but-present enum value is refused, never coerced to NULL
# ---------------------------------------------------------------------------
class TestFalsyEnumValuesAreRejectedNotCoerced:
    def test_force_zero_is_rejected_not_coerced_to_null(self, conn: sqlite3.Connection):
        rows = [_minimal_strength_row(id="Bad_Force_Zero", force=0)]
        with pytest.raises(ValueError, match="force"):
            import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0

    def test_empty_string_force_is_still_coerced_to_null(self, conn: sqlite3.Connection):
        # "" (the dataset's own way of saying "no opinion") stays a
        # legitimate coercion — only a non-string, non-empty value like
        # `0` is refused.
        rows = [_minimal_strength_row(id="Empty_Force", force="")]
        import_exercises(conn, rows)
        row = get_exercise_by_slug(conn, "Empty_Force")
        assert row is not None
        assert row["force"] is None


# ---------------------------------------------------------------------------
# M-d: instructions/images must be a list of strings
# ---------------------------------------------------------------------------
class TestInstructionsAndImagesMustBeStringLists:
    def test_instructions_as_a_bare_string_is_rejected(self, conn: sqlite3.Connection):
        rows = [_minimal_strength_row(id="Bad_Instructions", instructions="Do the thing.")]
        with pytest.raises(ValueError, match="instructions"):
            import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0

    def test_images_with_a_non_string_item_is_rejected(self, conn: sqlite3.Connection):
        rows = [_minimal_strength_row(id="Bad_Images", images=[123])]
        with pytest.raises(ValueError, match="images"):
            import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0


# ---------------------------------------------------------------------------
# M-e: a duplicate slug inside one input file is rejected up front, not
# silently last-wins
# ---------------------------------------------------------------------------
class TestDuplicateSlugWithinOneFileIsRejected:
    def test_duplicate_slug_raises_and_writes_nothing(self, conn: sqlite3.Connection):
        rows = [
            _minimal_strength_row(id="Dup"),
            _minimal_strength_row(id="Dup", name="Dup Two"),
        ]
        with pytest.raises(ValueError, match="Dup"):
            import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0

    def test_rerunning_the_same_duplicate_file_stays_rejected_both_times(
        self, conn: sqlite3.Connection
    ):
        rows = [
            _minimal_strength_row(id="Dup"),
            _minimal_strength_row(id="Dup", name="Dup Two"),
        ]
        for _ in range(2):
            with pytest.raises(ValueError):
                import_exercises(conn, rows)
        assert _row_count(conn, "exercise") == 0


# ---------------------------------------------------------------------------
# M-f: the 3 real dual-role rows in the vendored dataset store their
# shared muscle once, as primary — decision 2, enforced by migration 0029
# ---------------------------------------------------------------------------
class TestDualRoleMusclesStoreAsPrimaryOnly:
    @pytest.mark.parametrize(
        "slug,muscle",
        [
            ("Barbell_Step_Ups", "quadriceps"),
            ("Bent-Arm_Barbell_Pullover", "lats"),
            ("Clean_and_Press", "shoulders"),
        ],
    )
    def test_known_dual_role_row_stores_muscle_once_as_primary(
        self, conn: sqlite3.Connection, dataset: list[dict], slug: str, muscle: str
    ):
        import_exercises(conn, dataset)
        row = get_exercise_by_slug(conn, slug)
        assert row is not None
        stored = conn.execute(
            "SELECT role FROM exercise_muscle WHERE exercise_id = ? AND muscle = ?",
            (row["id"], muscle),
        ).fetchall()
        assert len(stored) == 1
        assert stored[0]["role"] == "primary"


# ---------------------------------------------------------------------------
# L-d: the CHECK-constraint enums in the migration DDL and the Python enum
# sets in core.training.exercises must never drift apart
# ---------------------------------------------------------------------------
class TestSchemaEnumsMatchPythonEnums:
    @staticmethod
    def _check_values(sql: str, column: str) -> set[str]:
        match = re.search(rf"\b{column}\b[^,]*?IN \(([^)]*)\)", sql)
        assert match, f"no CHECK ... IN (...) found for column {column!r} in: {sql}"
        return set(re.findall(r"'([^']*)'", match.group(1)))

    def test_check_constraints_match_python_enum_sets(self, conn: sqlite3.Connection):
        exercise_sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'exercise'"
        ).fetchone()["sql"]
        exercise_muscle_sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'exercise_muscle'"
        ).fetchone()["sql"]

        assert self._check_values(exercise_sql, "force") == FORCES
        assert self._check_values(exercise_sql, "mechanic") == MECHANICS
        assert self._check_values(exercise_sql, "equipment") == EQUIPMENT
        assert self._check_values(exercise_sql, "level") == LEVELS
        assert self._check_values(exercise_muscle_sql, "muscle") == MUSCLES
