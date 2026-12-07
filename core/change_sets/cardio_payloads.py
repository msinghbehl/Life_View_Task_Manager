"""The payloads of the lines that re-shape cardio (ticket 179 D1).

⚠️ A cardio range is the progression fold's (LVTM-0033 carried to cardio).
Only a create states one, as its seed; an edit that names `min_lo` or
`min_hi` is refused whatever the value, because a hand re-seed would throw
away the range the user's Bouts earned.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.change_sets.fields import (
    Id, integer, integer_list, optional, optional_ref, ref, refused, required, text,
)

RANGE_REFUSED = "the range comes from your Bouts; to start over, retire this Slot and create one"


@dataclass(frozen=True)
class CardioExerciseAdd:
    name: str = required(text)
    equipment: str | None = optional(text)


@dataclass(frozen=True)
class CardioSlotCreate:
    card_id: Id = ref(entity="card")
    exercise_id: Id = ref(entity="exercise")
    min_lo: int = required(integer)
    min_hi: int = required(integer)
    zone: int = required(integer)
    increment: int | None = optional(integer)
    notes: str | None = optional(text)


@dataclass(frozen=True)
class CardioSlotEdit:
    cardio_slot_id: Id = ref(entity="cardio_slot")
    exercise_id: Id | None = optional_ref(entity="exercise")
    min_lo: Any = refused(RANGE_REFUSED)
    min_hi: Any = refused(RANGE_REFUSED)
    zone: int | None = optional(integer)
    increment: int | None = optional(integer)
    notes: str | None = optional(text)


@dataclass(frozen=True)
class CardioSlotRetire:
    cardio_slot_id: Id = ref(entity="cardio_slot")


@dataclass(frozen=True)
class CardioSlotReorder:
    card_id: Id = ref(entity="card")
    cardio_slot_ids: tuple[int, ...] = required(integer_list)


# Keyed by `LineKind` value; `core.change_sets.lines` owns the enum.
CARDIO_PAYLOADS: dict[str, type] = {
    "cardio_exercise_add": CardioExerciseAdd,
    "cardio_slot_create": CardioSlotCreate,
    "cardio_slot_edit": CardioSlotEdit,
    "cardio_slot_retire": CardioSlotRetire,
    "cardio_slot_reorder": CardioSlotReorder,
}
