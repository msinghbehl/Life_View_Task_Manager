"""`core.economy.events.PricedEvent` -- the one value type every
per-entity economy fold returns (ticket 26), and its `Fraction`-only
structural guard (ticket 59; LVTM-0030)."""
from __future__ import annotations

from datetime import date
from fractions import Fraction

import pytest

from core.economy.events import PricedEvent
from core.economy.xp_rates import EconomyEntityKind


class TestXpMustBeAFraction:
    """⚠️ LVTM-0030: `price`/`milestone_bonus`/`streak_break_loss` all
    return exact `Fraction`s now, and nothing downstream may round until
    `core.economy.price.round_xp`. This structural guard exists so a
    regression (a caller passing a pre-rounded `int`, or a float sneaking
    in from somewhere) fails loudly at construction, not silently three
    folds away."""

    def test_rejects_a_plain_int(self):
        with pytest.raises(TypeError):
            PricedEvent(EconomyEntityKind.HABIT, 1, date(2026, 1, 1), 5)  # type: ignore[arg-type]

    def test_rejects_a_float(self):
        with pytest.raises(TypeError):
            PricedEvent(EconomyEntityKind.HABIT, 1, date(2026, 1, 1), 5.0)  # type: ignore[arg-type]

    def test_accepts_an_exact_fraction(self):
        event = PricedEvent(EconomyEntityKind.HABIT, 1, date(2026, 1, 1), Fraction(503, 10))
        assert event.xp == Fraction(503, 10)

    def test_a_whole_number_fraction_is_still_a_fraction(self):
        """`Fraction(10, 1)` is the correct shape even when the value
        happens to be a whole number -- callers must never special-case
        "it divides evenly" into a plain `int` before constructing this."""
        event = PricedEvent(EconomyEntityKind.HABIT, 1, date(2026, 1, 1), Fraction(10, 1))
        assert isinstance(event.xp, Fraction)
        assert event.xp == 10


class TestXpMustBeNonNegative:
    def test_rejects_a_negative_fraction(self):
        with pytest.raises(ValueError):
            PricedEvent(EconomyEntityKind.HABIT, 1, date(2026, 1, 1), Fraction(-1, 1))

    def test_zero_is_accepted(self):
        event = PricedEvent(EconomyEntityKind.HABIT, 1, date(2026, 1, 1), Fraction(0))
        assert event.xp == 0
