"""The shared period-outcome fold (LVTM-0004) — owned by neither Habit
nor Allowance.

Both entities decide, in their own module, what *produces* each closed
period's raw outcome: a Habit is `met` by a Completion, an Allowance by
closing within (or reaching) its bound. Once that raw sequence exists,
Streak, Best and Shield rules run over it **alone**, with no knowledge of
what produced it — that is the whole reason the two entities never had to
merge (LVTM-0004).

⚠️ This module must never import `core.habits` or `core.allowances`, and
its test suite must run byte-for-byte identically against synthetic
Habit-shaped and Allowance-shaped inputs — the ticket's own named risk is
"the period-outcome module quietly grows an owner."

Nothing here is a stored counter. `fold_period_outcomes` is a pure
function: same input sequence in, same `FoldResult` out, every time
(LVTM-0006). The one number a caller may choose to persist —
`best_streak` — is never written by this module; it is read off
`FoldResult.best_streak` (a plain `max()` over the fold) and it is the
*caller's* job to reconcile that against a stored high-water mark per
LVTM-0025/LVTM-0027's Correction-vs-Backfill rule. This module has no
opinion on which of those two acts is happening — it only folds.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

# Shields are earned at these streak lengths, and every 100 after the
# last one listed (200, 300, ...). Holding is capped at two at once
# (CONTEXT.md "Shield").
_SHIELD_BASE_MILESTONES = (10, 25, 50, 100)
_SHIELD_MILESTONE_STEP = 100
SHIELD_CAP = 2


class RawOutcome(Enum):
    """What the caller determined a single closed period settled into,
    *before* the shared streak/shield fold runs over it.

    `PAUSED` here has already had the "a partially-paused period that was
    met closes met, not paused" adjustment applied by the caller's own
    outcome-determination code (Habit's `period_outcomes_for` or
    Allowance's) — this module never re-derives that rule. It only ever
    sees the three raw possibilities; `shielded` does not exist yet at
    this stage, because whether a `failed` period gets shielded depends
    on the whole prior sequence, which is exactly what this fold computes.
    """

    MET = "met"
    FAILED = "failed"
    PAUSED = "paused"


class FoldedOutcome(Enum):
    """The four-value vocabulary a period settles into once the shield
    fold has run (LVTM-0004, CONTEXT.md "Period outcome")."""

    MET = "met"
    FAILED = "failed"
    SHIELDED = "shielded"
    PAUSED = "paused"


def _is_shield_milestone(streak: int) -> bool:
    if streak in _SHIELD_BASE_MILESTONES:
        return True
    return streak > _SHIELD_BASE_MILESTONES[-1] and streak % _SHIELD_MILESTONE_STEP == 0


def next_shield_milestone(streak: int) -> int:
    """The smallest shield milestone strictly above `streak` -- the streak
    length at which the next Shield would be earned (if fewer than
    `SHIELD_CAP` are held by then).

    ⚠️ Derived on every read from the one milestone rule above, never
    stored (LVTM-0006). A streak sitting exactly on a milestone has
    already earned it, so the answer is the one after.
    """
    for milestone in _SHIELD_BASE_MILESTONES:
        if streak < milestone:
            return milestone
    return (streak // _SHIELD_MILESTONE_STEP + 1) * _SHIELD_MILESTONE_STEP


def previous_shield_milestone(streak: int) -> int:
    """The largest shield milestone at or below `streak`, or 0 before the
    first. Paired with `next_shield_milestone` it bounds the stretch a
    progress ring draws; kept here so the client never copies the rule."""
    reached = [m for m in _SHIELD_BASE_MILESTONES if m <= streak]
    if streak >= _SHIELD_BASE_MILESTONES[-1]:
        return (streak // _SHIELD_MILESTONE_STEP) * _SHIELD_MILESTONE_STEP
    return reached[-1] if reached else 0


@dataclass(frozen=True)
class FoldResult:
    """Everything a caller needs to read off the fold, and nothing more.

    `outcomes` and `streak_after` are aligned index-for-index with the
    `closed_periods` sequence passed to `fold_period_outcomes` — the
    period at `outcomes[i]` closed with the streak sitting at
    `streak_after[i]`.
    """

    outcomes: tuple[FoldedOutcome, ...]
    streak_after: tuple[int, ...]
    shielded_period_indices: tuple[int, ...]
    current_streak: int
    shields_held: int
    shield_earned_indices: tuple[int, ...] = ()

    @property
    def shield_earned_by_last_period(self) -> int | None:
        """The streak at which a Shield was earned **if the most recently
        closed period earned it**, else `None`.

        This is how a Shield gets announced without a stored "seen" flag
        (CLAUDE.md: never store a consumed-flag). The answer is true for
        exactly one period, the one after the milestone closes, and goes
        away by itself when the next period closes. A Shield cannot be
        announced on the tick, because it does not exist until its period
        closes.
        """
        last = len(self.outcomes) - 1
        if last >= 0 and self.shield_earned_indices[-1:] == (last,):
            return self.streak_after[last]
        return None

    @property
    def best_streak(self) -> int:
        """The highest streak reached anywhere in this sequence — a pure
        `max()` over the fold's trajectory.

        This is deliberately *not* the value a caller should blindly
        write into a stored `best_streak` column: LVTM-0025/LVTM-0027
        require comparing this against the stored high-water mark
        (`max(stored, this)`) on ordinary progress or a Backfill, and
        using this value outright only on an explicit Correction, where
        it may be *lower* than what was previously stored. That
        reconciliation is the entity module's job, not this module's.
        """
        return max(self.streak_after, default=0)


def fold_period_outcomes(closed_periods: Sequence[RawOutcome]) -> FoldResult:
    """The one streak/shield fold, run identically regardless of what
    produced the sequence.

    Walks `closed_periods` forward exactly once, in order, tracking two
    local variables — `streak` and `shields_held` — that are never
    persisted anywhere (LVTM-0006). For each period:

    - `PAUSED` — nothing was ever due. The streak holds unchanged and the
      period is recorded as `paused`; it never earns or spends a shield.
    - `MET` — the streak advances by one. If the new streak lands on a
      milestone (10, 25, 50, 100, and every 100 after) and fewer than
      `SHIELD_CAP` shields are already held, one is earned.
    - `FAILED` — if a shield is held, one is spent automatically: the
      period is recorded as `shielded` and the streak **holds** (neither
      advances nor resets). Otherwise the period is recorded as `failed`
      and the streak resets to zero.

    A period only ever appears here once it has **closed** — the caller
    is responsible for excluding today's still-open period entirely; this
    function has no notion of "today" at all.
    """
    streak = 0
    shields_held = 0
    outcomes: list[FoldedOutcome] = []
    streak_after: list[int] = []
    shielded_indices: list[int] = []
    earned_indices: list[int] = []

    for index, raw in enumerate(closed_periods):
        if raw is RawOutcome.PAUSED:
            outcomes.append(FoldedOutcome.PAUSED)
            streak_after.append(streak)
            continue

        if raw is RawOutcome.MET:
            streak += 1
            outcomes.append(FoldedOutcome.MET)
            if shields_held < SHIELD_CAP and _is_shield_milestone(streak):
                shields_held += 1
                earned_indices.append(index)
            streak_after.append(streak)
            continue

        # raw is RawOutcome.FAILED
        if shields_held > 0:
            shields_held -= 1
            outcomes.append(FoldedOutcome.SHIELDED)
            shielded_indices.append(index)
            # Held, not advanced, not reset.
        else:
            outcomes.append(FoldedOutcome.FAILED)
            streak = 0
        streak_after.append(streak)

    return FoldResult(
        outcomes=tuple(outcomes),
        streak_after=tuple(streak_after),
        shielded_period_indices=tuple(shielded_indices),
        current_streak=streak,
        shields_held=shields_held,
        shield_earned_indices=tuple(earned_indices),
    )
