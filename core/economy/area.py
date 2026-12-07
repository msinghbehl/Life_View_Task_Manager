"""`AreaShare` -- one Area's windowed XP share of total Growth, plus the
computed top-earning rival (ticket 26; CONTEXT.md "Widget" -> `AreaShare`;
LVTM-0026).

⚠️ **Area is inherited live, with no historical copy anywhere.** A
Completion, Entry, achieved Goal or completed Task carries no `area_id`
of its own -- `_area_id_for` below always reads the entity's *current*
`area_id` off its live row (even a soft-deleted one, since soft-delete
never clears `area_id`), which is what makes re-filing an Area re-file
its XP history for free: move a Habit's `area_id` and the very next
`area_share` call attributes every one of its past earns to the new
Area, with nothing to migrate and nothing left pointing at the old one
(LVTM-0026, superseding the earlier "stamp `area_id` at award time"
design).

The rival is **computed, never named** -- the same principle 11 built
`AreaShare` on originally, so it survives an Area rename or merge for
free: whichever other Area happens to have the highest total in this
window *is* the rival, recomputed on every call.

⚠️ No wall-clock calls anywhere in this module.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from fractions import Fraction

from core.economy.events import PricedEvent
from core.economy.fold import _fold_everything
from core.economy.xp_rates import EconomyEntityKind

_ENTITY_KIND_TO_TABLE = {
    EconomyEntityKind.HABIT: "habit",
    EconomyEntityKind.ALLOWANCE: "allowance",
    EconomyEntityKind.GOAL: "goal",
    EconomyEntityKind.TASK: "item",
}


@dataclass(frozen=True)
class AreaShare:
    """One Area's share of total windowed Growth, plus the top-earning
    rival Area for the same window. `share`/`top_rival_share` are exact
    `fractions.Fraction`s, never floats (LVTM-0007's rule, extended).
    `top_rival_area_id` is `None` only when no *other* Area earned
    anything in the window at all."""

    area_id: int
    share: Fraction
    top_rival_area_id: int | None
    top_rival_share: Fraction


def _area_id_for(conn: sqlite3.Connection, entity_kind: EconomyEntityKind, entity_id: int) -> int:
    table = _ENTITY_KIND_TO_TABLE[entity_kind]
    row = conn.execute(f"SELECT area_id FROM {table} WHERE id = ?", (entity_id,)).fetchone()
    if row is None:  # pragma: no cover - defensive; the entity always exists by construction
        raise ValueError(f"{entity_kind.value} id={entity_id} does not exist")
    return int(row["area_id"])


def _growth_by_area(
    conn: sqlite3.Connection, since: date, until: date, today: date
) -> dict[int, Fraction]:
    """Net `growth` (earned minus streak-break losses, matching
    `core.economy.fold.growth`'s own definition) attributed to each
    Area's *current* `area_id`, for the window.

    ⚠️ Returns exact `Fraction` totals, never rounded (LVTM-0030):
    `share`/`top_rival_share` below are themselves already exact
    `Fraction` ratios by design (this module's own docstring, predating
    this ticket), so there is no "figure" here for `round_xp` to round --
    rounding a per-Area total before dividing would just make the ratio
    less exact for no reason."""
    events = _fold_everything(conn, today)
    totals: dict[int, Fraction] = {}

    def _add(event: PricedEvent, sign: int) -> None:
        if not (since <= event.on <= until):
            return
        area_id = _area_id_for(conn, event.entity_kind, event.entity_id)
        totals[area_id] = totals.get(area_id, Fraction(0)) + sign * event.xp

    for e in events.earned:
        _add(e, 1)
    for b in events.breaks:
        _add(b, -1)

    return totals


def area_share(
    conn: sqlite3.Connection, area_id: int, since: date, until: date, today: date
) -> AreaShare:
    """One Area's windowed Growth share, and the computed top rival.

    `share`/`top_rival_share` are `Fraction(0, 1)` when total Growth
    across every Area in the window is exactly zero (nothing to divide),
    rather than raising a `ZeroDivisionError` -- an empty window is a
    legitimate, common state (a brand-new Area, or a quiet month), not
    an error."""
    totals = _growth_by_area(conn, since, until, today)
    grand_total = sum(totals.values(), Fraction(0))
    area_total = totals.get(area_id, Fraction(0))

    if grand_total == 0:
        share = Fraction(0, 1)
    else:
        share = area_total / grand_total

    rival_id: int | None = None
    rival_total = Fraction(0)
    for other_id, total in totals.items():
        if other_id == area_id:
            continue
        if rival_id is None or total > rival_total:
            rival_id = other_id
            rival_total = total

    rival_share = Fraction(0, 1) if grand_total == 0 or rival_id is None else rival_total / grand_total

    return AreaShare(
        area_id=area_id,
        share=share,
        top_rival_area_id=rival_id,
        top_rival_share=rival_share,
    )
