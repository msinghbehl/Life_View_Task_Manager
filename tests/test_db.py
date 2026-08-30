"""Migration runner and store-level tests (LVTM-0002, LVTM-0006)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from core.db import MIGRATIONS_DIR, connect, run_migrations


def test_connect_enables_wal_mode(db_path: Path):
    connection = connect(db_path)
    try:
        mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode.lower() == "wal"
    finally:
        connection.close()


def test_connect_enables_foreign_keys(db_path: Path):
    connection = connect(db_path)
    try:
        enabled = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        assert enabled == 1
    finally:
        connection.close()


def test_run_migrations_applies_every_migration_file(db_path: Path):
    connection = connect(db_path)
    try:
        applied = run_migrations(connection)
        assert len(applied) >= 1
        assert all(name.endswith(".sql") for name in applied)
    finally:
        connection.close()


def test_run_migrations_records_schema_version(db_path: Path):
    connection = connect(db_path)
    try:
        run_migrations(connection)
        rows = connection.execute(
            "SELECT version, filename FROM schema_version ORDER BY version"
        ).fetchall()
        assert len(rows) >= 1
        assert rows[0]["version"] == 1
    finally:
        connection.close()


def test_run_migrations_is_idempotent(db_path: Path):
    """Re-running the runner against an already-migrated database applies
    nothing new and raises nothing."""
    connection = connect(db_path)
    try:
        first_run = run_migrations(connection)
        assert len(first_run) >= 1
        second_run = run_migrations(connection)
        assert second_run == []

        # Re-running did not duplicate seed data.
        count = connection.execute("SELECT COUNT(*) FROM area").fetchone()[0]
        connection2_count = count
        third_run = run_migrations(connection)
        assert third_run == []
        assert connection.execute("SELECT COUNT(*) FROM area").fetchone()[0] == (
            connection2_count
        )
    finally:
        connection.close()


def test_run_migrations_creates_the_area_table(conn: sqlite3.Connection):
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(area)").fetchall()
    }
    assert {"id", "label", "description", "seeded", "is_unsorted", "deleted_at"} <= columns


def test_area_table_uses_autoincrement(conn: sqlite3.Connection):
    """Plain `INTEGER PRIMARY KEY` reuses ids via max(rowid)+1 — the exact
    bug this project exists to avoid (LVTM-0002)."""
    sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='area'"
    ).fetchone()[0]
    assert "AUTOINCREMENT" in sql.upper()


def test_ids_are_never_reused_after_soft_delete(conn: sqlite3.Connection):
    from core.areas import create_area, retire_area

    new_id = create_area(conn, "Temp", "temporary area for this test")
    fitness = conn.execute(
        "SELECT id FROM area WHERE label = 'Fitness'"
    ).fetchone()["id"]
    retire_area(conn, new_id, reassign_to_id=fitness)

    another_id = create_area(conn, "Temp2", "another temporary area")
    assert another_id != new_id
    assert another_id > new_id


def test_migrations_dir_constant_points_at_real_directory():
    assert MIGRATIONS_DIR.is_dir()
    assert any(MIGRATIONS_DIR.glob("*.sql"))


def test_a_failing_migration_rolls_back_atomically_and_stays_retryable(
    db_path: Path, tmp_path: Path
):
    """A migration's own statements and its `schema_version` bookkeeping
    are one transaction. If the script fails partway (simulating a crash
    or a bad migration), nothing from it — not the DDL, not the version
    row — may be left committed, and a corrected re-run must still be able
    to apply it (never `table already exists`, per the migration-runner
    HIGH finding fixed here)."""
    migrations_dir = tmp_path / "migrations"
    migrations_dir.mkdir()
    broken = migrations_dir / "0001_broken.sql"
    broken.write_text(
        "CREATE TABLE widget (id INTEGER PRIMARY KEY AUTOINCREMENT);\n"
        "THIS IS NOT VALID SQL;\n"
    )

    connection = connect(db_path)
    try:
        try:
            run_migrations(connection, migrations_dir=migrations_dir)
            assert False, "expected the broken migration to raise"
        except sqlite3.OperationalError:
            pass

        # Nothing from the failed script survived: no widget table, no
        # version row recorded for it.
        table_exists = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='widget'"
        ).fetchone()
        assert table_exists is None
        version_rows = connection.execute(
            "SELECT * FROM schema_version WHERE version = 1"
        ).fetchall()
        assert version_rows == []

        # Fix the file in place and confirm it now applies cleanly rather
        # than failing with "table already exists".
        broken.write_text(
            "CREATE TABLE widget (id INTEGER PRIMARY KEY AUTOINCREMENT);\n"
        )
        applied = run_migrations(connection, migrations_dir=migrations_dir)
        assert applied == ["0001_broken.sql"]
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='widget'"
        ).fetchone() is not None
    finally:
        connection.close()
