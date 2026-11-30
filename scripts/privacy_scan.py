#!/usr/bin/env python3
"""Fail if a private name from the live database is in a tracked file.

> *"I just want to ensure my actual habits, tasks, goals etc don't get
> uploaded or end up in the repo itself."*

⚠️ **This script contains no private names.** It reads them from
`lifeview.db` at runtime — a file that is gitignored and has always been
— so committing the script leaks nothing. That is the whole trick: the
denylist cannot be committed, because the denylist *is* the secret.

⚠️ **The database was never the leak.** Habits, Allowances and Foods live
in SQLite, which git has never tracked. What leaked was their *names*,
typed by hand into test fixtures, migration comments and the classifier
prompt to make examples concrete. A `.gitignore` cannot catch that; only
reading the real names back and grepping can.

Run it before any push:

    python3 scripts/privacy_scan.py        # exit 1 if anything is found

⚠️ `ALWAYS_FINE` is a deliberate, reviewed exception list of common nouns
that identify nobody — "Gym" is the universal example habit, and
"Calories" names a `Unit`, not a person. Adding to it is a privacy
decision: the test is *"would this, alone, tell a stranger something
about the person?"*, never *"is it inconvenient to rename?"*.
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import subprocess
import sys
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# After `scripts/deploy.sh cutover` the live DB is no longer in this
# checkout. Look where it is, so the scan never stops silently.
LIVE_DB = Path.home() / "LifeView" / "data" / "lifeview.db"


def default_db() -> Path:
    """`LVTM_DB_PATH` if set, else the deployed DB, else this checkout's."""
    if os.environ.get("LVTM_DB_PATH"):
        return Path(os.environ["LVTM_DB_PATH"]).expanduser()
    return LIVE_DB if LIVE_DB.exists() else REPO / "lifeview.db"

#: Common nouns and unit-tied domain concepts. See the module docstring
#: for the test that governs additions.
#: Matched in any case, like the names themselves (ticket 157 D8).
ALWAYS_FINE = {
    "Walk", "Gym", "Bath", "Calories", "Protein", "Bread", "Egg", "Milk",
    "Banana", "Salmon", "Salad", "apple", "rice", "sausage", "bacon",
    "cheese", "plum", "donut", "cookie", "pizza", "medium banana",
    "large banana",
    "Coffee", "Savings", "Fluids", "Dining out", "Weigh in", "Egg Whites",
    "Brushing", "ON Protein",
}

#: Scanned extensions. A binary or snapshot cannot hold a readable name.
TEXT_SUFFIXES = (
    ".md", ".py", ".ts", ".tsx", ".js", ".json", ".sql", ".css", ".html",
    ".yml", ".yaml", ".txt", ".sh",
)

#: ⚠️ Shorter than this and a "name" is a substring of ordinary prose --
#: a food called "Egg" would flag every sentence containing the word.
#: Such names belong in ALWAYS_FINE if they are genuinely generic, and
#: should be renamed in the app if they are not.
MIN_NAME_LENGTH = 4

#: Every table that holds a name the user typed. `goal` was once left out
#: of a hand-written list (ticket 121), so this is the one list everything reads.
#: Where each private name lives. An Area's is `label`, and only the Areas
#: the user created count: a seeded one ("Fitness") is product vocabulary.
NAME_QUERIES = {
    "habit": "SELECT name FROM habit",
    "allowance": "SELECT name FROM allowance",
    "food": "SELECT name FROM food",
    "goal": "SELECT name FROM goal",
    "area": "SELECT label FROM area WHERE NOT seeded",
}
NAME_TABLES = tuple(NAME_QUERIES)


#: What may stand between two words of a name: spaces, or a line break and
#: whatever starts the next line (indent, `>`, `#`, `--`, `//`, `*`, `-`).
#: Possessive, so a long run of dashes cannot backtrack.
NAME_GAP = r"(?:[ \t]*\r?\n[ \t>#*/-]*+|[ \t]+)"


