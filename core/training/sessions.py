"""Session lifecycle: open (the freeze), finish, void (ticket 107b;
migration `0030_training_program_session.sql`; LVTM-0032).

`open_session` is the one place a Card's live Slots get copied onto a
fresh Session's `prescribed_set` rows -- the freeze migration `0030`'s
header describes at length. From that moment on, nothing in this module
or `core/training/session_log.py` ever reads a Session's targets back through
`card`/`slot`; they live entirely in `prescribed_set`.

⚠️ No wall-clock calls anywhere in this module -- `occurred_on` is always
an explicit `date` parameter, and `opened_at`/`finished_at`/`deleted_at`
timestamps are written by the migration's own `strftime(...)` SQL
default or literal, exactly like every voidable table elsewhere in this
codebase.

⚠️ **`session.occurred_on` has no re-date affordance here, deliberately
(fix-pass decision, migration `0031`'s header).** Nothing in this module
can change it once a Session is opened. Ticket 109's `mark(day)` will
read `occurred_on` to decide which day a Session grades, which puts it on
LVTM-0024's list the moment that fold exists -- re-dating a *finished*
Session at that point is a Correction (LVTM-0025), and building that
mechanism is 109's job. Do not add a plain `UPDATE session SET
occurred_on = ?` here before then.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.training.programs import get_live_program_or_raise
from core.repair_hooks import on_backfill, on_correction
from core.training.cardio_slots import freeze_cardio_slots, live_cardio_slots_for_card
from core.training.prescription import next_prescription
from core.training.ring import next_card
from core.training.slots import _validate_prescription, live_slots_for_card
from core.sources import Source


def get_session(conn: sqlite3.Connection, session_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM session WHERE id = ?", (session_id,)).fetchone()


def get_session_or_raise(conn: sqlite3.Connection, session_id: int) -> sqlite3.Row:
    row = get_session(conn, session_id)
    if row is None:
        raise ValueError(f"session id={session_id} does not exist")
    return row


def program_has_open_session(conn: sqlite3.Connection, program_id: int) -> bool:
    """Whether any live Session of this Program is not finished, on any day."""
    return conn.execute(
        "SELECT 1 FROM session WHERE program_id = ? AND finished_at IS NULL "
        "AND deleted_at IS NULL LIMIT 1",
        (program_id,),
    ).fetchone() is not None


def _open_session_for_day(
    conn: sqlite3.Connection, program_id: int, occurred_on: date
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM session WHERE program_id = ? AND occurred_on = ? "
        "AND finished_at IS NULL AND deleted_at IS NULL",
        (program_id, occurred_on.isoformat()),
    ).fetchone()


def open_session(
    conn: sqlite3.Connection, program_id: int, occurred_on: date, *, source: Source
) -> int:
    """Resolve the next Card via the ring and copy its live Slots onto a
    fresh Session's `prescribed_set` rows -- LVTM-0032's freeze.

    Returns the id of the **existing** open Session for `occurred_on` if
    one already exists, without creating a second row or re-freezing
    anything (ticket 107's "at most one open Session per day"). Two
    sequential (or lost-race concurrent) calls for the same
    `(program_id, occurred_on)` therefore always resolve to the one true
    row: the pre-insert check catches the ordinary case, and the
    `IntegrityError` from `ux_session_one_open_per_program_day` (migration
    `0030`) catches a genuine race between two writers.

    Ticket 129 (LVTM-0032 amended): each frozen row is
    `core.training.prescription.next_prescription(slot)` -- the rule's
    verdict on the Card's last finished Session of that Slot, or the Slot's
    own values when there is no history since it was last set by hand. The
    freeze itself is unchanged: once written, nothing here reads it back.

    Raises `ValueError` if the resolved Card has no live Slots of either
    kind (a cardio-only Card opens, ticket 177 D4) -- opening
    a Session against an empty Card would freeze zero Completeness units
    (sets plus prescribed Bouts), which makes ticket 109's
    `Completeness = min(1, logged/units)` divide by zero. Exactly the `goal_readings.progress` tripwire CLAUDE.md
    names: a guard stated in prose (`create_slot`/`edit_slot` refuse an
    empty prescription) that a second path -- opening a Session against a
    Card nobody ever put a Slot on -- never asked for. Checked, and the
    Card's live Slots fetched, BEFORE any row is written, so a refusal
    here never leaves a half-open Session behind.
    """
    get_live_program_or_raise(conn, program_id)

    existing = _open_session_for_day(conn, program_id, occurred_on)
    if existing is not None:
        return int(existing["id"])

    card = next_card(conn, program_id)
    slots = live_slots_for_card(conn, card["id"])
    if not slots and not live_cardio_slots_for_card(conn, card["id"]):
        raise ValueError(
            f"card {card['id']} has no live slots -- cannot open a session against an "
            "empty card"
        )

    try:
        cursor = conn.execute(
            "INSERT INTO session (program_id, card_id, occurred_on, source) "
            "VALUES (?, ?, ?, ?)",
            (program_id, card["id"], occurred_on.isoformat(), source.value),
        )
    except sqlite3.IntegrityError:
        conn.rollback()
        winner = _open_session_for_day(conn, program_id, occurred_on)
        if winner is None:  # pragma: no cover - defensive, should be unreachable
            raise
        return int(winner["id"])

    session_id = cursor.lastrowid
    if session_id is None:
        raise RuntimeError("INSERT into session did not produce a row id")

    for slot in slots:
        # Ticket 129 (D4): freeze what the progression fold says this Slot
        # opens at (`next_prescription`), not the raw Slot values. Whatever is
        # frozen here is permanent history from this line on, LVTM-0032 as before.
        prescription = next_prescription(conn, slot)
        # Defence-in-depth (L4): re-validate what is about to be frozen,
        # even though `create_slot`/`edit_slot` already guard the Slot
        # table itself -- a value that reached `slot` via raw SQL rather
        # than through those functions must not be allowed to propagate
        # a bad prescription into permanent, un-editable history.
        # ⚠️ Deliberately NOT cast through `int(...)` first -- that would
        # silently truncate a float (22.5 -> 22) instead of catching it,
        # exactly the bug this guard exists to refuse.
        _validate_prescription(
            prescription["target_sets"],
            prescription["rep_lo"],
            prescription["rep_hi"],
            prescription["load"],
        )
        conn.execute(
            "INSERT INTO prescribed_set "
            "(session_id, exercise_id, position, target_sets, rep_lo, rep_hi, load) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                slot["exercise_id"],
                slot["position"],
                prescription["target_sets"],
                prescription["rep_lo"],
                prescription["rep_hi"],
                prescription["load"],
            ),
        )
    # Ticket 175 D6: the Card's cardio Slots freeze onto `prescribed_bout`.
    freeze_cardio_slots(conn, session_id, card["id"])
    conn.commit()
    return session_id


def finish_session(conn: sqlite3.Connection, session_id: int, *, today: date) -> None:
    """Set `finished_at`, which is also the ring's sole advance signal
    (`core.training.ring.next_card`).

    ⚠️ **Design decision (left open by the ticket): refuses a second
    finish** rather than treating it as idempotent. Every other
    "already done" write in this codebase raises rather than silently
    no-oping (`core.training.exercises.delete_exercise` on an already-deleted row,
    `core.habit_log.void_pause` on an already-voided pause) -- an
    idempotent finish would also make it silently harmless to call
    `finish_session` twice from two racing requests, at the cost of
    hiding a caller bug that thinks it is finishing a session for the
    first time. Voiding first, then finishing again, is likewise refused:
    a voided Session is dead and does not come back by finishing it.

    ⚠️ **Ticket 109 (LVTM-0034): one of the three write paths
    `core.repair_hooks` must route through.** Finishing a Session is the
    moment this day's graded Completeness becomes real history -- exactly
    the "ordinary progress" trigger `core.habit_log.log_completion`
    already is for a Best -- so this calls `on_backfill` (the
    coaching-note regeneration queue; the Level is a fold, LVTM-0040)
    after the write commits. `today` is required, never defaulted to the wall clock
    (CLAUDE.md's rule, held throughout this module)."""
    session = get_session_or_raise(conn, session_id)
    if session["deleted_at"] is not None:
        raise ValueError(f"session {session_id} is voided -- cannot finish it")
    if session["finished_at"] is not None:
        raise ValueError(f"session {session_id} is already finished")
    conn.execute(
        "UPDATE session SET finished_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (session_id,),
    )
    conn.commit()
    on_backfill(conn, today, repaired_on=date.fromisoformat(session["occurred_on"]))


def void_session(conn: sqlite3.Connection, session_id: int, *, today: date) -> None:
    """Soft-delete a Session (LVTM-0002). A voided **finished** Session
    stops counting toward `core.training.ring.next_card`'s `finished_sessions`
    fold, which is how the ring rewinds itself with no separate undo path.
    Voiding a still-open Session is also legal (an abandon-and-erase), and
    is a pure no-op for the ring, which never counted it in the first
    place.

    ⚠️ **Ticket 109 fix pass (H2a): one of the three write paths
    `core.repair_hooks` must route through, and the one of the three that
    had NO hook at all.** Voiding a Session can move a day's graded
    Completeness in either direction depending on what `habit_day_
    completeness` reads once the row is gone -- a full-marks day can drop
    to zero (the day's own earned XP vanishes), so the Level (a fold,
    LVTM-0040) falls with it, and the write routes through `on_correction`
    (LVTM-0025's Correction, a void being "the past was different"). `today` is required, never defaulted to the wall
    clock (CLAUDE.md's rule, held throughout this module).

    ⚠️ This alone does not make voiding safe to call blindly: see
    `core.training.completeness.habit_day_completeness`'s own docstring
    for the H2 fix that closes the laundering path (voiding a bad Session
    on an INACTIVE-Program day used to RAISE that day's score to full
    marks). That fix lives in the pricing primitive itself, so it
    protects every caller of this function, including this one, by
    construction -- `on_correction` below re-folds through the FIXED
    primitive, not the one that could be gamed."""
    session = get_session_or_raise(conn, session_id)
    if session["deleted_at"] is not None:
        raise ValueError(f"session {session_id} is already voided")
    conn.execute(
        "UPDATE session SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (session_id,),
    )
    conn.commit()
    on_correction(conn, today, repaired_on=date.fromisoformat(session["occurred_on"]))
