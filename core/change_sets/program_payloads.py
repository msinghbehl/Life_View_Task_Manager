"""The payloads of the lines that re-structure a Program (ticket 172 D1).

⚠️ No payload has a `load` field, and none may (LVTM-0033: loads are the
progression fold's). A new Slot opens at pick-your-weight; `parse_line`
refuses a `load` key on any kind.
"""
from __future__ import annotations

from dataclasses import dataclass

from core.change_sets.fields import (
    Id, boolean, integer, integer_list, optional, optional_ref, ref, required, text,
)


@dataclass(frozen=True)
class ProgramCreate:
    area_id: int = required(integer)
    name: str = required(text)
    habit_id: Id | None = optional_ref(entity="habit")
    active: bool | None = optional(boolean)


@dataclass(frozen=True)
class ProgramEdit:
    program_id: Id = ref(entity="program")
    name: str | None = optional(text)
    habit_id: Id | None = optional_ref(entity="habit")
    active: bool | None = optional(boolean)


@dataclass(frozen=True)
class ProgramRetire:
    program_id: Id = ref(entity="program")


@dataclass(frozen=True)
class CardCreate:
    program_id: Id = ref(entity="program")
    name: str = required(text)
    position: int | None = optional(integer)


@dataclass(frozen=True)
class CardEdit:
    card_id: Id = ref(entity="card")
    name: str = required(text)


@dataclass(frozen=True)
class CardRetire:
    card_id: Id = ref(entity="card")


@dataclass(frozen=True)
class CardReorder:
    program_id: Id = ref(entity="program")
    card_ids: tuple[int, ...] = required(integer_list)


@dataclass(frozen=True)
class SlotCreate:
    card_id: Id = ref(entity="card")
    exercise_id: int = required(integer)
    target_sets: int = required(integer)
    rep_lo: int = required(integer)
    rep_hi: int = required(integer)
    position: int | None = optional(integer)
    increment: int | None = optional(integer)


@dataclass(frozen=True)
class SlotEdit:
    slot_id: Id = ref(entity="slot")
    exercise_id: int | None = optional(integer)
    target_sets: int | None = optional(integer)
    rep_lo: int | None = optional(integer)
    rep_hi: int | None = optional(integer)
    increment: int | None = optional(integer)


@dataclass(frozen=True)
class SlotRetire:
    slot_id: Id = ref(entity="slot")


@dataclass(frozen=True)
class SlotReorder:
    card_id: Id = ref(entity="card")
    slot_ids: tuple[int, ...] = required(integer_list)


# Keyed by `LineKind` value; `core.change_sets.lines` owns the enum.
PROGRAM_PAYLOADS: dict[str, type] = {
    "program_create": ProgramCreate,
    "program_edit": ProgramEdit,
    "program_retire": ProgramRetire,
    "card_create": CardCreate,
    "card_edit": CardEdit,
    "card_retire": CardRetire,
    "card_reorder": CardReorder,
    "slot_create": SlotCreate,
    "slot_edit": SlotEdit,
    "slot_retire": SlotRetire,
    "slot_reorder": SlotReorder,
}
