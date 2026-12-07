"""The reads the cardio surfaces render (ticket 176): a Card's cardio Slots,
a Session's frozen `prescribed_bout`s with their live Bouts, and the recent
standalone Bouts. Pure reads, each row a plain dict carrying its exercise's
name so a list renders without one request per row.

⚠️ Kept apart from `session_log.session_detail`: Completeness folds that
function, and no strength fold may read a Bout (LVTM-0043).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.training.cardio_gain import is_gain_bout
from core.training.cardio_progression import next_cardio_prescription
from core.training.cardio_slots import live_cardio_slots_for_card

_BOUT_COLUMNS = (
    "id, session_id, prescribed_bout_id, exercise_id, performed_on, duration_s, "
    "distance_m, zone, avg_hr, source, voided_at"
)


def _name(conn: sqlite3.Connection, exercise_id: int) -> str:
    return str(conn.execute("SELECT name FROM exercise WHERE id = ?", (exercise_id,)).fetchone()["name"])


def card_cardio_slots(conn: sqlite3.Connection, card_id: int) -> list[dict[str, object]]:
    return [
        {
            "id": row["id"], "card_id": row["card_id"], "exercise_id": row["exercise_id"],
            "exercise_name": _name(conn, row["exercise_id"]), "position": row["position"],
            "min_lo": row["min_lo"], "min_hi": row["min_hi"], "zone": row["zone"],
            "increment": row["increment"], "notes": row["notes"], "deleted": False,
        }
        for row in live_cardio_slots_for_card(conn, card_id)
    ]


def previewed_cardio_slots(conn: sqlite3.Connection, card_id: int) -> list[dict[str, object]]:
    """`card_cardio_slots` at the range the next Session freezes (ticket 177
    D5), so what the preview shows is what `open_session` writes."""
    by_id = {row["id"]: row for row in live_cardio_slots_for_card(conn, card_id)}
    return [
        {**slot, **next_cardio_prescription(conn, by_id[slot["id"]])}
        for slot in card_cardio_slots(conn, card_id)
    ]


def session_bouts(conn: sqlite3.Connection, session_id: int) -> list[dict[str, object]]:
    """Each frozen `prescribed_bout` in Card order with its live Bouts, oldest first."""
    blocks = []
    for prescribed in conn.execute(
        "SELECT * FROM prescribed_bout WHERE session_id = ? ORDER BY position, id", (session_id,)
    ).fetchall():
        bouts = conn.execute(
            f"SELECT {_BOUT_COLUMNS} FROM bout_live WHERE prescribed_bout_id = ? ORDER BY id",
            (prescribed["id"],),
        ).fetchall()
        blocks.append({
            "prescribed_bout": {**dict(prescribed), "exercise_name": _name(conn, prescribed["exercise_id"])},
            "bouts": [dict(bout) for bout in bouts],
        })
    return blocks


def standalone_bouts_since(conn: sqlite3.Connection, since: date) -> list[dict[str, object]]:
    """Live standalone Bouts on or after `since`, newest first, each saying
    whether it was a cardio Gain (ticket 178 D1: the standalone receipt)."""
    rows = conn.execute(
        f"SELECT {_BOUT_COLUMNS} FROM bout_live WHERE session_id IS NULL AND performed_on >= ? "
        "ORDER BY performed_on DESC, id DESC",
        (since.isoformat(),),
    ).fetchall()
    return [
        {**dict(row), "exercise_name": _name(conn, row["exercise_id"]), "gain": is_gain_bout(conn, row)}
        for row in rows
    ]
