"""Cardio Slot routes and the add-your-own cardio Exercise (ticket 176 D1/D2),
a thin HTTP layer over `core.training.cardio_slots` and
`core.training.exercises.add_cardio_exercise`.

The shapes and codes mirror `api_routes/training_slots.py`: a missing Card or
Slot is a 404, core's `ValueError` a 400, a `SlotConflict` (a second live
cardio Slot of one exercise on a Card) a 409. The figures are `Any` so a JSON
`true` reaches core's bool guards instead of being coerced to `1`.

`PATCH` forwards only the keys the body names (`model_fields_set`): `null`
clears `increment` or `notes`, and a key left out is left alone. An edit
that changes nothing is core's 400, never `{"ok": true}`.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn
from core.training.cardio_slots import (
    create_cardio_slot,
    delete_cardio_slot,
    edit_cardio_slot,
    reorder_cardio_slots,
)
from core.training.exercises import add_cardio_exercise
from core.training.programs import get_card_or_raise
from core.training.slot_rules import SlotConflict

router = APIRouter(tags=["training"])


class AddCardioExerciseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    equipment: str | None = None


class CreateCardioSlotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exercise_id: int
    min_lo: Any
    min_hi: Any
    zone: Any
    increment: Any = None
    notes: Any = None
    position: Any = None


class EditCardioSlotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exercise_id: Any = None
    min_lo: Any = None
    min_hi: Any = None
    zone: Any = None
    increment: Any = None
    notes: Any = None


class ReorderCardioSlotsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot_ids: list[int]


def _require_card(conn: sqlite3.Connection, card_id: int) -> None:
    try:
        get_card_or_raise(conn, card_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _require_slot(conn: sqlite3.Connection, slot_id: int) -> None:
    if conn.execute("SELECT 1 FROM cardio_slot WHERE id = ?", (slot_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail=f"cardio slot id={slot_id} does not exist")


def _refusal(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=409 if isinstance(exc, SlotConflict) else 400, detail=str(exc))


@router.post("/exercises/cardio", status_code=201)
def add_cardio_exercise_route(
    body: AddCardioExerciseRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    try:
        return {"id": add_cardio_exercise(conn, body.name, body.equipment)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/cards/{card_id}/cardio-slots", status_code=201)
def create_cardio_slot_route(
    card_id: int, body: CreateCardioSlotRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    _require_card(conn, card_id)
    try:
        slot_id = create_cardio_slot(
            conn, card_id, body.exercise_id, body.min_lo, body.min_hi, body.zone,
            increment=body.increment, notes=body.notes, position=body.position,
        )
    except ValueError as exc:
        raise _refusal(exc) from exc
    return {"id": slot_id}


@router.patch("/cardio-slots/{slot_id}")
def edit_cardio_slot_route(
    slot_id: int, body: EditCardioSlotRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    _require_slot(conn, slot_id)
    try:
        edit_cardio_slot(conn, slot_id, **{key: getattr(body, key) for key in body.model_fields_set})
    except ValueError as exc:
        raise _refusal(exc) from exc
    return {"ok": True}


@router.delete("/cardio-slots/{slot_id}", status_code=204)
def delete_cardio_slot_route(slot_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> Response:
    _require_slot(conn, slot_id)
    try:
        delete_cardio_slot(conn, slot_id)
    except ValueError as exc:
        raise _refusal(exc) from exc
    return Response(status_code=204)


@router.put("/cards/{card_id}/cardio-slots/order")
def reorder_cardio_slots_route(
    card_id: int, body: ReorderCardioSlotsRequest, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    _require_card(conn, card_id)
    try:
        reorder_cardio_slots(conn, card_id, body.slot_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}
