"""`GET /programs/{id}/block-review`, `POST .../generate`, `POST
.../apply` -- ticket 113's HTTP surface over `core.training.block_review`/
`core.training.block_review_gate`/`core.training.block_review_diff`/`core.training.block`.
Those four `core` modules shipped first with no route at all; this file
is what makes the feature reachable.

⚠️ **GET never generates.** It composes three plain reads
(`core.training.block.current_block_for`/`block_should_end`,
`core.training.block_review_gate.assess_data_gate`,
`core.coaching_note.latest_coaching_note_for`) and calls no `ModelCaller`
-- see `tests/test_api_block_review.py::TestGetNeverGenerates`, which
spies on `api_routes.deps.get_model_caller` the way
`tests/test_api_progression.py::TestNoLLM` spies on
`clients.openrouter.make_model_caller`.

⚠️ **`generate` is idempotent per Block.** `core.training.block_review
.generate_block_review` already makes a second call against the SAME
`today` return `"not_due"` (the reviewed Block closed and a fresh one
opened, which is not due yet) -- see that module's own `TestOneCallPerBlock`
core test. That alone satisfies "the model is called at most once per
Block", but a `"not_due"` response with nothing else would read, to a
caller that just asked for a review, as if nothing had happened. This
route therefore replays the most recently reviewed Block's own stored
note (`_already_reviewed_block`) whenever `core` reports `"not_due"`,
rather than returning an empty response -- the model is still called
zero additional times either way.

⚠️ **`apply` is the one write path onto a Slot**, reached only behind an
explicit `confirmed: true` and only for the `selected_slot_ids` the
caller names -- opt-IN per slot, mirroring `api_routes/sweep.py`'s own
`selected_item_ids` shape, never a whole-program all-or-nothing switch.
`core.training.block_review_diff.apply_program_diff` already writes every
entry handed to it in one pass with no partial-apply inside the
function; this route's only added job is turning a selection into the
filtered entry list and requiring the confirmation gate LVTM-0009/
LVTM-0029 demand for a Program-shaped write.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from api_routes.deps import get_conn, get_model_caller, get_today
from core.training.block_review import BlockReviewResult, find_weight_goal_id, generate_block_review
from core.training.block_review_diff import apply_program_diff, build_program_diff
from core.training.block_review_gate import assess_data_gate, refusal_message
from core.coaching_note import latest_coaching_note_for
from core.model_caller import ModelCaller
from core.training.programs import get_live_program_or_raise
from core.training.block import block_should_end, current_block_for, period_key_for_block

router = APIRouter(tags=["training-block-review"])

NO_WEIGHT_GOAL_DETAIL = "no weight Goal configured yet (expected a live Goal with unit=POUNDS)"


class BlockReviewApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # ⚠️ The ✅ gate itself (LVTM-0009/LVTM-0029's *shape*, not their
    # exemption -- a Program fails 0029's "whole config in one sentence"
    # test outright). Required, not defaulted: an omitted field must
    # refuse, never silently apply nothing as though that were success.
    confirmed: bool
    # Opt-IN per Slot (`api_routes/sweep.py`'s own `selected_item_ids`
    # shape) -- an empty list is a legitimate "reviewed, approved
    # nothing" outcome, not an error.
    selected_slot_ids: list[int] = Field(default_factory=list)


def _serialize_block(block: sqlite3.Row) -> dict[str, object]:
    return {
        "id": int(block["id"]),
        "started_on": block["started_on"],
        "ended_on": block["ended_on"],
    }


def _serialize_note(note: sqlite3.Row | None) -> dict[str, object] | None:
    if note is None:
        return None
    return {"id": int(note["id"]), "body": note["body"], "created_at": note["created_at"]}


def _serialize_gate(gate: dict[str, object]) -> dict[str, object]:
    shortfalls = list(gate["shortfalls"])  # type: ignore[arg-type]
    return {
        "ok": gate["ok"],
        "shortfalls": shortfalls,
        "message": refusal_message(shortfalls) if shortfalls else None,
    }


def _serialize_result(result: BlockReviewResult) -> dict[str, object]:
    return {
        "status": result.status,
        "block_id": result.block_id,
        "shortfalls": result.shortfalls,
        "message": result.message,
        "note": result.note,
        "diff": result.diff,
    }


def _require_weight_goal_id(conn: sqlite3.Connection) -> int:
    weight_goal_id = find_weight_goal_id(conn)
    if weight_goal_id is None:
        raise HTTPException(status_code=400, detail=NO_WEIGHT_GOAL_DETAIL)
    return weight_goal_id


def _already_reviewed_block(
    conn: sqlite3.Connection, program_id: int
) -> tuple[sqlite3.Row, sqlite3.Row] | None:
    """The most recently CLOSED Block for this Program that already has
    a stored note, if any -- `generate_block_review` always stores the
    note and closes the Block together on its one success path, so the
    most recent closed Block is the most recent review. Used only to
    replay an already-generated result when `core` reports `"not_due"`
    on a second call -- never to decide whether to call the model."""
    row = conn.execute(
        "SELECT * FROM training_block WHERE program_id = ? AND ended_on IS NOT NULL "
        "ORDER BY id DESC LIMIT 1",
        (program_id,),
    ).fetchone()
    if row is None:
        return None
    note = latest_coaching_note_for(conn, period_key_for_block(int(row["id"])))
    if note is None:
        return None
    return row, note


@router.get("/programs/{program_id}/block-review")
def get_block_review_route(
    program_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        get_live_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    weight_goal_id = _require_weight_goal_id(conn)

    block = current_block_for(conn, program_id, today)
    due = block_should_end(conn, program_id, today)
    gate = assess_data_gate(conn, program_id, weight_goal_id, today)
    note = latest_coaching_note_for(conn, period_key_for_block(int(block["id"])))

    return {
        "program_id": program_id,
        "block": _serialize_block(block),
        "due": due,
        "gate": _serialize_gate(gate),
        "note": _serialize_note(note),
    }


@router.post("/programs/{program_id}/block-review/generate")
def generate_block_review_route(
    program_id: int,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
    model: ModelCaller = Depends(get_model_caller),
) -> dict[str, object]:
    try:
        get_live_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    weight_goal_id = _require_weight_goal_id(conn)

    result = generate_block_review(conn, program_id, weight_goal_id, model, today)
    if result.status != "not_due":
        return _serialize_result(result)

    replay = _already_reviewed_block(conn, program_id)
    if replay is None:
        return _serialize_result(result)

    block_row, note_row = replay
    diff = build_program_diff(conn, program_id)
    return {
        "status": "generated",
        "block_id": int(block_row["id"]),
        "shortfalls": [],
        "message": None,
        "note": note_row["body"],
        "diff": diff,
    }


@router.post("/programs/{program_id}/block-review/apply")
def apply_block_review_route(
    program_id: int,
    body: BlockReviewApplyRequest,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    try:
        get_live_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if not body.confirmed:
        raise HTTPException(
            status_code=400, detail="apply requires explicit confirmation (confirmed=true)"
        )

    diff = build_program_diff(conn, program_id)
    diff_slot_ids = {int(entry["slot_id"]) for entry in diff}
    unknown = [sid for sid in body.selected_slot_ids if sid not in diff_slot_ids]
    if unknown:
        raise HTTPException(status_code=400, detail=f"unknown slot id(s) in selection: {unknown}")

    selected = set(body.selected_slot_ids)
    filtered = [entry for entry in diff if int(entry["slot_id"]) in selected]
    written = apply_program_diff(conn, filtered)
    return {"ok": True, "written": written}
