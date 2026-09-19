"""Motivation rotation -- derived history first, then unseen, then LRU;
no `seen` flag anywhere; 30+ rotations never need a reset."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.motivation import add_quote
from notifier_ops.motivation_rotation import pick_and_record_quote
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


class TestDerivedHistoryFirst:
    def test_a_current_all_time_high_streak_wins_over_the_quote_library(self, conn: sqlite3.Connection):
        add_quote(conn, "You can do it.")
        habit_id = create_habit(
            conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, date(2026, 8, 1),
            weekdays=frozenset(range(7)),
        )
        log_completion(conn, habit_id, date(2026, 8, 1), date(2026, 8, 2), source=Source.SCRIPT)

        line = pick_and_record_quote(conn, "checkin", date(2026, 8, 2))
        assert line is not None
        assert "Gym" in line
        assert "best ever" in line

    def test_no_derived_history_falls_back_to_the_quote_library(self, conn: sqlite3.Connection):
        add_quote(conn, "You can do it.")
        line = pick_and_record_quote(conn, "checkin", date(2026, 8, 2))
        assert line is not None
        assert "You can do it." in line

    def test_empty_everything_returns_none(self, conn: sqlite3.Connection):
        assert pick_and_record_quote(conn, "checkin", date(2026, 8, 2)) is None


class TestRotationNoSeenFlag:
    def test_no_seen_or_shown_boolean_column_exists_on_motivation(self, conn: sqlite3.Connection):
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(motivation)").fetchall()}
        assert not any("seen" in c.lower() or "shown" in c.lower() for c in columns)

    def test_unseen_quotes_are_picked_before_any_previously_shown_one(self, conn: sqlite3.Connection):
        add_quote(conn, "Quote A")
        line = pick_and_record_quote(conn, "checkin", date(2026, 8, 1))
        assert line is not None and "Quote A" in line

        add_quote(conn, "Quote B")
        line = pick_and_record_quote(conn, "checkin", date(2026, 8, 2))
        assert line is not None and "Quote B" in line  # unseen beats the already-shown A

    def test_thirty_rotations_over_a_pool_of_five_never_need_a_reset(self, conn: sqlite3.Connection):
        for i in range(5):
            add_quote(conn, f"Quote {i}")

        seen_each_round: list[str] = []
        today = date(2026, 8, 1)
        for _ in range(30):
            line = pick_and_record_quote(conn, "checkin", today)
            assert line is not None  # no reset call anywhere, and it never runs dry
            seen_each_round.append(line)
            today += timedelta(days=1)

        # Every one of the 5 quotes was shown at least once across 30 rounds.
        assert all(any(f"Quote {i}" in line for line in seen_each_round) for i in range(5))

    def test_rotation_cycles_rather_than_repeating_the_same_item(self, conn: sqlite3.Connection):
        for i in range(3):
            add_quote(conn, f"Quote {i}")

        today = date(2026, 8, 1)
        picks = []
        for _ in range(6):
            line = pick_and_record_quote(conn, "checkin", today)
            picks.append(line)
            today += timedelta(days=1)

        # The first 3 picks are the 3 distinct unseen quotes, in some order.
        assert len({p for p in picks[:3]}) == 3
