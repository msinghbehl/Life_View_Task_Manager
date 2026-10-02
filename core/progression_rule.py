"""The double-progression rule itself -- a pure function, no DB access
(ticket 108; LVTM-0033). Split out of `core/progression.py` purely to
keep both files under this project's ~300-line convention; `core.
progression` is the only caller and owns every DB read this rule's
inputs come from.

```
progress(slot) reads that Slot's most recent FINISHED Session:
  every set at rep_hi and RIR 3+  -> load + 2 increments, target reps -> rep_lo
  every set at rep_hi and RIR 0-2 -> load + 1 increment,  target reps -> rep_lo
  any set below rep_hi            -> HOLD load and target
  no logged set at all            -> HOLD (nothing was observed)
```

## Increment resolution, and the file-ownership constraint this inherits

The ticket calls for `increment` to be a column on `slot`, nullable,
overridable per Slot -- a schema change. That column does not exist
(`migrations/0030_training_program_session.sql` defines `slot` with no
such field), and adding it would mean a new migration plus an edit to
`core/slots.py`, both explicitly outside this ticket's file set while
two other workers run in parallel on this repo. So increment resolution
here is **equipment-class-only**, read straight off `exercise.equipment`
-- there is no per-Slot override today. See `core/progression.py`'s own
report for the follow-up ticket this leaves open.

`barbell`/`e-z curl bar`/`dumbbell` get a known smallest real jump (50 =
5 lb, LVTM-0007's scaled-int convention: 22.5 lb is 225). `body only`/
`bands` progress on **reps**, never load (ticket's own warning: handing
them a load increment makes the feature silently inert for every
bodyweight Slot). Every other class -- `machine`, `cable`, and also
`kettlebells`/`exercise ball`/`medicine ball`/`foam roll`/`other`, none
of which has a reliably-known smallest jump either -- resolves to
`needs_increment`: the fold returns an explicit state, **never a
number**, generalising the ticket's own "a machine's pin is not a
weight, ask don't guess" past its two named examples. A `NULL`
`equipment` (6 of 584 strength rows, migration `0028`'s header names
"Bodyweight_Walking_Lunge" and "Decline_Push-Up" as examples) is treated
as reps-only, for the same reason those two rows have no equipment at
all: they are bodyweight movements the dataset simply didn't tag.

## Missing RIR (left open by the ticket)

The rule table has no branch for "all sets hit rep_hi, but no RIR button
was ever pressed for this prescribed_set" -- `session_rir` is optional
(`core/session_log.py::set_rir` is never required to be called).
Refusing to progress at all whenever RIR is unset would make the whole
feature silently inert unless the user always taps the RIR button, which
reads like a usability trap rather than the ticket's intent. This module
treats a missing RIR the same as RIR 0-2 (the smaller, more conservative
bump) when every set hit rep_hi -- documented here as an explicit,
left-open design decision, not a guess smuggled past the rule table.
"""
from __future__ import annotations

# Scaled integers (LVTM-0007): 5 lb is 50.
LOAD_INCREMENT_BY_EQUIPMENT: dict[str, int] = {
    "barbell": 50,
    "e-z curl bar": 50,
    "dumbbell": 50,
}

# No load step -- "+1 increment" means `rep_hi + 1` instead (ticket's own
# warning, verbatim).
REPS_ONLY_EQUIPMENT = frozenset({"body only", "bands"})

# Every other equipment class (`machine`, `cable`, and every remaining
# class the fixed 12-value enum allows) has no reliably-known smallest
# real jump and resolves to `needs_increment` -- see module docstring.


def equipment_increment_kind(equipment: str | None) -> tuple[str, int | None]:
    """`("load", step)` / `("reps", None)` / `("needs_increment", None)`."""
    if equipment is None:
        return ("reps", None)
    if equipment in LOAD_INCREMENT_BY_EQUIPMENT:
        return ("load", LOAD_INCREMENT_BY_EQUIPMENT[equipment])
    if equipment in REPS_ONLY_EQUIPMENT:
        return ("reps", None)
    return ("needs_increment", None)


def format_load(scaled: int) -> str:
    """`225` -> `"22.5 lb"`, `120` -> `"12 lb"` -- LVTM-0007's scale, undone
    only for display; the stored/returned value is always the scaled int."""
    whole, tenth = divmod(scaled, 10)
    return f"{whole} lb" if tenth == 0 else f"{whole}.{tenth} lb"


