"""Deterministic import of the Exercise library (ticket 107). No LLM, no
network — pure validation and upsert, exactly `scripts/foods.py`'s CSV
import in shape, seeded from the vendored `data/exercises.json` instead.

Natural key: the dataset's own `id` (a stable string, e.g. `"3_4_Sit-Up"`),
stored as `exercise.slug`.

⚠️ Idempotent means **zero writes on a re-run with unchanged data**.
`exercise_muscle` has no natural key, so deleting and re-inserting an
identical set every import would quietly climb `sqlite_sequence`. This
module diffs against what's stored and only touches `exercise_muscle` when
the set actually changed.

⚠️ Validate-before-write, not write-then-rollback-on-error: every imported
row is normalized and checked against the fixed enums (`core.training.exercises`)
before a single `INSERT`/`UPDATE` is issued. An off-list value raises
`ValueError` and the whole import writes nothing — the `except` clause's
`conn.rollback()` is a second line of defense for a genuinely unexpected
DB-level failure, not the mechanism the "writes nothing on rejection"
guarantee actually depends on. A duplicate slug *within one input file* is
also caught in this same upfront pass (each slug must appear at most once
per import), rather than being allowed to flip-flop `added`/`updated` on
alternating re-runs.

⚠️ **This importer never hard-deletes, and never resurrects.** It only
`INSERT`s a slug it has not seen before or `UPDATE`s one it has — a slug
present in a *previous* import but missing from the *current* file is left
completely untouched, exactly as `scripts/foods.py`'s CSV import leaves
absent rows alone (CLAUDE.md: "Never hard-delete"). It also never writes
`deleted_at` in either direction: a soft-deleted exercise (`core.training.exercises
.delete_exercise`) that reappears in a later import stays deleted, because
nothing here ever reads or clears that column.

Only `strength` and `cardio` rows are imported, as that `kind` (LVTM-0035,
ticket 175). Every other row is dropped silently before validation: a
stretching or plyometrics row is not malformed, just out of scope. A cardio
row's muscles are stored as the dataset gives them and never read.

⚠️ **A muscle listed as both primary and secondary stores only as primary**
(migration `0029_training_exercise_fixes.sql`'s header, decision 2, 3 of
584 strength rows do this). LVTM-0035 weights primary 1.0 and secondary
0.5, so storing both would count that muscle at 1.5x for that exercise;
`ux_exercise_muscle_one_role` (0029) makes storing both a hard schema
error as a second line of defense.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from core.training.exercises import EQUIPMENT, FORCES, LEVELS, MECHANICS, MUSCLES

# Dataset `category` -> stored `exercise.kind`; any other category is skipped.
KIND_BY_CATEGORY = {"strength": "strength", "cardio": "cardio"}


@dataclass(frozen=True)
class ImportSummary:
    added: int
    updated: int
    unchanged: int
    skipped: int


@dataclass(frozen=True)
class _NormalizedRow:
    slug: str
    name: str
    force: str | None
    mechanic: str | None
    equipment: str | None
    level: str
    cues_json: str
    images_json: str
    muscles: frozenset[tuple[str, str]]  # (muscle, role)
    kind: str


def _require_enum(value: str | None, allowed: frozenset[str], field: str, slug: str) -> None:
    if value is not None and value not in allowed:
        raise ValueError(
            f"exercise {slug!r}: {field} {value!r} is not one of {sorted(allowed)}"
        )


def _coerce_optional_str(raw: dict, key: str, field: str, slug: str) -> str | None:
    """`""`/absent means "the dataset has no opinion" and becomes `None`.
    Anything else — including a falsy non-string like `0` — is NOT
    coerced: `0` is an off-list value, not an absence, and silently
    turning it into NULL would fabricate "field is absent" from data that
    said otherwise (CLAUDE.md: never write an off-list value, and never
    launder one into a different kind of wrong)."""
    value = raw.get(key)
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(
            f"exercise {slug!r}: {field} {value!r} ({type(value).__name__}) is not a string"
        )
    return value


def _normalize_string_list(raw: dict, key: str, slug: str) -> list[str]:
    """`instructions`/`images` must each be a list of strings. A bare
    string is a live hazard, not a hypothetical: `str` iterates into its
    own characters, so `instructions="a string"` would round-trip through
    `json.dumps`/`json.loads` and then explode into single-letter "steps"
    for anything (ticket 111) that iterates the parsed value."""
    value = raw.get(key)
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"exercise {slug!r}: {key} must be a list of strings, got {value!r}")
    return value


def _normalize_muscles(raw: dict, slug: str) -> frozenset[tuple[str, str]]:
    primary: set[str] = set()
    muscles: set[tuple[str, str]] = set()
    for muscle in raw.get("primaryMuscles") or []:
        if muscle not in MUSCLES:
            raise ValueError(
                f"exercise {slug!r}: muscle {muscle!r} is not one of {sorted(MUSCLES)}"
            )
        primary.add(muscle)
        muscles.add((muscle, "primary"))
    for muscle in raw.get("secondaryMuscles") or []:
        if muscle not in MUSCLES:
            raise ValueError(
                f"exercise {slug!r}: muscle {muscle!r} is not one of {sorted(MUSCLES)}"
            )
        if muscle in primary:
            # Primary wins (migration 0029's header, decision 2) — do not
            # also store it as secondary, which would double-count it in
            # LVTM-0035's weighted coverage fold.
            continue
        muscles.add((muscle, "secondary"))
    return frozenset(muscles)


def _normalize_row(raw: dict) -> _NormalizedRow:
    """Validate one imported row and translate it into the shape the DB
    stores. Raises `ValueError` on any off-list enum value or missing
    required field — never writes anything itself."""
    slug = (raw.get("id") or "").strip()
    if not slug:
        raise ValueError(f"exercise row missing its slug (id): {raw!r}")
    name = (raw.get("name") or "").strip()
    if not name:
        raise ValueError(f"exercise {slug!r} has no name")

    level = raw.get("level")
    if level not in LEVELS:
        raise ValueError(f"exercise {slug!r}: level {level!r} is not one of {sorted(LEVELS)}")

    force = _coerce_optional_str(raw, "force", "force", slug)
    _require_enum(force, FORCES, "force", slug)
    mechanic = _coerce_optional_str(raw, "mechanic", "mechanic", slug)
    _require_enum(mechanic, MECHANICS, "mechanic", slug)
    equipment = _coerce_optional_str(raw, "equipment", "equipment", slug)
    _require_enum(equipment, EQUIPMENT, "equipment", slug)

    return _NormalizedRow(
        slug=slug,
        name=name,
        force=force,
        mechanic=mechanic,
        equipment=equipment,
        level=level,
        cues_json=json.dumps(_normalize_string_list(raw, "instructions", slug)),
        images_json=json.dumps(_normalize_string_list(raw, "images", slug)),
        muscles=_normalize_muscles(raw, slug),
        kind=KIND_BY_CATEGORY[raw["category"]],
    )


def _reject_duplicate_slugs(normalized: list[_NormalizedRow]) -> None:
    """Part of the upfront validation pass (before any write): a slug
    repeated within one input file has no natural way to resolve — a
    naive last-wins upsert makes re-running the *same* file forever
    alternate `added`/`updated` on that slug, breaking the idempotency
    `scripts/exercises.py` promises. Reject the whole batch instead."""
    seen: dict[str, int] = {}
    for row in normalized:
        seen[row.slug] = seen.get(row.slug, 0) + 1
    duplicates = sorted(slug for slug, count in seen.items() if count > 1)
    if duplicates:
        raise ValueError(
            f"duplicate slug(s) in import batch: {duplicates} — each slug "
            "must appear at most once per file"
        )


def _existing_muscle_set(conn: sqlite3.Connection, exercise_id: int) -> frozenset[tuple[str, str]]:
    rows = conn.execute(
        "SELECT muscle, role FROM exercise_muscle WHERE exercise_id = ?", (exercise_id,)
    ).fetchall()
    return frozenset((r["muscle"], r["role"]) for r in rows)


def _write_muscles(
    conn: sqlite3.Connection, exercise_id: int, muscles: frozenset[tuple[str, str]]
) -> None:
    conn.execute("DELETE FROM exercise_muscle WHERE exercise_id = ?", (exercise_id,))
    conn.executemany(
        "INSERT INTO exercise_muscle (exercise_id, muscle, role) VALUES (?, ?, ?)",
        [(exercise_id, muscle, role) for muscle, role in sorted(muscles)],
    )


def _upsert_row(conn: sqlite3.Connection, row: _NormalizedRow) -> str:
    """Write one normalized row; returns 'added', 'updated' or 'unchanged'.

    'updated' must cover *either* a scalar `exercise` column changing or
    the `exercise_muscle` set changing — a muscle-only re-tag (the most
    common kind of change in this dataset) is a real write and must never
    report as 'unchanged'."""
    existing = conn.execute("SELECT * FROM exercise WHERE slug = ?", (row.slug,)).fetchone()

    if existing is None:
        cursor = conn.execute(
            "INSERT INTO exercise "
            "(slug, name, force, mechanic, equipment, level, cues_json, images_json, kind) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row.slug, row.name, row.force, row.mechanic, row.equipment,
                row.level, row.cues_json, row.images_json, row.kind,
            ),
        )
        exercise_id = cursor.lastrowid
        if exercise_id is None:
            raise RuntimeError("INSERT into exercise did not produce a row id")
        _write_muscles(conn, exercise_id, row.muscles)
        return "added"

    exercise_id = existing["id"]
    scalars_changed = (
        existing["name"] != row.name
        or existing["force"] != row.force
        or existing["mechanic"] != row.mechanic
        or existing["equipment"] != row.equipment
        or existing["level"] != row.level
        or existing["cues_json"] != row.cues_json
        or existing["images_json"] != row.images_json
        or existing["kind"] != row.kind
    )
    if scalars_changed:
        conn.execute(
            "UPDATE exercise SET name = ?, force = ?, mechanic = ?, equipment = ?, "
            "level = ?, cues_json = ?, images_json = ?, kind = ? WHERE id = ?",
            (
                row.name, row.force, row.mechanic, row.equipment, row.level,
                row.cues_json, row.images_json, row.kind, exercise_id,
            ),
        )

    muscles_changed = _existing_muscle_set(conn, exercise_id) != row.muscles
    if muscles_changed:
        _write_muscles(conn, exercise_id, row.muscles)

    return "updated" if (scalars_changed or muscles_changed) else "unchanged"


def import_exercises(conn: sqlite3.Connection, rows: list[dict]) -> ImportSummary:
    """Upsert `rows` (parsed straight from `data/exercises.json`'s top-level
    list) into the Exercise library, filtered to strength and cardio rows.

    Idempotent by `slug`. Raises `ValueError` and writes nothing at all if
    any imported row carries an off-list `muscle`, `equipment`, `force`,
    `mechanic` or `level`, is missing its `slug`/`name`/`level`, carries a
    non-list `instructions`/`images`, or if two rows in the batch share a
    slug — every row is validated (and the whole batch checked for
    duplicate slugs) before the first write is issued."""
    kept = [r for r in rows if r.get("category") in KIND_BY_CATEGORY]
    skipped = len(rows) - len(kept)

    # Validate the entire batch up front. Nothing below this line touches
    # the database, so a `ValueError` raised here leaves it untouched.
    normalized = [_normalize_row(r) for r in kept]
    _reject_duplicate_slugs(normalized)

    added = updated = unchanged = 0
    try:
        for row in normalized:
            outcome = _upsert_row(conn, row)
            if outcome == "added":
                added += 1
            elif outcome == "updated":
                updated += 1
            else:
                unchanged += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return ImportSummary(added=added, updated=updated, unchanged=unchanged, skipped=skipped)
