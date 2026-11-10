"""Double progression -- a fold over the Set log (ticket 108; LVTM-0033).
`core.training.progression`/`core.training.progression_rule`/`core.training.progression_e1rm`.

Covers the ticket's ten required cases. Each mutation named in a test's
docstring was hand-applied against the source, confirmed to make that
test fail, then reverted -- see this worker's final report for the
observed failure text.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.training.programs import create_card, create_program
from core.training.progression import deload_candidate, progress_for_slot, session_progression, stall
from core.training.progression_e1rm import epley_e1rm, exercise_pr_e1rm
from core.training.progression_rule import progress_from_log
from core.training.session_log import log_set, session_detail, set_rir, void_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot, edit_slot
from core.sources import Source

_ESTABLISHED = date(2020, 1, 1)

_exercise_slug_counter = 0

pytestmark = pytest.mark.usefixtures("no_calibration_window")


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(
    conn: sqlite3.Connection, *, equipment: str | None = "barbell", slug: str | None = None
) -> int:
    global _exercise_slug_counter
    _exercise_slug_counter += 1
    slug = slug or f"exercise_{_exercise_slug_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    conn.commit()
    return cursor.lastrowid


def _program_with_slot(
    conn: sqlite3.Connection,
    *,
    equipment: str | None = "barbell",
    target_sets: int = 3,
    rep_lo: int = 8,
    rep_hi: int = 10,
    load: int = 1000,
    increment: int | None = None,
) -> tuple[int, int, int, int]:
    """`(program_id, card_id, slot_id, exercise_id)` -- single-card,
    single-slot Program. `increment` (ticket 108's follow-up, migration
    `0033`) defaults to `None` -- no per-Slot override, matching every
    existing caller's prior behaviour."""
    exercise_id = _make_exercise(conn, equipment=equipment)
    program_id = create_program(conn, _area_id(conn), "Test Program", today=_ESTABLISHED)
    card_id = create_card(conn, program_id, "Card A")
    slot_id = create_slot(
        conn, card_id, exercise_id, target_sets, rep_lo, rep_hi, load, increment=increment
    )
    return program_id, card_id, slot_id, exercise_id


