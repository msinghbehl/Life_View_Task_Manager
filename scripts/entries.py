#!/usr/bin/env python3
"""Manage Allowance Entries from the terminal, through the same `core`
primitives the bot and web UI use -- `void_entry` has no HTTP route (see
`scripts/_common.py`'s module docstring), so this is its only surface
besides a Python shell.

    python scripts/entries.py list
    python scripts/entries.py list --since 2026-09-01
    python scripts/entries.py log --amount 12.00 --unit USD --allowance 5
    python scripts/entries.py log --amount 12.00 --unit USD --allowance 5 \
        --allowance 8 --on 2026-09-01 --note "lunch"
    python scripts/entries.py void 42

⚠️ **An Entry must name at least one Allowance** (CONTEXT.md "Allowance")
-- `--allowance` may repeat, but at least one is required; there is no
`Unsorted`-style fallback, because `Remaining` is a fold over Entries and
an unplaced one would make the gauge silently wrong rather than loudly
absent (`core.entries.create_entry`).

⚠️ **`--amount` is a human-typed decimal in `--unit`**, converted through
`Unit.parse` (LVTM-0007) -- never an already-scaled integer, and never
negative: to undo a mis-logged Entry, `void` it; to say it was always
wrong, that is a Correction this tool does not expose (there is no
`correct_entry` in `core` -- an Entry has no bound Version to correct).

⚠️ **An Allowance that has not started yet is filtered out before the
write**, exactly as `bot_ops/execute_writes.py` does -- `create_entry`
itself has no such guard (it would otherwise commit a phantom row and
then raise deep inside receipt-building, the exact silent-failure bug
fixed in commit `8531c32`). If every named Allowance is unstarted as of
the Entry's own date, this refuses instead of writing anything.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import add_yes_flag, base_parser, confirm, print_rows, run, today_from  # noqa: E402
from core.allowances import get_allowance_or_raise, started_by  # noqa: E402
from core.entries import create_entry, void_entry  # noqa: E402
from core.sources import Source
from core.units import Unit  # noqa: E402


def cmd_list(conn, args) -> None:  # type: ignore[no-untyped-def]
    query = (
        "SELECT e.id, e.amount, e.unit, e.occurred_on, e.note, "
        "GROUP_CONCAT(a.name, ', ') AS allowances "
        "FROM entry_live e "
        "LEFT JOIN entry_allowance ea ON ea.entry_id = e.id "
        "LEFT JOIN allowance a ON a.id = ea.allowance_id "
    )
    params: list[object] = []
    if args.since:
        query += "WHERE e.occurred_on >= ? "
        params.append(args.since)
    query += "GROUP BY e.id ORDER BY e.occurred_on, e.id"
    rows = conn.execute(query, params).fetchall()
    print_rows(
        [
            {
                "id": r["id"],
                "amount": f"{Unit(r['unit']).format(r['amount'])} {r['unit']}",
                "date": r["occurred_on"],
                "allowances": r["allowances"] or "-",
                "note": r["note"] or "-",
            }
            for r in rows
        ],
        [("id", "id"), ("amount", "amount"), ("date", "date"), ("allowances", "allowances"), ("note", "note")],
    )


def cmd_log(conn, args) -> None:  # type: ignore[no-untyped-def]
    try:
        unit = Unit[args.unit.upper()]
    except KeyError as exc:
        raise ValueError(f"{args.unit!r} is not a unit -- one of {[u.name for u in Unit]}") from exc

    today = today_from(args)
    occurred_on = date.fromisoformat(args.on) if args.on else today
    amount = unit.parse(args.amount)

    # ⚠️ Never write against an unstarted Allowance -- filter before the
    # call, exactly like `bot_ops/execute_writes.py`'s `_execute_entry`,
    # and refuse readably rather than let a phantom row through.
    allowance_ids = started_by(conn, args.allowance, occurred_on)
    if not allowance_ids:
        raise ValueError(
            f"none of {list(args.allowance)} have started as of {occurred_on} -- "
            "nothing to log this Entry against"
        )

    entry_id = create_entry(
        conn, amount, unit, occurred_on, allowance_ids, today,
        note=args.note, source=Source.SCRIPT,
    )
    names = ", ".join(get_allowance_or_raise(conn, a)["name"] for a in allowance_ids)
    print(f"  logged entry #{entry_id}: {unit.format(amount)} {unit.value} on {occurred_on} against {names}")


def cmd_void(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    if not confirm(f"void Entry #{args.id}?", assume_yes=args.yes):
        print("  cancelled")
        return
    void_entry(conn, args.id, today)
    print(f"  voided entry #{args.id} -- Remaining/best_streak/XP re-folded")


def main() -> None:
    parser = base_parser(__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    lst = sub.add_parser("list", help="show live Entries")
    lst.add_argument("--since", metavar="YYYY-MM-DD")
    lst.set_defaults(func=cmd_list)

    log = sub.add_parser("log", help="record an Entry against one or more Allowances")
    log.add_argument("--amount", required=True, metavar="12.00", help="a human decimal in --unit")
    log.add_argument("--unit", required=True, metavar="USD")
    log.add_argument(
        "--allowance", type=int, action="append", required=True, metavar="ID",
        help="repeatable -- an Entry may count against several Allowances at once",
    )
    log.add_argument("--on", metavar="YYYY-MM-DD", help="default: today")
    log.add_argument("--note")
    log.set_defaults(func=cmd_log)

    void = sub.add_parser("void", help="void a mis-logged Entry")
    void.add_argument("id", type=int)
    add_yes_flag(void)
    void.set_defaults(func=cmd_void)

    run(parser)


if __name__ == "__main__":
    main()
