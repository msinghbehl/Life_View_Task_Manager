"""Logged sets, RIR, and the frozen-prescription read (ticket 107b;
migration `0030_training_program_session.sql`; LVTM-0032).

⚠️ **`session_detail` reads targets from `prescribed_set` ONLY.** Never
join `session -> card -> slot` -- the moment anything here does, the
freeze migration `0030` documents at length becomes decorative and
editing the mutable Program template silently rewrites a past Session's
history, exactly the `task_due_dates` (migration `0017`) failure mode
this feature exists to avoid on the training side.

`log_set`/`set_rir` refuse to touch a **finished** Session -- see
`_require_open_session`'s docstring for why. ⚠️ **`void_set` is the one
exception, as of ticket 109 (LVTM-0034):** voiding an existing set can
only ever LOWER a graded day's Completeness, so it is allowed through a
finished Session as the one lowers-only Correction, routed through
`core.repair_hooks.on_correction` -- see `_require_live_session`'s and
`void_set`'s own docstrings. `core/training/session_correction.py` (split out
separately) holds the other post-close write this ticket adds,
`correct_prescription`.

⚠️ No wall-clock calls anywhere in this module.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.repair_hooks import on_correction
from core.training.sessions import get_session_or_raise
from core.sources import Source


def _require_live_session(conn: sqlite3.Connection, session_id: int) -> sqlite3.Row:
    """A Session that exists and has not been voided -- finished or not.

    Ticket 109's one carve-out from `_require_open_session` below:
    `void_set` uses THIS, not that, because voiding a logged set can only
    ever LOWER a graded day's numerator (`logged_sets`) -- self-correcting
    by construction, the opposite direction of the self-reported-magnitude
    loophole `_require_open_session`'s own docstring warns about (which is
    about *adding* sets, or editing the frozen *prescription*, after the
    day closes -- both of which can only ever RAISE a score). Refusing
    `void_set` on a finished Session would leave a mis-logged set
    permanently inflating that day's Completeness with no route to
    correct it -- exactly the gap ticket 109 must close (LVTM-0025's
    Correction: "visibly labelled, routed through `core.repair_hooks` so
    `xp_high_water` can fall")."""
    session = get_session_or_raise(conn, session_id)
    if session["deleted_at"] is not None:
        raise ValueError(f"session {session_id} is voided -- cannot act on it")
    return session


def _require_open_session(conn: sqlite3.Connection, session_id: int) -> sqlite3.Row:
    """A live, not-yet-finished Session -- the only kind `log_set`/
    `set_rir` may write against. ⚠️ `void_set` uses `_require_live_session`
    above instead, as of ticket 109 -- see its docstring for why.

    ⚠️ **Design decision (left open by the ticket):** once `finished_at`
    is set, this module refuses every `log_set`/`set_rir` write, full
    stop. ADR `docs/adr/0032-...md` says editing a Session's own frozen
    prescription after the day closes is a Correction (LVTM-0025) -- that
    applies most obviously to `prescribed_set` itself (uneditable through
    this module, frozen or not -- `correct_prescription` below is the one
    explicit, labelled exception), but the same reasoning extends to
    *adding to* `logged_set`/`session_rir` after the day closes: letting a
    finished Session's log still be appended to, with no audit trail,
    would reopen exactly the self-reported-magnitude loophole LVTM-0034
    (ticket 109) closes by pricing `Completeness` off this log. Refusing
    outright, rather than silently allowing it, remains the honest state
    for `log_set`/`set_rir` -- a caller that needs to add a set to a
    finished Session's log has no route here, by design, not by
    oversight. (Voiding an *existing* set is different, and ticket 109
    does build that route -- see `_require_live_session`.)
    """
    session = get_session_or_raise(conn, session_id)
    if session["deleted_at"] is not None:
        raise ValueError(f"session {session_id} is voided -- cannot log against it")
    if session["finished_at"] is not None:
        raise ValueError(
            f"session {session_id} is already finished -- editing a closed "
            "session's log is a Correction (LVTM-0025), not built in this phase"
        )
    return session


def _get_prescribed_set_or_raise(
    conn: sqlite3.Connection, session_id: int, prescribed_set_id: int
) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM prescribed_set WHERE id = ? AND session_id = ?",
        (prescribed_set_id, session_id),
    ).fetchone()
    if row is None:
        raise ValueError(
            f"prescribed_set {prescribed_set_id} does not belong to session {session_id}"
        )
    return row


