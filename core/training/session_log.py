"""Logged sets, their per-set effort, and the frozen-prescription read (ticket 107b;
migration `0030_training_program_session.sql`; LVTM-0032).

⚠️ **`session_detail` reads targets from `prescribed_set` ONLY.** Never
join `session -> card -> slot` -- the moment anything here does, the
freeze migration `0030` documents at length becomes decorative and
editing the mutable Program template silently rewrites a past Session's
history, exactly the `task_due_dates` (migration `0017`) failure mode
this feature exists to avoid on the training side.

`log_set` refuses to touch a **finished** Session -- see
`_require_open_session`'s docstring for why. The one route that adds a set
to a finished Session is `core.training.session_backfill.backfill_set`
(ticket 149): a labelled LVTM-0025 Backfill that stamps `logged_at`.
⚠️ **`void_set` is an exception too, as of ticket 109 (LVTM-0034):** voiding an existing set can
only ever LOWER a graded day's Completeness, so it is allowed through a
finished Session as the one lowers-only Correction, routed through
`core.repair_hooks.on_correction` -- see `_require_live_session`'s and
`void_set`'s own docstrings. `core/training/session_correction.py` (split out
separately) holds the other post-close writes: `correct_prescription` and,
as of ticket 140, `correct_set`.

⚠️ No wall-clock calls anywhere in this module.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.repair_hooks import on_correction
from core.training.exercises import get_exercise_or_raise, is_timed
from core.training.progression_rule import validate_rir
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
    Correction: "visibly labelled, routed through `core.repair_hooks`; the Level
    is a fold, LVTM-0040")."""
    session = get_session_or_raise(conn, session_id)
    if session["deleted_at"] is not None:
        raise ValueError(f"session {session_id} is voided -- cannot act on it")
    return session


def _require_open_session(conn: sqlite3.Connection, session_id: int) -> sqlite3.Row:
    """A live, not-yet-finished Session -- the only kind `log_set`
    may write against. ⚠️ `void_set` and ticket 140's `correct_set` use
    `_require_live_session` above instead -- see its docstring for why.

    ⚠️ **Design decision (left open by the ticket):** once `finished_at`
    is set, this module refuses every `log_set` write, full
    stop. ADR `docs/adr/0032-...md` says editing a Session's own frozen
    prescription after the day closes is a Correction (LVTM-0025) -- that
    applies most obviously to `prescribed_set` itself (uneditable through
    this module, frozen or not -- `correct_prescription` below is the one
    explicit, labelled exception), but the same reasoning extends to
    *adding to* `logged_set` after the day closes: letting a
    finished Session's log still be appended to, with no audit trail,
    would reopen exactly the self-reported-magnitude loophole LVTM-0034
    (ticket 109) closes by pricing `Completeness` off this log. Refusing
    outright, rather than silently allowing it, remains the honest state
    for `log_set`. Ticket 149 gave the audit trail (`logged_at`, migration
    `0042`) and the one explicit route, `backfill_set`; `log_set` itself
    still never writes to a finished Session. (Voiding an *existing* set is
    different, and ticket 109 builds that route -- see `_require_live_session`.)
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


def require_no_effort_on_timed(
    conn: sqlite3.Connection, prescribed_set_id: int, rir: int | None
) -> None:
    """A hold has no reps left to count (ticket 155): refuse an `rir` on a
    timed exercise so the log cannot drift from what the UI offers."""
    if rir is None:
        return
    exercise_id = conn.execute(
        "SELECT exercise_id FROM prescribed_set WHERE id = ?", (prescribed_set_id,)
    ).fetchone()["exercise_id"]
    exercise = get_exercise_or_raise(conn, exercise_id)
    if is_timed(exercise):
        raise ValueError(f"{exercise['name']} is a timed hold -- it takes seconds and no effort")


def log_set(
    conn: sqlite3.Connection,
    session_id: int,
    prescribed_set_id: int,
    reps: int,
    load: int,
    *,
    source: Source,
    rir: int | None = None,
) -> int:
    """Append one actually-performed set against a frozen `prescribed_set`
    line. `set_no` is computed here (next in sequence among this
    prescribed_set's logged sets), never supplied by the caller.

    `rir` is this set's own effort (0 failed, 1 = 0-1, 2 = 1-2, 3 = 3+ left), or
    `None` when nobody said (ticket 140). Recorded self-report, never folded
    into a score; progression reads the hardest live set's.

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
    care. Migration `0041` made it partial (live rows only) so a
    Correction's replacement can keep its original's `set_no`.
    """
    _require_open_session(conn, session_id)
    _get_prescribed_set_or_raise(conn, session_id, prescribed_set_id)
    _validate_reps_and_load(reps, load)
    validate_rir(rir)
    require_no_effort_on_timed(conn, prescribed_set_id, rir)
    return append_set(conn, session_id, prescribed_set_id, reps, load, rir, source)


def append_set(
    conn: sqlite3.Connection,
    session_id: int,
    prescribed_set_id: int,
    reps: int,
    load: int,
    rir: int | None,
    source: Source,
) -> int:
    """The one INSERT into `logged_set` for a new set, shared by `log_set` and
    `backfill_set`. Validates nothing: both callers have. Stamps `logged_at`
    (migration `0042`), the event record "added after finishing" folds over."""
    set_no = (
        conn.execute(
            "SELECT COALESCE(MAX(set_no), 0) AS n FROM logged_set "
            "WHERE prescribed_set_id = ?",
            (prescribed_set_id,),
        ).fetchone()["n"]
        + 1
    )

    cursor = conn.execute(
        "INSERT INTO logged_set (session_id, prescribed_set_id, set_no, reps, load, source, rir, "
        "logged_at) VALUES (?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
        (session_id, prescribed_set_id, set_no, reps, load, source.value, rir),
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
    Correction, never a Backfill (LVTM-0025) -- the Level (a fold,
    LVTM-0040) falls with it, via `on_correction`. Called unconditionally, on both an open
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


def session_detail(
    conn: sqlite3.Connection, session_id: int, *, include_voided: bool = False
) -> dict:
    """The frozen prescription joined to its logged sets (each with its own
    `rir`), plus
    `logged_sets`/`prescribed_sets` completeness counts.

    ⚠️ Reads `prescribed_set`/`logged_set` ONLY -- see this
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

    if prescribed_ids:
        placeholders = ",".join("?" for _ in prescribed_ids)
        for row in conn.execute(
            f"SELECT * FROM logged_set WHERE prescribed_set_id IN ({placeholders}) "
            "ORDER BY prescribed_set_id, set_no, id",
            prescribed_ids,
        ).fetchall():
            logged_by_prescribed[row["prescribed_set_id"]].append(row)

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
            }
        )

    return {
        "session": session,
        "exercises": exercises,
        "prescribed_sets": prescribed_sets_total,
        "logged_sets": logged_sets_total,
    }
