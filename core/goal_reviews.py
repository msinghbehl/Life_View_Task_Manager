"""The Review log and `Stalled` (ticket 25; CONTEXT.md "Review";
Open-ended Goals only).

Split out of `core.goals` purely to keep each file under this project's
~300-line convention -- see `core.goals`' module docstring for the
sibling-module map.

`Stalled` is never stored (LVTM-0006) -- `is_stalled` folds the Review
log against the Goal's own cadence on every read.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today` parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from enum import Enum

from core.goals import GoalKind, get_goal_or_raise, get_live_goal_or_raise


class ReviewOutcome(Enum):
    """What an Open-ended Goal's Review recorded (CONTEXT.md "Review"):
    log progress, set a date, or abandon. Only the review's *presence* in
    its window matters for `is_stalled` -- `outcome` is display metadata,
    read nowhere by the Stalled fold."""

    PROGRESS_LOGGED = "progress_logged"
    DATE_SET = "date_set"
    MISSED = "missed"


def log_review(conn: sqlite3.Connection, goal_id: int, today: date, outcome: ReviewOutcome) -> int:
    """Append a Review event (CONTEXT.md "Review") -- Open-ended Goals
    only. Its mere presence in its cadence window is what `is_stalled`
    reads; `outcome` is display metadata."""
    goal = get_live_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.OPEN_ENDED:
        raise ValueError(f"goal {goal_id} is Dated -- it has no Reviews")

    cursor = conn.execute(
        "INSERT INTO goal_review (goal_id, reviewed_on, outcome) VALUES (?, ?, ?)",
        (goal_id, today.isoformat(), outcome.value),
    )
    review_id = cursor.lastrowid
    if review_id is None:
        raise RuntimeError("INSERT into goal_review did not produce a row id")
    conn.commit()
    return review_id


def reviews_for(conn: sqlite3.Connection, goal_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM goal_review WHERE goal_id = ? ORDER BY reviewed_on, id",
        (goal_id,),
    ).fetchall()


def _created_date(goal: sqlite3.Row) -> date:
    # created_at is an ISO datetime string ("...T...Z"); only the date
    # part anchors the review-window clock.
    return date.fromisoformat(str(goal["created_at"])[:10])


def _closed_review_windows(start: date, cadence_days: int, today: date) -> list[tuple[date, date]]:
    """Every cadence-length window that has fully closed as of `today`,
    oldest first -- the still-open window containing `today` is never
    included, mirroring a Habit's "only a closed period counts"."""
    windows: list[tuple[date, date]] = []
    cursor = start
    while True:
        window_end = cursor + timedelta(days=cadence_days - 1)
        if window_end >= today:
            break
        windows.append((cursor, window_end))
        cursor = window_end + timedelta(days=1)
    return windows


def is_stalled(conn: sqlite3.Connection, goal_id: int, today: date) -> bool:
    """Whether the two most recent closed review windows both passed
    with no Review logged in them (CONTEXT.md "Stalled") -- a derived
    read, never a stored flag (LVTM-0006). Always `False` for a Dated
    Goal and while fewer than two review windows have closed yet."""
    goal = get_goal_or_raise(conn, goal_id)
    if GoalKind(goal["kind"]) is not GoalKind.OPEN_ENDED:
        return False

    cadence_days = int(goal["review_cadence_days"])
    windows = _closed_review_windows(_created_date(goal), cadence_days, today)
    if len(windows) < 2:
        return False

    reviewed_on_dates = [date.fromisoformat(r["reviewed_on"]) for r in reviews_for(conn, goal_id)]

    def _window_has_review(window: tuple[date, date]) -> bool:
        window_start, window_end = window
        return any(window_start <= d <= window_end for d in reviewed_on_dates)

    return all(not _window_has_review(window) for window in windows[-2:])