def _validate_reps_and_load(reps: int, load: int) -> None:
    if isinstance(reps, bool) or not isinstance(reps, int) or reps < 0:
        raise ValueError("reps must be a non-negative int")
    if isinstance(load, bool) or not isinstance(load, int) or load < 0:
        raise ValueError("load must be a non-negative scaled int (LVTM-0007)")


def log_set(
    conn: sqlite3.Connection,
    session_id: int,
    prescribed_set_id: int,
    reps: int,
    load: int,
    *,
    source: Source,
) -> int:
    """Append one actually-performed set against a frozen `prescribed_set`
    line. `set_no` is computed here (next in sequence among this
    prescribed_set's logged sets), never supplied by the caller.

    ⚠️ **`set_no` is `MAX(set_no) + 1` over EVERY row for this
    `prescribed_set_id`, voided rows included -- never a count of live
    rows alone.** Counting only live rows reuses a set_no the instant a
    middle set is voided: log 3 sets (set_nos 1, 2, 3), void #2, log
    again, and a live-rows-only count reads 2 live rows and assigns the
    new set `2 + 1 = 3` -- a duplicate of the still-live third set,
    giving live set_nos `[1, 3, 3]`. Numbering must stay monotonic
    (never reused, never re-ordered) so a set_no is a stable label for
    "the Nth set ever logged here", not a position that shifts under
    voiding -- `ux_logged_set_prescribed_set_no` (migration `0031`)
    makes this a structural DB guarantee, not just this function's own
    care, exactly the belt-and-suspenders `ux_session_rir_one_per_prescribed_set`
    (`0030`) already establishes for `set_rir`.
    """
    _require_open_session(conn, session_id)
    _get_prescribed_set_or_raise(conn, session_id, prescribed_set_id)
    _validate_reps_and_load(reps, load)

    set_no = (
        conn.execute(
            "SELECT COALESCE(MAX(set_no), 0) AS n FROM logged_set "
            "WHERE prescribed_set_id = ?",
            (prescribed_set_id,),
        ).fetchone()["n"]
        + 1
    )

    cursor = conn.execute(
        "INSERT INTO logged_set (session_id, prescribed_set_id, set_no, reps, load, source) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (session_id, prescribed_set_id, set_no, reps, load, source.value),
    )
    logged_set_id = cursor.lastrowid
    if logged_set_id is None:
        raise RuntimeError("INSERT into logged_set did not produce a row id")
    conn.commit()
    return logged_set_id


def void_set(
    conn: sqlite3.Connection, session_id: int, logged_set_id: int, *, today: date
) -> None:
    """Void a mis-logged set -- never hard-deleted (LVTM-0002); the row
    survives with `voided_at` set and any future fold skips it.

    ⚠️ **Ticket 109 (LVTM-0034): one of the three write paths
    `core.repair_hooks` must route through.** Voiding a logged set can
    only ever LOWER a graded day's Completeness (fewer live sets to count
    against the frozen `prescribed_set` denominator), so this is a
    Correction, never a Backfill (LVTM-0025) -- `xp_high_water` MAY FALL
    here, via `on_correction`. Called unconditionally, on both an open
    and a finished Session: whether this write moves anything already-
    closed depends on whether `session.occurred_on`'s own period has
    closed by `today`, not on `finished_at`, so there is no "safe to
    skip" case to special-case here (`core.repair_hooks`'s own warning
    against calling a hook on a guaranteed no-op does not apply -- voiding
    a set is never guaranteed to be one). `today` is required, never
    defaulted to the wall clock."""
    session = _require_live_session(conn, session_id)
    row = conn.execute(
        "SELECT * FROM logged_set WHERE id = ? AND session_id = ?",
        (logged_set_id, session_id),
    ).fetchone()
    if row is None:
        raise ValueError(f"logged_set {logged_set_id} does not belong to session {session_id}")
    if row["voided_at"] is not None:
        raise ValueError(f"logged_set {logged_set_id} is already voided")
    conn.execute(
        "UPDATE logged_set SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (logged_set_id,),
    )
    conn.commit()
    on_correction(conn, today, repaired_on=date.fromisoformat(session["occurred_on"]))


