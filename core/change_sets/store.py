"""Proposing, reading, deselecting and discarding a Change set (ticket 166
D6, D7, D9). Approval lives in `core.change_sets.approve`.

A proposal is validated and dry-run whole before anything is stored: one
bad line refuses the set and stores nothing.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Any

from core.change_sets.dry_run import DryRunFailure, dry_run
from core.change_sets.lines import (
    LineKind, ParsedLine, ReasonSource, history_source_problem, parse_line,
)
from core.change_sets.references import reference_problem
from core.standing_facts import is_live

NOW = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"


class ChangeSetStatus(StrEnum):
    PENDING = "pending"
    SUPERSEDED = "superseded"
    APPLIED = "applied"
    PARTIAL = "partial"
    DISCARDED = "discarded"


@dataclass(frozen=True)
class ProposedLine:
    kind: str
    payload: Any
    reason: str
    reason_source: str
    reason_fact_id: int | None = None


class ChangeSetRefused(Exception):
    """The set was not stored. `position` is the 1-based line at fault, or 0
    for the set as a whole."""

    def __init__(self, position: int, message: str) -> None:
        super().__init__(f"line {position}: {message}" if position else message)
        self.position = position
        self.message = message


@dataclass(frozen=True)
class StoredLine:
    id: int
    position: int
    kind: LineKind
    payload: Any
    reason: str
    reason_source: ReasonSource
    reason_fact_id: int | None
    selected: bool
    shown_impact: str
    applied_entity_id: int | None
    applied_at: str | None

    @property
    def parsed(self) -> ParsedLine:
        return ParsedLine(self.position, self.kind, self.payload)


@dataclass(frozen=True)
class ChangeSet:
    id: int
    summary: str
    status: ChangeSetStatus
    created_at: str
    decided_at: str | None
    lines: tuple[StoredLine, ...]


def _citation_problem(conn: sqlite3.Connection, line: ProposedLine) -> str | None:
    """A Standing fact is cited by `reason_source: "standing_fact"` and only
    by it, and must be live (169 D4); a fact itself comes only from chat (D3)."""
    if line.reason_source != ReasonSource.STANDING_FACT:
        if line.reason_fact_id is not None:
            return f"reason_fact_id is only for reason_source 'standing_fact', not {line.reason_source!r}"
    elif isinstance(line.reason_fact_id, bool) or not isinstance(line.reason_fact_id, int):
        return "reason_source 'standing_fact' needs the reason_fact_id of a live Standing fact"
    elif not is_live(conn, line.reason_fact_id):
        return f"Standing fact id={line.reason_fact_id} is not live"
    if line.kind == LineKind.STANDING_FACT_ADD and line.reason_source != ReasonSource.CHAT:
        return "a Standing fact can only come from the user's own words: reason_source must be 'chat'"
    return None


def _parse_proposed(conn: sqlite3.Connection, lines: list[ProposedLine]) -> list[ParsedLine]:
    parsed = []
    for position, line in enumerate(lines, start=1):
        if not isinstance(line.reason, str) or not line.reason.strip():
            raise ChangeSetRefused(position, "reason must not be empty")
        if line.reason_source not in set(ReasonSource):
            raise ChangeSetRefused(position, f"reason_source {line.reason_source!r} is not one of "
                                             f"{', '.join(ReasonSource)}")
        problem = _citation_problem(conn, line)
        if problem is not None:
            raise ChangeSetRefused(position, problem)
        try:
            kind, payload = parse_line(line.kind, line.payload)
        except ValueError as exc:
            raise ChangeSetRefused(position, str(exc)) from None
        problem = history_source_problem(kind, line.reason_source)
        if problem is not None:
            raise ChangeSetRefused(position, problem)
        parsed.append(ParsedLine(position, kind, payload))
    problem = reference_problem(parsed)
    if problem is not None:
        raise ChangeSetRefused(*problem)
    return parsed


def propose_change_set(
    conn: sqlite3.Connection, summary: str, lines: list[ProposedLine], today: date
) -> int:
    """Validate and dry-run `lines`, then store them as the one pending set,
    superseding any other. Raises `ChangeSetRefused` having stored nothing."""
    if not isinstance(summary, str) or not summary.strip():
        raise ChangeSetRefused(0, "summary must not be empty")
    if not lines:
        raise ChangeSetRefused(0, "a Change set needs at least one line")
    parsed = _parse_proposed(conn, lines)
    result = dry_run(conn, parsed, today)
    if isinstance(result, DryRunFailure):
        raise ChangeSetRefused(result.position, result.message)
    try:
        conn.execute(
            f"UPDATE change_set SET status = 'superseded', decided_at = {NOW} WHERE status = 'pending'"
        )
        set_id = conn.execute(
            "INSERT INTO change_set (summary, status) VALUES (?, 'pending')", (summary.strip(),)
        ).lastrowid
        conn.executemany(
            "INSERT INTO change_set_line (change_set_id, position, kind, payload_json, reason, "
            "reason_source, reason_fact_id, shown_impact) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (set_id, position, line.kind, json.dumps(line.payload, sort_keys=True),
                 line.reason.strip(), line.reason_source, line.reason_fact_id, result.impacts[position])
                for position, line in enumerate(lines, start=1)
            ],
        )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return set_id


def _stored_line(row: sqlite3.Row) -> StoredLine:
    kind, payload = parse_line(row["kind"], json.loads(row["payload_json"]))
    return StoredLine(
        id=row["id"], position=row["position"], kind=kind, payload=payload,
        reason=row["reason"], reason_source=ReasonSource(row["reason_source"]),
        reason_fact_id=row["reason_fact_id"],
        selected=not row["deselected"], shown_impact=row["shown_impact"],
        applied_entity_id=row["applied_entity_id"], applied_at=row["applied_at"],
    )


def get_change_set(conn: sqlite3.Connection, set_id: int) -> ChangeSet:
    row = conn.execute("SELECT * FROM change_set WHERE id = ?", (set_id,)).fetchone()
    if row is None:
        raise ValueError(f"Change set id={set_id} does not exist")
    lines = conn.execute(
        "SELECT * FROM change_set_line WHERE change_set_id = ? ORDER BY position", (set_id,)
    ).fetchall()
    return ChangeSet(
        id=row["id"], summary=row["summary"], status=ChangeSetStatus(row["status"]),
        created_at=row["created_at"], decided_at=row["decided_at"],
        lines=tuple(_stored_line(line) for line in lines),
    )


def pending_change_set(conn: sqlite3.Connection) -> ChangeSet | None:
    row = conn.execute("SELECT id FROM change_set WHERE status = 'pending'").fetchone()
    return get_change_set(conn, row["id"]) if row is not None else None


def get_pending_or_raise(conn: sqlite3.Connection, set_id: int) -> ChangeSet:
    change_set = get_change_set(conn, set_id)
    if change_set.status is not ChangeSetStatus.PENDING:
        raise ValueError(f"Change set id={set_id} is {change_set.status}, not pending")
    return change_set


def set_line_selected(conn: sqlite3.Connection, set_id: int, position: int, selected: bool) -> None:
    get_pending_or_raise(conn, set_id)
    cursor = conn.execute(
        "UPDATE change_set_line SET deselected = ? WHERE change_set_id = ? AND position = ?",
        (int(not selected), set_id, position),
    )
    if cursor.rowcount == 0:
        conn.rollback()
        raise ValueError(f"Change set id={set_id} has no line {position}")
    conn.commit()


def discard_change_set(conn: sqlite3.Connection, set_id: int) -> None:
    get_pending_or_raise(conn, set_id)
    conn.execute(
        f"UPDATE change_set SET status = 'discarded', decided_at = {NOW} WHERE id = ?", (set_id,)
    )
    conn.commit()
