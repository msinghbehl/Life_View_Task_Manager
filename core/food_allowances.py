"""Which COUNT Allowances a food consumes, stated on the food (ticket 97).

⚠️ **Why this exists at all.** `write_food_entries` has always resolved
CALORIES and GRAMS automatically, from the unit alone -- every live
Allowance measured in calories gets the calories. That works because the
*unit* is enough to identify the Allowance. It is not enough for a COUNT
Allowance: "no more than 3 coffee a day" and "brush twice a day" are both
COUNT/day, and nothing about the number 5 says which one a plate of egg
whites belongs to.

With no fact to read, that decision fell to the classifier, per message.
It got it wrong in both directions -- inventing a link to `Teeth` for
"5 egg whites" (2 of 4 trials) and omitting the real `Caffeine` link for
"office coffee" (4 of 4). A rule stated in a prompt is a request; a rule
stated here is a rule.

⚠️ **CALORIES and GRAMS may not be linked.** They are already resolved
from the unit, so a link would write the amount twice. The refusal is
here rather than in the migration because it is a domain rule, and
because a refusal that reaches the user as words beats a CHECK constraint
that reaches them as an opaque IntegrityError.

⚠️ **Nothing here is versioned** (contrast `allowance_bound_version`).
LVTM-0024's test -- "does `mark(day) = satisfied / required` read it?" --
is negative: this is read once at write time and the resolved amount is
stored on the Entry, which is the log. Re-linking changes future writes
and rewrites no closed verdict, exactly like editing `food.calories`.
"""
from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from fractions import Fraction

from core.allowances import get_allowance_or_raise
from core.food import get_live_food_or_raise, round_half_up
from core.units import Unit

#: Units `write_food_entries` already resolves from the unit alone, so a
#: link would double-count them.
AUTOMATIC_UNITS = frozenset({Unit.CALORIES, Unit.GRAMS})


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def link_food_to_allowance(
    conn: sqlite3.Connection, food_id: int, allowance_id: int, units_per_portion: int
) -> int:
    """Declare that ONE portion of this food consumes `units_per_portion`
    of this Allowance (a scaled integer in the Allowance's own unit).

    Re-linking an existing pair updates it in place rather than raising --
    correcting "one coffee is 1 cup" to "2" is an ordinary edit, and the
    pair is UNIQUE so there is never a second row to disagree with."""
    food = get_live_food_or_raise(conn, food_id)
    allowance = get_allowance_or_raise(conn, allowance_id)

    unit = Unit(allowance["unit"])
    if unit in AUTOMATIC_UNITS:
        raise ValueError(
            f"{allowance['name']!r} is measured in {unit.value}, which every food "
            "already writes automatically from its own nutrition -- linking it "
            "would count the same amount twice. Link only COUNT-style "
            "Allowances a food consumes on top of its nutrition, e.g. Caffeine."
        )
    if units_per_portion < 0:
        raise ValueError("units_per_portion must not be negative")

    conn.execute(
        """
        INSERT INTO food_allowance (food_id, allowance_id, units_per_portion, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (food_id, allowance_id)
        DO UPDATE SET units_per_portion = excluded.units_per_portion
        """,
        (food["id"], allowance_id, units_per_portion, _now()),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id FROM food_allowance WHERE food_id = ? AND allowance_id = ?",
        (food["id"], allowance_id),
    ).fetchone()
    return int(row["id"])


def unlink_food_from_allowance(
    conn: sqlite3.Connection, food_id: int, allowance_id: int
) -> None:
    """⚠️ A hard DELETE, and LVTM-0002 is not violated. Soft-delete
    protects *events* -- things that happened, which a later fold must
    still see. This row is neither: it is a write-time lookup, and every
    Entry it ever produced stores its own resolved amount and is
    untouched. Keeping a tombstone here would preserve nothing and would
    have to be filtered out of every read."""
    cursor = conn.execute(
        "DELETE FROM food_allowance WHERE food_id = ? AND allowance_id = ?",
        (food_id, allowance_id),
    )
    if cursor.rowcount == 0:
        raise ValueError(
            f"food {food_id} is not linked to allowance {allowance_id} -- nothing to unlink"
        )
    conn.commit()


def links_for_food(conn: sqlite3.Connection, food_id: int) -> list[sqlite3.Row]:
    """Every link on this food, joined to the LIVE Allowance. An
    Allowance soft-deleted after linking simply stops appearing, which is
    the same "that isn't tracked here" silence `write_food_entries`
    already applies to a unit with no live Allowance."""
    return conn.execute(
        """
        SELECT fa.allowance_id, fa.units_per_portion, a.name, a.unit
        FROM food_allowance fa
        JOIN allowance_live a ON a.id = fa.allowance_id
        WHERE fa.food_id = ?
        ORDER BY fa.allowance_id
        """,
        (food_id,),
    ).fetchall()


def allowance_units_for_food(
    conn: sqlite3.Connection, food_id: int, quantity: int | Fraction
) -> list[tuple[int, Unit, int]]:
    """`(allowance_id, unit, amount)` for every live linked Allowance,
    with `amount` scaled by `quantity`.

    Mirrors `core.food.resolve_food_to_entries` exactly: exact `Fraction`
    arithmetic throughout, rounded to the stored integer exactly ONCE at
    the end with `round_half_up` -- never the builtin `round()`, whose
    banker's rounding sends a half-unit to zero (LVTM-0007)."""
    qty = quantity if isinstance(quantity, Fraction) else Fraction(quantity)
    resolved: list[tuple[int, Unit, int]] = []
    for link in links_for_food(conn, food_id):
        amount = round_half_up(Fraction(link["units_per_portion"]) * qty)
        resolved.append((int(link["allowance_id"]), Unit(link["unit"]), amount))
    return resolved
