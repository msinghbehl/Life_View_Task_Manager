"""Ticket 31 (phase 10, the last): the two genuine code-level assertions
this ticket names -- everything else in that ticket is operational
(a real VPS, real Telegram bot tokens, a real 14-day dogfood window)
and cannot be asserted in a test suite. These two can, and the ticket
is explicit that they must be: "assert in code, in CI, so it cannot
regress."

LVTM-0016: the new database starts truly empty -- six seeded Areas plus
Unsorted, nothing else. No Task_IQ row is ever imported; no importer
exists or should be written, permanently (writing one reopens
LVTM-0016).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Directories that are legitimately full of prose *about* the old
# system's data (the wayfinder tickets/ADRs that record what was found
# when the Sheet was read once, on 2026-08-29) -- grepping those for
# words like "Sheets"/"gspread" would flag the very sentences that
# document why no importer exists, not an importer itself.
_DOC_DIRS = {"updates", "docs", "prototypes"}

# Source trees an importer or a live Sheets client could plausibly live
# in, if one were ever (wrongly) added.
_CODE_DIRS = ["core", "api_routes", "bot_ops", "notifier_ops", "migrations"]

_FORBIDDEN_PATTERNS = (
    "gspread",
    "google-api-python-client",
    "googleapiclient",
    "sheets.googleapis",
    "client_secret.json",
    "token.json",
)


def test_fresh_database_contains_exactly_six_areas_plus_unsorted_and_nothing_else(
    conn: sqlite3.Connection,
) -> None:
    """The empty-start assertion (LVTM-0016). A freshly migrated
    database -- the `conn` fixture every test in this suite already
    uses -- must contain exactly the seven seeded Area rows and zero
    rows in every other domain table. This is what "the new database
    starts truly empty" means made executable, not just prose."""
    areas = conn.execute("SELECT label, is_unsorted FROM area_live ORDER BY id").fetchall()
    assert len(areas) == 7
    assert sum(1 for a in areas if a["is_unsorted"]) == 1
    seeded_labels = {a["label"] for a in areas}
    assert seeded_labels == {
        "Fitness", "Financial", "Work", "Career", "Personal", "Leisure", "Unsorted",
    }

    # Every domain table that could hold a captured/derived row must be
    # empty on a fresh migration -- not "empty because nothing was
    # imported" (there is no importer to have run) but "empty because
    # this is what phase 1's migrations alone produce."
    domain_tables = [
        "item", "habit", "habit_schedule_version", "habit_completion", "habit_pause",
        "allowance", "allowance_bound_version", "entry", "entry_allowance", "allowance_pause",
        "goal", "goal_reading", "goal_extension", "goal_review", "goal_link",
        "view", "view_area",
        "unclassified", "motivation", "motivation_shown",
        "notifications_sent", "coaching_note", "coaching_note_regen_queue",
    ]
    for table in domain_tables:
        count = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
        assert count == 0, f"table {table!r} has {count} row(s) on a freshly migrated database"


def test_no_ledger_table_exists_anywhere() -> None:
    """LVTM-0026's own rule, re-asserted at the very last phase: there
    is no `ledger` table, and there must never be one. Every prior
    phase's own no-ledger test only inspects the migrations that
    existed as of that phase; this is the final, whole-schema version."""
    for migration in sorted((REPO_ROOT / "migrations").glob("*.sql")):
        text = migration.read_text().lower()
        assert "create table ledger" not in text, f"{migration.name} creates a ledger table"


class TestNoImporterExistsAnywhere:
    """The no-importer assertion (LVTM-0016): grep-level check that no
    Sheets client, no Category-mapping table, and no import path exists
    anywhere in the repo's actual source, permanently -- writing one
    reopens LVTM-0016 even after the flip."""

    def test_no_forbidden_import_related_pattern_in_source(self) -> None:
        for code_dir in _CODE_DIRS:
            directory = REPO_ROOT / code_dir
            if not directory.exists():
                continue
            for path in directory.rglob("*"):
                if path.is_dir() or path.suffix not in (".py", ".sql"):
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
                for pattern in _FORBIDDEN_PATTERNS:
                    assert pattern not in text, f"{path.relative_to(REPO_ROOT)} contains {pattern!r}"

    def test_no_category_to_area_mapping_table_or_column(self) -> None:
        """The `Category -> Area` mapping table was a named, void hazard
        (ticket 31's own "three earlier hazards are void" section) --
        confirm no migration ever created one."""
        for migration in sorted((REPO_ROOT / "migrations").glob("*.sql")):
            text = migration.read_text().lower()
            assert "category_area" not in text
            assert "category_to_area" not in text
            assert "create table category" not in text

    def test_pyproject_declares_no_google_or_sheets_dependency(self) -> None:
        pyproject_text = (REPO_ROOT / "pyproject.toml").read_text().lower()
        for pattern in ("gspread", "google-api", "google-auth", "googleapiclient"):
            assert pattern not in pyproject_text
