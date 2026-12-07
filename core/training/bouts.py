"""The Bout -- one logged piece of cardio (ticket 175 D7; migration
`0049_cardio.sql`; LVTM-0043).

A Bout is folded like a Set but never is one. A Session-bound Bout is logged
against a frozen `prescribed_bout`, under the same rules as `log_set`,
`backfill_set`, `void_set` and `correct_set`:

- `log_bout` needs an open Session; `backfill_bout` needs a finished one
  (LVTM-0025's Backfill, routed through `on_backfill`).
- `void_bout` and `correct_bout` work on an open or a finished Session and
  refuse a voided one. Both are Corrections, routed through `on_correction`.
  `correct_bout` edits in place (LVTM-0025): the Bout has no set number for
  a replacement row to keep.

A standalone Bout (a Saturday run) has no Session and no prescription. It
refuses a strength Exercise and a date after `today`.

No Bout completes or uncompletes any Habit (D8): nothing here touches
`habit_completion`, and slice 3 decides cardio's Completeness unit.

Amounts are integers and never zero or negative (LVTM-0007): seconds,
metres, a Zone of 1-5, an average heart rate of 30-250.

⚠️ No wall-clock calls in Python here: `today` is a required parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.repair_hooks import on_backfill, on_correction
from core.sources import Source
from core.training.exercises import get_exercise_or_raise, require_kind
from core.training.session_log import _require_live_session, _require_open_session
from core.training.slots import _UNSET, _Unset

_FIELDS = ("duration_s", "distance_m", "zone", "avg_hr")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate(duration_s: object, zone: object, distance_m: object, avg_hr: object) -> None:
    if not _is_int(duration_s) or duration_s <= 0:  # type: ignore[operator]
        raise ValueError(f"duration_s must be a positive whole number of seconds, got {duration_s!r}")
    if not _is_int(zone) or not 1 <= zone <= 5:  # type: ignore[operator]
        raise ValueError(f"zone must be an int from 1 to 5, got {zone!r}")
    if distance_m is not None and (not _is_int(distance_m) or distance_m <= 0):  # type: ignore[operator]
        raise ValueError(f"distance_m must be a positive whole number of metres, got {distance_m!r}")
    if avg_hr is not None and (not _is_int(avg_hr) or not 30 <= avg_hr <= 250):  # type: ignore[operator]
        raise ValueError(f"avg_hr must be an int from 30 to 250, got {avg_hr!r}")


def _prescribed_bout_or_raise(
    conn: sqlite3.Connection, session_id: int, prescribed_bout_id: int
) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM prescribed_bout WHERE id = ? AND session_id = ?",
        (prescribed_bout_id, session_id),
    ).fetchone()
    if row is None:
        raise ValueError(
            f"prescribed_bout {prescribed_bout_id} does not belong to session {session_id}"
        )
    return row


def _insert(
    conn: sqlite3.Connection,
    values: tuple[int | None, int | None, int, str, int, int | None, int, int | None],
    source: Source,
) -> int:
    bout_id = conn.execute(
        "INSERT INTO bout (session_id, prescribed_bout_id, exercise_id, performed_on, "
        "duration_s, distance_m, zone, avg_hr, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (*values, source.value),
    ).lastrowid
    if bout_id is None:
        raise RuntimeError("INSERT into bout did not produce a row id")
    conn.commit()
    return bout_id


def _session_bout(
    conn: sqlite3.Connection,
    session: sqlite3.Row,
    prescribed_bout_id: int,
    measures: tuple[int, int, int | None, int | None],
    source: Source,
) -> int:
    duration_s, zone, distance_m, avg_hr = measures
    prescribed = _prescribed_bout_or_raise(conn, session["id"], prescribed_bout_id)
    _validate(duration_s, zone, distance_m, avg_hr)
    return _insert(
        conn,
        (session["id"], prescribed_bout_id, prescribed["exercise_id"], session["occurred_on"],
         duration_s, distance_m, zone, avg_hr),
        source,
    )


def log_bout(
    conn: sqlite3.Connection,
    session_id: int,
    prescribed_bout_id: int,
    duration_s: int,
    zone: int,
    distance_m: int | None = None,
    avg_hr: int | None = None,
    *,
    source: Source,
) -> int:
    """Log one Bout against an open Session's frozen `prescribed_bout`."""
    session = _require_open_session(conn, session_id)
    return _session_bout(
        conn, session, prescribed_bout_id, (duration_s, zone, distance_m, avg_hr), source
    )


