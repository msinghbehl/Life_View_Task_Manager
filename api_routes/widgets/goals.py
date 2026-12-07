"""`GoalProgress` and `MeasureChart` (ticket 27).

Both ask their scope for every live Goal matching (measured, for
`MeasureChart`) rather than taking a single `goal_id` up front, matching
`RemainingGauge`/`StreakPanel`'s own "ask the scope for everything
matching" shape and the Area #7 test's own requirement that a brand-new
Area's page needs no id known in advance.

⚠️ **`GoalProgress` is the absorbing side of LVTM-0019.** Its `linked`
block is where a Goal's Habits/Allowances/Tasks actually render --
`api.goal_absorption` computes the identical id sets that
`StreakPanel`/`RemainingGauge`/`FilteredList` *exclude* from their own
standalone lists, so the two sides can never drift apart (one shared
function, read two ways). Each linked entity carries `badged_home_area`:
`True` when its own Area differs from the Goal's -- "how one thing
reaches two Areas without a second tag" (LVTM-0019).
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from api_routes.deps import get_conn, get_today
from api_routes.empty_state import (
    EmptyReason,
    broken_view_state,
    empty_state,
    list_envelope,
)
from api_routes.scope import BrokenViewError, ScopeError, ScopeParams, resolve_scope
from core.goal_extensions import slip_count
from core.goal_progress import LinkedKind, linked_entity_ids, progress_ladder
from core.goal_readings import current_value, list_live_readings
from core.goal_readings import progress as goal_progress_fraction
from core.goal_weekly import week_so_far, weekly_reading, weekly_series
from core.goals import goal_status
from core.views import Scope

router = APIRouter(prefix="/widgets", tags=["widgets"])


def _fraction_to_json(value: Fraction | None) -> dict[str, int] | None:
    if value is None:
        return None
    return {"numerator": value.numerator, "denominator": value.denominator}


def _live_goals_in_scope(conn: sqlite3.Connection, scope: Scope) -> list[sqlite3.Row]:
    if scope.all_areas:
        return conn.execute("SELECT * FROM goal_live ORDER BY id").fetchall()
    placeholders = ",".join("?" for _ in scope.area_ids)
    return conn.execute(
        f"SELECT * FROM goal_live WHERE area_id IN ({placeholders}) ORDER BY id",
        tuple(scope.area_ids),
    ).fetchall()


def _resolve_or_broken(
    conn: sqlite3.Connection, params: ScopeParams
) -> tuple[Scope | None, dict[str, Any] | None]:
    try:
        return resolve_scope(conn, params), None
    except BrokenViewError as exc:
        return None, list_envelope([], broken_view_state(str(exc)))
    except ScopeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


_LINKED_TABLE = {
    LinkedKind.HABIT: ("habit", "name"),
    LinkedKind.ALLOWANCE: ("allowance", "name"),
    LinkedKind.TASK: ("item", "body"),
}


def _linked_block(conn: sqlite3.Connection, goal_id: int, goal_area_id: int, kind: LinkedKind) -> list[dict[str, Any]]:
    table, name_column = _LINKED_TABLE[kind]
    # ⚠️ A Task also reports `status` and `due_date`: "what serves it" shows
    # whether it is done and when it is due. Habits/Allowances have neither.
    extra = ", status, due_date" if kind is LinkedKind.TASK else ""
    entries = []
    for entity_id in linked_entity_ids(conn, goal_id, kind):
        row = conn.execute(
            f"SELECT id, {name_column} AS name, area_id{extra} FROM {table} WHERE id = ?",
            (entity_id,),
        ).fetchone()
        if row is None:  # pragma: no cover - defensive; link integrity guaranteed at write time
            continue
        entry = {
            "id": row["id"],
            "name": row["name"],
            "home_area_id": row["area_id"],
            "badged_home_area": row["area_id"] != goal_area_id,
        }
        if kind is LinkedKind.TASK:
            entry["status"] = row["status"]
            entry["due_date"] = row["due_date"]
        entries.append(entry)
    return entries


def _weekly_fields(conn: sqlite3.Connection, row: sqlite3.Row, today: date) -> dict[str, Any]:
    """LVTM-0041: a `level` Goal's weekly figures. A `sum` Goal has none."""
    if row["measure_kind"] != "level":
        return {"current_week_start": None, "current_source": None, "week_so_far": None, "weekly": []}
    now = weekly_reading(conn, row["id"], on=today)
    so_far = week_so_far(conn, row["id"], on=today)
    return {
        "current_week_start": None if now.week_start is None else now.week_start.isoformat(),
        "current_source": now.source,
        "week_so_far": None if so_far is None else {"value": so_far.value, "count": so_far.count},
        "weekly": [
            {"week_start": w.week_start.isoformat(), "value": w.value, "count": w.count}
            for w in weekly_series(conn, row["id"])
            if w.week_start is not None
        ],
    }


