#!/usr/bin/env python3
"""Thin CLI entrypoint over `core.backup` — the logic lives in `core/`
(one implementation of every rule, LVTM-0005); this script only parses
arguments and calls it.

Usage:
    python scripts/backup.py snapshot <db_path> <backup_dir> [--tier daily|weekly|monthly]
    python scripts/backup.py restore <backup_path> <restore_to>

Wiring this into cron/launchd for daily/weekly/monthly retention is a
later phase's job (ticket 22 scopes this phase to the snapshot mechanism
alone).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.backup import restore, snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    snap = subparsers.add_parser("snapshot", help="Write a VACUUM INTO snapshot")
    snap.add_argument("db_path")
    snap.add_argument("backup_dir")
    snap.add_argument("--tier", default="daily", choices=["daily", "weekly", "monthly"])

    rest = subparsers.add_parser("restore", help="Restore a snapshot")
    rest.add_argument("backup_path")
    rest.add_argument("restore_to")

    args = parser.parse_args(argv)

    if args.command == "snapshot":
        dest = snapshot(args.db_path, args.backup_dir, tier=args.tier)
        sys.stderr.write(f"wrote {dest}\n")
    elif args.command == "restore":
        dest = restore(args.backup_path, args.restore_to)
        sys.stderr.write(f"restored to {dest}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
