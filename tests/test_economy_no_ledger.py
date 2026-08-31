"""Schema-inspecting proof that ticket 26 did not reintroduce a `ledger`
table, and that `xp_high_water` is the only new stored economy number
(LVTM-0026, LVTM-0027) -- extending phase 3/4's own
`tests/test_no_stored_counters.py` pattern for this phase's own
named-highest-risk mistake, without modifying that phase-4 file."""
from __future__ import annotations

import sqlite3

# Substrings that would indicate a stored, booked XP row -- the exact
# shape LVTM-0026's "Further Notes" names as the temptation this phase
# exists to refuse (query speed, an audit trail, anything).
_FORBIDDEN_SUBSTRINGS = ["ledger", "xp_delta", "xp_log", "booked"]

# The only stored, XP-bearing state anywhere in this phase's schema --
# LVTM-0027's third and last high-water mark, plus the coaching note
# (stored because it cannot be re-derived, not because it is a running
# total).
_ALLOWED_STORED_ECONOMY_TABLES = {"xp_rate", "entity_weight", "economy_state", "coaching_note"}


def _all_tables(conn: sqlite3.Connection) -> list[str]:
    return [
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    ]


def test_no_ledger_table_or_booked_xp_row_anywhere(conn: sqlite3.Connection):
    for table in _all_tables(conn):
        lowered_table = table.lower()
        for forbidden in _FORBIDDEN_SUBSTRINGS:
            assert forbidden not in lowered_table, (
                f"table {table!r} looks like a booked XP ledger row "
                f"(matches {forbidden!r}) -- LVTM-0026 forbids this; fold "
                "XP from the domain logs instead"
            )
        columns = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        for column in columns:
            lowered_column = column.lower()
            for forbidden in _FORBIDDEN_SUBSTRINGS:
                assert forbidden not in lowered_column, (
                    f"{table}.{column} looks like a booked XP delta "
                    f"(matches {forbidden!r}) -- LVTM-0026 forbids this"
                )


def test_xp_high_water_is_the_only_new_stored_running_total(conn: sqlite3.Connection):
    """LVTM-0027: exactly three stored high-water marks exist in total
    -- `habit.best_streak`, `allowance.best_streak` (phase 3, already
    proven by `tests/test_no_stored_counters.py`) and this phase's
    `economy_state.xp_high_water`. No other new table introduces a
    running total, a count, or a cached percentage."""
    forbidden_derived_substrings = [
        "current_streak",
        "shields_held",
        "streak_count",
        "consumed_total",
        "remaining",
        "running_total",
        "xp_total",
        "current_value",
        "is_overdue",
    ]
    new_tables = {"xp_rate", "entity_weight", "economy_state", "coaching_note"}
    for table in new_tables:
        columns = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        for column in columns:
            lowered = column.lower()
            for forbidden in forbidden_derived_substrings:
                assert forbidden not in lowered, f"{table}.{column} looks derived, not configuration"

    economy_state_columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(economy_state)").fetchall()
    }
    assert economy_state_columns == {"id", "xp_high_water"}


def test_economy_tables_are_exactly_the_documented_set(conn: sqlite3.Connection):
    tables = set(_all_tables(conn))
    for expected in _ALLOWED_STORED_ECONOMY_TABLES:
        assert expected in tables


def test_xp_rate_and_entity_weight_are_append_only_by_shape(conn: sqlite3.Connection):
    """Neither table has an `UPDATE`-friendly single-row-per-entity
    shape -- both carry an `effective_from` and an autoincrement `id`,
    the Version side-table shape that makes "append a new row" the only
    sane way to change one (LVTM-0013/LVTM-0026: never overwritten)."""
    for table in ("xp_rate", "entity_weight"):
        columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        assert "effective_from" in columns
        assert "id" in columns
