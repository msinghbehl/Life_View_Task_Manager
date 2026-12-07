"""Ticket 170: a Goal changed, so the Check-in asks whether to re-shape.

Today is Mon 2026-12-07. Goals are created on 2026-10-01 unless a test says
otherwise, so only the event under test is inside the 14-day window.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest

from core.change_sets.approve import approve_change_set
from core.change_sets.store import ProposedLine, discard_change_set, propose_change_set
from core.goal_extensions import extend_goal
from core.goals import GoalKind, create_goal, mark_achieved, mark_missed
from core.sources import Source
from notifier_ops.answers import answer_checkin, parse_checkin_callback
from notifier_ops.checkin import build_checkin
from notifier_ops.messages import question_keyboard
from notifier_ops.reshape_candidates import reshape_candidates
from notifier_ops.sent import record_sent
from notifier_ops.stake import Candidate, Tier, rank_candidates

TODAY = date(2026, 12, 7)
PERSONAL = 5
LONG_AGO = "2026-10-01T18:00:00.000Z"
NAME = "Driver's licence"


def _goal(conn: sqlite3.Connection, name: str = NAME, created_at: str = LONG_AGO) -> int:
    goal_id = create_goal(conn, PERSONAL, name, GoalKind.DATED, target_date=date(2027, 3, 1))
    conn.execute("UPDATE goal SET created_at = ? WHERE id = ?", (created_at, goal_id))
    conn.commit()
    return goal_id


def _propose(conn: sqlite3.Connection, created_at: str, lines: list[ProposedLine] | None = None) -> int:
    lines = lines or [ProposedLine("task_create", {"area_id": PERSONAL, "body": "Book the test"},
                                   "you said so", "chat")]
    set_id = propose_change_set(conn, "re-shape", lines, TODAY)
    conn.execute("UPDATE change_set SET created_at = ? WHERE id = ?", (created_at, set_id))
    conn.commit()
    return set_id


def _questions(conn: sqlite3.Connection, today: date = TODAY) -> list[str]:
    return [c.question_text for c in reshape_candidates(conn, today)]


class TestEachEventAsks:
    def test_created(self, conn):
        _goal(conn, created_at="2026-12-05T18:00:00.000Z")
        assert _questions(conn) == [f'"{NAME}" was created — re-shape what served it?']

    def test_achieved(self, conn):
        mark_achieved(conn, _goal(conn), date(2026, 12, 6))
        assert _questions(conn) == [f'"{NAME}" was achieved — re-shape what served it?']

    def test_missed(self, conn):
        mark_missed(conn, _goal(conn), date(2026, 12, 6))
        assert _questions(conn) == [f'"{NAME}" was missed — re-shape what served it?']

    def test_each_extension_is_its_own_event(self, conn):
        goal_id = _goal(conn)
        extend_goal(conn, goal_id, date(2027, 4, 1), "the test date moved", TODAY)
        extend_goal(conn, goal_id, date(2027, 5, 1), "it moved again", TODAY)
        conn.execute("UPDATE goal_extension SET created_at = '2026-12-01T18:00:00.000Z' WHERE new_target_date = '2027-04-01'")
        conn.execute("UPDATE goal_extension SET created_at = '2026-12-04T18:00:00.000Z' WHERE new_target_date = '2027-05-01'")
        assert _questions(conn) == [
            f'"{NAME}" was extended to 2027-05-01 — re-shape what served it?',
            f'"{NAME}" was extended to 2027-04-01 — re-shape what served it?',
        ]

    def test_the_candidate_is_a_prevent_tier_goal_question_keyed_by_the_event_day(self, conn):
        goal_id = _goal(conn, created_at="2026-12-06T05:00:00.000Z")
        (candidate,) = reshape_candidates(conn, TODAY)
        assert (candidate.kind, candidate.tier, candidate.entity_table, candidate.entity_id) == (
            "reshape", Tier.PREVENT, "goal", goal_id)
        assert candidate.secondary_sort == (-1, date(2026, 12, 5).toordinal())
        assert (candidate.dedupe_kind, candidate.dedupe_entity_id, candidate.dedupe_period_start) == (
            "reshape", goal_id, "2026-12-05")


class TestWhatIsNotAsked:
    def test_an_event_before_the_latest_change_set_is_not_asked(self, conn):
        mark_achieved(conn, _goal(conn), date(2026, 12, 3))
        set_id = _propose(conn, "2026-12-04T18:00:00.000Z")
        discard_change_set(conn, set_id)
        assert _questions(conn) == []

    def test_an_event_after_the_latest_change_set_is_asked(self, conn):
        _propose(conn, "2026-12-02T18:00:00.000Z")
        mark_achieved(conn, _goal(conn), date(2026, 12, 3))
        assert len(_questions(conn)) == 1

    def test_a_goal_the_agent_created_is_not_asked_about_until_it_settles(self, conn):
        line = ProposedLine("goal_create", {"area_id": PERSONAL, "name": NAME, "kind": "dated",
                                            "target_date": "2027-03-01"}, "you said so", "chat")
        set_id = _propose(conn, "2026-12-01T18:00:00.000Z", [line])
        approve_change_set(conn, set_id, TODAY, Source.BOT)
        goal_id = conn.execute("SELECT id FROM goal WHERE name = ?", (NAME,)).fetchone()["id"]
        conn.execute("UPDATE goal SET created_at = '2026-12-02T18:00:00.000Z' WHERE id = ?", (goal_id,))
        conn.commit()
        assert _questions(conn) == []
        mark_achieved(conn, goal_id, date(2026, 12, 6))
        assert _questions(conn) == [f'"{NAME}" was achieved — re-shape what served it?']

    def test_an_event_older_than_14_days_is_not_asked(self, conn):
        mark_achieved(conn, _goal(conn), TODAY - timedelta(days=15))
        mark_missed(conn, _goal(conn, "Half marathon"), TODAY - timedelta(days=14))
        assert _questions(conn) == ['"Half marathon" was missed — re-shape what served it?']


class TestTheCheckIn:
    def test_a_sent_reshape_is_not_asked_again(self, conn):
        mark_achieved(conn, _goal(conn), date(2026, 12, 6))
        first = build_checkin(conn, TODAY)
        assert any("re-shape" in q.text for q in first.question_bubbles)
        again = build_checkin(conn, TODAY + timedelta(days=1))
        assert again is None or not any("re-shape" in q.text for q in again.question_bubbles)

    def test_the_keyboard_asks_or_defers(self, conn):
        keyboard = question_keyboard("reshape", "goal", 12, "2026-12-06")
        assert [b.callback_data for b in keyboard.buttons] == [
            "checkin:reshape:goal:12:2026-12-06:ask", "checkin:reshape:goal:12:2026-12-06:later"]

    def test_a_reshape_ranks_after_a_review_and_before_an_overdue_goal(self, conn):
        mark_achieved(conn, _goal(conn), date(2026, 12, 6))
        (reshape,) = reshape_candidates(conn, TODAY)

        def other(kind: str, tier: Tier, secondary: tuple[int, ...]) -> Candidate:
            return Candidate(kind, tier, "goal", 99, "x", kind, secondary, kind, 99, "2026-12-01")

        backfill = other("backfill_habit", Tier.REPAIR, (0,))
        review = other("review", Tier.PREVENT, (0, -date(2027, 6, 1).toordinal()))
        overdue = other("overdue_goal", Tier.EXIT, (1, 40))
        ranked = rank_candidates([overdue, reshape, review, backfill])
        assert [c.kind for c in ranked] == ["backfill_habit", "review", "reshape", "overdue_goal"]


def _row_counts(conn: sqlite3.Connection) -> dict[str, int]:
    tables = [r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {t: conn.execute(f'SELECT COUNT(*) AS n FROM "{t}"').fetchone()["n"] for t in tables}


class TestTheAnswersWriteNothing:
    @pytest.mark.parametrize(("argument", "reply"), [
        ("ask", f'Open your Life View agent and say: re-shape around "{NAME}".'),
        ("later", "OK — it stays in your Inbox for 14 days."),
    ])
    def test_each_answer_replies_and_writes_nothing(self, conn, argument, reply):
        goal_id = _goal(conn)
        before = _row_counts(conn)
        answer = parse_checkin_callback(f"checkin:reshape:goal:{goal_id}:2026-12-06:{argument}")
        assert answer_checkin(conn, answer, TODAY) == reply
        assert _row_counts(conn) == before


class TestTheInboxAndTheAgent:
    def test_the_inbox_lists_open_reshapes_even_once_pushed(self, conn, client_factory):
        goal_id = _goal(conn)
        mark_achieved(conn, goal_id, date(2026, 12, 6))
        record_sent(conn, "reshape", goal_id, "2026-12-06", "2026-12-07T08:00:00.000000Z")
        expected = [{"goal_id": goal_id, "goal_name": NAME, "event": "achieved", "event_date": "2026-12-06",
                     "question": f'"{NAME}" was achieved — re-shape what served it?'}]
        client = client_factory(TODAY)
        assert client.get("/change-sets/reshapes").json() == expected
        assert client.get("/change-sets/context").json()["reshapes"] == expected

    def test_a_later_change_set_closes_it_in_the_inbox(self, conn, client_factory):
        mark_achieved(conn, _goal(conn), date(2026, 12, 6))
        _propose(conn, "2026-12-06T20:00:00.000Z")
        assert client_factory(TODAY).get("/change-sets/reshapes").json() == []

    def test_the_agent_is_told_to_mention_them(self):
        instructions = (Path(__file__).parent.parent / "mcp_server" / "instructions.md").read_text()
        assert "reshapes" in instructions
