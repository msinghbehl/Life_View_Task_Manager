"""`Heatmap`, `ProgressionBadge` and `AreaShare` (ticket 27).

⚠️ **`ProgressionBadge` is a genuinely global figure**
(`core.economy.level.level` is LVTM-0012's explicit "no per-Area levels"
number); it accepts `area_id`/`all_areas` purely so all the widget
endpoints share one calling convention, and ignores them.

⚠️ **`Heatmap` honours exactly one Area.** It used to ignore `area_id`
because `core.economy.heatmap.mark_for_day` had no per-Area cut. `core`
now has it (`area_id`), and ignoring it was a real contradiction: an Area
page's "Last 30 days" drew everyone's commitments next to the hub's
per-Area week dots, so a miss in Fitness painted Finance's page. A
request naming one Area (`area_id=N`, no `all_areas`) gets that Area's
cut; `all_areas` or no scope (Today, Growth) is unchanged, and several
Areas are refused (400) rather than silently widened to everything.

`AreaShare` is the one widget that is genuinely inapplicable outside a
single-Area scope (ticket 27) -- a multi-Area or all-Areas request gets a
`"applicable": false` shape, never a nonsensical computed share.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from fastapi import APIRouter, Depends, HTTPException, Query

from api_routes.deps import get_conn, get_today
from api_routes.empty_state import broken_view_state, list_envelope
from api_routes.scope import BrokenViewError, ScopeError, ScopeParams, resolve_scope
from core.economy.area import area_share
from core.economy.level import level, xp_high_water
from core.economy.heatmap import mark_for_day

router = APIRouter(prefix="/widgets", tags=["widgets"])


def _fraction_to_json(value: Fraction) -> dict[str, int]:
    return {"numerator": value.numerator, "denominator": value.denominator}


@router.get("/heatmap")
def heatmap(
    since: date = Query(...),
    until: date = Query(...),
    area_id: list[int] | None = Query(default=None),
    all_areas: bool = Query(default=False),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    if all_areas or not area_id:
        scoped_area: int | None = None
    elif len(set(area_id)) == 1:
        scoped_area = area_id[0]
    else:
        raise HTTPException(status_code=400, detail="heatmap takes one Area, or all_areas")
    if since > until:
        raise HTTPException(status_code=400, detail="since must not be after until")
    if until > today:
        raise HTTPException(status_code=400, detail="until must not be after today")

    days = (until - since).days + 1
    items = []
    for n in range(days):
        d = since + timedelta(days=n)
        items.append({"date": d.isoformat(), "state": mark_for_day(conn, d, scoped_area).value})
    return list_envelope(items, None)


@router.get("/progression-badge")
def progression_badge(
    area_id: list[int] | None = Query(default=None),
    all_areas: bool = Query(default=False),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    del area_id, all_areas  # global figure -- see module docstring
    return {"level": level(conn, today), "xp_high_water": xp_high_water(conn)}


@router.get("/area-share")
def area_share_widget(
    since: date = Query(...),
    until: date = Query(...),
    area_id: list[int] | None = Query(default=None),
    all_areas: bool = Query(default=False),
    view_id: int | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        scope = resolve_scope(conn, ScopeParams(area_id, all_areas, view_id))
    except BrokenViewError as exc:
        return {"applicable": False, "empty": broken_view_state(str(exc))}
    except ScopeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if scope.all_areas or len(scope.area_ids) != 1:
        return {
            "applicable": False,
            "reason": "AreaShare requires a scope naming exactly one Area.",
        }

    if since > until:
        raise HTTPException(status_code=400, detail="since must not be after until")
    if until > today:
        raise HTTPException(status_code=400, detail="until must not be after today")

    (target_area_id,) = tuple(scope.area_ids)
    result = area_share(conn, target_area_id, since, until, today)
    return {
        "applicable": True,
        "area_id": result.area_id,
        "share": _fraction_to_json(result.share),
        "top_rival_area_id": result.top_rival_area_id,
        "top_rival_share": _fraction_to_json(result.top_rival_share),
    }
