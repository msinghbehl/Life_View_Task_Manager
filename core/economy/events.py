"""The one value type every per-entity economy fold returns (ticket 26;
ticket 59, LVTM-0030).

Kept in its own file purely so `core.economy.habit_units`,
`core.economy.allowance_units` and `core.economy.goal_task_units` can each
import it without depending on one another -- there is no ownership
question here, just an import-cycle-avoidance seam.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from core.economy.xp_rates import EconomyEntityKind


@dataclass(frozen=True)
class PricedEvent:
    """One priced unit -- a realized earn, a Forgone counterfactual, or a
    streak-break loss -- dated at whichever day `core.economy.price.price`
    (or `streak_break_loss`) looked its rate/weight up against.

    `xp` is always a **non-negative magnitude**; which fold it belongs to
    (`growth`, `forgone`, or `lost` as a negative) is a property of which
    list the caller found it in, never of this value's own sign -- so an
    accidental double-negation bug cannot silently occur two layers away
    from where the sign is actually decided.

    ⚠️ `xp` is an exact `fractions.Fraction`, never an `int` or a float
    (LVTM-0030): `core.economy.price.price` multiplies by a Consistency
    factor that is rarely a whole number, and rounding it here -- one
    event at a time, inside a running fold -- would be exactly the
    per-unit rounding LVTM-0030 forbids. Nothing downstream of this value
    may round it until `core.economy.price.round_xp`, the one boundary
    where a figure (`growth`, `forgone`, `lost`, `level`, a
    `ForgoneReason`) is finally produced. The `__post_init__` check below
    enforces `Fraction` structurally rather than trusting every caller's
    discipline -- the same reason `core.economy.xp_rates.set_xp_rate` rejects a
    non-`int` rate rather than merely documenting that one is expected.
    """

    entity_kind: EconomyEntityKind
    entity_id: int
    on: date
    xp: Fraction

    def __post_init__(self) -> None:
        if not isinstance(self.xp, Fraction):
            raise TypeError(f"PricedEvent.xp must be a Fraction, got {type(self.xp).__name__}")
        if self.xp < 0:
            raise ValueError(f"PricedEvent.xp must be non-negative, got {self.xp}")
