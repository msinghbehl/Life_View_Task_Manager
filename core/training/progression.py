"""Double progression -- a fold over the Set log, never a coach (ticket
108; LVTM-0033).

**Every number here is computed in Python from `prescribed_set`/
`logged_set` (and the legacy `session_rir`), recomputed on every call. Nothing is written
by this module**, and nothing in it ever constructs an LLM client -- see
`docs/adr/0033-progression-is-a-fold-not-a-coach.md`.

```
progress(slot) reads that Slot's most recent FINISHED Session after its
seed (ticket 129: `slot.seeded_after_session_id`, a hand edit re-seeds):
  all prescribed sets at rep_hi, RIR 3+  -> load + 2 increments, reps -> rep_lo
  all prescribed sets at rep_hi, RIR 0-2 -> load + 1 increment,  reps -> rep_lo
  any set below rep_hi                   -> HOLD load and target
  fewer sets than prescribed            -> HOLD (incomplete; never advances)
  no logged set at all                  -> HOLD (nothing was observed)

Ticket 139 (LVTM-0033 amended): never jump from a load nobody lifted. An
exercise's first two weeks in a Program (`core.training.calibration`), and any
Session prescribed at 0 where a load was lifted, settle a weight with status
`calibrating` and never an increment. The rule above runs after the window.

stall(slot)            = no Gain on either of the Slot's two most recent
                         finished Sessions (ticket 147a, LVTM-0039;
                         `core.training.gain`), counted in Sessions
deload_candidate(prog) = more than one Slot stalled at once
```

The rule itself (increment resolution, missing-RIR handling) lives in
`core/training/progression_rule.py`, split out purely to keep both files under
this project's ~300-line convention -- see that module's docstring for
`resolve_increment_kind`'s full order (a Slot's own live `increment`
override, migration `0033`, wins unconditionally over the equipment-class
table) and for the missing-RIR decision (treated as the smaller, +1,
bump rather than refusing to progress).

Ticket 129 (LVTM-0033 amended): the Slot is the seed. `core.training.
prescription.next_prescription` opens the next Session at this fold's
verdict, so the Session a Slot's load is earned on opens at that load. This
module's `progress_for_slot` is the fold; it stays the one place the rule's
verdict is computed.

`progress_for_slot`/`stall` read `slot["increment"]` directly, since both
already hold the Slot row. `session_progression` has no Slot id to hand
(`prescribed_set` carries no `slot_id` -- it is frozen off `(card_id,
exercise_id)` at session-open time, never off a Slot's own id), so it
resolves the live Slot the same way `_recent_finished_prescribed_sets_
for_slot` already does: by this Session's `card_id` plus the
`prescribed_set`'s own `exercise_id`. A Slot removed or exercise-swapped
since the Session opened simply yields no live match, and
`resolve_increment_kind` falls through to the equipment-class default --
exactly as if no override had ever been set, never an error.

`core/training/progression_e1rm.py` (also split out) owns the Epley e1RM/PR fold
-- display and trend only; `progress_for_slot` never reads it, matching the
ticket's own instruction that the progression rule never consults e1RM.
`stall` reads the estimate only through a Gain (LVTM-0039), so it moves the
deload flag and never a load.
"""
from __future__ import annotations

import sqlite3

from core.training.bodyweight import BODYWEIGHT_EQUIPMENT, is_bodyweight, slot_is_bodyweight
from core.training.calibration import calibrated_verdict, calibration_window
from core.training.exercises import get_exercise_or_raise
from core.training.gain import session_gains
from core.training.programs import get_live_program_or_raise, live_cards_for_program
from core.training.progression_reads import live_loaded_sets, logged_reps_and_rir
from core.training.progression_e1rm import epley_e1rm, exercise_pr_e1rm
from core.training.progression_rule import progress_from_log
from core.training.slots import get_slot_or_raise, live_slots_for_card


