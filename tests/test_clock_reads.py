"""No inline `# noqa: DTZ` in runtime code -- read today with
`core.periods.today_pacific()`.

Ticket 42's bug shipped on the line `today = date.today()  # noqa: DTZ011
-- this file is the one legitimate wall-clock call site`: the timezone lint
was silenced on the very line it would have caught. The API's own
`get_today` carried the same comment and the same bug until 2026-11-01.
A genuine exception (the notifier's naive clock) goes in pyproject.toml's
`[tool.ruff.lint.per-file-ignores]`, where it is reviewed config rather
than a comment on the line that needed review.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ["core", "api_routes", "bot_ops", "bot_transport", "notifier_ops", "scripts", "api.py", "bot.py", "clients"]
INLINE_DTZ_SILENCE = re.compile(r"#\s*noqa:[^\n]*\bDTZ\d+")


def inline_clock_silences(root: Path = ROOT) -> list[str]:
    files: list[Path] = []
    for entry in RUNTIME:
        path = root / entry
        files.extend(sorted(path.rglob("*.py")) if path.is_dir() else [path] if path.exists() else [])
    return [
        f"{file.relative_to(root)}:{n}: {line.strip()}"
        for file in files
        for n, line in enumerate(file.read_text().splitlines(), start=1)
        if INLINE_DTZ_SILENCE.search(line)
    ]


def test_no_runtime_line_silences_the_timezone_lint() -> None:
    found = inline_clock_silences()
    assert not found, (
        "Read today with core.periods.today_pacific(); a real exception goes in "
        "pyproject.toml [tool.ruff.lint.per-file-ignores]:\n" + "\n".join(found)
    )


# A UTC *date* from SQLite is a domain day in the wrong zone from 17:00 Pacific
# (ticket 114). A UTC *instant* (a format carrying `T%H`) is an audit
# timestamp and is fine. Only the date-only forms are banned.
SQL_UTC_DATE = re.compile(
    r"strftime\(\s*'%Y-%m-%d'\s*,\s*'now'|\bdate\(\s*'now'|\bCURRENT_DATE\b|'localtime'",
    re.IGNORECASE,
)
# (path, reason) pairs that may carry a SQL clock date. Empty on purpose:
# every audit column (`deleted_at`, `voided_at`, `created_at`, ...) uses the
# instant format, which this pattern does not match.
SQL_CLOCK_DATE_ALLOWED: dict[str, str] = {}


def sql_utc_dates(root: Path = ROOT) -> list[str]:
    files: list[Path] = []
    for entry in [*RUNTIME, "migrations"]:
        path = root / entry
        if path.is_dir():
            files.extend(sorted([*path.rglob("*.py"), *path.rglob("*.sql")]))
        elif path.exists():
            files.append(path)
    return [
        f"{file.relative_to(root)}:{n}: {line.strip()}"
        for file in files
        if str(file.relative_to(root)) not in SQL_CLOCK_DATE_ALLOWED
        for n, line in enumerate(file.read_text().splitlines(), start=1)
        if SQL_UTC_DATE.search(line)
    ]


def test_no_runtime_sql_derives_a_day_from_sqlite_now() -> None:
    found = sql_utc_dates()
    assert not found, (
        "SQLite 'now' is UTC. Take the day from core.periods.today_pacific() or an "
        "injected `today` and bind it as a parameter:\n" + "\n".join(found)
    )


def test_the_utc_date_pattern_bites() -> None:
    assert SQL_UTC_DATE.search("SET completed_on = strftime('%Y-%m-%d', 'now') ")
    assert SQL_UTC_DATE.search("MIN(?, date('now'))")
    assert not SQL_UTC_DATE.search("deleted_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')")
