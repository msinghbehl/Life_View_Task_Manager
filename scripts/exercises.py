#!/usr/bin/env python3
"""Manage the Exercise reference library from the terminal, exactly
`scripts/foods.py`'s shape (ticket 107, "The Exercise library" section
only -- Program/Card/Slot/Session/Set are later phases, not this script).

    python scripts/exercises.py import                  # data/exercises.json
    python scripts/exercises.py import ~/my_exercises.json
    python scripts/exercises.py list
    python scripts/exercises.py list --muscle chest
    python scripts/exercises.py list --equipment barbell
    python scripts/exercises.py show Bench_Press

⚠️ **Deterministic, no LLM, no network.** The import reads a JSON file
shaped like the vendored `data/exercises.json` (yuhonas/free-exercise-db)
and validates every row against the fixed muscle/equipment/force/mechanic/
level enums before writing anything -- see `core/training/exercises_import.py`.

⚠️ **Only `strength` and `cardio` rows are imported**, as that `kind`
(ticket 175). LVTM-0035 keeps stretching/plyometrics/powerlifting/olympic-
weightlifting/strongman rows away from a Slot; the importer skips them
silently rather than rejecting the file. `list` shows strength only.

⚠️ **Re-running `import` is idempotent** -- a row already stored with
identical data produces zero writes, not just the same final count (see
`core/training/exercises_import.py`'s module docstring for why `exercise_muscle`
needs that distinction and not just `exercise`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import REPO_ROOT, base_parser, print_rows, run  # noqa: E402
from core.training.exercises import (  # noqa: E402
    get_exercise_by_slug,
    list_live_exercises,
    muscles_for,
)
from core.training.exercises_import import import_exercises  # noqa: E402

DEFAULT_EXERCISES_JSON = REPO_ROOT / "data" / "exercises.json"


def cmd_import(conn, args) -> None:  # type: ignore[no-untyped-def]
    path = Path(args.path) if args.path else DEFAULT_EXERCISES_JSON
    # `scripts/_common.run` only converts a `ValueError` into a clean
    # "refused: ..." line -- a missing file or malformed JSON is neither,
    # and would otherwise escape as a raw traceback. Convert both here so
    # a typo'd path reads like every other refusal in this CLI.
    # (`scripts/foods.py`'s `cmd_import` has the identical gap; left
    # unchanged in this pass -- not in scope here.)
    try:
        with open(path) as handle:
            rows = json.load(handle)
    except FileNotFoundError as exc:
        raise ValueError(f"no such file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc
    summary = import_exercises(conn, rows)
    print(
        f"  {summary.added} added, {summary.updated} updated, "
        f"{summary.unchanged} unchanged, {summary.skipped} skipped "
        "(not strength or cardio)"
    )


def cmd_list(conn, args) -> None:  # type: ignore[no-untyped-def]
    rows = list_live_exercises(conn, muscle=args.muscle, equipment=args.equipment)
    print_rows(
        [
            {
                "id": r["id"],
                "slug": r["slug"],
                "name": r["name"],
                "level": r["level"],
                "equipment": r["equipment"] or "-",
            }
            for r in rows
        ],
        [("id", "id"), ("slug", "slug"), ("name", "name"), ("level", "level"), ("equipment", "equipment")],
    )


def cmd_show(conn, args) -> None:  # type: ignore[no-untyped-def]
    row = get_exercise_by_slug(conn, args.slug)
    if row is None:
        raise ValueError(f"no exercise with slug {args.slug!r}")
    muscles = muscles_for(conn, row["id"])
    print(f"  #{row['id']}  {row['name']}  ({row['slug']})")
    print(f"  level: {row['level']}   force: {row['force'] or '-'}   mechanic: {row['mechanic'] or '-'}")
    print(f"  equipment: {row['equipment'] or '-'}")
    print(f"  primary muscles:   {', '.join(muscles['primary']) or '-'}")
    print(f"  secondary muscles: {', '.join(muscles['secondary']) or '-'}")
    if row["deleted_at"]:
        print(f"  (soft-deleted at {row['deleted_at']})")


def main() -> None:
    parser = base_parser(__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    imp = sub.add_parser("import", help="import strength exercises from a JSON file")
    imp.add_argument(
        "path", nargs="?", default=None,
        help="defaults to data/exercises.json",
    )
    imp.set_defaults(func=cmd_import)

    lst = sub.add_parser("list", help="show live exercises")
    lst.add_argument("--muscle", metavar="MUSCLE")
    lst.add_argument("--equipment", metavar="EQUIPMENT")
    lst.set_defaults(func=cmd_list)

    show = sub.add_parser("show", help="show one exercise's detail")
    show.add_argument("slug")
    show.set_defaults(func=cmd_show)

    run(parser)


if __name__ == "__main__":
    main()
