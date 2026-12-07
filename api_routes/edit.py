"""PATCH /entities/{kind}/{id} -- edit any field (ticket 32 Phase A).

⚠️ **Field taxonomy (decided, not open; see ticket 32 spec):**

1. **Versioned** (Bucket 1): Read by `mark(day)`. Edited via Supersede/Correct
   routes in versions.py and task_versions.py.
   - allowance.bound, habit.schedule, item.due_date

2. **Refused** (Bucket 2): Changes what a period IS; no continuity to version.
   Return 400 with archive-and-recreate message.
   - allowance.direction, allowance.period, allowance.unit
   - habit.schedule_kind
   - goal.measure_kind, goal.unit

3. **Special-cased** (Bucket 3): Mutable only through an existing verb that
   charges a price. Return 400 pointing at the real verb.
   - goal.target_date (→ extend_goal)
   - goal.kind (→ convert_to_dated)
   - goal.achieved_at, goal.missed_at (→ mark_achieved/mark_missed)
   - item.status (→ complete_task/delete_item)
   - allowance.archived_from (→ archive path)

4. **Plain** (Bucket 4): LVTM-0024 excludes these deliberately.
   - name (habit/allowance/goal)
   - item.body
   - area_id (all four kinds)
   - goal.start_value, goal.target_value, goal.review_cadence_days
   - goal.countdown (ticket 147c; a Dated Goal only, refused in core)
   - motivation.body/caption (handled by api_routes/motivation.py)

D2: `core/` owns every write -- no inline SQL in routes.
D4: Validation happens in `core/`, not the route (bot will use same paths).
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from api_routes.deps import get_conn, get_today
from api_routes.edit_refusals import _PLAIN_FIELDS, _refusal_for
from core.allowances import get_allowance_or_raise
from core.goals import get_live_goal_or_raise
from core.habits import get_habit_or_raise
from core.items import get_item_or_raise

router = APIRouter(prefix="/entities", tags=["entities"])


class EditEntityRequest(BaseModel):
    """PATCH /entities/{kind}/{id} body. Only fields being changed.

    ⚠️ Bucket 1 (Versioned) fields are declared here only to provide helpful
    refusal messages; they cannot be edited directly through this route.
    """
    model_config = ConfigDict(extra="forbid")

    # Bucket 4 fields (plain, editable)
    name: str | None = None
    body: str | None = None
    area_id: int | None = None
    # Goal-specific plain fields (Bucket 4)
    start_value: str | None = None
    target_value: str | None = None
    review_cadence_days: int | None = None
    # Ticket 147c D1. `Any`, like the refused fields below: a bool
    # annotation would let Pydantic coerce `"yes"` or answer 422 before
    # `core.goals_edit` can refuse it in words.
    countdown: Any = None
    # ⚠️ Every refused field below is typed `Any`, deliberately. A narrower
    # annotation (`bound: str | None`) makes Pydantic reject a wrong-typed
    # value BEFORE the handler runs, so `{"bound": 999999}` -- the natural
    # way to send it, and exactly what a caller tries first -- came back
    # `422 Input should be a valid string` instead of the refusal naming the
    # Supersede route. The refusal is the whole point of declaring these; a
    # type error that preempts it hides the one message worth sending.
    # Bucket 1 fields (versioned -- refused here with helpful message)
    bound: Any = None
    schedule: Any = None
    due_date: Any = None
    # Bucket 2 fields (refused)
    direction: Any = None
    period: Any = None
    unit: Any = None
    schedule_kind: Any = None
    measure_kind: Any = None
    # Bucket 3 fields (special-cased)
    target_date: Any = None
    kind: Any = None
    achieved_at: Any = None
    missed_at: Any = None
    status: Any = None
    archived_from: Any = None


def _validate_area_id_edit(conn: sqlite3.Connection, area_id: int) -> None:
    """Validate area_id can be edited to (must exist, not retired)."""
    from core.areas import get_live_area_or_raise

    get_live_area_or_raise(conn, area_id)


@router.patch("/{kind}/{entity_id}")
def edit_entity_route(
    kind: Literal["habit", "allowance", "goal", "task"],
    entity_id: int,
    body: EditEntityRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    """Edit bucket 4 (plain) fields or refuse bucket 1/2/3 fields with reason."""
    # Validate at least one field is being edited
    updates = {
        k: v
        for k, v in body.model_dump().items()
        if v is not None
    }
    if not updates:
        return {"ok": True}  # no-op

    # Validate entity exists (side effect of get_*_or_raise calls)
    if kind == "habit":
        get_habit_or_raise(conn, entity_id)
    elif kind == "allowance":
        get_allowance_or_raise(conn, entity_id)
    elif kind == "goal":
        get_live_goal_or_raise(conn, entity_id)
    else:  # task
        get_item_or_raise(conn, entity_id)

    # ⚠️ Whitelist, never blacklist. The three refusal maps below are keyed
    # by kind, so an earlier blacklist-shaped check let any field belonging
    # to a DIFFERENT kind fall through every branch and reach `_edit_habit`,
    # which reads only `name`/`area_id` and drops the rest -- so
    # `PATCH /entities/habit/1 {"target_date": ...}` answered
    # `200 {"ok": true}` having done nothing. A false success is worse than
    # either a refusal or a missing field: it tells the caller the write
    # landed. Anything not plainly editable for THIS kind is refused here.
    for field in updates:
        if field in _PLAIN_FIELDS[kind]:
            continue
        raise HTTPException(status_code=400, detail=_refusal_for(kind, field))

    # Apply bucket 4 (plain) edits — validation happens in core/, not here (D4)
    try:
        if kind == "habit":
            _edit_habit(conn, entity_id, updates)
        elif kind == "allowance":
            _edit_allowance(conn, entity_id, updates)
        elif kind == "goal":
            _edit_goal(conn, entity_id, updates, today)
        else:  # task
            _edit_task(conn, entity_id, updates)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"ok": True}


def _edit_habit(conn: sqlite3.Connection, habit_id: int, updates: dict[str, object]) -> None:
    """Edit habit's plain fields (name, area_id)."""
    from core.habits_edit import edit_habit

    edit_habit(conn, habit_id, name=updates.get("name"), area_id=updates.get("area_id"))


