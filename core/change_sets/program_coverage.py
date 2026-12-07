"""The Coverage impact (ticket 172 D2): one per Program a set touches, on the
last line that touches it, reading `core.training.coverage.audit_program` on
the dry run's copy before that Program's first line and after the whole set.
It lists only the muscles whose weekly sets changed.

A Program the set creates has no Coverage before it, and a retired one none
after: every muscle reads 0 there.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from datetime import date
from fractions import Fraction
from typing import Any

from core.change_sets.lines import PROGRAM_KINDS, LineKind
from core.training.coverage import BANDED_MUSCLES, audit_program
from core.training.programs import get_card_or_raise, get_program_or_raise
from core.training.slots import get_slot_or_raise

Audit = Mapping[str, Mapping[str, Any]]

_STATUS_WORDS = {"below_mev": "below MEV", "in_band": "in band", "above_mav": "above MAV",
                 "unbanded": "unbanded"}


def format_sets(weekly_sets: Fraction) -> str:
    """`Fraction(9, 2)` → `"4.5"`, `Fraction(12)` → `"12"`: one decimal at most."""
    whole, tenth = divmod(round(weekly_sets * 10), 10)
    return f"{whole}" if tenth == 0 else f"{whole}.{tenth}"


def _card_program(conn: sqlite3.Connection, card_id: int) -> int:
    return get_card_or_raise(conn, card_id)["program_id"]


# The Program each kind touches, from its resolved payload and the id it made.
_PROGRAM_OF: Mapping[LineKind, Callable[[sqlite3.Connection, Any, int | None], int | None]] = {
    LineKind.PROGRAM_CREATE: lambda conn, p, created: created,
    LineKind.PROGRAM_EDIT: lambda conn, p, created: p.program_id,
    LineKind.PROGRAM_RETIRE: lambda conn, p, created: p.program_id,
    LineKind.CARD_CREATE: lambda conn, p, created: p.program_id,
    LineKind.CARD_REORDER: lambda conn, p, created: p.program_id,
    LineKind.CARD_EDIT: lambda conn, p, created: _card_program(conn, p.card_id),
    LineKind.CARD_RETIRE: lambda conn, p, created: _card_program(conn, p.card_id),
    LineKind.SLOT_CREATE: lambda conn, p, created: _card_program(conn, p.card_id),
    LineKind.SLOT_REORDER: lambda conn, p, created: _card_program(conn, p.card_id),
    LineKind.SLOT_EDIT: lambda conn, p, created: _card_program(conn, get_slot_or_raise(conn, p.slot_id)["card_id"]),
    LineKind.SLOT_RETIRE: lambda conn, p, created: _card_program(conn, get_slot_or_raise(conn, p.slot_id)["card_id"]),
}


def _figure(audit: Audit, muscle: str) -> tuple[Fraction, str]:
    if muscle in audit:
        return audit[muscle]["weekly_sets"], audit[muscle]["status"]
    return Fraction(0), "below_mev" if muscle in BANDED_MUSCLES else "unbanded"


def coverage_text(before: Audit, after: Audit) -> str:
    changed = []
    for muscle in sorted(set(before) | set(after)):
        (was, was_status), (now, now_status) = _figure(before, muscle), _figure(after, muscle)
        if was == now:
            continue
        if was_status == now_status == "unbanded":
            statuses = "unbanded"
        else:
            statuses = f"{_STATUS_WORDS[was_status]} → {_STATUS_WORDS[now_status]}"
        changed.append(f"{muscle} {format_sets(was)} → {format_sets(now)} ({statuses})")
    return f"Coverage: {', '.join(changed)}." if changed else "Coverage: unchanged."


class CoverageImpacts:
    """Collects, over one dry run, each touched Program's Coverage before its
    first line and the position of its last line."""

    def __init__(self, today: date) -> None:
        self._today = today
        self._before: dict[int, Audit] = {}
        self._last: dict[int, int] = {}

    def _audit(self, copy: sqlite3.Connection, program_id: int) -> Audit:
        if get_program_or_raise(copy, program_id)["deleted_at"] is not None:
            return {}
        return audit_program(copy, program_id, today=self._today)

    def before(self, copy: sqlite3.Connection, kind: LineKind, payload: Any) -> None:
        if kind not in PROGRAM_KINDS or kind is LineKind.PROGRAM_CREATE:
            return
        program_id = _PROGRAM_OF[kind](copy, payload, None)
        if program_id not in self._before:
            self._before[program_id] = self._audit(copy, program_id)

    def after(self, copy: sqlite3.Connection, kind: LineKind, payload: Any, created: int | None,
              position: int) -> None:
        if kind not in PROGRAM_KINDS:
            return
        program_id = _PROGRAM_OF[kind](copy, payload, created)
        self._before.setdefault(program_id, {})
        self._last[program_id] = position

    def texts(self, copy: sqlite3.Connection) -> dict[int, str]:
        """`{position: Coverage text}` for the last line of each touched Program."""
        return {
            position: coverage_text(self._before[program_id], self._audit(copy, program_id))
            for program_id, position in self._last.items()
        }
