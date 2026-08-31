"""SQLite connection setup and the migration runner.

One file, WAL mode, no ORM — hand-written SQL only (LVTM-0005). Every
schema change is a new numbered `.sql` file under `migrations/`, applied
in order and recorded in `schema_version`. Re-running the runner against
an already-migrated database is a no-op — required so both `bot.py` and
`api.py` can call it unconditionally on startup.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

_VERSION_RE = re.compile(r"^(\d+)_")


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open a connection to `db_path` in WAL mode with row access by
    column name. Safe to call for a brand-new file, and safe to call
    repeatedly — every pragma here is set per-connection, not just once
    per database file.

    ⚠️ Phase 6 addition, additive only: `busy_timeout` set explicitly
    rather than left at sqlite3's implicit ~5s default. `bot.py` is a
    single-threaded long-poll loop with one writer, so this never
    mattered before; the HTTP API (phase 6) makes genuine concurrent
    writers routine (two tabs, a page firing several requests at once),
    and a bare `sqlite3.OperationalError: database is locked` surfacing
    past 5s of contention with no handling is a real, reproduced failure
    mode there. 10s gives real HTTP requests headroom without hanging
    indefinitely.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def _migration_version(filename: str) -> int:
    match = _VERSION_RE.match(filename)
    if not match:
        raise ValueError(
            f"migration filename {filename!r} must start with a zero-padded "
            "integer version, e.g. '0001_area.sql'"
        )
    return int(match.group(1))


def run_migrations(
    conn: sqlite3.Connection, migrations_dir: str | Path = MIGRATIONS_DIR
) -> list[str]:
    """Apply every not-yet-applied migration under `migrations_dir`, in
    version order.

    Idempotent: a migration's version, once recorded in `schema_version`,
    is never re-applied. Returns the filenames actually applied, in the
    order they ran — an empty list means the database was already fully
    migrated.
    """
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_version (
            version    INTEGER PRIMARY KEY,
            filename   TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        )
        """
    )
    conn.commit()

    applied_versions = {
        row[0] for row in conn.execute("SELECT version FROM schema_version")
    }

    migrations_dir = Path(migrations_dir)
    applied_now: list[str] = []
    for path in sorted(migrations_dir.glob("*.sql"), key=lambda p: p.name):
        version = _migration_version(path.name)
        if version in applied_versions:
            continue

        # Applying the migration's own statements and recording it in
        # `schema_version` must be one atomic unit — otherwise a crash
        # between the two (a killed process, a VPS power loss) leaves the
        # migration's tables/rows committed but unrecorded, and the next
        # run tries to re-apply a migration whose `CREATE TABLE` (not
        # `CREATE TABLE IF NOT EXISTS`) then fails. `executescript` always
        # commits any pending transaction before it runs, so the bookkeeping
        # insert is folded into the *same* script rather than issued as a
        # separate statement afterwards. Migration files must therefore not
        # wrap themselves in their own BEGIN/COMMIT.
        filename_escaped = path.name.replace("'", "''")
        combined_script = (
            "BEGIN;\n"
            f"{path.read_text()}\n"
            "INSERT INTO schema_version (version, filename) "
            f"VALUES ({version}, '{filename_escaped}');\n"
            "COMMIT;\n"
        )
        try:
            conn.executescript(combined_script)
        except Exception:
            conn.rollback()
            raise
        applied_now.append(path.name)

    return applied_now
