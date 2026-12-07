"""The cardio Gain and Stall (ticket 178 D1/D2; LVTM-0039's twin for a Bout,
LVTM-0043).

```
bar(b)     = the best live Bout of b's Exercise with performed_on in
             [b - 21 days, b), standalone or in a finished, live Session
best       = longest, then farthest (no distance is 0), then lowest Zone,
             then newest id
gain(b)    = b.zone <= bar.zone and b.duration >= bar.duration and
             (b.duration > bar.duration or both have a distance and
              b.distance > bar.distance)
             no bar, no Gain (gain.is_gain's rule)
stall(c)   = neither of cardio Slot c's two most recent finished Sessions
             (after its seed) has a Gain on its Exercise
```

A fold over `bout`, recomputed on every read; nothing is stored (LVTM-0006).
`progression.deload_candidate` never reads `cardio_stall`: there is no load
to lower. Strength Gains never read a Bout (D4).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import NamedTuple

from core.training.cardio_slots import live_cardio_slots_for_card
from core.training.gain import BAR_DAYS
from core.training.programs import live_cards_for_program


class Effort(NamedTuple):
    duration_s: int
    distance_m: int | None
    zone: int


def is_cardio_gain(bout: Effort, bar: Effort | None) -> bool:
    if bar is None:
        return False
    if bout.zone > bar.zone or bout.duration_s < bar.duration_s:
        return False
    if bout.duration_s > bar.duration_s:
        return True
    return bout.distance_m is not None and bar.distance_m is not None and bout.distance_m > bar.distance_m


_COUNTED = (
    "SELECT b.id, b.duration_s, b.distance_m, b.zone FROM bout_live b "
    "LEFT JOIN session_live s ON s.id = b.session_id "
    "WHERE b.exercise_id = ? AND (b.session_id IS NULL OR s.finished_at IS NOT NULL) "
)


def _effort(row: sqlite3.Row) -> Effort:
    return Effort(row["duration_s"], row["distance_m"], row["zone"])


def _rank(row: sqlite3.Row) -> tuple[int, int, int, int]:
    return (row["duration_s"], row["distance_m"] or 0, -row["zone"], row["id"])


def bar_before(conn: sqlite3.Connection, exercise_id: int, on: date) -> Effort | None:
    """The Bout a Bout on `on` must beat. Its own day is outside it."""
    rows = conn.execute(
        _COUNTED + "AND b.performed_on >= ? AND b.performed_on < ?",
        (exercise_id, (on - timedelta(days=BAR_DAYS)).isoformat(), on.isoformat()),
    ).fetchall()
    if not rows:
        return None
    return _effort(max(rows, key=_rank))


def _is_gain_row(conn: sqlite3.Connection, row: sqlite3.Row) -> bool:
    bar = bar_before(conn, row["exercise_id"], date.fromisoformat(row["performed_on"]))
    return is_cardio_gain(_effort(row), bar)


def _session_bouts(conn: sqlite3.Connection, session_id: int, exercise_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT b.* FROM bout_live b JOIN prescribed_bout pb ON pb.id = b.prescribed_bout_id "
        "WHERE b.session_id = ? AND b.exercise_id = ? ORDER BY pb.position, b.id",
        (session_id, exercise_id),
    ).fetchall()


def session_cardio_gains(conn: sqlite3.Connection, session_id: int, exercise_id: int) -> list[sqlite3.Row]:
    """The live Bouts of `exercise_id` in this Session that are Gains."""
    return [row for row in _session_bouts(conn, session_id, exercise_id) if _is_gain_row(conn, row)]


def finished_cardio_gains(conn: sqlite3.Connection, session_id: int) -> list[dict]:
    """The finish receipt's cardio Gains: one item per Exercise with a Gain, in
    Card order, carrying its best Gain Bout."""
    rows = conn.execute(
        "SELECT pb.exercise_id, e.name FROM prescribed_bout pb JOIN exercise e ON e.id = pb.exercise_id "
        "WHERE pb.session_id = ? ORDER BY pb.position, pb.id",
        (session_id,),
    ).fetchall()
    names = {r["exercise_id"]: r["name"] for r in rows}
    out = []
    for exercise_id, name in names.items():
        gains = session_cardio_gains(conn, session_id, exercise_id)
        if gains:
            best = max(gains, key=_rank)
            out.append({"exercise_id": exercise_id, "name": name, **_effort(best)._asdict()})
    return out


def is_gain_bout(conn: sqlite3.Connection, bout: sqlite3.Row) -> bool:
    """Whether one live Bout is a Gain, for the Recent cardio row."""
    return _is_gain_row(conn, bout)


def cardio_stall(conn: sqlite3.Connection, cardio_slot_id: int) -> bool:
    """True iff neither of this Slot's two most recent finished Sessions after
    its seed has a cardio Gain on its Exercise. Fewer than two is no Stall."""
    slot = conn.execute("SELECT * FROM cardio_slot WHERE id = ?", (cardio_slot_id,)).fetchone()
    if slot is None:
        raise ValueError(f"cardio slot id={cardio_slot_id} does not exist")
    recent = conn.execute(
        "SELECT DISTINCT s.id, s.finished_at FROM prescribed_bout pb JOIN session_live s ON s.id = pb.session_id "
        "WHERE s.card_id = ? AND pb.exercise_id = ? AND s.finished_at IS NOT NULL AND s.id > ? "
        "ORDER BY s.finished_at DESC, s.id DESC LIMIT 2",
        (slot["card_id"], slot["exercise_id"], slot["seeded_after_session_id"]),
    ).fetchall()
    if len(recent) < 2:
        return False
    return not any(session_cardio_gains(conn, s["id"], slot["exercise_id"]) for s in recent)


def program_cardio_stalls(conn: sqlite3.Connection, program_id: int) -> list[str]:
    """The Exercise name of each stalled live cardio Slot, in Card order."""
    return [
        conn.execute("SELECT name FROM exercise WHERE id = ?", (slot["exercise_id"],)).fetchone()["name"]
        for card in live_cards_for_program(conn, program_id)
        for slot in live_cardio_slots_for_card(conn, card["id"])
        if cardio_stall(conn, slot["id"])
    ]