def _recent_finished_prescribed_sets_for_slot(
    conn: sqlite3.Connection, slot: sqlite3.Row, limit: int
) -> list[sqlite3.Row]:
    """Up to `limit` most recent frozen `prescribed_set` rows this Slot's
    own (card_id, exercise_id) pair produced, newest first -- this Slot's
    own last `limit` outings, never a plain "last Session of the
    Program" (a different Card's Slot may have been trained since).

    Ticket 129 (D2): only Sessions whose id is past
    `slot.seeded_after_session_id` count. A hand edit to the prescription
    re-seeds the Slot, so `progress_for_slot`, `stall` and
    `deload_candidate` all restart from that edit -- a stall under the old
    prescription is not a stall under the new one."""
    return conn.execute(
        "SELECT ps.* FROM prescribed_set ps "
        "JOIN session s ON s.id = ps.session_id "
        "WHERE s.card_id = ? AND ps.exercise_id = ? "
        "AND s.finished_at IS NOT NULL AND s.deleted_at IS NULL "
        "AND s.id > ? "
        "ORDER BY s.finished_at DESC, s.id DESC "
        "LIMIT ?",
        (slot["card_id"], slot["exercise_id"], slot["seeded_after_session_id"], limit),
    ).fetchall()


def _lifted_base(prescribed: int, loaded: list[tuple[int, int]]) -> int:
    """The lightest load any live set was lifted at: the one every set reached.
    A 0 among loaded sets is a stray (0 means bodyweight), so it only becomes
    the base when every set was 0. Nothing logged keeps the prescription."""
    lifted = [load for _, load in loaded if load > 0]
    if lifted:
        return min(lifted)
    return 0 if loaded else prescribed


def _progress_for_prescribed_set(
    conn: sqlite3.Connection,
    prescribed_set: sqlite3.Row,
    equipment: str | None,
    slot_increment: int | None,
) -> dict:
    """Ticket 139: inside the exercise's calibration window, or when the
    prescribed load is 0 but a load was lifted, the verdict settles a weight
    (`calibrated_verdict`); only otherwise does double progression run, and a
    bodyweight set (ticket 144) then resolves as `body only`, never as its class.
    Ticket 146: that rule builds on the load every set was lifted at, never on
    a prescription nobody lifted that day."""
    session = conn.execute(
        "SELECT program_id, occurred_on FROM session WHERE id = ?", (prescribed_set["session_id"],)
    ).fetchone()
    window_end = calibration_window(conn, session, prescribed_set["exercise_id"])
    loaded = live_loaded_sets(conn, prescribed_set["id"])
    base = _lifted_base(prescribed_set["load"], loaded)
    bodyweight = is_bodyweight(
        conn,
        program_id=session["program_id"],
        exercise_id=prescribed_set["exercise_id"],
        load=base,
        session_id=prescribed_set["session_id"],
    )
    never_lifted = prescribed_set["load"] == 0 and any(load > 0 for _, load in loaded)
    if window_end is not None or never_lifted:
        result = calibrated_verdict(
            rep_lo=prescribed_set["rep_lo"],
            rep_hi=prescribed_set["rep_hi"],
            load=prescribed_set["load"],
            logged_sets=loaded,
        )
        return {
            **result,
            "calibrating_until": window_end.isoformat() if window_end else None,
            "bodyweight": bodyweight,
        }
    reps, rir = logged_reps_and_rir(conn, prescribed_set["id"])
    result = progress_from_log(
        rep_lo=prescribed_set["rep_lo"],
        rep_hi=prescribed_set["rep_hi"],
        load=base,
        equipment=BODYWEIGHT_EQUIPMENT if bodyweight else equipment,
        logged_reps=reps,
        rir=rir,
        target_sets=prescribed_set["target_sets"],
        slot_increment=slot_increment,
    )
    return {**result, "calibrating_until": None, "bodyweight": bodyweight}


def _live_slot_increment_for(
    conn: sqlite3.Connection, card_id: int, exercise_id: int
) -> int | None:
    """The live Slot's own `increment` override for this (card_id,
    exercise_id) pair, or `None` if no live Slot matches -- consulted
    fresh on every call, never frozen onto `prescribed_set` (migration
    `0033`'s header: increment is a configuration input to a live
    suggestion, not a value any past verdict was ever priced against).
    Mirrors `_recent_finished_prescribed_sets_for_slot`'s own (card_id,
    exercise_id) lookup rather than assuming a `slot_id` foreign key that
    `prescribed_set` does not have."""
    row = conn.execute(
        "SELECT increment FROM slot_live WHERE card_id = ? AND exercise_id = ? "
        "ORDER BY id DESC LIMIT 1",
        (card_id, exercise_id),
    ).fetchone()
    return row["increment"] if row is not None else None


