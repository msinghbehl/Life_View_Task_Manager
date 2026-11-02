"""`VACUUM INTO` snapshot backups, and restore.

Nightly snapshot, Mac pulls, kept daily/weekly/monthly forever — the
naming convention here (`lifeview-{tier}-YYYYMMDD.db`) makes that
retention scheme expressible by a caller (a cron entry, a pull script)
without this module needing to know about schedules itself. Wiring an
actual scheduler is a later phase's job; this module only makes and
restores snapshots.

Backups run from dogfood day one, before the first real write, per
LVTM-0006 — there must never be a window where the data exists in
exactly one place.
"""
from __future__ import annotations

import re
import shutil
import sqlite3
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

VALID_TIERS = frozenset({"daily", "weekly", "monthly"})

# Every other period boundary in this project is pinned to Pacific time
# (LVTM-0008) rather than the host's local clock — a VPS typically runs
# UTC, and a backup stamped by system-local time would fall on a
# different calendar day than the data it snapshots.
_PACIFIC = ZoneInfo("America/Los_Angeles")


def snapshot(
    db_path: str | Path,
    backup_dir: str | Path,
    tier: str = "daily",
    *,
    on_date: date | None = None,
) -> Path:
    """Write a consistent, checkpointed copy of `db_path` into
    `backup_dir`, via `VACUUM INTO`.

    `VACUUM INTO` produces a single, fully-checkpointed file even while
    the source is open in WAL mode, so this never needs to stop the
    running app. Returns the path written.
    """
    if tier not in VALID_TIERS:
        raise ValueError(f"unknown backup tier: {tier!r}, expected one of {sorted(VALID_TIERS)}")

    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = (on_date or datetime.now(_PACIFIC).date()).strftime("%Y%m%d")
    dest = backup_dir / f"lifeview-{tier}-{stamp}.db"

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("VACUUM INTO ?", (str(dest),))
    finally:
        conn.close()
    return dest


_LABEL = re.compile(r"[a-z0-9][a-z0-9-]*")


def labelled_snapshot(
    db_path: str | Path,
    backup_dir: str | Path,
    label: str,
    *,
    at: datetime | None = None,
) -> Path:
    """A one-off snapshot taken before a risky act, named for why it was
    taken and stamped to the second: `lifeview-{label}-YYYYMMDD-HHMMSS.db`,
    the same shape as the hand-made ones already in the backup dir.

    ⚠️ Never a tier name. `scripts/deploy.sh cutover` first took its safety
    snapshot as `daily`, which collided with the 3am job's file for the
    same day, and `VACUUM INTO` refuses to overwrite, so the cutover died
    before it began. A tier file belongs to the retention schedule; a
    one-off must never be able to take its name."""
    if not _LABEL.fullmatch(label) or label in VALID_TIERS:
        raise ValueError(f"backup label must be lowercase words joined by '-', not a tier: {label!r}")
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = (at or datetime.now(_PACIFIC)).strftime("%Y%m%d-%H%M%S")
    dest = backup_dir / f"lifeview-{label}-{stamp}.db"

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("VACUUM INTO ?", (str(dest),))
    finally:
        conn.close()
    return dest


def restore(backup_path: str | Path, restore_to: str | Path) -> Path:
    """Restore a snapshot by copying it into place.

    `VACUUM INTO` already wrote a complete, self-contained single file
    (no separate WAL/SHM to reconcile), so restoring is a plain file
    copy — deliberately not smarter than that.
    """
    restore_to = Path(restore_to)
    restore_to.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(backup_path, restore_to)
    return restore_to
