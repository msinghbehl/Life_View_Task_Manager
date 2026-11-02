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
RUNTIME = ["core", "api_routes", "bot_ops", "bot_transport", "notifier_ops", "scripts", "api.py", "bot.py", "telegram_client.py"]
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