def _edit_allowance(conn: sqlite3.Connection, allowance_id: int, updates: dict[str, object]) -> None:
    """Edit allowance's plain fields (name, area_id)."""
    from core.allowances import edit_allowance

    edit_allowance(
        conn,
        allowance_id,
        name=updates.get("name"),
        area_id=updates.get("area_id"),
    )


def _edit_goal(conn: sqlite3.Connection, goal_id: int, updates: dict[str, object], today: date) -> None:
    """Edit goal's plain fields (name, area_id, start_value, target_value, review_cadence_days, countdown)."""
    from core.goals_edit import edit_goal

    # Parse goal-specific numeric fields
    start_value = None
    if "start_value" in updates:
        val = updates["start_value"]
        try:
            start_value = int(val) if val is not None else None
        except (ValueError, TypeError) as exc:
            raise ValueError(f"start_value must be an integer, got {val!r}") from exc

    target_value = None
    if "target_value" in updates:
        val = updates["target_value"]
        try:
            target_value = int(val) if val is not None else None
        except (ValueError, TypeError) as exc:
            raise ValueError(f"target_value must be an integer, got {val!r}") from exc

    review_cadence_days = None
    if "review_cadence_days" in updates:
        val = updates["review_cadence_days"]
        if not isinstance(val, int):
            raise ValueError(f"review_cadence_days must be an integer, got {val!r}")
        review_cadence_days = val

    edit_goal(
        conn,
        goal_id,
        name=updates.get("name"),
        area_id=updates.get("area_id"),
        start_value=start_value,
        target_value=target_value,
        review_cadence_days=review_cadence_days,
        countdown=updates.get("countdown"),  # type: ignore[arg-type]
        today=today,
    )


def _edit_task(conn: sqlite3.Connection, item_id: int, updates: dict[str, object]) -> None:
    """Edit task's plain fields (body, area_id)."""
    from core.items_edit import edit_item

    edit_item(conn, item_id, body=updates.get("body"), area_id=updates.get("area_id"))
