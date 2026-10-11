"""Food reference table — lookup and resolution (ticket 34, D1–D3).

Food is reference data used at capture time to resolve "I ate 2 eggs" into
calorie and protein Entries. The food row is consulted once, at write time,
to compute amounts; the Entry stores the resolved amount, never a food_id
(D1). Correcting a food row leaves existing Entries untouched.

Per-unit values are stored at higher precision than the Entry's unit:
- calories: whole calories (no decimals)
- protein_mg: milligrams, not grams

At capture time, the resolver (resolve_food_to_entries) multiplies by
quantity using fractions.Fraction for exact arithmetic, and rounds to the
Entry's unit scale exactly once, at the end (D3), using half-up rounding
(round_half_up) on the exact Fraction — never Python's builtin round(),
which is banker's rounding and sends 0.5 -> 0. This prevents two separate
bugs: rounding per-unit first (a banana stored as 1g protein per unit,
multiplied by 3, reads 3g instead of 4g), and rounding in the wrong mode
(0.5g of protein reading as 0g instead of 1g).

Aliases are comma-separated lowercase names (the same pattern habit
schedules use for weekdays). Lookup is case-insensitive against the primary
name OR any alias, and returns a single food row or None (core.food.lookup_by_name_or_alias).
"""
from __future__ import annotations

import re

import sqlite3
from fractions import Fraction


def get_food(conn: sqlite3.Connection, food_id: int) -> sqlite3.Row | None:
    """Fetch a food row by id (read path — includes soft-deleted rows)."""
    return conn.execute("SELECT * FROM food WHERE id = ?", (food_id,)).fetchone()


def get_food_or_raise(conn: sqlite3.Connection, food_id: int) -> sqlite3.Row:
    """Fetch a food row by id, raising if not found."""
    row = get_food(conn, food_id)
    if row is None:
        raise ValueError(f"food id={food_id} does not exist")
    return row


def get_live_food_or_raise(conn: sqlite3.Connection, food_id: int) -> sqlite3.Row:
    """Fetch a live (not soft-deleted) food row by id, raising if not found
    or if soft-deleted. For write paths only."""
    row = get_food_or_raise(conn, food_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"food {food_id} is soft-deleted — cannot write against it")
    return row


class AmbiguousFoodError(ValueError):
    """Raised when a food query matches several foods and none exactly.

    A `ValueError` subclass on purpose: `bot_ops.execute` catches
    `ValueError` per-operation and turns it into a Question, so this
    reaches the user as words rather than as silence or a wrong write."""


def lookup_by_name_or_alias(conn: sqlite3.Connection, query: str) -> sqlite3.Row | None:
    """Case-insensitive lookup by name or any alias (D6). Returns None if
    no match; raises if multiple matches (ambiguous and should ask which one,
    per D6's note on sweep.py's label-substring matching).

    Query is matched against the primary name and each alias (comma-separated
    list), all lowercased. An exact match takes precedence over a substring
    match if both exist."""
    query_lower = query.lower().strip()
    if not query_lower:
        return None

    # Find rows where the query matches name or any alias
    rows = conn.execute(
        """
        SELECT * FROM food_live
        WHERE LOWER(name) LIKE ? OR LOWER(aliases) LIKE ?
        ORDER BY id
        """,
        (f"%{query_lower}%", f"%{query_lower}%"),
    ).fetchall()

    if not rows:
        return None

    # If there's an exact name match, prefer it
    exact_match = next((r for r in rows if r["name"].lower() == query_lower), None)
    if exact_match:
        return exact_match

    # If there's an exact alias match, prefer it (check if query is one of the aliases)
    for row in rows:
        if row["aliases"]:
            aliases = [a.strip() for a in row["aliases"].split(",")]
            if query_lower in aliases:
                return row

    # ⚠️ Several foods matched loosely and none matched exactly. This
    # used to `return rows[0]` -- and because the query is `ORDER BY id`,
    # that silently meant "the oldest food wins".
    #
    # Found in use: "chicken breast" matches both `Just Bare Chicken
    # Breast` (110 cal / 24 g, id 7) and `Canteen grilled chicken breast`
    # (190 cal / 28 g, id 10). The user meant the second and the log
    # recorded the first, twice, with no signal that a choice had been
    # made at all. A generic alias on an older row quietly steals every
    # later, more specific food -- `protein shake` on `Whey protein` does
    # the same to `Bottled protein shake`.
    #
    # Wrong nutrition written silently is worse than a question: the
    # gauge is a fold over these Entries, so it is wrong from then on and
    # nothing ever says so. This module's own docstring already promised
    # "raises if multiple matches (ambiguous and should ask which one)" --
    # the promise was there, the code just did not keep it.
    if len(rows) > 1:
        names = ", ".join(r["name"] for r in rows)
        raise AmbiguousFoodError(
            f'"{query}" matches {len(rows)} foods -- {names}. '
            f"Say which one, or add a more specific alias."
        )
    return rows[0]


