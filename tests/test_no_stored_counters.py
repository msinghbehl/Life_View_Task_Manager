"""Grep-level (well, `PRAGMA table_info`-level) proof of LVTM-0006: no
period state is stored anywhere except the two `best_streak` high-water
marks the ADRs explicitly carve out (LVTM-0027).

This is the ticket's own named highest-risk mistake, made a real,
schema-inspecting test rather than a promise in a docstring.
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
]

# The only column anywhere in the schema allowed to be named
# `best_streak` -- LVTM-0006's/LVTM-0027's single stored-exception class.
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
