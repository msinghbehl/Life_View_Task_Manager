"""Ticket 167 D1-D3: an approval request carries a fingerprint of exactly what
the review screen showed, and a ✅ approves only while that still holds."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from datetime import date

import pytest

import core.change_sets.approve as approve_module
from core.change_sets.approve import PartiallyApplied
from core.change_sets.requests import (
    answer_request, mark_sent, request_approval, selection_fingerprint, unsent_requests,
)
from core.change_sets.store import (
    ProposedLine, get_change_set, propose_change_set, set_line_selected,
)
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source

TODAY = date(2026, 12, 6)
PERSONAL = 5


def _line(kind: str, payload: dict) -> ProposedLine:
    return ProposedLine(kind, payload, "you said so", "chat")


TASK_A = _line("task_create", {"area_id": PERSONAL, "body": "Book driving test"})
TASK_B = _line("task_create", {"area_id": PERSONAL, "body": "Renew licence"})


def _tasks(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT body FROM item WHERE deleted_at IS NULL")}


def _status(conn: sqlite3.Connection, set_id: int) -> str:
    return conn.execute("SELECT status FROM change_set WHERE id = ?", (set_id,)).fetchone()[0]


def _answered_at(conn: sqlite3.Connection, request_id: int) -> str | None:
    return conn.execute(
        "SELECT answered_at FROM change_set_approval_request WHERE id = ?", (request_id,)
    ).fetchone()[0]


@pytest.fixture
def two_tasks(conn: sqlite3.Connection) -> int:
    return propose_change_set(conn, "two tasks", [TASK_A, TASK_B], TODAY)


def _archive_set(conn: sqlite3.Connection) -> tuple[int, int]:
    habit_id = create_habit(conn, PERSONAL, "Driving practice", ScheduleKind.WEEKDAY_SET,
                            date(2026, 11, 1), weekdays=list(range(7)))
    for day in (3, 4, 5):
        log_completion(conn, habit_id, date(2026, 12, day), TODAY, source=Source.WEB)
    set_id = propose_change_set(conn, "archive", [_line("habit_archive", {"habit_id": habit_id})], TODAY)
    return set_id, habit_id


def test_fingerprint_changes_on_deselect(conn, two_tasks):
    before = selection_fingerprint(get_change_set(conn, two_tasks))
    set_line_selected(conn, two_tasks, 2, False)
    after = selection_fingerprint(get_change_set(conn, two_tasks))
    assert before != after
    set_line_selected(conn, two_tasks, 2, True)
    assert selection_fingerprint(get_change_set(conn, two_tasks)) == before


def test_fingerprint_changes_when_an_impact_moves(conn):
    set_id, habit_id = _archive_set(conn)
    before = selection_fingerprint(get_change_set(conn, set_id))
    conn.execute("UPDATE change_set_line SET shown_impact = 'moved' WHERE change_set_id = ?", (set_id,))
    conn.commit()
    assert selection_fingerprint(get_change_set(conn, set_id)) != before


def test_request_stores_the_current_fingerprint_and_is_unsent(conn, two_tasks):
    request_id = request_approval(conn, two_tasks)
    row = conn.execute("SELECT * FROM change_set_approval_request WHERE id = ?", (request_id,)).fetchone()
    assert row["fingerprint"] == selection_fingerprint(get_change_set(conn, two_tasks))
    assert [r.id for r in unsent_requests(conn)] == [request_id]
    mark_sent(conn, request_id)
    assert unsent_requests(conn) == []


def test_request_needs_a_pending_set_with_a_selection(conn, two_tasks):
    set_line_selected(conn, two_tasks, 1, False)
    set_line_selected(conn, two_tasks, 2, False)
    with pytest.raises(ValueError, match="no line is selected"):
        request_approval(conn, two_tasks)
    set_line_selected(conn, two_tasks, 1, True)
    answer_request(conn, request_approval(conn, two_tasks), "discard", TODAY)
    with pytest.raises(ValueError, match="not pending"):
        request_approval(conn, two_tasks)


def test_approve_applies_exactly_the_selection(conn, two_tasks):
    set_line_selected(conn, two_tasks, 2, False)
    request_id = request_approval(conn, two_tasks)
    assert answer_request(conn, request_id, "approve", TODAY) == "Applied 1 line."
    assert "Book driving test" in _tasks(conn) and "Renew licence" not in _tasks(conn)
    assert _status(conn, two_tasks) == "applied"
    assert _answered_at(conn, request_id) is not None


def test_approve_pluralises(conn, two_tasks):
    assert answer_request(conn, request_approval(conn, two_tasks), "approve", TODAY) == "Applied 2 lines."


def test_stale_fingerprint_writes_nothing(conn, two_tasks):
    request_id = request_approval(conn, two_tasks)
    set_line_selected(conn, two_tasks, 2, False)
    changes = conn.total_changes
    reply = answer_request(conn, request_id, "approve", TODAY)
    assert reply == "Changed since you sent it — send it again from the review screen."
    assert conn.total_changes == changes
    assert _tasks(conn) == set() and _status(conn, two_tasks) == "pending"
    assert _answered_at(conn, request_id) is None


def test_impacts_moved_since_review(conn):
    set_id, habit_id = _archive_set(conn)
    request_id = request_approval(conn, set_id)
    log_completion(conn, habit_id, TODAY, TODAY, source=Source.WEB)
    reply = answer_request(conn, request_id, "approve", TODAY)
    assert reply == "Impacts moved since you reviewed — review again on the screen."
    assert conn.execute("SELECT deleted_at FROM habit WHERE id = ?", (habit_id,)).fetchone()[0] is None
    assert _status(conn, set_id) == "pending"


def test_refused_names_the_line(conn):
    habit_id = create_habit(conn, PERSONAL, "Driving practice", ScheduleKind.WEEKDAY_SET,
                            date(2026, 11, 1), weekdays=[0, 2])
    set_id = propose_change_set(conn, "archive", [_line("habit_archive", {"habit_id": habit_id})], TODAY)
    request_id = request_approval(conn, set_id)
    conn.execute("UPDATE habit SET deleted_at = '2026-12-01' WHERE id = ?", (habit_id,))
    conn.commit()
    reply = answer_request(conn, request_id, "approve", TODAY)
    assert reply.startswith("Refused: line 1 — ")
    assert _status(conn, set_id) == "pending"


def test_partial_is_reported(conn, two_tasks, monkeypatch):
    real = approve_module._apply_live

    def _fail_second(conn, set_id, selected, today, source):  # type: ignore[no-untyped-def]
        result = real(conn, set_id, selected[:1], today, source)
        return PartiallyApplied(result.positions, 2, "disk on fire")

    monkeypatch.setattr(approve_module, "_apply_live", _fail_second)
    reply = answer_request(conn, request_approval(conn, two_tasks), "approve", TODAY)
    assert reply == "⚠️ Applied lines 1; line 2 failed: disk on fire. The rest were not applied."


def test_already_answered(conn, two_tasks):
    request_id = request_approval(conn, two_tasks)
    answer_request(conn, request_id, "approve", TODAY)
    assert answer_request(conn, request_id, "approve", TODAY) == "Already answered."


def test_set_no_longer_pending(conn, two_tasks):
    first = request_approval(conn, two_tasks)
    second = request_approval(conn, two_tasks)
    answer_request(conn, first, "approve", TODAY)
    assert answer_request(conn, second, "approve", TODAY) == "That Change set is no longer pending."


def test_discard(conn, two_tasks):
    request_id = request_approval(conn, two_tasks)
    assert answer_request(conn, request_id, "discard", TODAY) == "Discarded. Nothing was applied."
    assert _status(conn, two_tasks) == "discarded" and _tasks(conn) == set()
    assert _answered_at(conn, request_id) is not None


def test_unknown_request_and_action(conn, two_tasks):
    assert answer_request(conn, 999, "approve", TODAY) == "That approval request no longer exists."
    with pytest.raises(ValueError, match="action"):
        answer_request(conn, request_approval(conn, two_tasks), "apply", TODAY)


def test_the_script_proposes_and_answers(db_path, conn):
    import subprocess
    import sys

    script = Path(__file__).resolve().parent.parent / "scripts" / "change_sets.py"
    spec = '{"summary": "s", "lines": [{"kind": "task_create", "payload": {"area_id": 5, "body": "Book driving test"}, "reason": "r", "reason_source": "chat"}]}'
    run = lambda *a: subprocess.run([sys.executable, str(script), "--db", str(db_path), *a],  # noqa: E731
                                    capture_output=True, text=True, check=True).stdout
    assert "proposed Change set #1" in run("propose", spec)
    request_id = request_approval(conn, 1)
    assert "Applied 1 line." in run("answer", str(request_id), "approve")
    assert _tasks(conn) == {"Book driving test"}