def backfill_bout(
    conn: sqlite3.Connection,
    session_id: int,
    prescribed_bout_id: int,
    duration_s: int,
    zone: int,
    distance_m: int | None = None,
    avg_hr: int | None = None,
    *,
    source: Source,
    today: date,
) -> int:
    """Add a Bout you did but didn't log to a FINISHED Session (a Backfill)."""
    session = _require_live_session(conn, session_id)
    if session["finished_at"] is None:
        raise ValueError(
            f"session {session_id} is not finished -- log the bout normally, "
            "a Backfill is only for a closed session"
        )
    bout_id = _session_bout(
        conn, session, prescribed_bout_id, (duration_s, zone, distance_m, avg_hr), source
    )
    on_backfill(conn, today, repaired_on=date.fromisoformat(session["occurred_on"]))
    return bout_id


def log_standalone_bout(
    conn: sqlite3.Connection,
    exercise_id: int,
    performed_on: date,
    duration_s: int,
    zone: int,
    distance_m: int | None = None,
    avg_hr: int | None = None,
    *,
    source: Source,
    today: date,
) -> int:
    """Log a Bout outside any Session. `today` is the Pacific date."""
    exercise = get_exercise_or_raise(conn, exercise_id)
    if exercise["deleted_at"] is not None:
        raise ValueError(f"{exercise['name']} is retired -- pick another exercise")
    require_kind(exercise, "cardio")
    if performed_on > today:
        raise ValueError(f"{performed_on.isoformat()} is in the future -- log it once it's done")
    _validate(duration_s, zone, distance_m, avg_hr)
    return _insert(
        conn,
        (None, None, exercise_id, performed_on.isoformat(), duration_s, distance_m, zone,
         avg_hr),
        source,
    )


def _live_bout_or_raise(conn: sqlite3.Connection, bout_id: int) -> sqlite3.Row:
    bout = conn.execute("SELECT * FROM bout WHERE id = ?", (bout_id,)).fetchone()
    if bout is None:
        raise ValueError(f"bout id={bout_id} does not exist")
    if bout["session_id"] is not None:
        _require_live_session(conn, bout["session_id"])
    if bout["voided_at"] is not None:
        raise ValueError(f"bout {bout_id} is already voided")
    return bout


def void_bout(conn: sqlite3.Connection, bout_id: int, *, today: date) -> None:
    """Void a mis-logged Bout; the row survives (LVTM-0002)."""
    bout = _live_bout_or_raise(conn, bout_id)
    conn.execute(
        "UPDATE bout SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (bout_id,),
    )
    conn.commit()
    on_correction(conn, today, repaired_on=date.fromisoformat(bout["performed_on"]))


def correct_bout(
    conn: sqlite3.Connection,
    bout_id: int,
    *,
    duration_s: int | _Unset = _UNSET,
    distance_m: int | None | _Unset = _UNSET,
    zone: int | _Unset = _UNSET,
    avg_hr: int | None | _Unset = _UNSET,
    today: date,
) -> None:
    """Correct a Bout's measures in place (LVTM-0025). Pass `distance_m=None`
    or `avg_hr=None` to clear them. Refuses a correction that changes
    nothing, an invalid value, a voided Bout and a voided Session's Bout."""
    bout = _live_bout_or_raise(conn, bout_id)
    asked = dict(zip(_FIELDS, (duration_s, distance_m, zone, avg_hr), strict=True))
    changes = {k: v for k, v in asked.items() if v is not _UNSET and bout[k] != v}
    if not changes:
        raise ValueError(f"correcting bout {bout_id} would change nothing")
    result = {**{k: bout[k] for k in _FIELDS}, **changes}
    _validate(result["duration_s"], result["zone"], result["distance_m"], result["avg_hr"])
    conn.execute(
        f"UPDATE bout SET {', '.join(f'{k} = ?' for k in changes)} WHERE id = ?",
        (*changes.values(), bout_id),
    )
    conn.commit()
    on_correction(conn, today, repaired_on=date.fromisoformat(bout["performed_on"]))