def _run_session(
    conn: sqlite3.Connection,
    program_id: int,
    occurred_on: date,
    *,
    sets: list[int],
    load: int | None = None,
    rir: int | None = None,
    finish: bool = True,
) -> tuple[int, int]:
    """Opens a Session, logs `sets` (a list of rep counts) against the
    Program's single prescribed_set, optionally sets RIR, optionally
    finishes it. Returns `(session_id, prescribed_set_id)`."""
    session_id = open_session(conn, program_id, occurred_on, source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    ps_load = load if load is not None else ps["load"]
    for reps in sets:
        log_set(conn, session_id, ps["id"], reps, ps_load, source=Source.SCRIPT)
    if rir is not None:
        set_rir(conn, session_id, ps["id"], rir)
    if finish:
        finish_session(conn, session_id, today=date(2030, 1, 1))
    return session_id, ps["id"]


# ---------------------------------------------------------------------------
# 1. Both RIR branches
# ---------------------------------------------------------------------------


class TestRirBranches:
    def test_rir_3_plus_gives_two_increments_and_resets_target_to_rep_lo(
        self, conn: sqlite3.Connection
    ):
        """Mutant: change `increments = 2 if rir == 3 else 1` to always `1`
        -- this test's `next_load == load + 100` assertion fails (gets
        `load + 50` instead)."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["next_load"] == 1000 + 2 * 50
        assert result["next_target_reps"] == 8  # rep_lo

    def test_rir_0_to_2_gives_one_increment_and_resets_target_to_rep_lo(
        self, conn: sqlite3.Connection
    ):
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=1)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["next_load"] == 1000 + 1 * 50
        assert result["next_target_reps"] == 8  # rep_lo

    def test_rir_failed_0_also_gives_one_increment(self, conn: sqlite3.Connection):
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=0)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["next_load"] == 1000 + 1 * 50


# ---------------------------------------------------------------------------
# 2. Short of target -> hold
# ---------------------------------------------------------------------------


class TestHoldOnShort:
    def test_one_set_short_holds(self, conn: sqlite3.Connection):
        """2-of-3 case: two sets at rep_hi, one short."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 8], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "hold"
        assert result["next_load"] == 1000
        assert result["next_target_reps"] == 10  # rep_hi, unchanged

    def test_all_but_last_short_holds(self, conn: sqlite3.Connection):
        """The all-but-last case: fatigue drops the final set."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 7], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "hold"

    def test_no_logged_set_at_all_holds(self, conn: sqlite3.Connection):
        """Mutant: drop the `if not logged_reps:` branch entirely -- an
        empty `logged_reps` then falls into `any(reps < rep_hi ...)`,
        which is vacuously False over an empty list, so the rule would
        wrongly PROGRESS on zero data. Confirmed: removing the guard
        made this test fail with `AssertionError: assert 'progress' ==
        'hold'`."""
        program_id, _, slot_id, _ = _program_with_slot(conn, equipment="barbell")
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        finish_session(conn, session_id, today=date(2030, 1, 1))

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "hold"
        assert result["reason"] == "no_data"


# ---------------------------------------------------------------------------
# 2b. Fewer sets than prescribed holds (ticket 128; LVTM-0033 amendment)
# ---------------------------------------------------------------------------


class TestIncompleteSession:
    def test_one_of_three_sets_logged_holds_as_incomplete(self, conn: sqlite3.Connection):
        """Mutant: delete the `len(logged_reps) < target_sets` check --
        this test then gets `progress` (the single set at 12 clears
        rep_hi), and the `reason`/summary assertions fail."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[12], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "hold"
        assert result["reason"] == "incomplete"
        assert result["next_load"] == 1000
        assert "1 of 3 sets" in result["summary"]

    def test_two_of_three_sets_at_rep_hi_holds_as_incomplete(self, conn: sqlite3.Connection):
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "hold"
        assert result["reason"] == "incomplete"

    def test_three_of_three_sets_at_rep_hi_progresses(self, conn: sqlite3.Connection):
        """The boundary: exactly the prescribed count still progresses."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"

    def test_four_of_three_sets_at_rep_hi_progresses(self, conn: sqlite3.Connection):
        """D3: an extra set neither helps nor hurts."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10, 10], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"

    def test_the_frozen_set_count_judges_the_session_not_the_live_slot(
        self, conn: sqlite3.Connection
    ):
        """D4 / LVTM-0032: raising the Slot to 5 sets afterwards must not
        turn a finished 3-of-3 Session into `incomplete`. Read through
        `session_progression`, which judges the Session's own frozen rows
        (ticket 129's re-seed makes `progress_for_slot` start over after
        an edit, so it can't carry this check).

        Mutant: pass the live Slot's `target_sets` in
        `_progress_for_prescribed_set` -- this test then reads `hold`."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        session_id, _ = _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)
        edit_slot(conn, slot_id, target_sets=5)

        (exercise,) = session_progression(conn, session_id)["exercises"]
        assert exercise["status"] == "progress"

    def test_voided_set_does_not_count_toward_the_prescribed_sets(
        self, conn: sqlite3.Connection
    ):
        """Three logged, one voided -> two live sets against three
        prescribed -> incomplete. `_logged_reps_and_rir` already filters
        voided rows, so the completeness check sees only live sets.

        Mutant: count every logged_set row, voided or not, in the
        `_logged_reps_and_rir` query -- this test then reads three live
        sets and progresses, so it fails."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
        log_set(conn, session_id, ps["id"], 10, ps["load"], source=Source.SCRIPT)
        log_set(conn, session_id, ps["id"], 10, ps["load"], source=Source.SCRIPT)
        voided_id = log_set(conn, session_id, ps["id"], 10, ps["load"], source=Source.SCRIPT)
        void_set(conn, session_id, voided_id, today=date(2030, 1, 1))
        set_rir(conn, session_id, ps["id"], 3)
        finish_session(conn, session_id, today=date(2030, 1, 1))

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "hold"
        assert result["reason"] == "incomplete"

    def test_two_consecutive_incomplete_sessions_is_a_stall(self, conn: sqlite3.Connection):
        """D5: an incomplete Session is a hold, so two in a row stall."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10], rir=3)
        _run_session(conn, program_id, date(2026, 1, 8), sets=[10], rir=3)

        assert stall(conn, slot_id) is True

    def test_target_sets_must_be_a_positive_int(self):
        """Mutant: drop `_validate_target_sets` -- `True`, `0` and `-1`
        then fall through to the fold and no ValueError is raised."""
        for bad in (True, 0, -1):
            with pytest.raises(ValueError):
                progress_from_log(
                    rep_lo=8, rep_hi=10, load=1000, equipment="barbell",
                    logged_reps=[10, 10, 10], rir=3, target_sets=bad,
                )


# ---------------------------------------------------------------------------
# 3. Bodyweight progresses reps, never load
# ---------------------------------------------------------------------------


class TestBodyweightProgressesReps:
    def test_bodyweight_slot_bumps_rep_hi_not_load(self, conn: sqlite3.Connection):
        """Mutant: in `progress_from_log`, delete the `if kind == "reps":
        ...` block so bodyweight falls through to the load branch.
        Confirmed failing: `step` is `None` for `body only` (no entry in
        `LOAD_INCREMENT_BY_EQUIPMENT`), so the mutant hits this module's
        own `assert step is not None  # kind == "load"` and both tests in
        this class raise `AssertionError` right there -- the instant load
        math is reached for a bodyweight Slot, something fails loudly."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="body only", rep_lo=8, rep_hi=10, load=0
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["next_load"] == 0  # unchanged -- no load step at all
        assert result["next_rep_hi"] == 12  # rep_hi + 2 increments
        assert result["next_target_reps"] == 12

    def test_null_equipment_is_treated_as_bodyweight(self, conn: sqlite3.Connection):
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment=None, rep_lo=5, rep_hi=8, load=0
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[8, 8, 8], rir=1)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["next_load"] == 0
        assert result["next_rep_hi"] == 9  # +1 increment


