#!/usr/bin/env python3
"""Manage the food reference table from the terminal, with no LLM involved.

The bot learns a new food on its own the first time you eat it (ticket 34
D4: it looks the food up, shows you the numbers, and remembers it once you
tap ✅). This tool is for everything else -- correcting a wrong number,
adding a batch of foods before you eat them, and bulk-editing the whole
table in a spreadsheet.

    python scripts/foods.py list
    python scripts/foods.py add "Protein Bar" "1 bar" --cal 190 --protein 16
    python scripts/foods.py add "Egg" "1 large" --cal 70 --protein 6 \
        --alias eggs,boiled egg
    python scripts/foods.py edit 4 --cal 185
    python scripts/foods.py rm 4
    python scripts/foods.py export ~/foods.csv     # edit in Numbers/Excel
    python scripts/foods.py import ~/foods.csv     # write the edits back

⚠️ **Protein is given in GRAMS here, and stored as milligrams.** The
extra precision is not decoration: a food's per-unit protein is
multiplied by the quantity you ate and rounded exactly once, at the end
(ticket 34 D3). Storing 1.48 g pre-rounded to 1 g would make three of
them read 3 g instead of 4, and the error compounds on every multi-item
meal. So `--protein 1.48` is both accepted and meaningful.

⚠️ **Editing a food never rewrites history.** An Entry stores the amount
that was resolved when you logged it, never a reference to this table
(D1), so correcting a number here changes what future captures compute
and leaves every past Entry exactly as it was.

⚠️ **A CSV import never deletes.** A row missing from the file is left
alone, not removed -- an accidental truncation in a spreadsheet must not
silently wipe the table. Use `rm` to retire a food deliberately.
"""
from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.db import connect  # noqa: E402
from core.food import (  # noqa: E402
    create_food,
    delete_food,
    edit_food,
    get_live_food_or_raise,
    list_live_foods,
)
from core.food_allowances import (  # noqa: E402
    link_food_to_allowance,
    links_for_food,
    unlink_food_from_allowance,
)
from core.units import Unit  # noqa: E402

DEFAULT_DB = str(Path(__file__).resolve().parent.parent / "lifeview.db")
CSV_FIELDS = ("id", "name", "portion", "calories", "protein_g", "aliases")


def _grams_to_mg(grams: str | float) -> int:
    """Grams (possibly fractional) to whole milligrams, exactly.

    `Fraction(str(...))` rather than `float(...)` so 1.48 is 1480 mg and
    not 1479.9999...; this mirrors how `core.food` does its own
    arithmetic (LVTM-0007's no-floats-in-amounts rule, applied to the
    reference table's own higher precision)."""
    return int(Fraction(str(grams)) * 1000)


def _mg_to_grams(mg: int) -> str:
    grams = Fraction(mg, 1000)
    return str(float(grams)) if grams.denominator != 1 else str(grams.numerator)


def _print_table(rows: list[sqlite3.Row]) -> None:
    if not rows:
        print("  (no foods yet)")
        return
    width = max(len(r["name"]) for r in rows)
    print(f"  {'id':>3}  {'name'.ljust(width)}  {'portion':<16} {'cal':>5} {'protein':>8}  aliases")
    for r in rows:
        print(
            f"  {r['id']:>3}  {r['name'].ljust(width)}  {(r['portion'] or ''):<16} "
            f"{r['calories']:>5} {_mg_to_grams(r['protein_mg']) + ' g':>8}  {r['aliases'] or ''}"
        )
    print(f"\n  {len(rows)} food{'s' if len(rows) != 1 else ''}")


def cmd_list(conn: sqlite3.Connection, _args: argparse.Namespace) -> None:
    _print_table(list_live_foods(conn))


