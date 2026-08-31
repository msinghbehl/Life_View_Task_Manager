"""The one value type every per-entity economy fold returns (ticket 26).

Kept in its own file purely so `core.economy_habit_units`,
`core.economy_allowance_units` and `core.economy_goal_task_units` can each
import it without depending on one another -- there is no ownership
question here, just an import-cycle-avoidance seam.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from core.xp_rates import EconomyEntityKind


@dataclass(frozen=True)
class PricedEvent:
    """One priced unit -- a realized earn, a Forgone counterfactual, or a
    streak-break loss -- dated at whichever day `core.economy_price.price`
    (or `streak_break_loss`) looked its rate/weight up against.

    `xp` is always a **non-negative magnitude**; which fold it belongs to
    (`growth`, `forgone`, or `lost` as a negative) is a property of which
    list the caller found it in, never of this value's own sign -- so an
    accidental double-negation bug cannot silently occur two layers away
    from where the sign is actually decided.
    """

    entity_kind: EconomyEntityKind
    entity_id: int
    on: date
    xp: int

    def __post_init__(self) -> None:
        if self.xp < 0:
            raise ValueError(f"PricedEvent.xp must be non-negative, got {self.xp}")
