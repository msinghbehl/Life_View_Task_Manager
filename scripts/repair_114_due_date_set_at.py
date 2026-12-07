"""One-off repair for ticket 114: due dates recorded as set on the UTC day.

Until 114 was fixed, `core.items.create_item` stamped `item.due_date_set_at`
(and `core.task_due_dates` the first `task_due_date_version.effective_from`)
with SQLite's `'now'`, which is UTC. A Task captured between 17:00 and
midnight Pacific therefore read as dated *tomorrow*. LVTM-0013 D5 earns a
Done Task's XP only when its due date was set on a strictly earlier day
than its completion, so a Task captured one evening and finished the next
day earned nothing it should have.

This is a **Correction** (LVTM-0025): the past was different, so the two
columns are edited in place to the Pacific day of `created_at`. It can only
ever restore XP. Moving `due_date_set_at` earlier can turn a failed D5 check
into a passing one, never the reverse.

A row is touched only when every one of these holds, which keeps the script
idempotent (a repaired row no longer matches):

- `created_at`'s UTC day differs from its Pacific day (captured 17:00–24:00 PT);
- `due_date_set_at` equals that UTC day, which is the bug's exact signature;
- the version row edited is that item's FIRST one, and still reads the UTC day.

Dry run by default. `--apply` writes inside one transaction. `--db` is
required, so this can never default onto a database by accident.

    python scripts/repair_114_due_date_set_at.py --db <path>            # dry run
    python scripts/repair_114_due_date_set_at.py --db <path> --apply
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")


@dataclass(frozen=True)
class Fix:
    item_id: int
    utc_day: str
    pacific_day: str
    version_id: int | None


def find_fixes(conn: sqlite3.Connection) -> list[Fix]:
    fixes: list[Fix] = []
    rows = conn.execute(
        "SELECT id, created_at, due_date_set_at FROM item "
        "WHERE due_date_set_at IS NOT NULL ORDER BY id"
    ).fetchall()
    for item_id, created_at, set_at in rows:
        instant = datetime.fromisoformat(created_at.replace("Z", "+00:00")).astimezone(timezone.utc)
        utc_day = instant.date().isoformat()
        pacific_day = instant.astimezone(PACIFIC).date().isoformat()
        if utc_day == pacific_day or set_at != utc_day:
            continue
        first = conn.execute(
            "SELECT id, effective_from FROM task_due_date_version WHERE item_id = ? ORDER BY id LIMIT 1",
            (item_id,),
        ).fetchone()
        version_id = first[0] if first is not None and first[1] == utc_day else None
        fixes.append(Fix(item_id, utc_day, pacific_day, version_id))
    return fixes


def apply_fixes(conn: sqlite3.Connection, fixes: list[Fix]) -> None:
    with conn:
        for f in fixes:
            conn.execute(
                "UPDATE item SET due_date_set_at = ? WHERE id = ? AND due_date_set_at = ?",
                (f.pacific_day, f.item_id, f.utc_day),
            )
            if f.version_id is not None:
                conn.execute(
                    "UPDATE task_due_date_version SET effective_from = ? WHERE id = ? AND effective_from = ?",
                    (f.pacific_day, f.version_id, f.utc_day),
                )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", required=True)
    parser.add_argument("--apply", action="store_true", help="write the fixes (default: dry run)")
    args = parser.parse_args(argv)

    conn = sqlite3.connect(args.db)
    fixes = find_fixes(conn)
    for f in fixes:
        version = f"version #{f.version_id}" if f.version_id is not None else "no version row to fix"
        print(f"item #{f.item_id}: due_date_set_at {f.utc_day} -> {f.pacific_day}; {version}")
    if not fixes:
        print("nothing to repair")
        return 0
    if not args.apply:
        print(f"dry run: {len(fixes)} item(s) would change; re-run with --apply to write")
        return 0
    apply_fixes(conn, fixes)
    print(f"applied: {len(fixes)} item(s) corrected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
