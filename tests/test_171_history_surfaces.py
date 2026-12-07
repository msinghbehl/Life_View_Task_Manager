"""Ticket 171 D4-D6: history lines are marked in the pending payload, counted
in the Telegram request, described by the kinds route, and the agent's
context carries the ids and records a history line names."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

from bot_ops.change_set_approval import send_requested_approvals
from core.allowances import AllowancePeriod, Direction, bound_versions_for, create_allowance
from core.change_sets.requests import request_approval
from core.change_sets.store import ProposedLine, propose_change_set, set_line_selected
from core.entries import create_entry
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit, schedule_versions_for
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 12, 6)
PERSONAL = 5
FITNESS = 1


def _habit(conn: sqlite3.Connection) -> int:
    return create_habit(conn, PERSONAL, "Stretch", ScheduleKind.WEEKDAY_SET, date(2026, 10, 1),
                        weekdays=list(range(7)))


def _history_set(conn: sqlite3.Connection, habit_id: int) -> int:
    lines = [
        ProposedLine("task_create", {"area_id": PERSONAL, "body": "Buy a mat"}, "you said", "chat"),
        ProposedLine("habit_backfill", {"habit_id": habit_id, "completed_on": "2026-12-01"},
                     "you said: I stretched on Tuesday", "chat"),
        ProposedLine("habit_backfill", {"habit_id": habit_id, "completed_on": "2026-12-02"},
                     "you said: and Wednesday", "chat"),
    ]
    return propose_change_set(conn, "Catch up", lines, TODAY)


def test_pending_marks_each_line_that_rewrites_history(client_factory, conn):
    _history_set(conn, _habit(conn))
    lines = client_factory(TODAY).get("/change-sets/pending").json()["lines"]
    assert [line["rewrites_history"] for line in lines] == [False, True, True]


def test_the_telegram_request_counts_selected_history_lines(conn):
    set_id = _history_set(conn, _habit(conn))
    set_line_selected(conn, set_id, 3, False)
    request_approval(conn, set_id)
    sent: list[str] = []
    send_requested_approvals(conn, lambda text, _: sent.append(text))
    assert sent == ["Catch up\n2 lines selected (1 rewrite history). ✅ approves exactly what the screen showed."]


def test_the_telegram_request_says_nothing_of_history_without_any(conn):
    set_id = propose_change_set(conn, "Tidy", [
        ProposedLine("task_create", {"area_id": PERSONAL, "body": "Buy a mat"}, "you said", "chat"),
    ], TODAY)
    request_approval(conn, set_id)
    sent: list[str] = []
    send_requested_approvals(conn, lambda text, _: sent.append(text))
    assert sent == ["Tidy\n1 line selected. ✅ approves exactly what the screen showed."]


def test_kinds_describes_the_history_fields(client_factory):
    kinds = client_factory(TODAY).get("/change-sets/kinds").json()
    entry = {f["name"]: f for f in kinds["entry_backfill"]["fields"]}
    assert entry["allowance_ids"] == {"name": "allowance_ids", "required": True, "reference": False,
                                      "type": "array", "items": "integer"}
    assert entry["note"]["required"] is False
    correct = {f["name"]: f for f in kinds["habit_correct"]["fields"]}
    assert correct["weekdays"]["type"] == "array" and correct["version_id"]["type"] == "integer"


def test_context_carries_versions_and_the_last_30_days_of_records(client_factory, conn):
    habit = _habit(conn)
    for day in (date(2026, 11, 5), date(2026, 11, 6), date(2026, 12, 4)):
        log_completion(conn, habit, day, day, source=Source.BOT)
    calories = create_allowance(conn, FITNESS, "Calories", Direction.CAP, AllowancePeriod.DAY,
                                Unit.CALORIES, 2400, date(2026, 10, 1))
    old = create_entry(conn, 900, Unit.CALORIES, date(2026, 11, 5), [calories], TODAY, source=Source.BOT)
    recent = create_entry(conn, 1800, Unit.CALORIES, date(2026, 12, 3), [calories], TODAY, source=Source.BOT)
    context = client_factory(TODAY).get("/change-sets/context").json()

    stretch = next(h for h in context["habits"] if h["id"] == habit)
    version = schedule_versions_for(conn, habit)[0]
    assert stretch["versions"] == [{"id": version["id"], "kind": "weekday_set", "weekdays": list(range(7)),
                                    "n_per_week": None, "effective_from": "2026-10-01"}]
    completions = conn.execute(
        "SELECT id, completed_on FROM habit_completion WHERE completed_on >= ? ORDER BY completed_on",
        ((TODAY - timedelta(days=30)).isoformat(),),
    ).fetchall()
    assert stretch["recent_completions"] == [{"id": r["id"], "date": r["completed_on"]} for r in completions]
    assert [c["date"] for c in stretch["recent_completions"]] == ["2026-11-06", "2026-12-04"]

    cap = next(a for a in context["allowances"] if a["id"] == calories)
    bound = bound_versions_for(conn, calories)[0]
    assert cap["versions"] == [{"id": bound["id"], "amount": 2400, "effective_from": "2026-10-01"}]
    assert cap["recent_entries"] == [{"id": recent, "date": "2026-12-03", "amount": 1800}]
    assert old not in [e["id"] for e in cap["recent_entries"]]


def test_the_agent_is_told_history_lines_need_the_users_word():
    text = " ".join((Path(__file__).parent.parent / "mcp_server" / "instructions.md").read_text().split())
    assert "point out a record that looks wrong, but only as a question" in text
    assert 'only after the user says what really happened, quoting them, with reason_source "chat"' in text
