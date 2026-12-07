#!/usr/bin/env python3
"""Manage Allowances from the terminal, through the same `core`
primitives the bot and web UI use -- `delete_allowance`, `archive_allowance`
and friends have no HTTP route (see `scripts/_common.py`'s module
docstring), so this is their only surface besides a Python shell.

    python scripts/allowances.py list
    python scripts/allowances.py add "Groceries" --area Financial --cap \\
        --period month --unit USD --amount 400.00 --from 2026-09-01
    python scripts/allowances.py add "Protein" --area Fitness --floor \\
        --period day --unit GRAMS --amount 120 --from 2026-09-01
    python scripts/allowances.py rename 4 "Groceries + Household"
    python scripts/allowances.py refile 4 --area Personal
    python scripts/allowances.py bound 4 --amount 350.00
    python scripts/allowances.py bound 4 --amount 350.00 --correct
    python scripts/allowances.py buffer 4 --amount 150 --from 2026-10-06
    python scripts/allowances.py buffer 4 --amount 200
    python scripts/allowances.py archive 4 --from 2026-10-01
    python scripts/allowances.py rm 4

⚠️ **`direction` (Cap <-> Floor) and `period` (day/week/month) are
permanent** (LVTM-0024) -- either one changes what a period *is*, so
there is no flag to change them here, ever. To change either: `archive`
this Allowance from a date and `add` a new one starting then.

⚠️ **`bound` defaults to a Supersede** -- it appends a new bound version
that lands at the next *day* boundary and leaves every closed period's
verdict untouched (LVTM-0025); tightening a Cap at 3pm must never fire
a Breach for what was already spent under the old bound. **`--correct`
is a different act**: it edits the version currently in force *in
place*, asserting the recorded bound was never true -- history
re-folds and `best_streak` may fall. Nothing here infers one from the
size of the change; you say which you mean.

⚠️ **An Allowance created with a future `--from` has not started yet.**
`list` shows that state rather than asking for its `Remaining` (which
raises for an Allowance not yet in force) -- see
`core.allowances.has_started_by`'s docstring for the outage this once
caused.

⚠️ **`buffer` is `cap`-only** (ticket 69 Q3) -- refused outright for a
`floor` Allowance, which `establish_buffer`/`supersede_buffer` both
enforce in `core`, not here. The first call for a given Allowance
establishes (lands on `--from`, today by default, since nothing was
previously in force to protect); every call after that supersedes
(always lands at the next day boundary, never today -- LVTM-0024). This
command picks whichever applies by checking whether a buffer Version
already exists; it never infers one from the size of the change.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import (  # noqa: E402
    add_yes_flag,
    base_parser,
    confirm,
    print_rows,
    resolve_area,
    run,
    today_from,
)
from core.allowance_buffer import buffer_versions_for  # noqa: E402
from core.allowance_buffer import establish_buffer  # noqa: E402
from core.allowance_buffer import supersede_buffer as _supersede_buffer  # noqa: E402
from core.allowance_log import current_bound  # noqa: E402
from core.allowances import (  # noqa: E402
    AllowancePeriod,
    Direction,
    archive_allowance,
    bound_versions_for,
    create_allowance,
    delete_allowance,
    edit_allowance,
    get_live_allowance_or_raise,
    has_started_by,
    supersede_bound,
)
from core.allowances import correct_bound as _correct_bound  # noqa: E402
from core.units import Unit  # noqa: E402
from core.versions import resolve_as_of  # noqa: E402

_UNIT_CHOICES = [u.value for u in Unit]


def cmd_list(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    rows = conn.execute(
        "SELECT al.id, al.name, ar.label AS area, al.direction, al.period, "
        "al.unit, al.archived_from FROM allowance_live al "
        "JOIN area ar ON ar.id = al.area_id ORDER BY al.id"
    ).fetchall()
    out = []
    for r in rows:
        unit = Unit(r["unit"])
        first_version = bound_versions_for(conn, r["id"])[0]
        started = has_started_by(conn, r["id"], today)

        if r["archived_from"] is not None and r["archived_from"] <= today.isoformat():
            status = f"archived {r['archived_from']}"
        elif not started:
            status = f"starts {first_version['effective_from']}"
        else:
            status = "active"

        bound_amount = current_bound(conn, r["id"], today) if started else first_version["amount"]

        out.append(
            {
                "id": r["id"],
                "name": r["name"],
                "area": r["area"],
                "direction": r["direction"],
                "period": r["period"],
                "unit": r["unit"],
                "bound": f"{unit.format(bound_amount)} {unit.value}",
                "status": status,
            }
        )
    print_rows(
        out,
        [
            ("id", "id"),
            ("name", "name"),
            ("area", "area"),
            ("direction", "direction"),
            ("period", "period"),
            ("unit", "unit"),
            ("bound", "bound"),
            ("status", "status"),
        ],
    )


def cmd_add(conn, args) -> None:  # type: ignore[no-untyped-def]
    area_id = resolve_area(conn, args.area)
    direction = Direction.CAP if args.cap else Direction.FLOOR
    period = AllowancePeriod(args.period)
    unit = Unit(args.unit)
    amount = unit.parse(args.amount)
    start = date.fromisoformat(args.from_date)

    allowance_id = create_allowance(conn, area_id, args.name, direction, period, unit, amount, start)
    print(
        f"  added #{allowance_id}  {args.name} ({args.area}, {direction.value} "
        f"per {period.value}) {unit.format(amount)} {unit.value} from {start}"
    )


def cmd_rename(conn, args) -> None:  # type: ignore[no-untyped-def]
    before = get_live_allowance_or_raise(conn, args.id)
    edit_allowance(conn, args.id, name=args.new_name)
    print(f"  #{args.id}: {before['name']!r} -> {args.new_name!r}")


def cmd_refile(conn, args) -> None:  # type: ignore[no-untyped-def]
    before = get_live_allowance_or_raise(conn, args.id)
    area_id = resolve_area(conn, args.area)
    edit_allowance(conn, args.id, area_id=area_id)
    print(f"  #{args.id} {before['name']}: refiled to {args.area}")


def cmd_bound(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    allowance = get_live_allowance_or_raise(conn, args.id)
    unit = Unit(allowance["unit"])
    amount = unit.parse(args.amount)

    if args.correct:
        versions = bound_versions_for(conn, args.id)
        current = resolve_as_of(versions, today)
        _correct_bound(conn, args.id, current["id"], amount, today)
        print(
            f"  #{args.id}: corrected version {current['id']} "
            f"(effective {current['effective_from']}) to {unit.format(amount)} {unit.value} "
            "in place -- history re-folded"
        )
    else:
        supersede_bound(conn, args.id, amount, today)
        new_version = bound_versions_for(conn, args.id)[-1]
        print(
            f"  #{args.id}: superseded -- {unit.format(amount)} {unit.value} effective "
            f"{new_version['effective_from']} (past periods unaffected)"
        )


def cmd_buffer(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    allowance = get_live_allowance_or_raise(conn, args.id)
    unit = Unit(allowance["unit"])
    amount = unit.parse(args.amount)

    if not buffer_versions_for(conn, args.id):
        # First-ever buffer for this Allowance: an establishment, lands
        # on `--from` (today by default) -- there is nothing previously
        # in force to protect (core/allowance_buffer.py).
        effective_from = date.fromisoformat(args.from_date) if args.from_date else today
        establish_buffer(conn, args.id, amount, effective_from)
        print(
            f"  #{args.id}: buffer established -- {unit.format(amount)} {unit.value} "
            f"effective {effective_from}"
        )
    else:
        if args.from_date:
            print("  note: --from is ignored once a buffer already exists -- a Supersede "
                  "always lands at the next day boundary (LVTM-0024)")
        _supersede_buffer(conn, args.id, amount, today)
        new_version = buffer_versions_for(conn, args.id)[-1]
        print(
            f"  #{args.id}: buffer superseded -- {unit.format(amount)} {unit.value} effective "
            f"{new_version['effective_from']} (past periods unaffected)"
        )


def cmd_archive(conn, args) -> None:  # type: ignore[no-untyped-def]
    row = get_live_allowance_or_raise(conn, args.id)
    archived_from = date.fromisoformat(args.from_date)
    archive_allowance(conn, args.id, archived_from)
    print(f"  #{args.id} {row['name']}: archived from {archived_from} (stays due before that date)")


def cmd_rm(conn, args) -> None:  # type: ignore[no-untyped-def]
    row = get_live_allowance_or_raise(conn, args.id)
    if not confirm(
        f"retire Allowance #{args.id} {row['name']}? it stops appearing anywhere due",
        assume_yes=args.yes,
    ):
        print("  cancelled")
        return
    delete_allowance(conn, args.id)
    print(f"  retired #{args.id} {row['name']} (soft-deleted -- the row is still there)")


def main() -> None:
    parser = base_parser(__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="show every live Allowance").set_defaults(func=cmd_list)

    add = sub.add_parser("add", help="create an Allowance")
    add.add_argument("name")
    add.add_argument("--area", required=True, metavar="LABEL")
    direction = add.add_mutually_exclusive_group(required=True)
    direction.add_argument("--cap", action="store_true", help="a ceiling -- breaches above it")
    direction.add_argument("--floor", action="store_true", help="a minimum -- settles at close")
    add.add_argument("--period", required=True, choices=[p.value for p in AllowancePeriod])
    add.add_argument("--unit", required=True, choices=_UNIT_CHOICES)
    add.add_argument("--amount", required=True, help="human decimal, e.g. 2500 or 12.00")
    add.add_argument("--from", dest="from_date", required=True, metavar="YYYY-MM-DD")
    add.set_defaults(func=cmd_add)

    rename = sub.add_parser("rename", help="rename an Allowance")
    rename.add_argument("id", type=int)
    rename.add_argument("new_name")
    rename.set_defaults(func=cmd_rename)

    refile = sub.add_parser("refile", help="move an Allowance to a different Area")
    refile.add_argument("id", type=int)
    refile.add_argument("--area", required=True, metavar="LABEL")
    refile.set_defaults(func=cmd_refile)

    bound = sub.add_parser(
        "bound",
        help="change an Allowance's bound (Supersede by default, --correct to edit in place)",
        epilog="direction and period are permanent -- archive this Allowance "
        "and `add` a new one instead.",
    )
    bound.add_argument("id", type=int)
    bound.add_argument("--amount", required=True, help="human decimal in the Allowance's own unit")
    bound.add_argument(
        "--correct",
        action="store_true",
        help="edit the version currently in force in place, instead of "
        "appending a new one at the next day boundary",
    )
    bound.set_defaults(func=cmd_bound)

    buffer = sub.add_parser(
        "buffer",
        help="set or retune an Allowance's buffer for what never gets logged (cap-only)",
        epilog="refused for a floor Allowance (ticket 69 Q3) -- credits for "
        "unlogged consumption pay you for not logging.",
    )
    buffer.add_argument("id", type=int)
    buffer.add_argument("--amount", required=True, help="human decimal in the Allowance's own unit")
    buffer.add_argument(
        "--from",
        dest="from_date",
        metavar="YYYY-MM-DD",
        help="first establishment only -- ignored once a buffer already exists",
    )
    buffer.set_defaults(func=cmd_buffer)

    archive = sub.add_parser("archive", help="stop an Allowance from being due, from a date")
    archive.add_argument("id", type=int)
    archive.add_argument("--from", dest="from_date", required=True, metavar="YYYY-MM-DD")
    archive.set_defaults(func=cmd_archive)

    rm = sub.add_parser("rm", help="retire an Allowance (soft-delete)")
    rm.add_argument("id", type=int)
    add_yes_flag(rm)
    rm.set_defaults(func=cmd_rm)

    run(parser)


if __name__ == "__main__":
    main()