def _validate_logged_reps(logged_reps: list[int]) -> None:
    for value in logged_reps:
        # `True == 1` in Python (CLAUDE.md's `set_rir` trap) -- guarded
        # here too, since this is a comparison (`reps < rep_hi`) a bool
        # would silently pass.
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("logged_reps must contain only non-negative ints")


def _validate_rir(rir: int | None) -> None:
    if rir is not None and (isinstance(rir, bool) or rir not in (0, 1, 3)):
        raise ValueError("rir must be None or one of 0 (failed), 1 (1-2 left), 3 (3+ left)")


def progress_from_log(
    *,
    rep_lo: int,
    rep_hi: int,
    load: int,
    equipment: str | None,
    logged_reps: list[int],
    rir: int | None,
) -> dict:
    """The pure rule, over one prescribed_set's own (already-live-filtered)
    logged reps and its single RIR value.

    The returned `next_target_reps` is the ticket's own "target reps"
    language made concrete as a single number to chase next outing --
    `rep_lo` the moment a load (or needs-increment) jump is earned, since
    heavier weight means fewer reps achievable at first; `rep_hi`
    (bumped, for a reps-only/bodyweight jump, since there is no load to
    make the next outing easier) otherwise, including every HOLD. `next_
    load`/`next_rep_lo`/`next_rep_hi` describe the full next prescription
    (`next_load` is `None` only for `needs_increment`, where the rule
    fired but the jump size is unknown -- never guessed)."""
    _validate_logged_reps(logged_reps)
    _validate_rir(rir)

    if not logged_reps:
        return {
            "status": "hold",
            "reason": "no_data",
            "increments": 0,
            "next_load": load,
            "next_rep_lo": rep_lo,
            "next_rep_hi": rep_hi,
            "next_target_reps": rep_hi,
            "basis": {"reps": [], "rir": rir},
            "summary": "held — nothing logged",
        }

    reps_str = ",".join(str(r) for r in logged_reps)

    if any(reps < rep_hi for reps in logged_reps):
        return {
            "status": "hold",
            "reason": "short",
            "increments": 0,
            "next_load": load,
            "next_rep_lo": rep_lo,
            "next_rep_hi": rep_hi,
            "next_target_reps": rep_hi,
            "basis": {"reps": logged_reps, "rir": rir},
            "summary": f"held — {reps_str} of {rep_hi}",
        }

    # Every logged set hit rep_hi or beyond.
    increments = 2 if rir == 3 else 1
    kind, step = equipment_increment_kind(equipment)

    if kind == "needs_increment":
        return {
            "status": "needs_increment",
            "reason": "unknown_increment",
            "increments": increments,
            "next_load": None,
            "next_rep_lo": rep_lo,
            "next_rep_hi": rep_hi,
            "next_target_reps": rep_lo,
            "basis": {"reps": logged_reps, "rir": rir},
            "summary": (
                f"{reps_str} at {format_load(load)} — earned a jump, but "
                f"{equipment!r}'s increment isn't set. Ask, don't guess."
            ),
        }

    if kind == "reps":
        bumped_hi = rep_hi + increments
        plural = "" if increments == 1 else "s"
        return {
            "status": "progress",
            "reason": "reps",
            "increments": increments,
            "next_load": load,
            "next_rep_lo": rep_lo,
            "next_rep_hi": bumped_hi,
            "next_target_reps": bumped_hi,
            "basis": {"reps": logged_reps, "rir": rir},
            "summary": (
                f"{reps_str} reps — earned +{increments} rep{plural} "
                f"(target now {bumped_hi})"
            ),
        }

    assert step is not None  # kind == "load"
    next_load = load + increments * step
    return {
        "status": "progress",
        "reason": "load",
        "increments": increments,
        "next_load": next_load,
        "next_rep_lo": rep_lo,
        "next_rep_hi": rep_hi,
        "next_target_reps": rep_lo,
        "basis": {"reps": logged_reps, "rir": rir},
        "summary": (
            f"{reps_str} at {format_load(load)} — earned the jump to "
            f"{format_load(next_load)}"
        ),
    }
