"""Dry-run a Change set's lines through the real writers on an in-memory copy
of the database (ticket 166 D4).

Every core writer commits on its own, so a rolled-back transaction cannot
hold a dry run: the first writer would commit it. The live connection is
only ever read, by `backup`.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from core.change_sets.apply import apply_line, resolve
from core.change_sets.cardio_impacts import CARDIO_IMPACTS
from core.change_sets.history_impacts import HISTORY_IMPACTS
from core.change_sets.impacts import IMPACTS
from core.change_sets.lines import ParsedLine
from core.change_sets.program_coverage import CoverageImpacts
from core.change_sets.program_impacts import PROGRAM_IMPACTS
from core.change_sets.system_impacts import SYSTEM_IMPACTS
from core.sources import Source

_IMPACTS = {**IMPACTS, **HISTORY_IMPACTS, **PROGRAM_IMPACTS, **SYSTEM_IMPACTS, **CARDIO_IMPACTS}


@dataclass(frozen=True)
class DryRunPassed:
    impacts: Mapping[int, str]


@dataclass(frozen=True)
class DryRunFailure:
    position: int
    message: str


DryRunResult = DryRunPassed | DryRunFailure


def dry_run(conn: sqlite3.Connection, lines: Sequence[ParsedLine], today: date) -> DryRunResult:
    """Apply `lines` in position order on a copy of `conn`, rendering each
    line's impact. The first line that raises stops the run."""
    copy = sqlite3.connect(":memory:")
    copy.row_factory = conn.row_factory
    try:
        conn.backup(copy)
        copy.execute("PRAGMA foreign_keys = ON")
        refs: dict[int, int] = {}
        impacts: dict[int, str] = {}
        coverage = CoverageImpacts(today)
        for line in sorted(lines, key=lambda line: line.position):
            try:
                payload = resolve(line.payload, refs)
                render = _IMPACTS[line.kind](copy, payload, today)
                coverage.before(copy, line.kind, payload)
                # The source only reaches `item.source` on the throwaway copy.
                created = apply_line(copy, line, refs, today, Source.SCRIPT, line_id=None)
                impacts[line.position] = render(copy, created)
                coverage.after(copy, line.kind, payload, created, line.position)
            except Exception as exc:  # any failure refuses the set, whatever raised it
                return DryRunFailure(line.position, str(exc) or type(exc).__name__)
            if created is not None:
                refs[line.position] = created
        for position, text in coverage.texts(copy).items():
            impacts[position] += "\n" + text
        return DryRunPassed(impacts)
    finally:
        copy.close()
