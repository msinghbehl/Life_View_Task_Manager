"""Backup snapshot + restore tests.

A snapshot must restore to a byte-identical *logical* dataset — every row
in every table matches — even though `VACUUM INTO` does not guarantee an
identical on-disk byte layout to a live WAL-mode file.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from core.areas import create_area, rename_area
from core.backup import restore, snapshot
from core.db import connect, run_migrations


def _dump_all_tables(connection: sqlite3.Connection) -> dict[str, list[tuple]]:
    tables = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    ]
    dump = {}
    for table in sorted(tables):
        rows = connection.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
        dump[table] = [tuple(row) for row in rows]
    return dump


@pytest.fixture
def populated_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "lifeview.db"
    connection = connect(db_path)
    run_migrations(connection)
    create_area(connection, "Side Projects", "Independent builds.")
    rename_area(
        connection,
        connection.execute("SELECT id FROM area WHERE label='Fitness'").fetchone()[0],
        "Health",
    )
    connection.close()
    return db_path


def test_snapshot_creates_a_file(populated_db: Path, tmp_path: Path):
    backup_dir = tmp_path / "backups"
    dest = snapshot(populated_db, backup_dir, tier="daily")
    assert dest.exists()
    assert dest.parent == backup_dir


def test_snapshot_filename_follows_the_tier_convention(
    populated_db: Path, tmp_path: Path
):
    from datetime import date

    backup_dir = tmp_path / "backups"
    dest = snapshot(populated_db, backup_dir, tier="weekly", on_date=date(2026, 8, 30))
    assert dest.name == "lifeview-weekly-20260830.db"


def test_snapshot_rejects_an_unknown_tier(populated_db: Path, tmp_path: Path):
    with pytest.raises(ValueError):
        snapshot(populated_db, tmp_path / "backups", tier="hourly")


def test_restore_produces_a_logically_identical_dataset(
    populated_db: Path, tmp_path: Path
):
    backup_dir = tmp_path / "backups"
    dest = snapshot(populated_db, backup_dir, tier="daily")

    restored_path = tmp_path / "restored.db"
    restore(dest, restored_path)

    original_conn = sqlite3.connect(populated_db)
    restored_conn = sqlite3.connect(restored_path)
    try:
        original_dump = _dump_all_tables(original_conn)
        restored_dump = _dump_all_tables(restored_conn)
        assert original_dump == restored_dump
        assert original_dump["area"]  # sanity: there is actually data here
    finally:
        original_conn.close()
        restored_conn.close()


def test_restored_database_passes_integrity_check(
    populated_db: Path, tmp_path: Path
):
    backup_dir = tmp_path / "backups"
    dest = snapshot(populated_db, backup_dir, tier="monthly")
    restored_path = tmp_path / "restored.db"
    restore(dest, restored_path)

    connection = sqlite3.connect(restored_path)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()[0]
        assert result == "ok"
    finally:
        connection.close()


def test_restored_database_is_independently_usable(
    populated_db: Path, tmp_path: Path
):
    """The restored file must work with our own connect()/migrations, not
    just raw sqlite3 — a real disaster-recovery smoke test."""
    dest = snapshot(populated_db, tmp_path / "backups", tier="daily")
    restored_path = tmp_path / "restored.db"
    restore(dest, restored_path)

    connection = connect(restored_path)
    try:
        applied = run_migrations(connection)
        assert applied == []  # already fully migrated, nothing new to apply
        labels = {
            row[0] for row in connection.execute("SELECT label FROM area").fetchall()
        }
        assert "Side Projects" in labels
        assert "Health" in labels
    finally:
        connection.close()
