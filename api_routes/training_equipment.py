"""The equipment inventory's HTTP surface (ticket 112b) -- a thin layer
over `core.training.equipment` (ticket 112a), matching every other training route's
own convention: this module validates nothing about the domain itself,
only translates `core`'s `ValueError` into 400.

⚠️ **`available` is typed `bool`, not `Any`.** Every other training route's
`Any`-typed field (`reps`/`load`/`rir`/`target_sets`/...) exists to stop
Pydantic's `int` coercion from laundering a JSON `true`/`false` into `1`/`0`
*before* `core`'s own `isinstance(x, bool)` guard ever sees it. That hazard
is specific to fields that are genuinely amounts/counts masquerading as
bools. `available` has no such double life -- it IS a boolean, so the
ordinary Pydantic `bool` field is the correct, narrower type here, not a
missed case of the other routes' pattern.

⚠️ **No `get_or_raise` existence check precedes the `core` call.**
`core.training.equipment` has no row-by-id existence concept to check first --
`is_available`/`set_available` validate `equipment` against the fixed
12-value `EQUIPMENT` enum themselves and raise a plain `ValueError` for
anything off that list (unlike `training_slots.py`'s 404-vs-400 split,
which exists because THAT module's ids come from an autoincrementing
table a row can genuinely be missing from). An unknown equipment class
is therefore a 400 here, like every other `core`-raised `ValueError` on
this route, never a 404 -- there is no id to have "not found".

⚠️ **A no-op write is refused, not swallowed into a false `{"ok": true}`**
(CLAUDE.md) -- `core.training.equipment.set_available` already raises `ValueError`
when `available` already matches the stored value; this route's only job
is to surface that as 400, matching `training_slots.py`'s "at least one
field to edit" precedent for the identical shape of refusal.
"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn
from core.training.equipment import list_inventory, set_available

router = APIRouter(tags=["training-equipment"])


class SetEquipmentAvailableRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available: bool


def _equipment_row(row: sqlite3.Row) -> dict[str, object]:
    return {"equipment": row["equipment"], "available": bool(row["available"])}


@router.get("/equipment")
def list_equipment_route(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict[str, object]]:
    """Every one of the 12 fixed equipment classes and whether it is
    marked available right now -- `core.training.equipment.list_inventory`'s own
    alphabetical order, unchanged. A plain read: nothing here can 404 or
    400, since the migration seeds all 12 rows unconditionally."""
    return [_equipment_row(row) for row in list_inventory(conn)]


@router.patch("/equipment/{equipment}")
def set_equipment_available_route(
    equipment: str,
    body: SetEquipmentAvailableRequest,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    """Toggle one equipment class. Returns the row's new state (not a bare
    `{"ok": true}`) so the caller can show exactly what changed -- the
    ticket's own "say which class was turned off, and that it can be
    turned back on" requirement reads directly off this response, with no
    extra round trip to `GET /equipment` needed to confirm what just
    happened.

    ⚠️ Marking a class unavailable never touches `prescribed_set` --
    `core.training.equipment` is read live by whatever still-to-come suggestion
    logic consults it (ticket 110), never joined into a frozen Session's
    history. `tests/test_equipment.py::TestUnavailableNeverTouchesFrozen
    History` already proves `core.training.equipment.set_available` itself keeps
    that promise; this route adds no write of its own beyond the single
    `core` call.
    """
    try:
        set_available(conn, equipment, body.available)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"equipment": equipment, "available": body.available}
