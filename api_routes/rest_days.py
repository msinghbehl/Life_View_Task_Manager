"""The standing rest-day rule — `GET`/`PUT /rest-days` (ticket 103).

⚠️ A rest day is **not** a recurring freeze. A freeze pauses the whole
period containing it (`any_pause_covers` tests overlap), so a standing
Saturday freeze would permanently excuse every n-per-week Habit and every
weekly/monthly Allowance. A rest day excuses only a period that IS that
day. See `core/rest_days.py` for the measured numbers.

⚠️ `PUT`, not `PATCH`, and it appends rather than updates: the rule is
versioned (LVTM-0024) so changing it must never re-judge a past
Saturday. `effective_from` therefore defaults to **tomorrow**, never
today — the same "a change lands at the next boundary" rule
CLAUDE.md applies to every other versioned field, and for the same
reason: flipping today's rule at 3pm would rewrite a verdict for hours
already lived under the old one.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api_routes.deps import get_conn, get_today
from core.rest_days import rest_day_versions, rest_weekdays_on, set_rest_days
from core.sources import Source

router = APIRouter(prefix="/rest-days", tags=["rest-days"])

_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class RestDaysRequest(BaseModel):
    """`weekdays` is Monday=0 .. Sunday=6, matching `date.weekday()` and
    the `weekday_set` Habit schedule so the two never need translating.
    An EMPTY list turns the rule off from `effective_from` onward without
    erasing which Saturdays were already excused."""

    weekdays: list[int]
    effective_from: str | None = None


@router.get("")
def get_rest_days(
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    in_force = sorted(rest_weekdays_on(conn, today))
    return {
        "weekdays": in_force,
        "names": [_NAMES[d] for d in in_force],
        "today_is_rest": today.weekday() in in_force,
        # ⚠️ The client never re-derives the next-boundary rule; it is
        # stated once, here, exactly as `/days/{day}/freeze` carries
        # `can_change` rather than letting the UI decide.
        "next_effective_from": (today + timedelta(days=1)).isoformat(),
        "history": [
            {"weekdays": r["weekdays"], "effective_from": r["effective_from"]}
            for r in rest_day_versions(conn)
        ],
    }


@router.put("", status_code=201)
def put_rest_days(
    body: RestDaysRequest,
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    effective_from = (
        date.fromisoformat(body.effective_from)
        if body.effective_from
        else today + timedelta(days=1)
    )
    if effective_from <= today:
        raise HTTPException(
            status_code=400,
            detail=(
                f"effective_from {effective_from.isoformat()} is not in the future. "
                "A rest-day rule lands at the next day boundary, never today -- "
                "changing it mid-day would re-judge hours already lived under the "
                "old rule."
            ),
        )
    try:
        rule_id = set_rest_days(conn, set(body.weekdays), effective_from, source=Source.WEB)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "id": rule_id,
        "weekdays": sorted(set(body.weekdays)),
        "effective_from": effective_from.isoformat(),
    }