def fold(text: str) -> str:
    """How every name and every text is compared: compatibility-normalised,
    every `NAME_GAP` read as one space, then case-folded.

    ⚠️ Until ticket 157 the scan compared exact case on single lines, so a
    name the tree used in another case, or one a re-wrap had split across
    two lines, was invisible to it."""
    return re.sub(NAME_GAP, " ", unicodedata.normalize("NFKC", text)).strip().casefold()


def private_names(db_path: Path) -> set[str]:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    names: set[str] = set()
    # ⚠️ Never skip a table that cannot be read: `SELECT name FROM area` raised
    # (the column is `label`), was swallowed, and no Area was ever scanned.
    for table, query in NAME_QUERIES.items():
        try:
            rows = conn.execute(query).fetchall()
        except sqlite3.OperationalError as exc:
            conn.close()
            raise SystemExit(f"privacy_scan: cannot read names from {table}: {exc}") from exc
        names |= {str(r[0]) for r in rows if r[0]}
    conn.close()
    fine = {fold(n) for n in ALWAYS_FINE}
    return {n for n in names if len(n) >= MIN_NAME_LENGTH and fold(n) not in fine}


def tracked_text_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout.split("\n")
    return [REPO / f for f in out if f.endswith(TEXT_SUFFIXES)]


def scan(db_path: Path) -> dict[str, list[str]]:
    names = {n: fold(n) for n in private_names(db_path)}
    found: dict[str, list[str]] = {}
    for path in tracked_text_files():
        try:
            body = fold(path.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            continue
        for name, folded in names.items():
            if folded in body:
                found.setdefault(name, []).append(str(path.relative_to(REPO)))
    return found


def unpushed_commit_messages(upstream: str) -> str:
    """Every commit message not yet published.

    ⚠️ A second surface entirely, and the first version of this script
    missed it: scrubbing the working tree left 31 private names sitting
    in commit messages, and the scan reported "no private names found".
    A guard that gives a false all-clear is worse than no guard, because
    it is believed."""
    try:
        return subprocess.run(
            ["git", "log", "--format=%B", f"{upstream}..HEAD"],
            cwd=REPO, capture_output=True, text=True, check=True,
        ).stdout
    except subprocess.CalledProcessError:
        return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--db", type=Path, default=default_db())
    parser.add_argument(
        "--print-db", action="store_true",
        help="print the database the scan would read; exit 1 if it is missing",
    )
    parser.add_argument(
        "--upstream", default="origin/main",
        help="what counts as already published, for the commit-message scan",
    )
    args = parser.parse_args()

    if args.print_db:
        print(args.db)
        return 0 if args.db.exists() else 1
    if not args.db.exists():
        print(f"  no database at {args.db} — nothing to check against")
        return 0

    found = scan(args.db)
    files = len(tracked_text_files())

    # ⚠️ Commit messages are rewritten only by rewriting history, which
    # is a far heavier act than editing a file — so they are reported
    # separately rather than mixed into the file list.
    log = fold(unpushed_commit_messages(args.upstream))
    in_messages = sorted(n for n in private_names(args.db) if fold(n) in log)

    if not found and not in_messages:
        print(f"  scanned {files} tracked files and the unpushed log — nothing found")
        return 0

    print(f"  scanned {files} tracked files\n")
    for name, paths in sorted(found.items()):
        print(f"  ✗ {name!r} appears in {len(paths)} file(s):")
        for p in paths[:4]:
            print(f"      {p}")
        if len(paths) > 4:
            print(f"      … and {len(paths) - 4} more")
    if found:
        print(f"\n  {len(found)} private name(s) in tracked files. Rename them, or")
        print("  add genuinely generic ones to ALWAYS_FINE (see the docstring).")
    if in_messages:
        print(f"\n  ⚠️ {len(in_messages)} private name(s) in UNPUSHED COMMIT MESSAGES:")
        for n in in_messages[:8]:
            print(f"      {n}")
        if len(in_messages) > 8:
            print(f"      … and {len(in_messages) - 8} more")
        print("  Editing files does not touch these — only rewriting history does.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