@router.get("/goal-progress")
def goal_progress_widget(
    area_id: list[int] | None = Query(default=None),
    all_areas: bool = Query(default=False),
    view_id: int | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    scope, broken = _resolve_or_broken(conn, ScopeParams(area_id, all_areas, view_id))
    if broken is not None:
        return broken
    assert scope is not None

    items = []
    for row in _live_goals_in_scope(conn, scope):
        ladder = progress_ladder(conn, row["id"], today=today)
        items.append(
            {
                "goal_id": row["id"],
                "name": row["name"],
                "area_id": row["area_id"],
                "kind": row["kind"],
                "status": goal_status(conn, row["id"]).value,
                # Ticket 161 D3: a closed Goal's pill names its date.
                "target_date": row["target_date"],
                "closed_on": row["achieved_at"] or row["missed_at"],
                "pinned": bool(row["pinned"]),
                # Ticket 147c D1: the Goal block's "Count down every morning".
                "countdown": bool(row["countdown"]),
                # Ticket 163 D4: the Extend choice's "Uses 1 of 3 extensions".
                "slip_count": slip_count(conn, row["id"]),
                **_weekly_fields(conn, row, today),
                "rung": ladder.rung.value,
                "fraction": _fraction_to_json(ladder.fraction),
                "linked": {
                    "habits": _linked_block(conn, row["id"], row["area_id"], LinkedKind.HABIT),
                    "allowances": _linked_block(conn, row["id"], row["area_id"], LinkedKind.ALLOWANCE),
                    "tasks": _linked_block(conn, row["id"], row["area_id"], LinkedKind.TASK),
                },
            }
        )

    items.sort(key=lambda e: (not e["pinned"], e["goal_id"]))

    if items:
        return list_envelope(items, None)
    return list_envelope(
        [], empty_state(EmptyReason.EMPTY_AND_CORRECT, "No Goals in this scope yet.")
    )


@router.get("/measure-chart")
def measure_chart(
    area_id: list[int] | None = Query(default=None),
    all_areas: bool = Query(default=False),
    view_id: int | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    scope, broken = _resolve_or_broken(conn, ScopeParams(area_id, all_areas, view_id))
    if broken is not None:
        return broken
    assert scope is not None

    items = []
    for row in _live_goals_in_scope(conn, scope):
        if row["measure_kind"] is None:
            continue
        readings = [
            {
                "id": r["id"],
                "amount": r["amount"],
                "occurred_on": r["occurred_on"],
                "note": r["note"],
            }
            for r in list_live_readings(conn, row["id"])
        ]
        items.append(
            {
                "goal_id": row["id"],
                "name": row["name"],
                "area_id": row["area_id"],
                "unit": row["unit"],
                "measure_kind": row["measure_kind"],
                "start_value": row["start_value"],
                "target_value": row["target_value"],
                "current_value": current_value(conn, row["id"], today=today),
                "progress": _fraction_to_json(goal_progress_fraction(conn, row["id"], today=today)),
                **_weekly_fields(conn, row, today),
                "readings": readings,
                "pinned": bool(row["pinned"]),
            }
        )

    items.sort(key=lambda e: (not e["pinned"], e["goal_id"]))

    if items:
        return list_envelope(items, None)
    return list_envelope(
        [], empty_state(EmptyReason.EMPTY_AND_CORRECT, "No Measured Goals in this scope yet.")
    )
