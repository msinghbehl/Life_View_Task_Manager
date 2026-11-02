"""The data-sufficiency gate ticket 113 ships LIVE, knowing it will
refuse for weeks against the real database (LVTM-0033; 70's own
argument, restated in 113: *"a coach that says 'not enough data yet, 9
of 21 weigh-ins' is trustworthy; one that guesses is not."*).

Three independent series, each producing AT MOST one shortfall message,
in a fixed order matching the ticket's own spec order:

    weight    >= 21 live Readings on the named weight Goal,
                spanning  >= 28 days
    calories  >= 21 distinct days with a live CALORIES Entry logged
    sessions  >= 8 finished Sessions for the named Program,
                across    >= 3 distinct ISO calendar weeks

`assess_data_gate` is a plain read, re-run fresh on every call -- never
cached, never stored (LVTM-0006) -- and calls no LLM. `core.training.block_review`
is the only module that calls it on the path to a model invocation.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.goal_readings import list_live_readings

WEIGHT_MIN_READINGS = 21
WEIGHT_MIN_SPAN_DAYS = 28
CALORIE_MIN_DAYS = 21
SESSION_MIN_FINISHED = 8
SESSION_MIN_WEEKS = 3


def _weight_shortfall(conn: sqlite3.Connection, weight_goal_id: int, today: date) -> str | None:
    readings = [
        r
        for r in list_live_readings(conn, weight_goal_id)
        if date.fromisoformat(r["occurred_on"]) <= today
    ]
    count = len(readings)
    if count < WEIGHT_MIN_READINGS:
        return f"{count} of {WEIGHT_MIN_READINGS} weigh-ins"
    dates = [date.fromisoformat(r["occurred_on"]) for r in readings]
    span_days = (max(dates) - min(dates)).days
    if span_days < WEIGHT_MIN_SPAN_DAYS:
        # Enough READINGS, but they don't yet SPAN enough days -- a
        # distinct failure mode from "too few weigh-ins" (ticket 70's
        # own two-points-in-one-day example), so it gets its own count
        # rather than being silently folded into the same message.
        return f"{span_days} of {WEIGHT_MIN_SPAN_DAYS} days of weigh-ins"
    return None


def _calorie_shortfall(conn: sqlite3.Connection, today: date) -> str | None:
    row = conn.execute(
        "SELECT COUNT(DISTINCT occurred_on) AS n FROM entry_live "
        "WHERE unit = 'CALORIES' AND occurred_on <= ?",
        (today.isoformat(),),
    ).fetchone()
    count = int(row["n"])
    if count < CALORIE_MIN_DAYS:
        return f"{count} of {CALORIE_MIN_DAYS} days with calories logged"
    return None


def _session_shortfall(conn: sqlite3.Connection, program_id: int, today: date) -> str | None:
    rows = conn.execute(
        "SELECT occurred_on FROM session_live "
        "WHERE program_id = ? AND finished_at IS NOT NULL AND occurred_on <= ?",
        (program_id, today.isoformat()),
    ).fetchall()
    count = len(rows)
    weeks = {date.fromisoformat(r["occurred_on"]).isocalendar()[:2] for r in rows}
    if count < SESSION_MIN_FINISHED or len(weeks) < SESSION_MIN_WEEKS:
        return f"{count} of {SESSION_MIN_FINISHED} sessions"
    return None


def assess_data_gate(
    conn: sqlite3.Connection, program_id: int, weight_goal_id: int, today: date
) -> dict[str, object]:
    """`{"ok": bool, "shortfalls": [str, ...]}` -- one entry per short
    series, weight/calories/sessions order. `ok` is True iff
    `shortfalls` is empty, i.e. every series cleared its own
    threshold."""
    shortfalls = [
        message
        for message in (
            _weight_shortfall(conn, weight_goal_id, today),
            _calorie_shortfall(conn, today),
            _session_shortfall(conn, program_id, today),
        )
        if message is not None
    ]
    return {"ok": not shortfalls, "shortfalls": shortfalls}


def refusal_message(shortfalls: list[str]) -> str:
    """`"not enough data yet: 0 of 8 sessions, 16 of 21 weigh-ins"` --
    the ticket's own exact phrasing (113: *"Refuse to generate when
    unmet, and NAME WHICH SERIES IS SHORT, with counts"*), comma-joined
    in whatever order `shortfalls` was handed."""
    return "not enough data yet: " + ", ".join(shortfalls)
