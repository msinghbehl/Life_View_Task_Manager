"""Ticket 166: a Change set is refused whole, never writes live before
approval, holds one pending set at a time, re-checks its impacts at approval,
and reports a partial apply instead of hiding it."""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import date

import pytest

import core.allowances
from core.change_sets.approve import (
    Applied, ImpactsChanged, PartiallyApplied, Refused, approve_change_set,
)
from core.change_sets.lines import LineKind, ReasonSource
from core.change_sets.store import (
    ChangeSetRefused, ProposedLine, discard_change_set, get_change_set,
    pending_change_set, propose_change_set, set_line_selected,
)
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source

TODAY = date(2026, 12, 6)
PERSONAL = 5
CHANGE_SET_TABLES = {"change_set", "change_set_line"}


def _line(kind: str, payload: dict, reason: str = "you said so", source: str = "chat") -> ProposedLine:
    return ProposedLine(kind, payload, reason, source)


def _habit(conn: sqlite3.Connection, weekdays=(0, 2, 4)) -> int:
    return create_habit(conn, PERSONAL, "Driving practice", ScheduleKind.WEEKDAY_SET,
                        date(2026, 11, 1), weekdays=weekdays)


HABIT_CREATE = _line("habit_create", {
    "area_id": PERSONAL, "name": "Evening walk", "schedule_kind": "weekday_set", "weekdays": [1, 3],
})
TASK_CREATE = _line("task_create", {"area_id": PERSONAL, "body": "Book driving test"})
ALLOWANCE_CREATE = _line("allowance_create", {
    "area_id": 1, "name": "Calories", "direction": "cap", "period": "day",
    "unit": "CALORIES", "bound_amount": 2400,
})


def _checksum(conn: sqlite3.Connection) -> str:
    digest = hashlib.sha256()
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    )]
    for table in tables:
        if table in CHANGE_SET_TABLES:
            continue
        rows = sorted(repr(tuple(r)) for r in conn.execute(f"SELECT * FROM {table}"))
        digest.update(f"{table}:{rows}".encode())
    return digest.hexdigest()