def cmd_add(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    food_id = create_food(
        conn, args.name, args.portion, args.cal, _grams_to_mg(args.protein),
        aliases=args.alias,
    )
    print(f"  added #{food_id}  {args.name} ({args.portion})  {args.cal} cal, {args.protein} g")


def cmd_edit(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    before = get_live_food_or_raise(conn, args.id)
    edit_food(
        conn, args.id,
        calories=args.cal,
        protein_mg=_grams_to_mg(args.protein) if args.protein is not None else None,
        portion=args.portion,
        aliases=args.alias,
    )
    after = get_live_food_or_raise(conn, args.id)
    print(
        f"  #{args.id} {after['name']}: "
        f"{before['calories']} -> {after['calories']} cal, "
        f"{_mg_to_grams(before['protein_mg'])} -> {_mg_to_grams(after['protein_mg'])} g"
    )
    print("  (past Entries are unchanged -- they stored their own resolved amounts)")


def cmd_rm(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    row = get_live_food_or_raise(conn, args.id)
    delete_food(conn, args.id)
    print(f"  retired #{args.id} {row['name']} (soft-deleted; the row is still there)")


def cmd_export(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    rows = list_live_foods(conn)
    with open(args.path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "id": r["id"], "name": r["name"], "portion": r["portion"],
                "calories": r["calories"], "protein_g": _mg_to_grams(r["protein_mg"]),
                "aliases": r["aliases"] or "",
            })
    print(f"  wrote {len(rows)} foods to {args.path}")
    print("  edit it, then: python scripts/foods.py import " + str(args.path))


def cmd_import(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    """A row with an `id` updates that food; a row without one creates a
    food. A food absent from the file is left alone -- never deleted."""
    added = updated = 0
    with open(args.path, newline="") as handle:
        for line in csv.DictReader(handle):
            name = (line.get("name") or "").strip()
            if not name:
                continue
            calories = int(line["calories"])
            protein_mg = _grams_to_mg(line["protein_g"])
            portion = (line.get("portion") or "").strip()
            raw_id = (line.get("id") or "").strip()
            if raw_id:
                edit_food(conn, int(raw_id), calories=calories,
                          protein_mg=protein_mg, portion=portion or None)
                updated += 1
            else:
                create_food(conn, name, portion, calories, protein_mg,
                            aliases=(line.get("aliases") or "").strip() or None)
                added += 1
    print(f"  {added} added, {updated} updated (nothing deleted -- use `rm` for that)")


def cmd_link(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    allowance = conn.execute(
        "SELECT name, unit FROM allowance WHERE id = ?", (args.allowance_id,)
    ).fetchone()
    if allowance is None:
        raise ValueError(f"allowance {args.allowance_id} does not exist")
    scaled = Unit(allowance["unit"]).parse(args.units)
    link_food_to_allowance(conn, args.food_id, args.allowance_id, scaled)
    food = get_live_food_or_raise(conn, args.food_id)
    print(
        f"  linked  {food['name']} -> {allowance['name']}: "
        f"{args.units} {allowance['unit']} per portion"
    )


def cmd_unlink(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    unlink_food_from_allowance(conn, args.food_id, args.allowance_id)
    print(f"  unlinked food {args.food_id} from allowance {args.allowance_id}")


def cmd_links(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    food = get_live_food_or_raise(conn, args.food_id)
    rows = links_for_food(conn, args.food_id)
    if not rows:
        print(f"  {food['name']}: no Allowance links")
        return
    print(f"  {food['name']} ({food['portion']}) counts against:")
    for r in rows:
        unit = Unit(r["unit"])
        print(f"    #{r['allowance_id']:<3} {r['name']:<24} {unit.format(r['units_per_portion'])} {unit.value} per portion")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--db", default=DEFAULT_DB, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="show every food").set_defaults(func=cmd_list)

    add = sub.add_parser("add", help="add a food")
    add.add_argument("name")
    add.add_argument("portion", help='e.g. "1 bar", "150 g", "1 scoop"')
    add.add_argument("--cal", type=int, required=True)
    add.add_argument("--protein", required=True, help="in grams; decimals fine (1.48)")
    add.add_argument("--alias", help="comma-separated alternative names")
    add.set_defaults(func=cmd_add)

    edit = sub.add_parser("edit", help="correct a food")
    edit.add_argument("id", type=int)
    edit.add_argument("--cal", type=int)
    edit.add_argument("--protein", help="in grams")
    edit.add_argument("--portion")
    edit.add_argument("--alias", help="comma-separated, replaces the whole list")
    edit.set_defaults(func=cmd_edit)

    link = sub.add_parser(
        "link",
        help="declare that one portion of a food counts against an Allowance",
    )
    link.add_argument("food_id", type=int)
    link.add_argument("allowance_id", type=int)
    link.add_argument(
        "--units", default="1",
        help="units of the Allowance per ONE portion (default 1, e.g. 1 cup of coffee)",
    )
    link.set_defaults(func=cmd_link)

    unlink = sub.add_parser("unlink", help="remove a food's Allowance link")
    unlink.add_argument("food_id", type=int)
    unlink.add_argument("allowance_id", type=int)
    unlink.set_defaults(func=cmd_unlink)

    links = sub.add_parser("links", help="show a food's Allowance links")
    links.add_argument("food_id", type=int)
    links.set_defaults(func=cmd_links)

    rm = sub.add_parser("rm", help="retire a food (soft-delete)")
    rm.add_argument("id", type=int)
    rm.set_defaults(func=cmd_rm)

    exp = sub.add_parser("export", help="write every food to a CSV")
    exp.add_argument("path")
    exp.set_defaults(func=cmd_export)

    imp = sub.add_parser("import", help="apply a CSV's edits back")
    imp.add_argument("path")
    imp.set_defaults(func=cmd_import)

    args = parser.parse_args()
    try:
        args.func(connect(args.db), args)
    except ValueError as exc:
        # A refusal from `core/` -- or a mistyped number -- is written to
        # be read by a person. Printing the message beats a traceback that
        # buries it under `Fraction.__new__`.
        print(f"  refused: {exc}")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
