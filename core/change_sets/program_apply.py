"""The writers Program lines call (ticket 172 D1), reached only through
`core.change_sets.apply.apply_line`.

⚠️ No line carries a load. A new Slot opens at `PICK_YOUR_WEIGHT` and
calibrates; a Slot whose exercise changes starts over there too, its jump
cleared, as `core.training.slot_swap` does: the old exercise's weight never
transfers. Every other edit leaves the load to the progression fold.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from datetime import date
from typing import Any

from core.change_sets.lines import LineKind
from core.change_sets.program_payloads import (
    CardCreate, CardEdit, CardReorder, CardRetire, ProgramCreate, ProgramEdit, ProgramRetire,
    SlotCreate, SlotEdit, SlotReorder, SlotRetire,
)
from core.sources import Source
from core.training import programs, slots

PICK_YOUR_WEIGHT = 0


def is_swap(conn: sqlite3.Connection, p: SlotEdit) -> bool:
    return p.exercise_id is not None and p.exercise_id != slots.get_slot_or_raise(conn, p.slot_id)["exercise_id"]


def _program_create(conn: sqlite3.Connection, p: ProgramCreate, today: date, source: Source, line_id: int | None) -> int:
    return programs.create_program(
        conn, p.area_id, p.name, today=today, habit_id=p.habit_id,
        active=True if p.active is None else p.active,
    )


def _program_edit(conn: sqlite3.Connection, p: ProgramEdit, today: date, source: Source, line_id: int | None) -> None:
    edits: dict[str, Any] = {"name": p.name, "active": p.active, "today": today}
    if p.habit_id is not None:
        edits["habit_id"] = p.habit_id
    programs.edit_program(conn, p.program_id, **edits)


def _program_retire(conn: sqlite3.Connection, p: ProgramRetire, today: date, source: Source, line_id: int | None) -> None:
    programs.delete_program(conn, p.program_id)


def _card_create(conn: sqlite3.Connection, p: CardCreate, today: date, source: Source, line_id: int | None) -> int:
    return programs.create_card(conn, p.program_id, p.name, position=p.position)


def _card_edit(conn: sqlite3.Connection, p: CardEdit, today: date, source: Source, line_id: int | None) -> None:
    programs.edit_card(conn, p.card_id, name=p.name)


def _card_retire(conn: sqlite3.Connection, p: CardRetire, today: date, source: Source, line_id: int | None) -> None:
    programs.delete_card(conn, p.card_id)


def _card_reorder(conn: sqlite3.Connection, p: CardReorder, today: date, source: Source, line_id: int | None) -> None:
    programs.reorder_cards(conn, p.program_id, list(p.card_ids))


def _slot_create(conn: sqlite3.Connection, p: SlotCreate, today: date, source: Source, line_id: int | None) -> int:
    return slots.create_slot(
        conn, p.card_id, p.exercise_id, p.target_sets, p.rep_lo, p.rep_hi, PICK_YOUR_WEIGHT,
        position=p.position, increment=p.increment,
    )


def _slot_edit(conn: sqlite3.Connection, p: SlotEdit, today: date, source: Source, line_id: int | None) -> None:
    edits: dict[str, Any] = {
        "exercise_id": p.exercise_id, "target_sets": p.target_sets, "rep_lo": p.rep_lo, "rep_hi": p.rep_hi,
    }
    if is_swap(conn, p):
        edits.update(load=PICK_YOUR_WEIGHT, increment=None)
    if p.increment is not None:
        edits["increment"] = p.increment
    slots.edit_slot(conn, p.slot_id, **edits)


def _slot_retire(conn: sqlite3.Connection, p: SlotRetire, today: date, source: Source, line_id: int | None) -> None:
    slots.delete_slot(conn, p.slot_id)


def _slot_reorder(conn: sqlite3.Connection, p: SlotReorder, today: date, source: Source, line_id: int | None) -> None:
    slots.reorder_slots(conn, p.card_id, list(p.slot_ids))


PROGRAM_WRITERS: Mapping[LineKind, Any] = {
    LineKind.PROGRAM_CREATE: _program_create,
    LineKind.PROGRAM_EDIT: _program_edit,
    LineKind.PROGRAM_RETIRE: _program_retire,
    LineKind.CARD_CREATE: _card_create,
    LineKind.CARD_EDIT: _card_edit,
    LineKind.CARD_RETIRE: _card_retire,
    LineKind.CARD_REORDER: _card_reorder,
    LineKind.SLOT_CREATE: _slot_create,
    LineKind.SLOT_EDIT: _slot_edit,
    LineKind.SLOT_RETIRE: _slot_retire,
    LineKind.SLOT_REORDER: _slot_reorder,
}
