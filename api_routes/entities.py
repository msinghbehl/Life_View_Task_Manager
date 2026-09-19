"""`POST /entities` -- closes ticket 28's biggest documented gap: the web
UI's `CreateEntityForm` was built against this exact contract while
phase 6 shipped with no route to receive it (`web/src/lib/gapApi.ts`'s
own docstring flagged it `NOT_YET_ON_SERVER`).

This is the one place a Habit's schedule, an Allowance's direction/
period/bound, or a Task/Goal's Area is ever set by hand -- LVTM-0009
("the bot records events; the web UI configures") is what puts entity
creation here rather than in a Telegram chat flow.

⚠️ A Goal created here is always Open-ended and unmeasured: the form
does not yet collect a Goal's kind (dated/open-ended) or its measure
fields (unit/start/target). That is a separate, narrower gap in
`CreateEntityForm` itself, not something this route should guess at --
an under-specified Goal is a safe default (no target_date to get wrong),
where guessing a Dated Goal's `target_date` would not be.

When `from_item_id` is present, the caller is completing a Promote
(Idea->Task/Goal/Habit or Task->Habit, `core.promote`'s four legal
transitions) -- this route creates the target row first, then performs
the link, exactly matching `core.promote.promote`'s own documented
contract ("the caller is responsible for creating the target entity
first"). Allowance is not a legal Promote target (`core.promote`'s own
`_LEGAL_PROMOTIONS`), so `from_item_id` alongside `kind=allowance` is
rejected rather than silently ignored.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn, get_today
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.goals import GoalKind, create_goal
from core.habits import ScheduleKind, create_habit
from core.items import Kind, create_item
from core.promote import PromotedToKind, promote, validate_promotable_source
from core.sources import Source
from core.units import Unit

router = APIRouter(prefix="/entities", tags=["entities"])

_PROMOTE_TARGET_KIND: dict[str, PromotedToKind] = {
    "task": PromotedToKind.TASK,
    "goal": PromotedToKind.GOAL,
    "habit": PromotedToKind.HABIT,
}


class CreateEntityRequest(BaseModel):
    kind: Literal["habit", "goal", "task", "allowance"]
    name: str
    area_id: int
    from_item_id: int | None = None
    direction: Literal["cap", "floor"] | None = None
    schedule_kind: Literal["weekday_set", "n_per_week"] | None = None
    weekdays: list[int] | None = None
    n_per_week: int | None = None
    period: Literal["day", "week", "month"] | None = None
    amount: str | None = None
    unit: str | None = None


def _create_habit(conn: sqlite3.Connection, body: CreateEntityRequest, today: date) -> int:
    if body.schedule_kind is None:
        raise ValueError("a Habit requires schedule_kind")
    return create_habit(
        conn,
        body.area_id,
        body.name,
        ScheduleKind(body.schedule_kind),
        today,
        weekdays=body.weekdays,
        n_per_week=body.n_per_week,
    )


def _create_allowance(conn: sqlite3.Connection, body: CreateEntityRequest, today: date) -> int:
    if body.direction is None or body.period is None or body.amount is None or body.unit is None:
        raise ValueError("an Allowance requires direction, period, amount and unit")
    try:
        unit = Unit(body.unit)
    except ValueError as exc:
        raise ValueError(f"unknown unit {body.unit!r}") from exc
    bound_amount = unit.parse(body.amount)
    return create_allowance(
        conn,
        body.area_id,
        body.name,
        Direction(body.direction),
        AllowancePeriod(body.period),
        unit,
        bound_amount,
        today,
    )


def _create_goal(conn: sqlite3.Connection, body: CreateEntityRequest) -> int:
    return create_goal(conn, body.area_id, body.name, GoalKind.OPEN_ENDED)


def _create_task(conn: sqlite3.Connection, body: CreateEntityRequest) -> int:
    return create_item(conn, Kind.TASK, body.name, body.area_id, source=Source.WEB)


@router.post("", status_code=201)
def create_entity_route(
    body: CreateEntityRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    # ⚠️ EVERY promote precondition is checked before anything is created.
    # Each `core` create commits internally, and `core.promote` requires
    # the target to exist first, so a promote that fails *after* creation
    # returns 400 while leaving a fully-committed, permanently orphaned
    # Habit/Goal/Task behind. Pre-checking only the Allowance case (as
    # this route first did) left every other failure -- a source already
    # Promoted, soft-deleted, or of an illegal kind -- leaking a row.
    target_kind = _PROMOTE_TARGET_KIND.get(body.kind)
    if body.from_item_id is not None:
        if target_kind is None:
            raise HTTPException(
                status_code=400, detail=f"{body.kind} cannot be a Promote target"
            )
        try:
            validate_promotable_source(conn, body.from_item_id, target_kind)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        if body.kind == "habit":
            entity_id = _create_habit(conn, body, today)
        elif body.kind == "allowance":
            entity_id = _create_allowance(conn, body, today)
        elif body.kind == "goal":
            entity_id = _create_goal(conn, body)
        else:
            entity_id = _create_task(conn, body)

        if body.from_item_id is not None:
            assert target_kind is not None  # guaranteed by the check above
            promote(conn, body.from_item_id, target_kind, entity_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"id": entity_id}
