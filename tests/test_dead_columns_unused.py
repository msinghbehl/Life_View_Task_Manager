"""LVTM-0040 (ticket 125, D3): the three former stored peaks are dead.

`habit.best_streak`, `allowance.best_streak` and
`economy_state.xp_high_water` stay in the schema -- migrations are
append-only once live, and both `best_streak` columns are
`NOT NULL DEFAULT 0` -- but a Best and the Level are folds of the log, so no
runtime SQL may read or write any of the three. A comment that reasoned
from the old stored peak would be a tripwire; a query that still read one
would silently prop a number up.

The check walks every string literal in the runtime packages (the
f-string parts too) and fails on one that is SQL and names a dead column.
The API response field `best_streak` is a dict key, not SQL, and is not
caught; neither is a docstring (skipped by position, not by guessing).
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ("core", "bot_ops", "bot_transport", "notifier_ops", "api_routes", "clients")
RUNTIME_FILES = ("bot.py", "api.py")
DEAD_COLUMNS = ("best_streak", "xp_high_water")
SQL_WORD = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|VALUES|FROM|SET|PRAGMA)\b", re.IGNORECASE)


def _runtime_files() -> list[Path]:
    files = [p for d in RUNTIME for p in sorted((ROOT / d).rglob("*.py"))]
    files += [ROOT / f for f in RUNTIME_FILES]
    return files


def _literals(source: str) -> list[tuple[int, str]]:
    """Every string literal that is not a docstring."""
    tree = ast.parse(source)
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    return [
        (node.lineno, node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings
    ]


def dead_column_sql(source: str) -> list[tuple[int, str]]:
    """The non-docstring string literals in `source` that are SQL and name
    a dead column."""
    return [
        (lineno, text)
        for lineno, text in _literals(source)
        if any(c in text for c in DEAD_COLUMNS) and SQL_WORD.search(text)
    ]


def test_no_runtime_sql_touches_a_dead_column():
    offenders = []
    for path in _runtime_files():
        for lineno, text in dead_column_sql(path.read_text()):
            offenders.append(f"{path.relative_to(ROOT)}:{lineno}: {text.strip()[:80]!r}")
    assert not offenders, "runtime SQL reads or writes a dead column (LVTM-0040):\n" + "\n".join(offenders)


def test_the_check_itself_catches_a_read_and_a_write():
    """The ban must be able to fail: a read, a write and an INSERT each trip it."""
    for sql in (
        'conn.execute("SELECT best_streak FROM habit WHERE id = ?")',
        'conn.execute("UPDATE economy_state SET xp_high_water = ? WHERE id = 1")',
        'conn.execute("INSERT INTO habit (name, best_streak) VALUES (?, 0)")',
        'conn.execute(f"SELECT {cols}, xp_high_water FROM economy_state")',
    ):
        assert dead_column_sql(sql), sql


def test_an_api_field_and_a_dict_key_are_not_sql():
    assert not dead_column_sql('entry["best_streak"] = 3')
    assert not dead_column_sql('{"best_streak": n}')
