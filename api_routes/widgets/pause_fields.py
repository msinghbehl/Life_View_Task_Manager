"""The pause reason, flattened for the widget payloads (ticket 119).

Split out of `gauges.py` to keep that pinned file from growing.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.pause_visibility import pause_cause_on


def pause_cause_fields(
    conn: sqlite3.Connection, entity_kind: str, entity_id: int, day: date
) -> dict[str, object]:
    """The pause reason, flattened for the widget payload (ticket 119).

    ⚠️ `pause_undoable_here` is the one the UI acts on, and it is
    deliberately computed in `core` rather than left to the client to
    derive from the three flags. A client re-deriving it would be a
    second copy of the rule, and the two would drift — the shape of bug
    this project keeps finding."""
    cause = pause_cause_on(conn, entity_kind, entity_id, day)
    return {
        "pause_id": cause.own_pause_id,
        "pause_day_frozen": cause.day_frozen,
        "pause_rest_day": cause.rest_day,
        "pause_undoable_here": cause.undoable_here,
    }
