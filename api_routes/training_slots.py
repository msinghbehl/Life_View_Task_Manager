"""Slot configuration routes (ticket 107c) -- one Exercise-plus-
prescription line on a Card, a thin HTTP layer over `core.training.slots`. Split
out of `api_routes/training_programs.py` purely to keep both files under
this project's ~300-line convention, mirroring `core/training/slots.py`'s own
split off `core/training/programs.py`.

⚠️ **`target_sets`/`rep_lo`/`rep_hi`/`load`/`position` are typed `Any`,
deliberately -- never `int`.** Pydantic's `int` field type silently
accepts a JSON `true`/`false` and coerces it to the Python int `1`/`0`
(`isinstance(True, int)` is `True` in Python), which would launder a bool
past `core.training.slots._validate_prescription`/`_validate_position`'s own
explicit `isinstance(value, bool)` guards before either guard ever saw
the original value -- exactly the "must not coerce with `int(...)` before
calling `core`" trap the ticket calls out, one layer up the stack (in
Pydantic's own field coercion rather than a route's own cast). Declaring
`Any` and forwarding the wire value unchanged is what lets `core`'s
guards actually see the bool, or the float `22.5` (which Pydantic *does*
reject correctly for a typed `int` field -- but the bool case is silent,
so every prescription-shaped field gets the same `Any` treatment for
consistency, matching `api_routes/edit.py`'s existing precedent for a
different reason: there, pre-empting a refusal message; here, pre-empting
silent coercion).

⚠️ **404 vs 400:** `get_slot_or_raise`/`get_card_or_raise` (plain
existence) map a miss to 404; `core.training.slots`'s own `ValueError` (soft-
deleted, bad prescription, "at least one field to edit") maps to 400 --
mirroring `api_routes/training_programs.py`.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn
from core.training.programs import get_card_or_raise
from core.training.slots import (
    create_slot,
    delete_slot,
    edit_slot,
    get_slot_or_raise,
    reorder_slots,
)

router = APIRouter(tags=["training"])


def _slot_summary(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "card_id": row["card_id"],
        "exercise_id": row["exercise_id"],
        "position": row["position"],
        "target_sets": row["target_sets"],
        "rep_lo": row["rep_lo"],
        "rep_hi": row["rep_hi"],
        "load": row["load"],
        "increment": row["increment"],
        "deleted": row["deleted_at"] is not None,
    }


class CreateSlotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exercise_id: int
    target_sets: Any
    rep_lo: Any
    rep_hi: Any
    load: Any
    position: Any = None
    # `Any`, same reasoning as `target_sets`/`rep_lo`/`rep_hi`/`load` above
    # -- a typed `int | None` would let Pydantic coerce a JSON `true` to
    # the int `1` before `core.training.slots._validate_increment`'s own
    # `isinstance(x, bool)` guard ever saw it. `None` here is a plain
    # default (no override at creation), not the clear-vs-omit ambiguity
    # `EditSlotRequest` has -- there is no stored value yet to distinguish
    # "omitted" from "clear".
    increment: Any = None


class EditSlotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exercise_id: int | None = None
    target_sets: Any = None
    rep_lo: Any = None
    rep_hi: Any = None
    load: Any = None
    # `Any`, same bool-coercion reasoning as the other prescription
    # fields. `None` is a LEGAL value here (clear the override), so the
    # route below reads `model_fields_set` to tell "omitted" apart from
    # "explicitly sent null" -- mirroring `api_routes/training_programs
    # .py`'s own `habit_id` three-way read.
    increment: Any = None


class ReorderSlotsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot_ids: list[int]


@router.post("/cards/{card_id}/slots", status_code=201)
def create_slot_route(
    card_id: int,
    body: CreateSlotRequest,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    try:
        get_card_or_raise(conn, card_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        slot_id = create_slot(
            conn,
            card_id,
            body.exercise_id,
            body.target_sets,
            body.rep_lo,
            body.rep_hi,
            body.load,
            position=body.position,
            increment=body.increment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": slot_id}


@router.patch("/slots/{slot_id}")
def edit_slot_route(
    slot_id: int,
    body: EditSlotRequest,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    try:
        get_slot_or_raise(conn, slot_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    # `increment` needs the same three-way read `api_routes/training_
    # programs.py::edit_program_route` already does for `habit_id`: `null`
    # (clear the override) must reach `core.training.slots.edit_slot` as an explicit
    # `increment=None`, while "not mentioned at all" must leave `edit_slot`'s
    # own `_UNSET` sentinel default alone. `model_fields_set` is Pydantic's
    # own record of which keys the caller's JSON body actually named, which
    # is the only way to tell those two apart (both read as `None` by value).
    edit_kwargs: dict[str, object] = {}
    if "increment" in body.model_fields_set:
        edit_kwargs["increment"] = body.increment

    try:
        edit_slot(
            conn,
            slot_id,
            exercise_id=body.exercise_id,
            target_sets=body.target_sets,
            rep_lo=body.rep_lo,
            rep_hi=body.rep_hi,
            load=body.load,
            **edit_kwargs,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.delete("/slots/{slot_id}", status_code=204)
def delete_slot_route(slot_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> Response:
    try:
        get_slot_or_raise(conn, slot_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        delete_slot(conn, slot_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(status_code=204)


@router.put("/cards/{card_id}/slots/order")
def reorder_slots_route(
    card_id: int,
    body: ReorderSlotsRequest,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    try:
        get_card_or_raise(conn, card_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        reorder_slots(conn, card_id, body.slot_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}