# ---------------------------------------------------------------------------
# 4. Machine Slot with no increment set asks, never guesses
# ---------------------------------------------------------------------------


class TestNeedsIncrement:
    def test_machine_slot_returns_needs_increment_never_a_number(
        self, conn: sqlite3.Connection
    ):
        """Mutant: make `machine` fall into `_LOAD_INCREMENT_BY_EQUIPMENT`
        with a guessed step (e.g. add `"machine": 10`). Confirmed
        failing: `result["status"] == "progress"` and `next_load` became
        a concrete (wrong, invented) number instead of the test's
        expected `"needs_increment"` / `None`."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="machine", rep_lo=8, rep_hi=10, load=400
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "needs_increment"
        assert result["next_load"] is None

    def test_cable_slot_also_needs_increment(self, conn: sqlite3.Connection):
        program_id, _, slot_id, _ = _program_with_slot(conn, equipment="cable")
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)
        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "needs_increment"

    def test_kettlebells_also_needs_increment(self, conn: sqlite3.Connection):
        """Not one of the ticket's two named examples, but has no
        reliably-known smallest jump either -- see module docstring."""
        program_id, _, slot_id, _ = _program_with_slot(conn, equipment="kettlebells")
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)
        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "needs_increment"
        assert result["next_load"] is None


# ---------------------------------------------------------------------------
# 4b. Ticket 108's follow-up: the per-Slot increment override (migration
# `0033_slot_increment.sql`)
# ---------------------------------------------------------------------------


class TestSlotIncrementOverride:
    def test_machine_slot_with_an_override_progresses_by_it(self, conn: sqlite3.Connection):
        """The headline case this whole ticket exists for: a machine Slot
        -- otherwise permanently stuck at `needs_increment` -- resolves
        and progresses once its own `increment` is set.

        Mutant: in `core.training.progression.progress_for_slot`, drop
        `slot["increment"]` from the `progress_from_log`/
        `_progress_for_prescribed_set` call (pass nothing, i.e. leave the
        default `None`). Observed failure:
        `AssertionError: assert 'needs_increment' == 'progress'`,
        since the machine equipment's own fallback has no load step."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="machine", rep_lo=8, rep_hi=10, load=400, increment=25
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["next_load"] == 400 + 2 * 25  # RIR 3+ -> 2 increments
        assert result["next_target_reps"] == 8  # rep_lo

    def test_machine_slot_without_an_override_still_needs_increment(
        self, conn: sqlite3.Connection
    ):
        """The flip side of the same mutation target: with no override set
        at all, the refusal-to-guess state must still fire -- the override
        is OPT-IN, never a change to the default."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="machine", rep_lo=8, rep_hi=10, load=400, increment=None
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "needs_increment"
        assert result["next_load"] is None

    def test_slot_increment_overrides_the_equipment_default_on_dumbbell(
        self, conn: sqlite3.Connection
    ):
        """`dumbbell` already has a known 5 lb (50) default -- setting a
        Slot's own 2.5 lb (25) override must win over it, not add to it or
        get ignored.

        Mutant: in `core.training.progression_rule.resolve_increment_kind`, swap
        the body to `return equipment_increment_kind(equipment)`
        unconditionally (i.e. ignore `slot_increment` entirely). Observed
        failure: `AssertionError: assert 450 == 425` -- the mutant jumps
        by the equipment's own 5 lb default (`400 + 50`) instead of the
        Slot's overridden 2.5 lb (`400 + 25`)."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="dumbbell", rep_lo=8, rep_hi=10, load=400, increment=25
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=1)  # 1 increment

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["next_load"] == 400 + 25  # 2.5 lb jump, not the 5 lb default
        assert result["next_load"] != 400 + 50

    def test_clearing_the_override_restores_equipment_class_behaviour(
        self, conn: sqlite3.Connection
    ):
        """Set an override, clear it via `edit_slot(increment=None)`, and
        confirm the very next read falls straight back to the plain
        equipment-class table -- proving the fallback is live, not cached
        from the Slot's creation-time state."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="dumbbell", rep_lo=8, rep_hi=10, load=400, increment=25
        )
        edit_slot(conn, slot_id, increment=None)
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=1)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["next_load"] == 400 + 50  # back to dumbbell's own 5 lb default

    def test_body_only_slot_with_an_override_takes_the_load_path(
        self, conn: sqlite3.Connection
    ):
        """Decision (documented in `core.training.progression_rule`'s module
        docstring): a Slot's own `increment` override wins UNCONDITIONALLY,
        even over `body only`/`bands`, which otherwise progress on reps
        alone. Justification: `body only` means "no reliably-known default
        jump", not "this movement cannot take added load" -- a weighted
        pull-up/dip is `body only` equipment and is routinely progressed
        by a stated added-weight increment. Without this, the override
        would be useless for exactly the Slots most likely to need it,
        since no equipment-class table entry could ever cover them.

        Mutant: in `core.training.progression_rule.resolve_increment_kind`, check
        `equipment_increment_kind` FIRST and only consult `slot_increment`
        as a fallback for the `needs_increment` case (i.e. let the
        equipment table win whenever it has ANY answer, reps included).
        Observed failure: `AssertionError: assert 'reps' == 'load'` on
        this test's `result["reason"] == "load"` assertion -- `status` is
        still `"progress"` either way (`body only` hits `REPS_ONLY_
        EQUIPMENT` before the override is ever consulted), but the reason
        and the load math are wrong: `next_load` would stay `0` instead of
        jumping to `25`."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="body only", rep_lo=8, rep_hi=10, load=0, increment=25
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=1)

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["reason"] == "load"
        assert result["next_load"] == 25
        assert result["next_target_reps"] == 8  # rep_lo, a load jump was earned


