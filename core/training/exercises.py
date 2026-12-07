"""Exercise reference table — lookup, listing and soft-delete (ticket 107,
"The Exercise library" section only).

Exercise is reference data, seeded once (see `core/training/exercises_import.py`
and `scripts/exercises.py`) from the vendored `data/exercises.json`
(yuhonas/free-exercise-db). It mirrors `core/food.py`'s shape: a lookup
table read by later phases (Slots, prescribed_sets — not built in this
ticket), never joined through by anything the economy or the heatmap
folds over (that invariant belongs to `prescribed_set`/`logged_set`,
which freeze their own copies of what an exercise asked for).

The five enums below are the exact values present in the vendored
`data/exercises.json` (verified by direct enumeration against the file,
not copied from ticket prose — see migration `0028_training_exercise.sql`'s
header for the discrepancy this caught: the ticket's own text claims 13
equipment classes where the file contains 12). They are declared here,
once, and both the DB migration's CHECK constraints and
`core/training/exercises_import.py`'s validation are hand-kept in sync with them —
an off-list value must never reach `import_exercises` in the first place,
so these are the source of truth a test failure would point back to.
"""
from __future__ import annotations

import re
import sqlite3

MUSCLES = frozenset({
    "abdominals", "abductors", "adductors", "biceps", "calves", "chest",
    "forearms", "glutes", "hamstrings", "lats", "lower back", "middle back",
    "neck", "quadriceps", "shoulders", "traps", "triceps",
})

EQUIPMENT = frozenset({
    "bands", "barbell", "body only", "cable", "dumbbell", "e-z curl bar",
    "exercise ball", "foam roll", "kettlebells", "machine", "medicine ball",
    "other",
})

FORCES = frozenset({"push", "pull", "static"})

MECHANICS = frozenset({"compound", "isolation"})

LEVELS = frozenset({"beginner", "intermediate", "expert"})

KINDS = frozenset({"strength", "cardio"})


def is_timed(row: sqlite3.Row) -> bool:
    """A hold counts seconds, not reps (ticket 155): the catalogue calls its
    `force` `static`. Derived from the row on every read, never stored."""
    return row["force"] == "static"


def get_exercise(conn: sqlite3.Connection, exercise_id: int) -> sqlite3.Row | None:
    """Fetch an exercise row by id (read path — includes soft-deleted rows)."""
    return conn.execute("SELECT * FROM exercise WHERE id = ?", (exercise_id,)).fetchone()


def get_exercise_or_raise(conn: sqlite3.Connection, exercise_id: int) -> sqlite3.Row:
    """Fetch an exercise row by id, raising if it does not exist."""
    row = get_exercise(conn, exercise_id)
    if row is None:
        raise ValueError(f"exercise id={exercise_id} does not exist")
    return row


def get_exercise_by_slug(conn: sqlite3.Connection, slug: str) -> sqlite3.Row | None:
    """Fetch an exercise row by its natural key (includes soft-deleted rows) —
    the lookup `core.training.exercises_import.import_exercises` upserts against."""
    return conn.execute("SELECT * FROM exercise WHERE slug = ?", (slug,)).fetchone()


def require_kind(exercise: sqlite3.Row, kind: str) -> None:
    """Refuse an Exercise of the other kind (ticket 175): strength goes in a
    `slot`, cardio in a `cardio_slot` or a Bout, never the other way."""
    if exercise["kind"] != kind:
        raise ValueError(
            f"{exercise['name']} is {exercise['kind']}; it goes in a {exercise['kind']} Slot"
        )


def add_cardio_exercise(conn: sqlite3.Connection, name: str, equipment: str | None) -> int:
    """Add a cardio Exercise the dataset lacks (ticket 175 D3, LVTM-0043).
    There is no user-added strength (LVTM-0035)."""
    name = name.strip()
    words = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not words:
        raise ValueError(f"exercise name {name!r} has no letters or digits")
    if equipment is not None and equipment not in EQUIPMENT:
        raise ValueError(f"equipment {equipment!r} is not one of {sorted(EQUIPMENT)}")
    slug = f"user-{words}"
    if get_exercise_by_slug(conn, slug) is not None:
        raise ValueError(f"an exercise with slug {slug!r} already exists")
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json, kind, "
        "added_by) VALUES (?, ?, ?, 'beginner', '[]', '[]', 'cardio', 'user')",
        (slug, name, equipment),
    ).lastrowid
    if exercise_id is None:
        raise RuntimeError("INSERT into exercise did not produce a row id")
    conn.commit()
    return exercise_id


def list_live_exercises(
    conn: sqlite3.Connection,
    *,
    muscle: str | None = None,
    equipment: str | None = None,
    kind: str | None = "strength",
) -> list[sqlite3.Row]:
    """Live (not soft-deleted) exercises, optionally filtered.

    `muscle` matches either a primary or a secondary role — this is a
    library browse, not the coverage fold (LVTM-0035), which is the one
    place primary/secondary weighting matters. `equipment` is an exact
    match against the exercise's own single `equipment` column.

    An off-list `muscle`/`equipment` is refused with `ValueError` rather
    than silently returning `[]` — `muscle="chets"` and a correct-but-empty
    result would otherwise print identically as "(nothing here yet)",
    which teaches nothing about the typo.

    `kind` defaults to strength (ticket 175 D4), so every picker stays
    strength-only until it opts in; `None` lists both kinds."""
    if kind is not None and kind not in KINDS:
        raise ValueError(f"kind {kind!r} is not one of {sorted(KINDS)}")
    if muscle is not None and muscle not in MUSCLES:
        raise ValueError(f"muscle {muscle!r} is not one of {sorted(MUSCLES)}")
    if equipment is not None and equipment not in EQUIPMENT:
        raise ValueError(f"equipment {equipment!r} is not one of {sorted(EQUIPMENT)}")

    query = "SELECT DISTINCT exercise_live.* FROM exercise_live"
    conditions: list[str] = []
    params: list[str] = []

    if muscle is not None:
        query += (
            " JOIN exercise_muscle ON exercise_muscle.exercise_id = exercise_live.id"
        )
        conditions.append("exercise_muscle.muscle = ?")
        params.append(muscle)

    if equipment is not None:
        conditions.append("exercise_live.equipment = ?")
        params.append(equipment)

    if kind is not None:
        conditions.append("exercise_live.kind = ?")
        params.append(kind)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY exercise_live.id"

    return conn.execute(query, params).fetchall()


def muscles_for(conn: sqlite3.Connection, exercise_id: int) -> dict[str, list[str]]:
    """The muscles an exercise trains, split by role.

    Returns `{"primary": [...], "secondary": [...]}`, each sorted by
    muscle name — this is display/lookup, not LVTM-0035's weighted fold,
    which reads `exercise_muscle` itself rather than this helper."""
    rows = conn.execute(
        "SELECT muscle, role FROM exercise_muscle WHERE exercise_id = ? ORDER BY muscle",
        (exercise_id,),
    ).fetchall()
    return {
        "primary": [r["muscle"] for r in rows if r["role"] == "primary"],
        "secondary": [r["muscle"] for r in rows if r["role"] == "secondary"],
    }


def delete_exercise(conn: sqlite3.Connection, exercise_id: int) -> None:
    """Soft-delete an exercise row (LVTM-0002). A re-import of the same
    slug does not undelete it — `import_exercises` never writes
    `deleted_at`, in either direction."""
    row = get_exercise_or_raise(conn, exercise_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"exercise {exercise_id} is already deleted")
    conn.execute(
        "UPDATE exercise SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (exercise_id,),
    )
    conn.commit()
