"""The next Shield milestone, derived on read (LVTM-0006).

The streak ring and its detail sheet draw "how far to the next Shield".
The milestone rule lives only in `core.period_outcomes`; the client gets
`next_shield_at` / `prev_shield_at` / `shield_cap` from the streak panel
and never carries a copy of the rule.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.period_outcomes import (
    SHIELD_CAP,
    next_shield_milestone,
    previous_shield_milestone,
)
from core.sources import Source

TODAY = date(2026, 9, 28)


@pytest.mark.parametrize(
    ("streak", "expected_next"),
    [
        (0, 10), (1, 10), (9, 10),
        (10, 25), (24, 25),
        (25, 50), (49, 50),
        (50, 100), (99, 100),
        (100, 200), (199, 200),
        (200, 300), (250, 300),
    ],
)
def test_next_shield_milestone_is_strictly_above_the_streak(streak, expected_next):
    assert next_shield_milestone(streak) == expected_next


@pytest.mark.parametrize(
    ("streak", "expected_prev"),
    [(0, 0), (9, 0), (10, 10), (24, 10), (25, 25), (49, 25), (50, 50),
     (99, 50), (100, 100), (150, 100), (200, 200), (299, 200)],
)
def test_previous_shield_milestone_is_at_or_below_the_streak(streak, expected_prev):
    assert previous_shield_milestone(streak) == expected_prev


def _daily(conn: sqlite3.Connection) -> int:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    return create_habit(
        conn, area, "Walk", ScheduleKind.WEEKDAY_SET, date(2026, 8, 1),
        weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


def test_streak_panel_exposes_the_next_shield(conn, client_factory):
    habit = _daily(conn)
    for back in range(1, 10):  # nine consecutive days before today
        log_completion(conn, habit, TODAY - timedelta(days=back), TODAY, source=Source.SCRIPT)
    client = client_factory(today=TODAY)
    url = "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today"
    item = client.get(url).json()["items"][0]
    assert (item["current_streak"], item["shields_held"]) == (9, 0)
    assert (item["next_shield_at"], item["prev_shield_at"], item["shield_cap"]) == (
        10, 0, SHIELD_CAP,
    )

    # Ticking today settles the open period, so the streak reads 10 and the
    # target moves on. ⚠️ `shields_held` folds CLOSED periods only
    # (`core.habit_log.shields_held`), so the Shield for day 10 is counted
    # when that day closes, not on the tick.
    log_completion(conn, habit, TODAY, TODAY, source=Source.SCRIPT)
    item = client.get(url).json()["items"][0]
    assert (item["current_streak"], item["shields_held"]) == (10, 0)
    assert (item["next_shield_at"], item["prev_shield_at"]) == (25, 10)

    tomorrow = client_factory(today=TODAY + timedelta(days=1))
    item = tomorrow.get(url).json()["items"][0]
    assert item["shields_held"] == 1
