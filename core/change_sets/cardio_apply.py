"""The writers cardio lines call (ticket 179 D1), reached only through
`core.change_sets.apply.apply_line`. A create's range is the seed; an edit
forwards every field it names, and the 175 seed rule in
`core.training.cardio_slots.edit_cardio_slot` decides whether it re-seeds.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import fields
from datetime import date
from typing import Any

from core.change_sets.cardio_payloads import (
    CardioExerciseAdd, CardioSlotCreate, CardioSlotEdit, CardioSlotReorder, CardioSlotRetire,
)
from core.change_sets.lines import LineKind
from core.sources import Source
from core.training import cardio_slots, exercises


def _exercise_add(conn: sqlite3.Connection, p: CardioExerciseAdd, today: date, source: Source, line_id: int | None) -> int:
    return exercises.add_cardio_exercise(conn, p.name, p.equipment)


def _slot_create(conn: sqlite3.Connection, p: CardioSlotCreate, today: date, source: Source, line_id: int | None) -> int:
    return cardio_slots.create_cardio_slot(
        conn, p.card_id, p.exercise_id, p.min_lo, p.min_hi, p.zone, increment=p.increment, notes=p.notes,
    )


def _slot_edit(conn: sqlite3.Connection, p: CardioSlotEdit, today: date, source: Source, line_id: int | None) -> None:
    named = {spec.name: getattr(p, spec.name) for spec in fields(p) if spec.name != "cardio_slot_id"}
    cardio_slots.edit_cardio_slot(
        conn, p.cardio_slot_id, **{name: value for name, value in named.items() if value is not None},
    )


def _slot_retire(conn: sqlite3.Connection, p: CardioSlotRetire, today: date, source: Source, line_id: int | None) -> None:
    cardio_slots.delete_cardio_slot(conn, p.cardio_slot_id)


def _slot_reorder(conn: sqlite3.Connection, p: CardioSlotReorder, today: date, source: Source, line_id: int | None) -> None:
    cardio_slots.reorder_cardio_slots(conn, p.card_id, list(p.cardio_slot_ids))


CARDIO_WRITERS: Mapping[LineKind, Any] = {
    LineKind.CARDIO_EXERCISE_ADD: _exercise_add,
    LineKind.CARDIO_SLOT_CREATE: _slot_create,
    LineKind.CARDIO_SLOT_EDIT: _slot_edit,
    LineKind.CARDIO_SLOT_RETIRE: _slot_retire,
    LineKind.CARDIO_SLOT_REORDER: _slot_reorder,
}