def progress_for_slot(conn: sqlite3.Connection, slot_id: int) -> dict:
    """`progress(slot)` -- the ticket's rule, applied to this Slot's own
    most recent finished Session. Returns the "hold / nothing was
    observed" shape if this Slot has never had a finished Session."""
    slot = get_slot_or_raise(conn, slot_id)
    exercise = get_exercise_or_raise(conn, slot["exercise_id"])
    recent = _recent_finished_prescribed_sets_for_slot(conn, slot, limit=1)
    if not recent:
        return {
            **progress_from_log(
                rep_lo=slot["rep_lo"],
                rep_hi=slot["rep_hi"],
                load=slot["load"],
                equipment=exercise["equipment"],
                logged_reps=[],
                rir=None,
                target_sets=slot["target_sets"],
                slot_increment=slot["increment"],
            ),
            "calibrating_until": None,
            "bodyweight": slot_is_bodyweight(conn, slot),
        }
    return _progress_for_prescribed_set(conn, recent[0], exercise["equipment"], slot["increment"])


def stall(conn: sqlite3.Connection, slot_id: int) -> bool:
    """True iff neither of this Slot's own two most recent finished Sessions
    has a Gain on its exercise (LVTM-0039). More reps at the same load is a
    Gain, so it is not a stall. Fewer than two finished Sessions for this
    Slot is never a stall -- there is nothing to compare "two consecutive"
    against yet -- and neither is a `calibrating` one (ticket 139): a lifter
    still finding a weight is not stuck."""
    slot = get_slot_or_raise(conn, slot_id)
    recent = _recent_finished_prescribed_sets_for_slot(conn, slot, limit=2)
    if len(recent) < 2:
        return False
    equipment = get_exercise_or_raise(conn, slot["exercise_id"])["equipment"]
    if any(
        _progress_for_prescribed_set(conn, ps, equipment, slot["increment"])["status"] == "calibrating"
        for ps in recent
    ):
        return False
    return not any(session_gains(conn, ps["session_id"], slot["exercise_id"]) for ps in recent)


def deload_candidate(conn: sqlite3.Connection, program_id: int) -> bool:
    """`deload_candidate(program)` -- true iff more than one of this
    Program's live Slots (across every live Card) is currently stalled."""
    get_live_program_or_raise(conn, program_id)
    stalled = sum(
        1
        for card in live_cards_for_program(conn, program_id)
        for slot in live_slots_for_card(conn, card["id"])
        if stall(conn, slot["id"])
    )
    return stalled > 1


def session_progression(conn: sqlite3.Connection, session_id: int) -> dict:
    """Per-exercise progression suggestion read directly off `session_id`'s
    own frozen `prescribed_set` rows and their logged sets/RIR -- "the
    next target, and the logged sets that produced it" (ticket's
    surfacing section), for exactly the Session a caller already has in
    hand. Never searches for "the most recent Session" itself -- the
    caller supplies which Session to read, so this doubles as a plain
    historical view for any past, already-finished Session too."""
    session_row = conn.execute(
        "SELECT card_id FROM session WHERE id = ?", (session_id,)
    ).fetchone()
    card_id = session_row["card_id"] if session_row is not None else None

    prescribed_rows = conn.execute(
        "SELECT * FROM prescribed_set WHERE session_id = ? ORDER BY position, id",
        (session_id,),
    ).fetchall()

    exercises = []
    for ps in prescribed_rows:
        exercise = get_exercise_or_raise(conn, ps["exercise_id"])
        slot_increment = (
            _live_slot_increment_for(conn, card_id, ps["exercise_id"])
            if card_id is not None
            else None
        )
        result = _progress_for_prescribed_set(conn, ps, exercise["equipment"], slot_increment)
        # Best e1RM among THIS session's own logged sets (display/trend
        # only -- the progression rule above never reads it), from each
        # set's OWN actually-lifted load, not the prescribed target --
        # plus the all-time PR fold for the exercise. Both re-scan the
        # live log on every call; neither is cached (LVTM-0027).
        set_rows = conn.execute(
            "SELECT reps, load FROM logged_set WHERE prescribed_set_id = ? "
            "AND voided_at IS NULL",
            (ps["id"],),
        ).fetchall()
        session_best_e1rm = max(
            (
                e1rm
                for row in set_rows
                if (e1rm := epley_e1rm(row["load"], row["reps"])) is not None
            ),
            default=None,
        )
        exercises.append(
            {
                "exercise_id": ps["exercise_id"],
                "exercise_name": exercise["name"],
                "prescribed_set_id": ps["id"],
                **result,
                "e1rm": session_best_e1rm,
                "pr_e1rm": exercise_pr_e1rm(conn, ps["exercise_id"]),
            }
        )

    return {"session_id": session_id, "exercises": exercises}
