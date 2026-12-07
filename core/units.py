"""The `Unit` enum: arithmetic and display for scaled-integer amounts.

Every amount this system stores is an integer count of its unit's
smallest increment — `$12.00` is `1200`, `2.5 lbs` is `25` (LVTM-0007).
The rule forbids *floats*, not *fractions*: a caller types and reads
ordinary decimals through `parse`/`format`; the scaled integer is a
storage detail that never otherwise surfaces.

Unlike `Area`, `Unit` is a genuine code enum (LVTM-0003) — a unit carries
arithmetic and display semantics, so adding one is necessarily a code
change.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum


class Unit(Enum):
    """A code enum owning one amount kind's scale and display format.

    Never cast an amount to `float` anywhere on this path — that is the
    one bug LVTM-0007 exists to prevent, because `Remaining` folds over
    every Entry on every read, so drift would accumulate onto the number
    the product exists to show.
    """

    USD = "USD"
    POUNDS = "POUNDS"
    CALORIES = "CALORIES"
    MINUTES = "MINUTES"
    GRAMS = "GRAMS"
    FLUID_OUNCES = "FLUID_OUNCES"
    COUNT = "COUNT"

    @property
    def decimal_places(self) -> int:
        return _DECIMAL_PLACES[self]

    @property
    def scale(self) -> int:
        """The integer multiplier between a typed decimal and its stored
        smallest-increment integer, e.g. 100 for USD (dollars -> cents)."""
        return 10**self.decimal_places

    def parse(self, text: str) -> int:
        """Parse a human-typed decimal string into a scaled integer.

        Raises `ValueError` for garbage input or for more precision than
        this unit supports (e.g. `$12.345`) — it never silently rounds.
        """
        try:
            value = Decimal(str(text).strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(
                f"{text!r} is not a valid amount for {self.value}"
            ) from exc

        scaled = value * self.scale
        if scaled != scaled.to_integral_value():
            raise ValueError(
                f"{text!r} has more precision than {self.value} supports "
                f"({self.decimal_places} decimal place(s))"
            )
        return int(scaled)

    def format(self, amount: int) -> str:
        """Format a stored scaled integer back into a decimal string.

        Raises `TypeError` if `amount` is not a plain `int` — a `float`
        (or a `bool`, which is an `int` subclass but never a valid
        amount) must never reach this path.
        """
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise TypeError(f"amount must be int, got {type(amount).__name__}")

        sign = "-" if amount < 0 else ""
        whole, frac = divmod(abs(amount), self.scale)
        if self.decimal_places == 0:
            return f"{sign}{whole}"
        return f"{sign}{whole}.{frac:0{self.decimal_places}d}"


_DECIMAL_PLACES: dict[Unit, int] = {
    Unit.USD: 2,
    Unit.POUNDS: 1,
    Unit.CALORIES: 0,
    Unit.MINUTES: 0,
    Unit.GRAMS: 0,
    # Whole ounces -- fluid intake is logged as "16 oz", never "16.4".
    Unit.FLUID_OUNCES: 0,
    Unit.COUNT: 0,
}


@dataclass(frozen=True)
class Amount:
    """An integer amount paired with the `Unit` that scales it.

    The one shared value type carried by Allowance bounds, Entry amounts,
    and a Goal's `start_value`/`target_value` alike (LVTM-0007) — built
    once here so phases 3 and 4 consume it unchanged rather than each
    inventing their own amount representation.
    """

    value: int
    unit: Unit

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, int):
            raise TypeError(
                f"Amount.value must be int, got {type(self.value).__name__}"
            )

    @classmethod
    def parse(cls, text: str, unit: Unit) -> Amount:
        return cls(unit.parse(text), unit)

    def format(self) -> str:
        return self.unit.format(self.value)
