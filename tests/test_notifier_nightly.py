"""`run_nightly_checks` -- the full pipeline: mocked transport, mocked
LLM, idempotence across repeated ticks and across a skipped night."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime

from core.goals import GoalKind, create_goal
from notifier_ops.messages import Keyboard
from notifier_ops.nightly import run_nightly_checks


@dataclass
class FakeSender:
    sent: list[tuple[str, Keyboard | None, bool]] = field(default_factory=list)

    def send(self, text: str, *, keyboard: Keyboard | None, silent: bool) -> None:
        self.sent.append((text, keyboard, silent))


def _fake_model(prompt: str) -> str:
    return "A short note."


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


class TestIdempotence:
    def test_running_twice_in_the_same_minute_sends_each_push_once(self, conn: sqlite3.Connection):
        create_goal(conn, _area_id(conn), "Overdue Goal", GoalKind.DATED, target_date=date(2026, 7, 1))
        sender = FakeSender()
        now = datetime(2026, 8, 10, 8, 30)

        first = run_nightly_checks(conn, now, sender, _fake_model)
        assert first.checkin_sent is True
        first_count = len(sender.sent)
        assert first_count > 0

        second = run_nightly_checks(conn, now, sender, _fake_model)
        assert second.checkin_sent is False
        assert len(sender.sent) == first_count  # nothing new sent

    def test_skipping_a_night_leaves_no_residue_and_no_error(self, conn: sqlite3.Connection):
        create_goal(conn, _area_id(conn), "Overdue Goal", GoalKind.DATED, target_date=date(2026, 7, 1))
        sender = FakeSender()

        # The window is entirely missed on day 1 (checked at 2pm, long past).
        missed = run_nightly_checks(conn, datetime(2026, 8, 10, 14, 0), sender, _fake_model)
        assert missed.checkin_sent is False
        assert sender.sent == []

        # The next day, inside the window, it sends normally -- the
        # candidate simply reappears, free.
        next_day = run_nightly_checks(conn, datetime(2026, 8, 11, 8, 30), sender, _fake_model)
        assert next_day.checkin_sent is True
        assert len(sender.sent) > 0


class TestOutsideAnyWindowSendsNothing:
    def test_mid_afternoon_sends_nothing_at_all(self, conn: sqlite3.Connection):
        create_goal(conn, _area_id(conn), "Overdue Goal", GoalKind.DATED, target_date=date(2026, 7, 1))
        sender = FakeSender()
        result = run_nightly_checks(conn, datetime(2026, 8, 10, 14, 0), sender, _fake_model)
        assert result.checkin_sent is False
        assert result.last_call_sent is False
        assert result.reminders_sent == 0
        assert sender.sent == []
