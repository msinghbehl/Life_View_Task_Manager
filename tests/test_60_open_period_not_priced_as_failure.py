"""A period that closes today has not finished, and must not be priced
as a failure (ticket 60).

⚠️ Found in real use, not by a test: five daily Habits completed on
09-07 showed `lost = -18 XP` on 09-08 mid-morning, charging streak-break
losses for a day the user still had ahead of them. The same fold
returned 0 when asked as of 09-07.

This is ticket 37's open-period problem in the economy, where it costs
XP rather than merely reading oddly.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.economy.fold import forgone, growth, lost
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source


def _area_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _daily(conn: sqlite3.Connection, name: str, start: date) -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.WEEKDAY_SET, start,
        weekdays=frozenset(range(7)),
    )


class TestTodayIsNotYetAFailure:
    def test_an_unmet_habit_costs_nothing_until_its_day_is_over(self, conn):
        """The reported bug. A streak built and then a day still in
        progress must not charge a break."""
        start = date(2026, 9, 1)
        habit_id = _daily(conn, "Read a few pages", start)
        for i in range(6):  # 09-01 .. 09-06, a real streak
            log_completion(conn, habit_id, start + timedelta(days=i), start + timedelta(days=i), source=Source.SCRIPT)

        today = date(2026, 9, 7)  # not completed, and not over
        assert lost(conn, start, today, today) == 0, "today is not a failure yet"
        assert forgone(conn, start, today, today) == 0

    def test_it_does_cost_once_the_day_has_closed(self, conn):
        """⚠️ The other half. A fix that simply never charges would make
        breaking a streak free, which is the opposite defect and would
        quietly delete LVTM-0014's whole penalty."""
        start = date(2026, 9, 1)
        habit_id = _daily(conn, "Read a few pages", start)
        for i in range(6):
            log_completion(conn, habit_id, start + timedelta(days=i), start + timedelta(days=i), source=Source.SCRIPT)

        # 09-07 was missed; ask on 09-08, once 09-07 has actually closed.
        tomorrow = date(2026, 9, 8)
        assert lost(conn, start, tomorrow, tomorrow) < 0, "a closed miss must still cost"

    def test_a_completion_today_still_earns_immediately(self, conn):
        """⚠️ The asymmetry is deliberate and must survive. A met period's
        verdict cannot change, so it earns now — that is what makes the
        receipt's level-up line possible. Only the *loss* waits."""
        today = date(2026, 9, 7)
        habit_id = _daily(conn, "Meditate", today)
        before = growth(conn, today, today, today)
        log_completion(conn, habit_id, today, today, source=Source.SCRIPT)
        assert growth(conn, today, today, today) > before