def _count_sets(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM change_set").fetchone()[0]


def _task_exists(conn: sqlite3.Connection) -> bool:
    return conn.execute(
        "SELECT COUNT(*) FROM item WHERE body = 'Book driving test'"
    ).fetchone()[0] == 1


def test_propose_never_writes_live(conn):
    habit_id = _habit(conn)
    lines = [HABIT_CREATE, _line("habit_archive", {"habit_id": habit_id}), TASK_CREATE]
    before_sum, before_changes = _checksum(conn), conn.total_changes
    propose_change_set(conn, "re-shape", lines, TODAY)
    assert _checksum(conn) == before_sum
    assert conn.total_changes - before_changes == 1 + len(lines), "only the set and its lines"
    assert conn.execute("SELECT deleted_at FROM habit WHERE id = ?", (habit_id,)).fetchone()[0] is None


def test_a_schedule_kind_switch_refuses_the_whole_set(conn):
    habit_id = _habit(conn)
    lines = [HABIT_CREATE, TASK_CREATE, _line("habit_supersede", {"habit_id": habit_id, "n_per_week": 3})]
    with pytest.raises(ChangeSetRefused) as refused:
        propose_change_set(conn, "re-shape", lines, TODAY)
    assert refused.value.position == 3
    assert "refused" in refused.value.message
    assert _count_sets(conn) == 0
    assert not _task_exists(conn)


@pytest.mark.parametrize("bad, field", [
    (_line("habit_teleport", {}), "habit_teleport"),
    (_line("task_create", {"area_id": PERSONAL}), "body"),
    (_line("task_create", {"area_id": PERSONAL, "body": "x", "colour": "red"}), "colour"),
    (_line("task_create", {"area_id": "five", "body": "x"}), "area_id"),
    (_line("task_create", {"area_id": PERSONAL, "body": "x"}, reason="  "), "reason"),
    (_line("task_create", {"area_id": PERSONAL, "body": "x"}, source="vibes"), "reason_source"),
    (_line("goal_link", {"goal_id": {"line": 3}, "entity_kind": "habit", "entity_id": 1}), "line 3"),
    (_line("goal_link", {"goal_id": {"line": 1}, "entity_kind": "habit", "entity_id": 1}), "line 1"),
])
def test_a_bad_second_line_refuses_the_whole_set(conn, bad, field):
    with pytest.raises(ChangeSetRefused) as refused:
        propose_change_set(conn, "re-shape", [TASK_CREATE, bad, HABIT_CREATE], TODAY)
    assert refused.value.position == 2
    assert field in refused.value.message
    assert _count_sets(conn) == 0


def test_an_empty_set_is_refused(conn):
    with pytest.raises(ChangeSetRefused):
        propose_change_set(conn, "nothing", [], TODAY)
    assert _count_sets(conn) == 0


def _goal_habit_link() -> list[ProposedLine]:
    return [
        _line("goal_create", {"area_id": PERSONAL, "name": "Driver's licence", "kind": "open_ended"}),
        _line("habit_create", {"area_id": PERSONAL, "name": "Driving practice",
                               "schedule_kind": "weekday_set", "weekdays": [5]}),
        _line("goal_link", {"goal_id": {"line": 1}, "entity_kind": "habit", "entity_id": {"line": 2}}),
    ]


def test_references_apply_with_the_created_ids(conn):
    set_id = propose_change_set(conn, "learn to drive", _goal_habit_link(), TODAY)
    assert get_change_set(conn, set_id).lines[2].shown_impact == (
        '"Driving practice" now serves "Driver\'s licence".'
    )
    assert approve_change_set(conn, set_id, TODAY, Source.BOT) == Applied((1, 2, 3))
    lines = get_change_set(conn, set_id).lines
    link = conn.execute("SELECT * FROM goal_link_live").fetchone()
    assert (link["goal_id"], link["entity_id"]) == (lines[0].applied_entity_id, lines[1].applied_entity_id)
    assert conn.execute("SELECT name FROM goal WHERE id = ?", (link["goal_id"],)).fetchone()[0] == "Driver's licence"


def test_deselecting_a_referenced_line_refuses_approval(conn):
    set_id = propose_change_set(conn, "learn to drive", _goal_habit_link(), TODAY)
    set_line_selected(conn, set_id, 1, False)
    result = approve_change_set(conn, set_id, TODAY, Source.BOT)
    assert isinstance(result, Refused) and result.position == 3
    assert "line 3" in result.message and "line 1" in result.message
    assert get_change_set(conn, set_id).status == "pending"
    assert conn.execute("SELECT COUNT(*) FROM habit").fetchone()[0] == 0


def test_a_second_propose_supersedes_the_first(conn):
    first = propose_change_set(conn, "first", [TASK_CREATE], TODAY)
    second = propose_change_set(conn, "second", [HABIT_CREATE], TODAY)
    old = get_change_set(conn, first)
    assert (old.status, old.decided_at is not None) == ("superseded", True)
    assert pending_change_set(conn).id == second


def test_the_database_holds_one_pending(conn):
    propose_change_set(conn, "first", [TASK_CREATE], TODAY)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO change_set (summary, status) VALUES ('raw', 'pending')")


def test_a_moved_impact_is_shown_again_before_anything_applies(conn):
    habit_id = _habit(conn, weekdays=range(7))
    for day in (date(2026, 12, 3), date(2026, 12, 4), date(2026, 12, 5)):
        log_completion(conn, habit_id, day, TODAY, source=Source.WEB)
    set_id = propose_change_set(conn, "drop it", [_line("habit_archive", {"habit_id": habit_id})], TODAY)
    assert get_change_set(conn, set_id).lines[0].shown_impact.startswith("Ends a 3-day streak")

    log_completion(conn, habit_id, TODAY, TODAY, source=Source.WEB)
    assert approve_change_set(conn, set_id, TODAY, Source.BOT) == ImpactsChanged((1,))
    assert conn.execute("SELECT deleted_at FROM habit WHERE id = ?", (habit_id,)).fetchone()[0] is None
    assert get_change_set(conn, set_id).lines[0].shown_impact == "Ends a 4-day streak; Best 4 unchanged."

    assert approve_change_set(conn, set_id, TODAY, Source.BOT) == Applied((1,))
    assert conn.execute("SELECT deleted_at FROM habit WHERE id = ?", (habit_id,)).fetchone()[0]


def test_a_writer_failing_mid_apply_is_reported_as_partial(conn, monkeypatch):
    real = core.allowances.create_allowance

    def fails_on_live(c, *args, **kwargs):
        if c is conn:
            raise RuntimeError("disk on fire")
        return real(c, *args, **kwargs)

    set_id = propose_change_set(conn, "three", [HABIT_CREATE, ALLOWANCE_CREATE, TASK_CREATE], TODAY)
    monkeypatch.setattr(core.allowances, "create_allowance", fails_on_live)
    result = approve_change_set(conn, set_id, TODAY, Source.BOT)
    assert isinstance(result, PartiallyApplied)
    assert (result.applied_positions, result.failed_position) == ((1,), 2)
    assert "disk on fire" in result.message
    stored = get_change_set(conn, set_id)
    assert stored.status == "partial"
    assert stored.lines[0].applied_entity_id is not None and stored.lines[1].applied_entity_id is None
    assert conn.execute("SELECT COUNT(*) FROM habit WHERE name = 'Evening walk'").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM allowance").fetchone()[0] == 0
    assert not _task_exists(conn)


def test_a_deselected_line_is_not_applied(conn):
    set_id = propose_change_set(conn, "two", [HABIT_CREATE, TASK_CREATE], TODAY)
    set_line_selected(conn, set_id, 2, False)
    assert approve_change_set(conn, set_id, TODAY, Source.BOT) == Applied((1,))
    assert not _task_exists(conn)
    assert get_change_set(conn, set_id).lines[1].applied_at is None


def test_get_change_set_reads_back_the_lines(conn):
    set_id = propose_change_set(conn, "two", [HABIT_CREATE, _line(
        "task_create", {"area_id": PERSONAL, "body": "Book driving test"}, "from the log", "log",
    )], TODAY)
    stored = get_change_set(conn, set_id)
    assert (stored.summary, stored.status) == ("two", "pending")
    task = stored.lines[1]
    assert (task.position, task.kind, task.payload.body) == (2, LineKind.TASK_CREATE, "Book driving test")
    assert (task.reason, task.reason_source, task.selected) == ("from the log", ReasonSource.LOG, True)
    assert task.shown_impact == 'New Task "Book driving test" in Personal.'


def test_discard_ends_a_pending_set(conn):
    set_id = propose_change_set(conn, "one", [TASK_CREATE], TODAY)
    discard_change_set(conn, set_id)
    assert get_change_set(conn, set_id).status == "discarded"
    assert pending_change_set(conn) is None


@pytest.mark.parametrize("end", ["discard", "apply"])
def test_only_a_pending_set_can_change(conn, end):
    set_id = propose_change_set(conn, "one", [TASK_CREATE], TODAY)
    if end == "discard":
        discard_change_set(conn, set_id)
    else:
        approve_change_set(conn, set_id, TODAY, Source.BOT)
    with pytest.raises(ValueError):
        set_line_selected(conn, set_id, 1, False)
    with pytest.raises(ValueError):
        discard_change_set(conn, set_id)
    with pytest.raises(ValueError):
        approve_change_set(conn, set_id, TODAY, Source.BOT)