def list_live_foods(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """All live (not soft-deleted) food rows, ordered by id."""
    return conn.execute("SELECT * FROM food_live ORDER BY id").fetchall()


_BARE_COUNT_PORTION = re.compile(r"^\d+(?:\.\d+)?$")


def _reject_bare_count_portion(portion: str) -> None:
    """A portion may describe ONE unit, never several (ticket 91).

    ⚠️ `Egg white` was stored with the portion `"5"` and 125 cal — the
    figures for *five* whites. Logging "egg whites 5" then multiplied by
    the quantity a second time and recorded **625 cal / 125 g protein**:
    five whites logged as twenty-five.

    ⚠️ This is the row ticket 81's own audit looked straight at and waved
    through. That audit asked "does the portion lead with a number other
    than 1?" and then excused every hit as a mass or volume — `240 ml`,
    `150 g`, `86 g` and, wrongly, `5`. The distinction it missed is that
    a mass or volume *is* one serving ("one 240 ml serving"), while a
    bare number is a COUNT of servings, which is exactly the defect.

    So the rule is narrow and structural: a portion that is **nothing but
    a number** carries no unit for the quantity to multiply, and is
    refused. Every legitimate portion in the table survives it, because
    each names what one of it is.

    ⚠️ Enforced in `core`, not in a route or the bot, because the food
    table is written from three places (the classifier's lookup, the
    `scripts/foods.py` terminal tool, and a CSV import) and a guard on
    one of them guards nothing.
    """
    if _BARE_COUNT_PORTION.match(portion):
        raise ValueError(
            f"portion {portion!r} is a bare count, not a serving -- it names how "
            "MANY, and the logged quantity already does that, so the numbers "
            'would be multiplied twice. Describe one unit instead, e.g. "1 egg '
            'white (33g)" or "5 egg whites (165g)" with the figures for that.'
        )


def create_food(
    conn: sqlite3.Connection,
    name: str,
    portion: str,
    calories: int,
    protein_mg: int,
    aliases: str | None = None,
) -> int:
    """Create a food row. Aliases are comma-separated lowercase names.

    Returns the food_id of the created row."""
    name = name.strip()
    if not name:
        raise ValueError("food name must not be empty")
    portion = portion.strip()
    if not portion:
        raise ValueError("portion description must not be empty")
    _reject_bare_count_portion(portion)
    if calories < 0:
        raise ValueError("calories must not be negative")
    if protein_mg < 0:
        raise ValueError("protein_mg must not be negative")

    # Normalize aliases: lowercase, strip whitespace, remove empty entries
    aliases_text = None
    if aliases:
        alias_list = [a.strip().lower() for a in aliases.split(",") if a.strip()]
        if alias_list:
            aliases_text = ",".join(alias_list)

    cursor = conn.execute(
        "INSERT INTO food (name, portion, calories, protein_mg, aliases) "
        "VALUES (?, ?, ?, ?, ?)",
        (name, portion, calories, protein_mg, aliases_text),
    )
    food_id = cursor.lastrowid
    if food_id is None:
        raise RuntimeError("INSERT into food did not produce a row id")
    conn.commit()
    return food_id


def edit_food(
    conn: sqlite3.Connection,
    food_id: int,
    *,
    calories: int | None = None,
    protein_mg: int | None = None,
    portion: str | None = None,
    aliases: str | None = None,
) -> None:
    """Edit a food row (in-place, like a Correction). `name` stays
    immutable; everything else here is editable.

    ⚠️ `aliases` was excluded with no stated reason, and the omission had
    a cost: the only way to teach the matcher a new name for a food was
    to retire it and add it again. When "microsoft grilled chicken"
    matched nothing -- only `msft` was an alias -- there was no way to fix
    it in place.

    Editing an alias cannot rewrite history: an Entry stores the amount
    resolved *at write time* and never a `food_id` the fold dereferences
    later (ticket 34 D1). So this is a matching hint, not a record, and is
    safe to correct.

    An unspecified field is left alone. Soft-deleted rows cannot be edited."""
    get_live_food_or_raise(conn, food_id)

    updates = []
    params = []

    if calories is not None:
        if calories < 0:
            raise ValueError("calories must not be negative")
        updates.append("calories = ?")
        params.append(calories)

    if protein_mg is not None:
        if protein_mg < 0:
            raise ValueError("protein_mg must not be negative")
        updates.append("protein_mg = ?")
        params.append(protein_mg)

    if portion is not None:
        portion = portion.strip()
        if not portion:
            raise ValueError("portion description must not be empty")
        _reject_bare_count_portion(portion)
        updates.append("portion = ?")
        params.append(portion)

    if aliases is not None:
        # Normalized exactly as `create_food` does, so a food edited here
        # and one created with the same list match identically.
        alias_list = [a.strip().lower() for a in aliases.split(",") if a.strip()]
        updates.append("aliases = ?")
        params.append(",".join(alias_list) if alias_list else None)

    if not updates:
        return  # No-op

    params.append(food_id)
    conn.execute(
        f"UPDATE food SET {', '.join(updates)} WHERE id = ?",
        params,
    )
    conn.commit()


def delete_food(conn: sqlite3.Connection, food_id: int) -> None:
    """Soft-delete a food row (LVTM-0002)."""
    row = get_food_or_raise(conn, food_id)
    if row["deleted_at"] is not None:
        raise ValueError(f"food {food_id} is already deleted")
    conn.execute(
        "UPDATE food SET deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ?",
        (food_id,),
    )
    conn.commit()


def round_half_up(value: Fraction) -> int:
    """Round a `Fraction` to the nearest integer, ties rounding UP —
    never Python's builtin `round()`, which is banker's rounding
    (half-to-even) and sends `2.5 -> 2` and, worse, `0.5 -> 0`. A food
    with half a gram of protein must not log as zero, and a recurring
    `x.5` must not silently under-count every single day (D3's rounding-
    mode amendment).

    Every amount this system stores is non-negative (LVTM-0007's amounts,
    a food's calories/protein, a resolved quantity), so plain "add a half,
    floor" is the correct and only half-up rule this function needs —
    it is not a general-purpose round-half-away-from-zero for negatives."""
    return (value + Fraction(1, 2)).__floor__()


def resolve_food_to_entries(
    conn: sqlite3.Connection, food_id: int, quantity: int | Fraction
) -> tuple[int, int] | None:
    """Resolve a food row to per-unit amounts (D3): multiply the stored
    per-unit values by quantity using exact Fraction arithmetic, and round
    to the Entry's unit scale exactly once, at the end, using half-up
    rounding (`round_half_up`), never the builtin `round()`.

    Returns (calories_amount, protein_amount) where each is a scaled integer
    for its unit (CALORIES for calories, GRAMS for protein), or None if the
    food row is soft-deleted or not found.

    The caller decides which units (CALORIES, GRAMS) are in scope — this
    function returns both, and the caller filters by live Allowances (D2:
    "If only Calories exists, write the calorie Entry and skip protein
    silently; never write an Entry against zero Allowances")."""
    row = get_food(conn, food_id)
    if row is None or row["deleted_at"] is not None:
        return None

    # Convert quantity to Fraction for exact arithmetic
    qty = Fraction(quantity) if not isinstance(quantity, Fraction) else quantity

    # Calories: multiply stored calories by quantity, round to nearest integer
    calories_exact = Fraction(row["calories"]) * qty
    calories_amount = round_half_up(calories_exact)

    # Protein: stored in milligrams, Entry unit is GRAMS (1000 mg = 1 g)
    # Multiply stored protein_mg by quantity, then divide by 1000 to convert mg->g,
    # then round to nearest gram.
    protein_mg_exact = Fraction(row["protein_mg"]) * qty
    protein_g_exact = protein_mg_exact / 1000
    protein_amount = round_half_up(protein_g_exact)

    return (calories_amount, protein_amount)
