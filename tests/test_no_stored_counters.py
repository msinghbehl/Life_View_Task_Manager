"""Grep-level (well, `PRAGMA table_info`-level) proof of LVTM-0006: no
period state is stored anywhere. The two `best_streak` columns the ADRs
once carved out (LVTM-0027) are dead since LVTM-0040: they stay in the
schema (migrations are append-only) and nothing reads or writes them --
`tests/test_dead_columns_unused.py` proves that.

This is the ticket's own named highest-risk mistake, made a real,
schema-inspecting test rather than a promise in a docstring.

Extended in ticket 25 (phase 4) with Goal's own named-highest-risk
mistake: a `current_value` column was the last stored derived number in
the whole schema (LVTM-0011), and the fix is only real if nothing this
phase adds regresses it -- plus `slip_count` (a trivial `COUNT(*)` fold
over `goal_extension`) and `stalled`/`is_overdue` (both derived reads),
which would be the same bug wearing three different names.
"""
from __future__ import annotations

import sqlite3

# Substrings that would indicate a stored running total, count or streak
# -- the exact shapes LVTM-0006's "Further Notes" warns against. Matched
# case-insensitively against every column name in every table.
_FORBIDDEN_SUBSTRINGS = [
    "current_streak",
    "shields_held",
    "shield_count",
    "streak_count",
    "consumed_total",
    "consumed_amount",
    "remaining",
    "running_total",
    "xp_total",
    # Ticket 25 (phase 4) additions -- Goal's own derived figures.
    "current_value",
    "slip_count",
    "is_stalled",
    "stalled",
    "is_overdue",
    "days_overdue",
]

# The only tables where a dead `best_streak` column remains (LVTM-0040:
# never read or written; it stays because migrations are append-only).
_ALLOWED_BEST_STREAK_TABLES = {"habit", "allowance"}


def _all_tables(conn: sqlite3.Connection) -> list[str]:
    return [
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    ]


def test_no_forbidden_running_counter_columns_anywhere(conn: sqlite3.Connection):
    for table in _all_tables(conn):
        columns = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        for column in columns:
            lowered = column.lower()
            for forbidden in _FORBIDDEN_SUBSTRINGS:
                assert forbidden not in lowered, (
                    f"{table}.{column} looks like a stored derived counter "
                    f"(matches {forbidden!r}) -- LVTM-0006 forbids this; "
                    "fold it from the log instead"
                )


def test_best_streak_column_exists_only_on_habit_and_allowance(conn: sqlite3.Connection):
    tables_with_best_streak = set()
    for table in _all_tables(conn):
        columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if "best_streak" in columns:
            tables_with_best_streak.add(table)

    assert tables_with_best_streak == _ALLOWED_BEST_STREAK_TABLES


def test_habit_and_allowance_each_have_exactly_one_best_streak_column(
    conn: sqlite3.Connection,
):
    for table in _ALLOWED_BEST_STREAK_TABLES:
        columns = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        assert columns.count("best_streak") == 1


def test_goal_table_has_no_current_value_column(conn: sqlite3.Connection):
    """LVTM-0011's whole point, pinned directly: `current_value` was the
    last stored derived number in the schema, and the fix is
    `core.goal_readings.current_value` folding `goal_reading` on every
    read instead of a column on `goal`."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(goal)").fetchall()}
    assert "current_value" not in columns
    assert "start_value" in columns  # setup, not derived (LVTM-0011)
    assert "target_value" in columns  # setup, not derived (LVTM-0011)


def test_goal_extension_table_has_no_slip_count_column(conn: sqlite3.Connection):
    """`slip_count` is a `COUNT(*)` fold over `goal_extension`
    (`core.goal_extensions.slip_count`), never a column anywhere --
    including on `goal_extension` itself, which would be a counter
    counting its own row count."""
    goal_columns = {row["name"] for row in conn.execute("PRAGMA table_info(goal)").fetchall()}
    extension_columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(goal_extension)").fetchall()
    }
    assert "slip_count" not in goal_columns
    assert "slip_count" not in extension_columns


def test_goal_table_has_no_stalled_or_overdue_column(conn: sqlite3.Connection):
    """`Stalled` (`core.goal_reviews.is_stalled`) and `Overdue`
    (`core.goal_extensions.is_overdue`) are both derived reads, folded
    fresh from `target_date`/`goal_review` on every call -- never a
    cached flag on `goal`."""
    columns = {row["name"].lower() for row in conn.execute("PRAGMA table_info(goal)").fetchall()}
    for forbidden in ("stalled", "is_stalled", "overdue", "is_overdue"):
        assert forbidden not in columns
