"""`backfill_set` -- add a set you did but didn't log to a FINISHED Session
(ticket 149; migration `0042`).

This is LVTM-0025's **Backfill** ("the past was incomplete"), never a
Correction: it appends, so it can only RAISE that day's Completeness, and it
routes through `core.repair_hooks.on_backfill`. Calling `on_correction` here
would mislabel the act; since LVTM-0040 neither hook holds a peak, and the
Level is simply the fold of the log.

The audit trail `log_set` once lacked is `logged_set.logged_at`, an event
record stamped by the insert. "Added after finishing" is the fold
`logged_at > session.finished_at`; nothing here stores a flag.

⚠️ Refuses an OPEN Session (use `log_set`) and a voided one. The two acts stay
separate on purpose: a stale page must not turn an ordinary log into a Backfill
by accident, and the UI labels this one.

⚠️ No wall-clock calls in Python here: `today` is a required parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.repair_hooks import on_backfill
from core.sources import Source
from core.training.progression_rule import validate_rir
from core.training.session_log import (
    _get_prescribed_set_or_raise,
    _require_live_session,
    _validate_reps_and_load,
    append_set,
    require_no_effort_on_timed,
)


def backfill_set(
    conn: sqlite3.Connection,
    session_id: int,
    prescribed_set_id: int,
    reps: int,
    load: int,
    *,
    rir: int | None = None,
    source: Source,
    today: date,
) -> int:
    """Append one set to a finished Session at the next `set_no` and return
    its id. Same validation as `log_set` (no negative or float amounts, `rir`
    on the 0-3 list)."""
    session = _require_live_session(conn, session_id)
    if session["finished_at"] is None:
        raise ValueError(
            f"session {session_id} is not finished -- log the set normally, "
            "a Backfill is only for a closed session"
        )
    _get_prescribed_set_or_raise(conn, session_id, prescribed_set_id)
    _validate_reps_and_load(reps, load)
    validate_rir(rir)
    require_no_effort_on_timed(conn, prescribed_set_id, rir)
    logged_set_id = append_set(conn, session_id, prescribed_set_id, reps, load, rir, source)
    on_backfill(conn, today, repaired_on=date.fromisoformat(session["occurred_on"]))
    return logged_set_id
