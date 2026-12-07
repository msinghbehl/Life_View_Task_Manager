"""Approving a pending Change set (ticket 166 D8).

Approval re-proves the selected lines on a fresh copy before writing
anything live, and refuses to apply when an impact moved since it was
shown: the person approves what they saw, or sees it again.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from core.change_sets.apply import apply_line
from core.change_sets.dry_run import DryRunFailure, dry_run
from core.change_sets.lines import references
from core.change_sets.store import NOW, StoredLine, get_pending_or_raise
from core.sources import Source


@dataclass(frozen=True)
class Refused:
    position: int
    message: str


@dataclass(frozen=True)
class ImpactsChanged:
    positions: tuple[int, ...]


@dataclass(frozen=True)
class Applied:
    positions: tuple[int, ...]


@dataclass(frozen=True)
class PartiallyApplied:
    applied_positions: tuple[int, ...]
    failed_position: int
    message: str


ApprovalResult = Refused | ImpactsChanged | Applied | PartiallyApplied


def _missing_dependency(lines: tuple[StoredLine, ...]) -> Refused | None:
    deselected = {line.position for line in lines if not line.selected}
    for line in lines:
        if not line.selected:
            continue
        for _, ref, _ in references(line.payload):
            if ref.line in deselected:
                return Refused(line.position, f"line {line.position} needs line {ref.line}")
    return None


def _apply_live(
    conn: sqlite3.Connection, set_id: int, selected: list[StoredLine], today: date, source: Source
) -> Applied | PartiallyApplied:
    refs: dict[int, int] = {}
    applied: list[int] = []
    for line in selected:
        try:
            created = apply_line(conn, line.parsed, refs, today, source)
        except Exception as exc:  # reported as partial, never hidden or retried
            conn.rollback()
            conn.execute(
                f"UPDATE change_set SET status = 'partial', decided_at = {NOW} WHERE id = ?", (set_id,)
            )
            conn.commit()
            return PartiallyApplied(tuple(applied), line.position, str(exc) or type(exc).__name__)
        if created is not None:
            refs[line.position] = created
        conn.execute(
            f"UPDATE change_set_line SET applied_entity_id = ?, applied_at = {NOW} "
            "WHERE change_set_id = ? AND position = ?",
            (created, set_id, line.position),
        )
        conn.commit()
        applied.append(line.position)
    conn.execute(f"UPDATE change_set SET status = 'applied', decided_at = {NOW} WHERE id = ?", (set_id,))
    conn.commit()
    return Applied(tuple(applied))


def approve_change_set(
    conn: sqlite3.Connection, set_id: int, today: date, source: Source
) -> ApprovalResult:
    """Apply the selected lines of pending set `set_id`, written as `source`.
    Raises `ValueError` if the set is not pending."""
    change_set = get_pending_or_raise(conn, set_id)
    missing = _missing_dependency(change_set.lines)
    if missing is not None:
        return missing

    selected = [line for line in change_set.lines if line.selected]
    if not selected:
        return Refused(0, "no line is selected; discard the set instead")
    result = dry_run(conn, [line.parsed for line in selected], today)
    if isinstance(result, DryRunFailure):
        return Refused(result.position, result.message)

    moved = [line for line in selected if result.impacts[line.position] != line.shown_impact]
    if moved:
        conn.executemany(
            "UPDATE change_set_line SET shown_impact = ? WHERE change_set_id = ? AND position = ?",
            [(result.impacts[line.position], set_id, line.position) for line in moved],
        )
        conn.commit()
        return ImpactsChanged(tuple(line.position for line in moved))

    return _apply_live(conn, set_id, selected, today, source)
