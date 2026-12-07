"""The double-progression rule itself -- a pure function, no DB access
(ticket 108; LVTM-0033). Split out of `core/training/progression.py` purely to
keep both files under this project's ~300-line convention; `core.
progression` is the only caller and owns every DB read this rule's
inputs come from.

```
progress(slot) reads that Slot's most recent FINISHED Session:
  all prescribed sets at rep_hi, RIR 3+  -> load + 2 increments, reps -> rep_lo
  all prescribed sets at rep_hi, RIR 0-2 -> load + 1 increment,  reps -> rep_lo
  any set below rep_hi                   -> HOLD load and target
  fewer sets than prescribed            -> HOLD (incomplete; never advances)
  no logged set at all                  -> HOLD (nothing was observed)
```

## Increment resolution (ticket 108's follow-up, migration `0033_slot_
increment.sql`)

`slot.increment` is now a nullable, per-Slot override column (`core
.slots.create_slot`/`.edit_slot`). Resolution order, `resolve_increment_
kind` below:

```
slot.increment is not None   -> ("load", slot.increment) -- unconditional,
                                 even for machine/cable/kettlebells
else equipment class known   -> its default step (table below)
else body only / bands / NULL equipment -> reps progression (rep_hi + 1)
else                         -> needs_increment
```

The override check is **first and unconditional** -- it fires even for a
`body only`/`bands` Slot. That is a deliberate reading of the ticket's own
resolution order, not an oversight: `body only` means "no reliably-known
smallest real jump for this exercise by default", not "this movement is
structurally incapable of taking added load" -- a weighted pull-up or a
weighted dip is `body only` equipment in the vendored dataset and is
routinely progressed by a known added-weight increment (a 5 lb dip belt
plate, say) once the user states it. Refusing the override for
`body only`/`bands` would make the exact case the override exists for --
"the equipment table doesn't know, but I do" -- inert for precisely the
Slots most likely to need it (nothing in `LOAD_INCREMENT_BY_EQUIPMENT`
could ever cover them). `needs_increment` is unaffected either way: it
is already the explicit "equipment doesn't know, and neither does the
Slot" state, and setting `slot.increment` is exactly how a `machine`/
`cable`/`kettlebells` Slot escapes it for good.

`barbell`/`e-z curl bar`/`dumbbell` get a known smallest real jump (50 =
5 lb, LVTM-0007's scaled-int convention: 22.5 lb is 225) as the
EQUIPMENT-CLASS default, used only when `slot.increment` is `None`.
`body only`/`bands` progress on **reps**, never load, under that same
fallback (ticket's own warning: handing them a load increment by default
makes the feature silently inert for every bodyweight Slot -- hence the
override being opt-IN per Slot rather than a changed default). Every
other class -- `machine`, `cable`, and also `kettlebells`/`exercise
ball`/`medicine ball`/`foam roll`/`other`, none of which has a
reliably-known smallest jump either -- resolves to `needs_increment` when
no override is set: the fold returns an explicit state, **never a
number**, generalising the ticket's own "a machine's pin is not a
weight, ask don't guess" past its two named examples -- now a REFUSAL the
user CAN resolve, by setting `slot.increment`, rather than a dead end. A
`NULL` `equipment` (6 of 584 strength rows, migration `0028`'s header
names "Bodyweight_Walking_Lunge" and "Decline_Push-Up" as examples) is
treated as reps-only under the same fallback, for the same reason those
two rows have no equipment at all: they are bodyweight movements the
dataset simply didn't tag.

## Missing RIR (left open by the ticket)

The rule table has no branch for "all sets hit rep_hi, but no RIR button
was ever pressed for this prescribed_set" -- a set's `rir` is optional
(`log_set(rir=...)` never has to be given one; ticket 140).
Refusing to progress at all whenever RIR is unset would make the whole
feature silently inert unless the user always taps the RIR button, which
reads like a usability trap rather than the ticket's intent. This module
treats a missing RIR the same as RIR 0-2 (the smaller, more conservative
bump) when every set hit rep_hi -- documented here as an explicit,
left-open design decision, not a guess smuggled past the rule table.

"RIR 0-2" is Failed, 0-1 or 1-2 left (codes 0, 1, 2; ticket 151): all one increment.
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
    """`("load", step)` / `("reps", None)` / `("needs_increment", None)` --
    the EQUIPMENT-CLASS fallback alone, with no Slot override considered.
    Kept as its own function (rather than folded into `resolve_increment_
    kind`) because it is still the whole answer whenever `slot.increment`
    is `None`, and tests want to exercise the fallback table in isolation."""
    if equipment is None:
        return ("reps", None)
    if equipment in LOAD_INCREMENT_BY_EQUIPMENT:
        return ("load", LOAD_INCREMENT_BY_EQUIPMENT[equipment])
    if equipment in REPS_ONLY_EQUIPMENT:
        return ("reps", None)
    return ("needs_increment", None)


def resolve_increment_kind(
    equipment: str | None, slot_increment: int | None
) -> tuple[str, int | None]:
    """The full resolution order (module docstring): a non-`None`
    `slot_increment` wins unconditionally, even over `body only`/`bands`
    -- see the docstring's worked example (a weighted pull-up/dip). Only
    when no override is set does this fall through to the plain
    equipment-class table."""
    if slot_increment is not None:
        return ("load", slot_increment)
    return equipment_increment_kind(equipment)


def format_load(scaled: int) -> str:
    """`225` -> `"22.5 lb"`, `120` -> `"12 lb"` -- LVTM-0007's scale, undone
    only for display; the stored/returned value is always the scaled int."""
    whole, tenth = divmod(scaled, 10)
    return f"{whole} lb" if tenth == 0 else f"{whole}.{tenth} lb"


def _validate_logged_reps(logged_reps: list[int]) -> None:
    for value in logged_reps:
        # `True == 1` in Python (CLAUDE.md's bool-laundering trap) -- guarded
        # here too, since this is a comparison (`reps < rep_hi`) a bool
        # would silently pass.
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("logged_reps must contain only non-negative ints")


# A set's effort, hardest first so the hardest set is the `min` (ticket 151).
RIR_CODES = (0, 1, 2, 3)


def validate_rir(rir: int | None) -> None:
    # `True == 1`, so without the bool clause a JSON `true` is stored as 0-1 left.
    if rir is not None and (isinstance(rir, bool) or not isinstance(rir, int) or rir not in RIR_CODES):
        raise ValueError("rir must be None or one of 0 (failed), 1 (0-1 left), 2 (1-2 left), 3 (3+ left)")


def _validate_target_sets(target_sets: int) -> None:
    if isinstance(target_sets, bool) or not isinstance(target_sets, int) or target_sets <= 0:
        raise ValueError("target_sets must be a positive int")


def _validate_slot_increment(slot_increment: int | None) -> None:
    """Defense-in-depth mirror of `core.training.slots._validate_increment` --
    this module has no DB access and trusts its caller, but a value that
    reaches here already wrong (bool, float, non-positive) must fail
    loudly rather than silently mis-price a load jump."""
    if slot_increment is None:
        return
    if (
        isinstance(slot_increment, bool)
        or not isinstance(slot_increment, int)
        or slot_increment <= 0
    ):
        raise ValueError("slot_increment must be None or a positive scaled int (LVTM-0007)")


def progress_from_log(
    *,
    rep_lo: int,
    rep_hi: int,
    load: int,
    equipment: str | None,
    logged_reps: list[int],
    rir: int | None,
    target_sets: int,
    slot_increment: int | None = None,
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
    fired but the jump size is unknown -- never guessed).

    `slot_increment` is the calling Slot's own live `increment` override
    (`core.training.slots`, migration `0033`), `None` by default -- see the module
    docstring's `resolve_increment_kind` for the full resolution order."""
    _validate_logged_reps(logged_reps)
    validate_rir(rir)
    _validate_target_sets(target_sets)
    _validate_slot_increment(slot_increment)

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

    if len(logged_reps) < target_sets:
        return {
            "status": "hold",
            "reason": "incomplete",
            "increments": 0,
            "next_load": load,
            "next_rep_lo": rep_lo,
            "next_rep_hi": rep_hi,
            "next_target_reps": rep_hi,
            "basis": {"reps": logged_reps, "rir": rir},
            "summary": f"held — {len(logged_reps)} of {target_sets} sets",
        }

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
    kind, step = resolve_increment_kind(equipment, slot_increment)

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
