"""`GET /coverage`, `GET /coverage/swap` -- ticket 110's own HTTP surface
over `core.training.coverage_logged`, a thin layer that owns no rule of its own
(D4): every status, band value and swap candidate below is exactly what
`core` already computed, converted to JSON-friendly shapes at the
boundary.

⚠️ **`GET /coverage/swap` is a GET, and must never write.** ADR 0035 draws
this boundary in ink -- the band may *offer* a swap, it may never *apply*
one -- and `core.training.coverage_logged.suggest_swap` itself performs no write at
all (`tests/test_api_coverage.py` asserts the Program's own rows are
unchanged after calling it, not just that the HTTP verb is GET).

⚠️ **`Fraction` is converted to `float` here, and only here.** Every fold
in `core.training.coverage`/`core.training.coverage_logged` is exact `Fraction` arithmetic
(LVTM-0007's sibling rule for any authoritative derived figure); JSON has
no Fraction type, so the conversion happens at the one place this value
crosses the HTTP boundary, never inside `core`.

⚠️ **The 0.5-for-a-secondary convention is stated on every response**,
never left for the client to infer or hardcode -- see `_SECONDARY_WEIGHT_
NOTE` below. CLAUDE.md's "an unlabelled convention presented as a
measurement is the same class of dishonesty as an unlabelled estimate"
applies here precisely because `weekly_sets` looks like a plain count.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from fastapi import APIRouter, Depends, HTTPException, Query

from api_routes.deps import get_conn, get_today
from core.training.cardio_coverage import audit_logged_cardio, days_since_cardio
from core.training.coverage import BANDED_MUSCLES
from core.training.coverage_logged import WINDOW_DAYS, audit_coverage, days_since, suggest_swap
from core.training.programs import get_program_or_raise

router = APIRouter(tags=["training"])

_SECONDARY_WEIGHT_NOTE = (
    "A secondary muscle counts half a set -- a declared convention, not a "
    "measurement (ADR 0035)."
)


def _num(value: Fraction) -> float:
    return float(value)


def _exercise_summary(row: sqlite3.Row) -> dict[str, object]:
    return {
        "id": row["id"],
        "slug": row["slug"],
        "name": row["name"],
        "equipment": row["equipment"],
    }


@router.get("/coverage")
def get_coverage_route(
    program_id: int = Query(...),
    window: str = Query(default="7d"),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    try:
        get_program_or_raise(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if window not in WINDOW_DAYS:
        raise HTTPException(
            status_code=400, detail=f"window must be one of {sorted(WINDOW_DAYS)}, got {window!r}"
        )

    audit = audit_coverage(conn, program_id, window=window, today=today)
    recency = days_since(conn, program_id, today=today)
    items = [
        {
            "muscle": muscle,
            "weekly_sets": _num(info["weekly_sets"]),
            "status": info["status"],
            "banded": muscle in BANDED_MUSCLES,
            "band": info["band"],
            "days_since": recency.get(muscle),
        }
        for muscle, info in sorted(audit.items())
    ]
    cardio = audit_logged_cardio(conn, program_id, window=window, today=today)
    return {
        "program_id": program_id,
        "window": window,
        "secondary_weight": 0.5,
        "secondary_weight_note": _SECONDARY_WEIGHT_NOTE,
        "items": items,
        "cardio": {
            **cardio,
            "weekly_minutes": _num(cardio["weekly_minutes"]),
            "days_since": days_since_cardio(conn, program_id, today=today),
        },
    }


@router.get("/coverage/swap")
def suggest_swap_route(
    muscle: str = Query(...),
    limit: int = Query(default=5, ge=1, le=20),
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict[str, object]:
    """⚠️ Read-only -- see this module's own docstring. The offer links
    nowhere by itself; applying it means adding/editing a Slot through
    the existing Program/Slot write routes (`api_routes/training_
    programs.py`, `api_routes/training_slots.py`), a deliberate, separate
    step (ADR 0035: "never applies")."""
    try:
        candidates = suggest_swap(conn, muscle, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "muscle": muscle,
        "secondary_weight_note": _SECONDARY_WEIGHT_NOTE,
        "items": [_exercise_summary(row) for row in candidates],
    }
