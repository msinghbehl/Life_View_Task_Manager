"""`correct_prescription` and `correct_set` -- the explicit, labelled Corrections
(LVTM-0025) tickets 109 and 140 build (migration
`0030_training_program_session.sql`; LVTM-0032; LVTM-0034).

Split out of `core/training/session_log.py` purely to keep that file under this
project's ~300-line convention -- mirroring `core/training/slots.py`'s own split
off `core/training/programs.py`, not an ownership boundary. `_require_live_session`/
`_get_prescribed_set_or_raise` stay defined in `core.training.session_log` (this
module's only import from it) since `log_set`/`void_set` need them too.

⚠️ **This is the remaining route to LVTM-0034's self-reported-magnitude
loophole**, per ADR `0032`'s own words: lowering a closed day's
denominator manufactures full marks for sets that were never done.
There is no other way to change a `prescribed_set` row anywhere in this
codebase -- migration `0030`'s header calls the table "deliberately NO
`deleted_at`... frozen history" -- so calling this function IS the label.
A caller surfacing this in a UI must present it as correcting the record,
never as an ordinary edit, and must never offer it in response to a
Session that was simply never logged (that is a **Backfill**: open a
Session for that date and log against it -- nothing here is the right
call for that case, and this function does not create Sessions).

⚠️ No wall-clock calls anywhere in this module -- `today` is always an
explicit parameter, required by `core.repair_hooks.on_correction`.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.repair_hooks import on_correction
from core.sources import Source
from core.training.progression_rule import validate_rir
from core.training.session_log import (
    _get_prescribed_set_or_raise,
    _require_live_session,
    _validate_reps_and_load,
    require_no_effort_on_timed,
)
from core.training.slots import _validate_prescription


def correct_prescription(
    conn: sqlite3.Connection,
    session_id: int,
    prescribed_set_id: int,
    *,
    target_sets: int,
    rep_lo: int,
    rep_hi: int,
    load: int,
    today: date,
) -> None:
    """Overwrite one `prescribed_set` row's four prescription fields in
    place -- a Correction, never a silent edit (LVTM-0025).

    Requires all four fields, not a partial patch -- a prescription is
    one unit (LVTM-0032), so silently leaving three fields at their old
    values while "only" changing one reads as a caller bug, not a feature
    (CLAUDE.md: a write must say what it wrote, in full).

    Always routes through `core.repair_hooks.on_correction`, never
    `on_backfill` -- a Correction is its own named act (LVTM-0025);
    the Level is a fold, so it follows the corrected log (LVTM-0040). Works whether the Session is
    open or finished (`_require_live_session`'s own carve-out) -- only a
    VOIDED Session refuses this, since there is nothing left to correct.
    """
    session = _require_live_session(conn, session_id)
    _get_prescribed_set_or_raise(conn, session_id, prescribed_set_id)
    _validate_prescription(target_sets, rep_lo, rep_hi, load)
    conn.execute(
        "UPDATE prescribed_set SET target_sets = ?, rep_lo = ?, rep_hi = ?, load = ? "
        "WHERE id = ? AND session_id = ?",
        (target_sets, rep_lo, rep_hi, load, prescribed_set_id, session_id),
    )
    conn.commit()
    on_correction(conn, today, repaired_on=date.fromisoformat(session["occurred_on"]))


def correct_set(
    conn: sqlite3.Connection,
    session_id: int,
    logged_set_id: int,
    *,
    reps: int,
    load: int,
    rir: int | None,
    today: date,
    source: Source,
) -> int:
    """Replace one logged set with a corrected one and return the new id
    (ticket 140). The wrong row is voided and a replacement is inserted at
    the SAME `prescribed_set_id` and `set_no`, with `replaces_id` pointing
    back, so the mistake stays visible (LVTM-0002) and a later set's number
    never shifts. The replacement inherits the original's `logged_at`: it is
    the same set, fixed, so a correction made after finishing must not read as
    "added later" (ticket 149).

    ⚠️ This is a Correction (LVTM-0025), never a Backfill: it can lower or
    raise a closed verdict (a wrong load is a wrong calibration, ticket 139),
    so it routes through `on_correction`, and the Level (a fold,
    LVTM-0040) follows -- exactly as `void_set` does. Works on an open and a finished Session.

    Refuses a voided row, a row of another Session, an invalid value, and a
    correction that changes nothing (CLAUDE.md: a write that changes nothing
    must never answer ok). Clearing `rir` to `None` is a change."""
    session = _require_live_session(conn, session_id)
    row = conn.execute(
        "SELECT * FROM logged_set WHERE id = ? AND session_id = ?", (logged_set_id, session_id)
    ).fetchone()
    if row is None:
        raise ValueError(f"logged_set {logged_set_id} does not belong to session {session_id}")
    if row["voided_at"] is not None:
        raise ValueError(f"logged_set {logged_set_id} is already voided")
    _validate_reps_and_load(reps, load)
    validate_rir(rir)
    require_no_effort_on_timed(conn, row["prescribed_set_id"], rir)
    if (reps, load, rir) == (row["reps"], row["load"], row["rir"]):
        raise ValueError(f"correcting logged_set {logged_set_id} would change nothing")

    try:
        conn.execute(
            "UPDATE logged_set SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
            (logged_set_id,),
        )
        cursor = conn.execute(
            "INSERT INTO logged_set (session_id, prescribed_set_id, set_no, reps, load, source, "
            "rir, replaces_id, logged_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                row["prescribed_set_id"],
                row["set_no"],
                reps,
                load,
                source.value,
                rir,
                logged_set_id,
                row["logged_at"],
            ),
        )
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise
    new_id = cursor.lastrowid
    if new_id is None:
        raise RuntimeError("INSERT into logged_set did not produce a row id")
    on_correction(conn, today, repaired_on=date.fromisoformat(session["occurred_on"]))
    return new_id
