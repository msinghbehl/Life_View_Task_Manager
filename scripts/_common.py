"""Shared plumbing for the `scripts/` command-line tools.

These tools exist because a large part of this system's `core` API has no
HTTP route: `delete_habit`, `delete_allowance`, `delete_goal`,
`delete_item`, `archive_allowance`, `void_entry`, `void_completion`,
`mark_achieved`/`mark_missed`, `extend_goal` and `add_quote` are all
reachable only from Python. The bot records events and the web UI
configures (LVTM-0009), but neither covers retiring a commitment or
undoing a mis-logged Entry -- these scripts are that third surface, and
they go through the same `core` primitives everything else does, never
inline SQL.

⚠️ **`print()` is correct here and nowhere else.** CLAUDE.md's "no
`print()` in production runtime code" governs `bot.py`, `api.py` and
`core/` -- a terminal tool whose entire job is to print is the exception,
not a violation.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = str(REPO_ROOT / "lifeview.db")

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def base_parser(description: str) -> argparse.ArgumentParser:
    """An `ArgumentParser` carrying the two options every tool shares.

    `--date` exists because almost every `core` write takes an explicit
    `today` rather than reading the wall clock -- the whole system is
    built that way so history is reproducible. Exposing it means you can
    correct or backfill from the terminal exactly as the bot can.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--db", default=DEFAULT_DB, help=argparse.SUPPRESS)
    parser.add_argument(
        "--date",
        default=None,
        metavar="YYYY-MM-DD",
        help="treat this as today (default: the real today)",
    )
    return parser


def today_from(args: argparse.Namespace) -> date:
    from core.periods import today_pacific

    return date.fromisoformat(args.date) if args.date else today_pacific()


def open_db(args: argparse.Namespace) -> sqlite3.Connection:
    from core.db import connect

    return connect(args.db)


def confirm(prompt: str, *, assume_yes: bool = False) -> bool:
    """Ask before anything irreversible-feeling.

    ⚠️ Nothing here hard-deletes -- `delete_*` sets `deleted_at` and
    `archive_*` sets a date (LVTM-0002), so every one of these is
    recoverable by clearing that column. The prompt is still worth it:
    "recoverable in principle" is not the same as "you meant to do it",
    and a retired Habit silently stops counting toward streaks.
    """
    if assume_yes:
        return True
    answer = input(f"  {prompt} [y/N] ").strip().lower()
    return answer in ("y", "yes")


def add_yes_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-y", "--yes", action="store_true", help="skip the confirmation prompt")


def resolve_area(conn: sqlite3.Connection, value: str) -> int:
    """A CLI-only convenience: accept either a numeric Area id or a
    case-insensitive label match, so `--area Fitness` and `--area 2` both
    work from a terminal where the id is rarely memorized.

    This is read-only lookup logic living in the script layer, not a
    second `validate_area_id` -- the actual write path still runs every
    supplied id through `core.areas.validate_area_id` (or the equivalent
    check inside `create_habit`/`create_allowance`/...), so Unsorted and
    a retired Area stay unwritable by hand exactly as everywhere else.
    Shared here because `habits.py`'s and `allowances.py`'s `add`/`refile`
    all need it identically.
    """
    from core.areas import list_live_areas

    if value.strip().isdigit():
        return int(value.strip())

    areas = list_live_areas(conn)
    matches = [a for a in areas if a["label"].strip().lower() == value.strip().lower()]
    if not matches:
        available = ", ".join(a["label"] for a in areas if not a["is_unsorted"])
        raise ValueError(f"no Area named {value!r} -- available: {available}")
    return matches[0]["id"]


def print_rows(rows: list[sqlite3.Row], columns: list[tuple[str, str]]) -> None:
    """Render rows as an aligned table. `columns` is (heading, key) pairs.

    Values are stringified as-is; a caller wanting a formatted amount
    should pass it through `core.units.Unit.format` first, because the
    scale belongs to the Unit and never to a display helper
    (LVTM-0007).
    """
    if not rows:
        print("  (nothing here yet)")
        return
    widths = [
        max(len(heading), max(len(str(row[key] if row[key] is not None else "")) for row in rows))
        for heading, key in columns
    ]
    header = "  ".join(h.ljust(w) for (h, _), w in zip(columns, widths))
    print(f"  {header}")
    for row in rows:
        line = "  ".join(
            str(row[key] if row[key] is not None else "").ljust(w)
            for (_, key), w in zip(columns, widths)
        )
        print(f"  {line}")
    print(f"\n  {len(rows)} row{'s' if len(rows) != 1 else ''}")


def run(parser: argparse.ArgumentParser) -> None:
    """Parse, open the database, dispatch to the chosen subcommand.

    A `ValueError` from `core/` is a *refusal* -- a permanent field, a
    breached invariant, an already-deleted row -- and those messages are
    written to be read by a person, so they are printed as-is rather than
    dumped as a traceback.
    """
    args = parser.parse_args()
    try:
        args.func(open_db(args), args)
    except ValueError as exc:
        print(f"  refused: {exc}")
        raise SystemExit(1) from exc