def set_rir(conn: sqlite3.Connection, session_id: int, prescribed_set_id: int, rir: int) -> None:
    """Record the per-exercise RIR button (0 = failed, 1 = 1-2 left,
    3 = 3+ left) for `prescribed_set_id`'s last set.

    Overwrites in place rather than appending a new row -- RIR is
    recorded, self-reported context, never folded (mirroring
    `habit_pause.reason`, LVTM-0014), so there is no history to preserve
    by versioning it. `ux_session_rir_one_per_prescribed_set` (migration
    `0030`) makes "at most one RIR per prescribed_set" structurally true
    regardless."""
    _require_open_session(conn, session_id)
    _get_prescribed_set_or_raise(conn, session_id, prescribed_set_id)
    # ⚠️ The `isinstance(rir, bool)` clause is load-bearing, not defensive
    # noise: `True == 1` and `False == 0` in Python, so `rir in (0, 1, 3)`
    # ACCEPTS a bool and silently stores `True` as `1` -- "1-2 reps left"
    # invented out of a JSON `true`. This is the same laundering hazard
    # `_validate_reps_and_load` guards for `reps`/`load` above; it was
    # missed here until ticket 107c's review.
    if isinstance(rir, bool) or rir not in (0, 1, 3):
        raise ValueError("rir must be one of 0 (failed), 1 (1-2 left), 3 (3+ left)")

    existing = conn.execute(
        "SELECT id FROM session_rir WHERE prescribed_set_id = ?", (prescribed_set_id,)
    ).fetchone()
    if existing is not None:
        conn.execute("UPDATE session_rir SET rir = ? WHERE id = ?", (rir, existing["id"]))
    else:
        conn.execute(
            "INSERT INTO session_rir (session_id, prescribed_set_id, rir) VALUES (?, ?, ?)",
            (session_id, prescribed_set_id, rir),
        )
    conn.commit()


def session_detail(
    conn: sqlite3.Connection, session_id: int, *, include_voided: bool = False
) -> dict:
    """The frozen prescription joined to its logged sets and RIR, plus
    `logged_sets`/`prescribed_sets` completeness counts.

    ⚠️ Reads `prescribed_set`/`logged_set`/`session_rir` ONLY -- see this
    module's docstring. `prescribed_sets` is the SUM of `target_sets`
    across this Session's prescribed_set rows (the total number of
    individual sets the day asked for); the top-level `logged_sets` is
    always the COUNT of live (non-voided) logged_set rows across all of
    them -- the numerator and denominator ticket 109's `Completeness`
    will price, not computed or priced here.

    ⚠️ **`logged_sets` means one thing (L3, fix pass).** By default, each
    exercise's own `exercises[i]["logged_sets"]` list ALSO excludes
    voided rows, so the same word never means "live count" at the top
    level and "everything, voided included" one level down. Pass
    `include_voided=True` for the rare caller that genuinely wants an
    audit view showing voided sets alongside live ones -- the top-level
    `logged_sets` count is unaffected either way, since a voided set was
    never live to begin with.
    """
    session = get_session_or_raise(conn, session_id)

    prescribed_rows = conn.execute(
        "SELECT * FROM prescribed_set WHERE session_id = ? ORDER BY position, id",
        (session_id,),
    ).fetchall()
    prescribed_ids = [row["id"] for row in prescribed_rows]

    logged_by_prescribed: dict[int, list[sqlite3.Row]] = {pid: [] for pid in prescribed_ids}
    rir_by_prescribed: dict[int, int] = {}

    if prescribed_ids:
        placeholders = ",".join("?" for _ in prescribed_ids)
        for row in conn.execute(
            f"SELECT * FROM logged_set WHERE prescribed_set_id IN ({placeholders}) "
            "ORDER BY prescribed_set_id, set_no, id",
            prescribed_ids,
        ).fetchall():
            logged_by_prescribed[row["prescribed_set_id"]].append(row)
        for row in conn.execute(
            f"SELECT * FROM session_rir WHERE prescribed_set_id IN ({placeholders})",
            prescribed_ids,
        ).fetchall():
            rir_by_prescribed[row["prescribed_set_id"]] = row["rir"]

    exercises = []
    prescribed_sets_total = 0
    logged_sets_total = 0
    for row in prescribed_rows:
        logged = logged_by_prescribed[row["id"]]
        live_logged = [entry for entry in logged if entry["voided_at"] is None]
        prescribed_sets_total += int(row["target_sets"])
        logged_sets_total += len(live_logged)
        exercises.append(
            {
                "prescribed_set": row,
                "logged_sets": logged if include_voided else live_logged,
                "rir": rir_by_prescribed.get(row["id"]),
            }
        )

    return {
        "session": session,
        "exercises": exercises,
        "prescribed_sets": prescribed_sets_total,
        "logged_sets": logged_sets_total,
    }
