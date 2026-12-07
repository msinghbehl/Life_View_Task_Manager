"""Approval requests: the web screen asks, the Telegram ✅ answers (ticket 167
D2, D3; LVTM-0042).

A request carries a fingerprint of exactly what the review screen showed.
`answer_request` approves only while the pending set still matches it, so a
tap can never approve a selection or an impact the person did not see.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import date

from core.change_sets.approve import (
    Applied, ApprovalResult, ImpactsChanged, PartiallyApplied, Refused, approve_change_set,
)
from core.change_sets.store import (
    NOW, ChangeSet, ChangeSetStatus, discard_change_set, get_change_set, get_pending_or_raise,
)
from core.sources import Source

ACTIONS = ("approve", "discard")


@dataclass(frozen=True)
class ApprovalRequest:
    id: int
    change_set_id: int
    fingerprint: str


def selection_fingerprint(change_set: ChangeSet) -> str:
    """SHA-256 of the selected lines' `(position, shown_impact)`, in position order."""
    shown = [[line.position, line.shown_impact] for line in change_set.lines if line.selected]
    canonical = json.dumps(shown, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def request_approval(conn: sqlite3.Connection, set_id: int) -> int:
    change_set = get_pending_or_raise(conn, set_id)
    if not any(line.selected for line in change_set.lines):
        raise ValueError("no line is selected; discard the set instead")
    request_id = conn.execute(
        "INSERT INTO change_set_approval_request (change_set_id, fingerprint) VALUES (?, ?)",
        (set_id, selection_fingerprint(change_set)),
    ).lastrowid
    conn.commit()
    return request_id


def unsent_requests(conn: sqlite3.Connection) -> list[ApprovalRequest]:
    rows = conn.execute(
        "SELECT id, change_set_id, fingerprint FROM change_set_approval_request "
        "WHERE sent_at IS NULL ORDER BY id"
    ).fetchall()
    return [ApprovalRequest(r["id"], r["change_set_id"], r["fingerprint"]) for r in rows]


def mark_sent(conn: sqlite3.Connection, request_id: int) -> None:
    conn.execute(f"UPDATE change_set_approval_request SET sent_at = {NOW} WHERE id = ?", (request_id,))
    conn.commit()


def has_live_request(conn: sqlite3.Connection, change_set: ChangeSet) -> bool:
    """An unanswered request that a ✅ would still honour for this exact selection."""
    row = conn.execute(
        "SELECT 1 FROM change_set_approval_request "
        "WHERE change_set_id = ? AND answered_at IS NULL AND fingerprint = ?",
        (change_set.id, selection_fingerprint(change_set)),
    ).fetchone()
    return row is not None


def lines_phrase(n: int) -> str:
    return f"{n} line{'' if n == 1 else 's'}"


def render_approval(result: ApprovalResult) -> str:
    match result:
        case Applied(positions):
            return f"Applied {lines_phrase(len(positions))}."
        case ImpactsChanged():
            return "Impacts moved since you reviewed — review again on the screen."
        case Refused(position, message):
            return f"Refused: line {position} — {message}" if position else f"Refused: {message}"
        case PartiallyApplied(applied, failed, message):
            done = ", ".join(str(p) for p in applied) or "none"
            return f"⚠️ Applied lines {done}; line {failed} failed: {message}. The rest were not applied."
    raise AssertionError(f"unhandled approval result {result!r}")


def answer_request(conn: sqlite3.Connection, request_id: int, action: str, today: date) -> str:
    """Approve or discard through request `request_id`; returns the reply text."""
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {', '.join(ACTIONS)}, not {action!r}")
    row = conn.execute(
        "SELECT change_set_id, fingerprint, answered_at FROM change_set_approval_request WHERE id = ?",
        (request_id,),
    ).fetchone()
    if row is None:
        return "That approval request no longer exists."
    if row["answered_at"] is not None:
        return "Already answered."
    change_set = get_change_set(conn, row["change_set_id"])
    if change_set.status is not ChangeSetStatus.PENDING:
        return "That Change set is no longer pending."
    if selection_fingerprint(change_set) != row["fingerprint"]:
        return "Changed since you sent it — send it again from the review screen."

    if action == "approve":
        reply = render_approval(approve_change_set(conn, change_set.id, today, Source.BOT))
    else:
        discard_change_set(conn, change_set.id)
        reply = "Discarded. Nothing was applied."
    conn.execute(f"UPDATE change_set_approval_request SET answered_at = {NOW} WHERE id = ?", (request_id,))
    conn.commit()
    return reply
