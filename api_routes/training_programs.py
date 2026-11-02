"""Program and Card configuration routes (ticket 107c) -- a thin HTTP
layer over `core.training.programs`, which already owns every rule (D2/D4). No
new core rule, no new migration; Slot routes live in
`api_routes/training_slots.py` to keep both files under this project's
~300-line convention.

⚠️ **Every request body below is `extra="forbid"`.** A field belonging
to a different entity kind (e.g. a Slot's `target_sets` sent to
`PATCH /programs/{id}`) is simply not declared on that model, so FastAPI
refuses it with 422 before any handler code runs -- this is ticket 32's
whitelist-not-blacklist mechanic, expressed here as "the model doesn't
know that field exists" rather than a lookup table, since each kind
already gets its own route and its own model (unlike the generic
`PATCH /entities/{kind}/{id}` in `api_routes/edit.py`, which has to
disambiguate a shared body against four kinds).

⚠️ **`position` is typed `Any`, deliberately -- not `int`.** Pydantic's
`int` field silently accepts a JSON `true`/`false` and coerces it to the
Python int `1`/`0` (`isinstance(True, int)` is `True` in Python), which
would launder a bool past `core.training.slots._validate_position`'s own explicit
`isinstance(value, bool)` guard before that guard ever saw the original
value. Declaring `Any` and forwarding the raw wire value unchanged is
what lets `core`'s guard actually see the bool -- the same reasoning
`api_routes/edit.py` already documents for refused fields, applied here
for a different reason (there: pre-empting a refusal message; here:
pre-empting silent coercion).

⚠️ **404 vs 400, consistently:** every route first resolves the
path-segment id with a plain existence check (`get_*_or_raise`, not the
`_live` variant) and maps a miss to 404 -- mirroring
`api_routes/motivation.py`'s `patch_motivation_route`. Only after that do
we call the actual `core` mutator, whose own `ValueError` (soft-deleted,
invalid field, "at least one field to edit") becomes 400. This is what
lets `PATCH /programs/{id} {}` (nothing to edit) come back 400 rather
than a false `{"ok": true}` -- `core.training.programs.edit_program` already
refuses an all-default call (CLAUDE.md: "a write that changes nothing
must never answer ok"), so this route only has to surface it.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from api_routes.training_slots import _slot_summary
from core.training.programs import (
    create_card,
    create_program,
    delete_card,
    delete_program,
    edit_card,
    edit_program,
    get_card_or_raise,
    get_program_or_raise,
    live_cards_for_program,
    reorder_cards,
)
from core.training.slots import live_slots_for_card

router = APIRouter(tags=["training"])


def _program_summary(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "area_id": row["area_id"],
        "habit_id": row["habit_id"],
        "name": row["name"],
        "active": bool(row["active"]),
        "deleted": row["deleted_at"] is not None,
    }


def _card_summary(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "program_id": row["program_id"],
        "name": row["name"],
        "position": row["position"],
        "deleted": row["deleted_at"] is not None,
    }


class CreateProgramRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area_id: int
    name: str
    habit_id: int | None = None
    active: bool = True


class EditProgramRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    area_id: int | None = None
    habit_id: int | None = None
    active: bool | None = None


class CreateCardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    position: Any = None


class EditCardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None


class ReorderCardsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_ids: list[int]


# ---------------------------------------------------------------------------
# Program
# ---------------------------------------------------------------------------


@router.get("/programs")
def list_programs_route(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
    rows = conn.execute("SELECT * FROM program_live ORDER BY id").fetchall()
    return [_program_summary(row) for row in rows]


@router.get("/programs/{program_id}")
def get_program_route(
    program_id: int, conn: sqlite3.Connection = Depends(get_conn)
) -> dict[str, object]:
    try:
        program = get_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    cards = []
    for card in live_cards_for_program(conn, program_id):
        cards.append(
            {
                **_card_summary(card),
                "slots": [_slot_summary(slot) for slot in live_slots_for_card(conn, card["id"])],
            }
        )
    return {**_program_summary(program), "cards": cards}


@router.post("/programs", status_code=201)
def create_program_route(
    body: CreateProgramRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        program_id = create_program(
            conn,
            body.area_id,
            body.name,
            today=today,
            habit_id=body.habit_id,
            active=body.active,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": program_id}


@router.patch("/programs/{program_id}")
def edit_program_route(
    program_id: int,
    body: EditProgramRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        get_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    # `habit_id` needs a three-way read: "not mentioned" (leave
    # `core.training.programs.edit_program`'s own `_UNSET` sentinel default alone),
    # `null` (explicitly clear the link), or a real id. Only the middle
    # case is indistinguishable from "not mentioned" by value alone, which
    # is exactly what `model_fields_set` (Pydantic's own record of which
    # keys the caller actually sent) resolves -- so `habit_id` is passed
    # through to `core` only when the caller's JSON body actually named it.
    edit_kwargs: dict[str, object] = {}
    if "habit_id" in body.model_fields_set:
        edit_kwargs["habit_id"] = body.habit_id

    try:
        edit_program(
            conn,
            program_id,
            name=body.name,
            area_id=body.area_id,
            active=body.active,
            today=today,
            **edit_kwargs,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.delete("/programs/{program_id}", status_code=204)
def delete_program_route(
    program_id: int, conn: sqlite3.Connection = Depends(get_conn)
) -> Response:
    try:
        get_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        delete_program(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Card
# ---------------------------------------------------------------------------


@router.post("/programs/{program_id}/cards", status_code=201)
def create_card_route(
    program_id: int,
    body: CreateCardRequest,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    try:
        get_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        card_id = create_card(conn, program_id, body.name, position=body.position)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": card_id}


@router.patch("/cards/{card_id}")
def edit_card_route(
    card_id: int,
    body: EditCardRequest,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    try:
        get_card_or_raise(conn, card_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        edit_card(conn, card_id, name=body.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.delete("/cards/{card_id}", status_code=204)
def delete_card_route(card_id: int, conn: sqlite3.Connection = Depends(get_conn)) -> Response:
    try:
        get_card_or_raise(conn, card_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        delete_card(conn, card_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(status_code=204)


@router.put("/programs/{program_id}/cards/order")
def reorder_cards_route(
    program_id: int,
    body: ReorderCardsRequest,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    try:
        get_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        reorder_cards(conn, program_id, body.card_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}
