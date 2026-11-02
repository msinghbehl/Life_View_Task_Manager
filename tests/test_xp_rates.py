"""`xp_rate`/`entity_weight`: append-only, as-of-the-date lookups (ticket
26). Every test is shaped (versions in) -> (as-of-date figure out), the
same shape phase 3/4's Version tables already use."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.economy.xp_rates import (
    DEFAULT_WEIGHT,
    EconomyEntityKind,
    XpEvent,
    entity_weight_as_of,
    set_entity_weight,
    set_xp_rate,
    xp_rate_as_of,
)


class TestXpRateSeedDefaults:
    def test_seed_rates_are_in_force_from_day_one(self, conn: sqlite3.Connection):
        assert xp_rate_as_of(conn, XpEvent.HABIT_COMPLETION, date(2026, 1, 1)) == 5
        assert xp_rate_as_of(conn, XpEvent.ALLOWANCE_PERIOD_MET, date(2026, 1, 1)) == 5
        assert xp_rate_as_of(conn, XpEvent.GOAL_ACHIEVED, date(2026, 1, 1)) == 100
        assert xp_rate_as_of(conn, XpEvent.TASK_COMPLETED, date(2026, 1, 1)) == 5


class TestSetXpRate:
    def test_retuning_appends_never_overwrites(self, conn: sqlite3.Connection):
        set_xp_rate(conn, XpEvent.HABIT_COMPLETION, 10, date(2026, 6, 1))

        # Before the change: old rate.
        assert xp_rate_as_of(conn, XpEvent.HABIT_COMPLETION, date(2026, 5, 31)) == 5
        # On and after the change: new rate.
        assert xp_rate_as_of(conn, XpEvent.HABIT_COMPLETION, date(2026, 6, 1)) == 10
        assert xp_rate_as_of(conn, XpEvent.HABIT_COMPLETION, date(2026, 12, 1)) == 10

        rows = conn.execute(
            "SELECT COUNT(*) AS n FROM xp_rate WHERE event = 'habit_completion'"
        ).fetchone()
        assert rows["n"] == 2  # appended, not overwritten

    def test_retuning_never_moves_a_past_date_already_queried(self, conn: sqlite3.Connection):
        before = xp_rate_as_of(conn, XpEvent.HABIT_COMPLETION, date(2026, 3, 1))
        set_xp_rate(conn, XpEvent.HABIT_COMPLETION, 999, date(2026, 8, 1))
        after = xp_rate_as_of(conn, XpEvent.HABIT_COMPLETION, date(2026, 3, 1))
        assert before == after == 5

    def test_rejects_non_int_xp(self, conn: sqlite3.Connection):
        with pytest.raises(TypeError):
            set_xp_rate(conn, XpEvent.HABIT_COMPLETION, 5.0, date(2026, 1, 1))  # type: ignore[arg-type]


class TestXpRateAsOfMissing:
    def test_raises_if_queried_before_any_row_is_in_force(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            xp_rate_as_of(conn, XpEvent.HABIT_COMPLETION, date(1999, 1, 1))


class TestEntityWeight:
    def test_defaults_to_standard_with_no_row(self, conn: sqlite3.Connection):
        assert entity_weight_as_of(conn, EconomyEntityKind.HABIT, 1, date(2026, 1, 1)) == DEFAULT_WEIGHT
        assert DEFAULT_WEIGHT == 2

    def test_set_weight_applies_from_its_effective_date(self, conn: sqlite3.Connection):
        set_entity_weight(conn, EconomyEntityKind.HABIT, 1, 3, date(2026, 6, 1))
        assert entity_weight_as_of(conn, EconomyEntityKind.HABIT, 1, date(2026, 5, 31)) == DEFAULT_WEIGHT
        assert entity_weight_as_of(conn, EconomyEntityKind.HABIT, 1, date(2026, 6, 1)) == 3

    def test_retuning_appends_never_overwrites(self, conn: sqlite3.Connection):
        set_entity_weight(conn, EconomyEntityKind.HABIT, 1, 3, date(2026, 6, 1))
        set_entity_weight(conn, EconomyEntityKind.HABIT, 1, 1, date(2026, 9, 1))

        assert entity_weight_as_of(conn, EconomyEntityKind.HABIT, 1, date(2026, 7, 1)) == 3
        assert entity_weight_as_of(conn, EconomyEntityKind.HABIT, 1, date(2026, 9, 1)) == 1

        rows = conn.execute(
            "SELECT COUNT(*) AS n FROM entity_weight WHERE entity_kind = 'habit' AND entity_id = 1"
        ).fetchone()
        assert rows["n"] == 2

    def test_different_entities_never_share_weight(self, conn: sqlite3.Connection):
        set_entity_weight(conn, EconomyEntityKind.HABIT, 1, 3, date(2026, 1, 1))
        assert entity_weight_as_of(conn, EconomyEntityKind.HABIT, 2, date(2026, 6, 1)) == DEFAULT_WEIGHT
        assert entity_weight_as_of(conn, EconomyEntityKind.ALLOWANCE, 1, date(2026, 6, 1)) == DEFAULT_WEIGHT

    def test_rejects_invalid_weight(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            set_entity_weight(conn, EconomyEntityKind.HABIT, 1, 4, date(2026, 1, 1))
        with pytest.raises(ValueError):
            set_entity_weight(conn, EconomyEntityKind.HABIT, 1, 0, date(2026, 1, 1))
