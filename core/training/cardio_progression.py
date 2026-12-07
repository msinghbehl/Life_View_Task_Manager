"""The next cardio range, a fold over the Bout log (ticket 177 D1; LVTM-0033's
twin for cardio, LVTM-0043).

```
next_cardio_prescription(slot):
    last = most recent FINISHED, non-voided Session of this Slot's
           (card, exercise) pair with id > slot.seeded_after_session_id
           that froze a prescribed_bout for it
    if last is None:   -> the Slot's own values                (the seed)
    top reached  = a live Bout against last's prescribed_bout lasted
                   min_hi minutes at or below its Zone
    top reached, increment > 0  -> last's range + increment, same Zone
    otherwise                   -> last's frozen range, unchanged
```

`increment` is the Slot's: NULL is the default of 5, and 0 is an interval
Slot that always holds. A Session's verdict is computed once, in `_verdict`,
for both the next range and the finish receipt.

Pure reads, no wall clock. Never reads `cardio_slot` through a Session: a
Slot's history is keyed by `(card_id, exercise_id)`, as a strength Slot's is.
"""
from __future__ import annotations

import sqlite3

DEFAULT_INCREMENT = 5


def _last_prescribed_bout(conn: sqlite3.Connection, slot: sqlite3.Row) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT pb.* FROM prescribed_bout pb JOIN session s ON s.id = pb.session_id "
        "WHERE s.card_id = ? AND pb.exercise_id = ? "
        "AND s.finished_at IS NOT NULL AND s.deleted_at IS NULL AND s.id > ? "
        "ORDER BY s.finished_at DESC, s.id DESC LIMIT 1",
        (slot["card_id"], slot["exercise_id"], slot["seeded_after_session_id"]),
    ).fetchone()


def _verdict(conn: sqlite3.Connection, prescribed: sqlite3.Row, increment: int | None) -> dict:
    """What `prescribed`'s live Bouts earned, and the range that follows."""
    bouts = conn.execute(
        "SELECT duration_s, zone FROM bout_live WHERE prescribed_bout_id = ?", (prescribed["id"],)
    ).fetchall()
    long_enough = [b for b in bouts if b["duration_s"] >= prescribed["min_hi"] * 60]
    step = DEFAULT_INCREMENT if increment is None else increment
    lo, hi = prescribed["min_lo"], prescribed["min_hi"]
    if not bouts:
        status = "no_bout"
    elif any(b["zone"] <= prescribed["zone"] for b in long_enough):
        status = "progress" if step > 0 else "hold"
        lo, hi = lo + step, hi + step
    elif long_enough:
        status = "above_zone"
    else:
        status = "hold"
    return {"status": status, "interval": step == 0, "min_lo": lo, "min_hi": hi,
            "zone": prescribed["zone"]}


def cardio_progress_for_slot(conn: sqlite3.Connection, slot: sqlite3.Row) -> dict:
    """`{status, interval, min_lo, min_hi, zone}`: the verdict on this Slot's
    last finished Session and the range the next one opens at. A Slot with no
    such Session is `no_bout` at its own values."""
    last = _last_prescribed_bout(conn, slot)
    if last is None:
        return {"status": "no_bout", "interval": slot["increment"] == 0,
                "min_lo": slot["min_lo"], "min_hi": slot["min_hi"], "zone": slot["zone"]}
    return _verdict(conn, last, slot["increment"])


def next_cardio_prescription(conn: sqlite3.Connection, slot: sqlite3.Row) -> dict:
    """`{min_lo, min_hi, zone}` for the next Session of `slot` (a
    `cardio_slot` row, read as it is now)."""
    result = cardio_progress_for_slot(conn, slot)
    return {key: result[key] for key in ("min_lo", "min_hi", "zone")}


def session_cardio_verdicts(conn: sqlite3.Connection, session_id: int) -> list[dict]:
    """The finish receipt: each frozen `prescribed_bout` of the Session, in Card
    order, with its verdict and the range that follows. The increment is the
    live Slot's for that (card, exercise); a Slot removed since reads as NULL."""
    rows = conn.execute(
        "SELECT pb.*, e.name AS exercise_name, "
        "(SELECT c.increment FROM cardio_slot_live c WHERE c.card_id = s.card_id "
        " AND c.exercise_id = pb.exercise_id ORDER BY c.id DESC LIMIT 1) AS slot_increment "
        "FROM prescribed_bout pb JOIN session s ON s.id = pb.session_id "
        "JOIN exercise e ON e.id = pb.exercise_id "
        "WHERE pb.session_id = ? ORDER BY pb.position, pb.id",
        (session_id,),
    ).fetchall()
    return [
        {"exercise_id": row["exercise_id"], "exercise_name": row["exercise_name"],
         **_verdict(conn, row, row["slot_increment"])}
        for row in rows
    ]
