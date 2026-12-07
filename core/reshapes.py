"""Open Re-shapes: Goal lifecycle events nobody has asked the agent about yet
(ticket 170; CONTEXT.md "Re-shape").

Derived on every read, nothing stored (LVTM-0006). An event is open while
it is at most `WINDOW_DAYS` old and no Change set, of any status, was
proposed after it: a later proposal means you already went and asked. A
Goal that an applied `goal_create` line made was created *in* the agent's
conversation, so its creation is not asked about.

⚠️ `achieved_at` and `missed_at` hold a bare Pacific date, not a timestamp,
so they count as happening at that day's Pacific midnight. A proposal
earlier on the same day therefore also covers them.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from core.periods import PACIFIC, local_midnight

WINDOW_DAYS = 14


class GoalEvent(StrEnum):
    CREATED = "created"
    EXTENDED = "extended"
    ACHIEVED = "achieved"
    MISSED = "missed"


_LIFECYCLE_ORDER = {GoalEvent.CREATED: 0, GoalEvent.EXTENDED: 1, GoalEvent.ACHIEVED: 2, GoalEvent.MISSED: 2}


@dataclass(frozen=True)
class Reshape:
    goal_id: int
    goal_name: str
    event: GoalEvent
    at: datetime
    extended_to: str | None = None

    @property
    def event_date(self) -> date:
        return self.at.astimezone(PACIFIC).date()

    @property
    def question(self) -> str:
        happened = f"was extended to {self.extended_to}" if self.extended_to else f"was {self.event.value}"
        return f'"{self.goal_name}" {happened} — re-shape what served it?'

    def view(self) -> dict[str, Any]:
        return {"goal_id": self.goal_id, "goal_name": self.goal_name, "event": self.event.value,
                "event_date": self.event_date.isoformat(), "question": self.question}


def _instant(stored: str) -> datetime:
    """A stored UTC timestamp, or a bare Pacific date read as its midnight."""
    if "T" not in stored:
        return local_midnight(date.fromisoformat(stored))
    moment = datetime.fromisoformat(stored.replace("Z", "+00:00"))
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _events(conn: sqlite3.Connection) -> list[Reshape]:
    events = [
        Reshape(row["id"], row["name"], GoalEvent.CREATED, _instant(row["created_at"]))
        for row in conn.execute(
            "SELECT g.id, g.name, g.created_at FROM goal_live g WHERE NOT EXISTS ("
            " SELECT 1 FROM change_set_line l"
            " WHERE l.kind = 'goal_create' AND l.applied_entity_id = g.id)"
        )
    ]
    for row in conn.execute("SELECT id, name, achieved_at, missed_at FROM goal_live"):
        if row["achieved_at"] is not None:
            events.append(Reshape(row["id"], row["name"], GoalEvent.ACHIEVED, _instant(row["achieved_at"])))
        if row["missed_at"] is not None:
            events.append(Reshape(row["id"], row["name"], GoalEvent.MISSED, _instant(row["missed_at"])))
    events.extend(
        Reshape(row["goal_id"], row["name"], GoalEvent.EXTENDED, _instant(row["created_at"]),
                row["new_target_date"])
        for row in conn.execute(
            "SELECT e.goal_id, g.name, e.created_at, e.new_target_date "
            "FROM goal_extension e JOIN goal_live g ON g.id = e.goal_id"
        )
    )
    return events


def _latest_change_set(conn: sqlite3.Connection) -> datetime | None:
    latest = conn.execute("SELECT MAX(created_at) AS at FROM change_set").fetchone()["at"]
    return _instant(latest) if latest is not None else None


def open_reshapes(conn: sqlite3.Connection, today: date) -> list[Reshape]:
    """Newest first. Two events of one Goal on one day are one question,
    the later in its lifecycle, since they share a dedupe key."""
    latest = _latest_change_set(conn)
    open_events = [
        event for event in _events(conn)
        if 0 <= (today - event.event_date).days <= WINDOW_DAYS and (latest is None or event.at > latest)
    ]
    by_day: dict[tuple[int, date], Reshape] = {}
    for event in sorted(open_events, key=lambda e: (_LIFECYCLE_ORDER[e.event], e.at)):
        by_day[(event.goal_id, event.event_date)] = event
    return sorted(by_day.values(), key=lambda e: (e.event_date, e.goal_id), reverse=True)