# ---------------------------------------------------------------------------
# 5. Stall needs two consecutive holds
# ---------------------------------------------------------------------------


class TestStall:
    def test_one_bad_session_is_not_a_stall(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id, _ = _program_with_slot(conn, equipment="barbell")
        _run_session(conn, program_id, date(2026, 1, 1), sets=[8, 8, 8], rir=1)  # hold
        assert stall(conn, slot_id) is False

    def test_two_consecutive_holds_is_a_stall(self, conn: sqlite3.Connection):
        """Mutant: change `stall`'s `_recent_finished_prescribed_sets_for_
        slot(conn, slot, limit=2)` call to `limit=1`. Confirmed failing:
        `stall()` then NEVER returns `True` for anything, because only one
        row is ever fetched and the `len(recent) < 2` guard always trips
        first -- `assert stall(conn, slot_id) is True` fails with `assert
        False is True`."""
        program_id, card_id, slot_id, _ = _program_with_slot(conn, equipment="barbell")
        _run_session(conn, program_id, date(2026, 1, 1), sets=[8, 8, 8], rir=1)
        _run_session(conn, program_id, date(2026, 1, 8), sets=[8, 8, 8], rir=1)
        assert stall(conn, slot_id) is True

    def test_a_progress_session_breaks_the_stall(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[8, 8, 8], rir=1)  # hold
        _run_session(conn, program_id, date(2026, 1, 8), sets=[10, 10, 10], rir=3)  # progress
        assert stall(conn, slot_id) is False


# ---------------------------------------------------------------------------
# 6. deload_candidate needs more than one stalled Slot
# ---------------------------------------------------------------------------


class TestDeloadCandidate:
    def test_single_stalled_slot_is_not_a_deload_candidate(self, conn: sqlite3.Connection):
        exercise_id = _make_exercise(conn, equipment="barbell")
        program_id = create_program(conn, _area_id(conn), "P", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Card A")
        create_slot(conn, card_id, exercise_id, 3, 8, 10, 1000)

        _run_session(conn, program_id, date(2026, 1, 1), sets=[8, 8, 8], rir=1)
        _run_session(conn, program_id, date(2026, 1, 8), sets=[8, 8, 8], rir=1)

        assert deload_candidate(conn, program_id) is False

    def test_two_stalled_slots_is_a_deload_candidate(self, conn: sqlite3.Connection):
        """Mutant: change `deload_candidate`'s `stalled > 1` to `stalled
        >= 1` -- confirmed failing: the single-stalled-slot test above
        then wrongly reports `True`."""
        ex1 = _make_exercise(conn, equipment="barbell", slug="squat")
        ex2 = _make_exercise(conn, equipment="barbell", slug="bench")
        program_id = create_program(conn, _area_id(conn), "P", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Card A")
        create_slot(conn, card_id, ex1, 3, 8, 10, 1000)
        create_slot(conn, card_id, ex2, 3, 8, 10, 1000)

        for occurred_on in (date(2026, 1, 1), date(2026, 1, 8)):
            session_id = open_session(conn, program_id, occurred_on, source=Source.SCRIPT)
            detail = session_detail(conn, session_id)
            for exercise in detail["exercises"]:
                ps = exercise["prescribed_set"]
                for reps in (8, 8, 8):
                    log_set(conn, session_id, ps["id"], reps, ps["load"], source=Source.SCRIPT)
                set_rir(conn, session_id, ps["id"], 1)
            finish_session(conn, session_id, today=date(2030, 1, 1))

        assert deload_candidate(conn, program_id) is True


# ---------------------------------------------------------------------------
# 7. Nothing is stored
# ---------------------------------------------------------------------------


class TestNothingIsStored:
    def test_no_suggestion_column_anywhere(self, conn: sqlite3.Connection):
        """`slot.increment` (migration `0033_slot_increment.sql`, ticket
        108's follow-up) is the one deliberate exception to this guard --
        a per-Slot CONFIGURATION override, never a derived/cached
        suggestion: that migration's own header confirms nothing folds
        over `slot` at all, and `core.training.progression_rule.resolve_increment_
        kind` reads it fresh on every call, exactly like every other
        input this rule consults. Every other table, and every other kind
        of name on `slot` itself, stays forbidden -- this remains the
        regression guard against ever caching a suggestion (LVTM-0006).

        Mutant: widen the exception to allow `increment` on
        `prescribed_set` too -- fails immediately, since that table
        legitimately has no such column and never should (a frozen
        prescription has no live override to consult)."""
        for table in ("slot", "prescribed_set", "logged_set", "session_rir", "session"):
            columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            forbidden = {
                c
                for c in columns
                if "suggest" in c
                or "next_load" in c
                or ("increment" in c and not (table == "slot" and c == "increment"))
            }
            assert not forbidden, f"{table} gained a stored suggestion/increment column: {forbidden}"

    def test_voiding_sets_in_an_open_session_never_perturbs_the_live_fold(
        self, conn: sqlite3.Connection
    ):
        """⚠️ `core.training.session_log.void_set` now ALSO works against a
        FINISHED Session (ticket 109/LVTM-0034's one lowers-only
        Correction) -- this test's premise is NOT that refusal, which
        109 reversed. This test is about an OPEN Session instead: voiding
        happens here while the second Session is still open, i.e. before
        it ever counts toward `progress_for_slot` (which reads finished
        Sessions only). This proves there is no cache to go stale:
        logging-then-voiding sets in an in-flight Session never moves the
        live suggestion away from what the finished history alone already
        implies -- "the suggestion returns to its prior value" because it
        never left it.

        Mutant: drop `AND s.finished_at IS NOT NULL` from `_recent_
        finished_prescribed_sets_for_slot`'s SQL. Run, but NOT confirmed
        failing here -- SQLite sorts NULL `finished_at` LAST under
        `ORDER BY finished_at DESC`, so the still-open Session B (whose
        `finished_at` is NULL) still sorts behind the finished Session A
        and `LIMIT 1` still picks A. The filter remains correct defence
        (a second open Session opened on an earlier date, or any future
        query shape without this exact ORDER BY, would not get this
        accidental protection), but this specific test cannot be the one
        that proves it -- see `test_a_mis_logged_and_voided_set_never_
        drags_down_the_finished_result` below for the mutant this class
        actually does kill."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)
        prior = progress_for_slot(conn, slot_id)
        assert prior["status"] == "progress"

        # Open (but do not finish) a second Session, log a short set that
        # -- if finished -- would flip the suggestion to HOLD, then void
        # it before finishing.
        session_id = open_session(conn, program_id, date(2026, 1, 8), source=Source.SCRIPT)
        ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
        logged_set_id = log_set(conn, session_id, ps["id"], 3, ps["load"], source=Source.SCRIPT)

        # Still open: the live suggestion is untouched.
        assert progress_for_slot(conn, slot_id) == prior

        void_set(conn, session_id, logged_set_id, today=date(2030, 1, 1))

        # Voided, still open: the suggestion is unchanged -- returned to
        # (because it never left) its prior value.
        result = progress_for_slot(conn, slot_id)
        assert result == prior

    def test_a_mis_logged_and_voided_set_never_drags_down_the_finished_result(
        self, conn: sqlite3.Connection
    ):
        """A sharper probe at `_logged_reps_and_rir`'s `voided_at IS NULL`
        filter than the test above: log a short (mistaken) set, void it,
        then log the three real working sets at rep_hi -- the FINISHED
        Session's live log is `[10, 10, 10]` and should progress.

        Mutant: drop `AND voided_at IS NULL` from `_logged_reps_and_rir`'s
        SQL. Confirmed failing: the voided `reps=5` set then still counts,
        the live-looking reps become `[5, 10, 10, 10]`, "any set below
        rep_hi" fires, and `result["status"]` is `'hold'` instead of this
        test's expected `'progress'`."""
        program_id, _, slot_id, _ = _program_with_slot(
            conn, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]

        mistake_id = log_set(conn, session_id, ps["id"], 5, 1000, source=Source.SCRIPT)
        void_set(conn, session_id, mistake_id, today=date(2030, 1, 1))
        for reps in (10, 10, 10):
            log_set(conn, session_id, ps["id"], reps, 1000, source=Source.SCRIPT)
        set_rir(conn, session_id, ps["id"], 3)
        finish_session(conn, session_id, today=date(2030, 1, 1))

        result = progress_for_slot(conn, slot_id)
        assert result["status"] == "progress"
        assert result["basis"]["reps"] == [10, 10, 10]


# ---------------------------------------------------------------------------
# 8. e1RM hidden above 10 reps
# ---------------------------------------------------------------------------


class TestE1rmVisibility:
    def test_e1rm_computed_for_ten_reps_or_fewer(self):
        assert epley_e1rm(1000, 10) == round(1000 * (1 + 10 / 30))

    def test_e1rm_hidden_above_ten_reps(self):
        """Mutant: change the `reps > 10` gate to `reps > 12` -- confirmed
        failing: `epley_e1rm(1000, 11)` then returns a number instead of
        `None`."""
        assert epley_e1rm(1000, 11) is None

    def test_e1rm_rejects_bool_poisoning(self):
        with pytest.raises(ValueError):
            epley_e1rm(1000, True)  # True == 1 -- must not silently pass as reps=1


# ---------------------------------------------------------------------------
# 9. No best_e1rm exists -- PR is max(fold)
# ---------------------------------------------------------------------------


class TestNoBestE1rmColumn:
    def test_no_best_e1rm_column_anywhere(self, conn: sqlite3.Connection):
        for table in ("exercise", "slot", "prescribed_set", "logged_set"):
            columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            assert "best_e1rm" not in columns

    def test_voiding_the_pr_set_lowers_the_displayed_pr(self, conn: sqlite3.Connection):
        """Mutant: make `exercise_pr_e1rm` filter `voided_at IS NOT NULL`
        instead of `IS NULL` (an easy copy-paste flip). Confirmed failing:
        the PR then reads `None` immediately (every live set excluded)
        rather than falling from the big-set's e1RM to the small-set's
        after voiding."""
        program_id, _, slot_id, exercise_id = _program_with_slot(
            conn, equipment="barbell", rep_lo=1, rep_hi=1, load=1000
        )
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]

        log_set(conn, session_id, ps["id"], 5, 1000, source=Source.SCRIPT)
        pr_set_id = log_set(conn, session_id, ps["id"], 1, 2000, source=Source.SCRIPT)

        pr_before = exercise_pr_e1rm(conn, exercise_id)
        assert pr_before == epley_e1rm(2000, 1)

        void_set(conn, session_id, pr_set_id, today=date(2030, 1, 1))

        pr_after = exercise_pr_e1rm(conn, exercise_id)
        assert pr_after == epley_e1rm(1000, 5)
        assert pr_after < pr_before


# ---------------------------------------------------------------------------
# 10. No LLM is called
# ---------------------------------------------------------------------------


class TestNoLLM:
    def test_no_openrouter_client_constructed_on_any_progression_path(
        self, conn: sqlite3.Connection
    ):
        """Every progression read runs, with no way to reach a model.

        This used to spy on `telegram_client.make_model_caller`, which could
        not fail: `api_routes.deps` binds that name at import, so a call
        through it would never touch the patched attribute. A `core`
        function can only call a model it is handed, so the real guarantee
        is that no progression module can get one: none imports
        `core.model_caller`, `clients` or an HTTP library. Combined with
        `tests/test_package_layering.py`, nothing on these paths can make a
        model call."""
        import ast
        import inspect

        functions = (progress_for_slot, stall, deload_candidate, session_progression, exercise_pr_e1rm)
        reachable = {"core.model_caller", "clients", "httpx"}
        for path in sorted({inspect.getfile(f) for f in functions}):
            tree = ast.parse(open(path).read())
            imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            imported |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
            hits = {m for m in imported if m in reachable or m.split(".")[0] in reachable}
            assert not hits, f"{path} can reach a model through {hits}"

        program_id, _, slot_id, exercise_id = _program_with_slot(conn, equipment="barbell")
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)
        session_id, _ = _run_session(
            conn, program_id, date(2026, 1, 8), sets=[8, 8, 8], rir=0, finish=False
        )
        finish_session(conn, session_id, today=date(2030, 1, 1))

        progress_for_slot(conn, slot_id)
        stall(conn, slot_id)
        deload_candidate(conn, program_id)
        session_progression(conn, session_id)
        exercise_pr_e1rm(conn, exercise_id)


# ---------------------------------------------------------------------------
# Pure-fold unit coverage (bool-poisoning guards, needs_increment summary
# never leaking a number)
# ---------------------------------------------------------------------------


class TestPureRuleGuards:
    def test_progress_from_log_rejects_bool_reps(self):
        """Mutant: drop `isinstance(value, bool)` from `_validate_logged_
        reps` -- confirmed failing: `progress_from_log(..., logged_reps=
        [True, True], ...)` then silently proceeds (treating `True` as
        `reps=1 < rep_hi`, holding) instead of raising, exactly the
        `session_rir.set_rir` trap CLAUDE.md names."""
        with pytest.raises(ValueError):
            progress_from_log(
                rep_lo=8, rep_hi=10, load=1000, equipment="barbell",
                logged_reps=[True, True], rir=3, target_sets=3,
            )

    def test_progress_from_log_rejects_bool_rir(self):
        with pytest.raises(ValueError):
            progress_from_log(
                rep_lo=8, rep_hi=10, load=1000, equipment="barbell",
                logged_reps=[10, 10], rir=True, target_sets=2,
            )

    def test_needs_increment_summary_never_contains_a_number_for_next_load(self):
        result = progress_from_log(
            rep_lo=8, rep_hi=10, load=400, equipment="machine",
            logged_reps=[10, 10, 10], rir=3, target_sets=3,
        )
        assert result["next_load"] is None
        assert result["status"] == "needs_increment"
