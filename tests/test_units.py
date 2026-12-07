"""Unit round-trip tests (LVTM-0007).

Every enum member must parse a typed decimal into an integer at its own
precision, and format that integer back into the same decimal — and no
float may appear anywhere on the path.
"""
from __future__ import annotations

import inspect
from dataclasses import FrozenInstanceError

import pytest

from core.units import Amount, Unit

# (unit, typed string, expected stored integer, expected formatted string)
ROUND_TRIP_CASES = [
    (Unit.USD, "12", 1200, "12.00"),
    (Unit.USD, "12.34", 1234, "12.34"),
    (Unit.USD, "0.01", 1, "0.01"),
    (Unit.USD, "0", 0, "0.00"),
    (Unit.POUNDS, "2.5", 25, "2.5"),
    (Unit.POUNDS, "182.5", 1825, "182.5"),
    (Unit.POUNDS, "0.0", 0, "0.0"),
    (Unit.CALORIES, "2200", 2200, "2200"),
    (Unit.CALORIES, "0", 0, "0"),
    (Unit.MINUTES, "40", 40, "40"),
    (Unit.GRAMS, "150", 150, "150"),
    (Unit.FLUID_OUNCES, "100", 100, "100"),
    (Unit.FLUID_OUNCES, "0", 0, "0"),
    (Unit.COUNT, "3", 3, "3"),
]


@pytest.mark.parametrize("unit,text,expected_int,expected_text", ROUND_TRIP_CASES)
def test_parse_then_format_round_trips(unit, text, expected_int, expected_text):
    stored = unit.parse(text)
    assert stored == expected_int
    assert type(stored) is int
    assert unit.format(stored) == expected_text


def test_every_enum_member_has_a_round_trip_case():
    covered = {case[0] for case in ROUND_TRIP_CASES}
    assert covered == set(Unit)


@pytest.mark.parametrize(
    "unit,text",
    [
        (Unit.USD, "12.345"),  # more precision than 2dp
        (Unit.POUNDS, "2.55"),  # more precision than 1dp
        (Unit.CALORIES, "2200.5"),  # calories has no fractional part
        (Unit.COUNT, "3.5"),
        (Unit.FLUID_OUNCES, "16.4"),  # whole ounces -- nobody logs 16.4
    ],
)
def test_parse_rejects_excess_precision(unit, text):
    with pytest.raises(ValueError):
        unit.parse(text)


@pytest.mark.parametrize("unit", list(Unit))
def test_parse_rejects_garbage(unit):
    with pytest.raises(ValueError):
        unit.parse("not-a-number")


def test_negative_amounts_round_trip():
    stored = Unit.USD.parse("-12.34")
    assert stored == -1234
    assert Unit.USD.format(stored) == "-12.34"


def test_format_rejects_float_type():
    """The one bug that would silently survive every other test."""
    with pytest.raises(TypeError):
        Unit.USD.format(12.34)


def test_format_rejects_bool_masquerading_as_int():
    with pytest.raises(TypeError):
        Unit.COUNT.format(True)


def test_parse_never_returns_a_float():
    for unit in Unit:
        result = unit.parse("1")
        assert type(result) is int


def test_units_module_never_calls_float():
    """Static guard: no amount-path code may cast to float at all."""
    import core.units as units_module

    source = inspect.getsource(units_module)
    assert "float(" not in source


def test_scale_matches_decimal_places():
    assert Unit.USD.scale == 100
    assert Unit.POUNDS.scale == 10
    assert Unit.CALORIES.scale == 1
    assert Unit.MINUTES.scale == 1
    assert Unit.GRAMS.scale == 1
    assert Unit.COUNT.scale == 1


class TestAmount:
    def test_parse_builds_amount_with_correct_unit(self):
        amount = Amount.parse("12.34", Unit.USD)
        assert amount.value == 1234
        assert amount.unit is Unit.USD
        assert amount.format() == "12.34"

    def test_rejects_non_int_value(self):
        with pytest.raises(TypeError):
            Amount(12.34, Unit.USD)

    def test_rejects_bool_value(self):
        with pytest.raises(TypeError):
            Amount(True, Unit.COUNT)

    def test_is_frozen(self):
        amount = Amount(100, Unit.USD)
        with pytest.raises(FrozenInstanceError):
            amount.value = 200
