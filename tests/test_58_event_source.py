"""Ticket 58: every event row records which surface wrote it.

⚠️ **These tests deliberately do not hand `source` in.** CONTEXT.md names
that exact trap: ticket 33's `from_voice` suite stayed green while the
wiring was mutated, because every test supplied the flag by hand instead
of exercising the path that sets it. So every wiring test here drives a
real entry point -- a FastAPI route, `handle_inbound_text`, a `scripts/`
command -- and reads `source` back out of the row.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from bot_ops.dispatch import handle_inbound_text
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.goals import GoalKind, MeasureKind, create_goal
from core.habits import ScheduleKind, create_habit
from core.items import Kind, create_item
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 9, 5)

EVENT_TABLES = ("habit_completion", "entry", "goal_reading", "item", "day_freeze")


class _Model:
    """A stand-in classifier: returns canned JSON, never touches the network."""

    def __init__(self, *responses: str):
        self._responses = list(responses)

    def __call__(self, prompt: str) -> str:
        return self._responses.pop(0)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _source_of(conn: sqlite3.Connection, table: str, row_id: int) -> str | None:
    row = conn.execute(f"SELECT source FROM {table} WHERE id = ?", (row_id,)).fetchone()
    return row["source"]


def _only_source(conn: sqlite3.Connection, table: str) -> str | None:
    rows = conn.execute(f"SELECT source FROM {table}").fetchall()
    assert len(rows) == 1, f"expected exactly one {table} row, got {len(rows)}"
    return rows[0]["source"]


# --------------------------------------------------------------------------
# The column itself
# --------------------------------------------------------------------------
class TestSchema:
    @pytest.mark.parametrize("table", EVENT_TABLES)
    def test_every_event_table_carries_source(self, conn: sqlite3.Connection, table: str):
        cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        assert "source" in cols

    @pytest.mark.parametrize("table", EVENT_TABLES)
    def test_off_list_value_is_refused_at_the_boundary(
        self, conn: sqlite3.Connection, table: str
    ):
        """CONTEXT.md: never write an off-list value to storage. `notifier`
        is the specific value the ticket's first draft proposed and this
        implementation deliberately does not have."""
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(f"INSERT INTO {table} (source) VALUES ('notifier')")

    def test_a_pre_migration_row_reads_null_rather_than_a_guess(
        self, conn: sqlite3.Connection
    ):
        """Rows written before 0023 carry NULL. That is honest -- we do not
        know where they came from -- and a backfilled default would assert
        provenance that was never recorded."""
        conn.execute(
            "INSERT INTO day_freeze (day, reason) VALUES (?, NULL)", ("2026-09-09",)
        )
        assert _only_source(conn, "day_freeze") is None

    def test_the_enum_has_exactly_three_members(self):
        assert [s.value for s in Source] == ["bot", "web", "script"]


# --------------------------------------------------------------------------
# The guard: a new call site cannot silently write NULL
# --------------------------------------------------------------------------
class TestSourceIsRequired:
    """`source` is keyword-only and has no default, so a call site that
    forgets it fails loudly at the call rather than quietly writing NULL."""

    def test_create_item_refuses_to_be_called_without_a_source(
        self, conn: sqlite3.Connection
    ):
        with pytest.raises(TypeError):
            create_item(conn, Kind.TASK, "no source given", _area_id(conn))  # type: ignore[call-arg]

    def test_create_entry_refuses_to_be_called_without_a_source(
        self, conn: sqlite3.Connection
    ):
        from core.entries import create_entry

        allowance_id = create_allowance(
            conn, _area_id(conn), "Snacks", Direction.CAP,
            AllowancePeriod.WEEK, Unit.CALORIES, 5000, TODAY,
        )
        with pytest.raises(TypeError):
            create_entry(  # type: ignore[call-arg]
                conn, 100, Unit.CALORIES, TODAY, [allowance_id], TODAY
            )


# --------------------------------------------------------------------------
# Wiring: the web surface
# --------------------------------------------------------------------------
class TestWebWritesWeb:
    def test_post_entries_records_web(self, conn: sqlite3.Connection, client_factory):
        allowance_id = create_allowance(
            conn, _area_id(conn), "Takeout", Direction.CAP,
            AllowancePeriod.WEEK, Unit.USD, 5000, TODAY,
        )
        client: TestClient = client_factory(today=TODAY)
        response = client.post(
            "/entries",
            json={
                "allowance_ids": [allowance_id],
                "amount": "12.50",
                "occurred_on": TODAY.isoformat(),
            },
        )
        assert response.status_code == 201
        assert _source_of(conn, "entry", response.json()["id"]) == "web"

    def test_post_entities_task_records_web(self, conn: sqlite3.Connection, client_factory):
        client: TestClient = client_factory(today=TODAY)
        response = client.post(
            "/entities",
            json={"kind": "task", "name": "file taxes", "area_id": _area_id(conn)},
        )
        assert response.status_code == 201
        assert _source_of(conn, "item", response.json()["id"]) == "web"

    def test_freezing_a_day_from_the_web_records_web(
        self, conn: sqlite3.Connection, client_factory
    ):
        client: TestClient = client_factory(today=TODAY)
        response = client.post(f"/days/{TODAY.isoformat()}/freeze", json={"reason": "flying"})
        assert response.status_code == 201
        assert _only_source(conn, "day_freeze") == "web"

    def test_habit_backfill_records_web(self, conn: sqlite3.Connection, client_factory):
        habit_id = create_habit(
            conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=3
        )
        client: TestClient = client_factory(today=TODAY)
        response = client.post(
            f"/habits/{habit_id}/completions",
            json={"occurred_on": TODAY.isoformat()},
        )
        assert response.status_code == 201
        assert _only_source(conn, "habit_completion") == "web"

    def test_sorting_the_inbox_by_hand_records_web_not_bot(
        self, conn: sqlite3.Connection, client_factory
    ):
        """⚠️ The *words* came from Telegram, but the row is the web UI's
        write. `source` answers who wrote the row, so this is `web`."""
        held = handle_inbound_text(conn, "some gibberish", TODAY, _Model("junk", "junk"))
        assert held.unclassified_id is not None

        client: TestClient = client_factory(today=TODAY)
        response = client.post(
            f"/unclassified/{held.unclassified_id}/keep",
            json={"kind": "Note", "body": "some gibberish", "area_id": _area_id(conn)},
        )
        assert response.status_code == 200
        assert _source_of(conn, "item", response.json()["item_id"]) == "web"


# --------------------------------------------------------------------------
# Wiring: the bot surface
# --------------------------------------------------------------------------
class TestBotWritesBot:
    def test_a_captured_item_records_bot(self, conn: sqlite3.Connection):
        model = _Model(json.dumps({"operations": [
            {"type": "item", "item_kind": "Task", "body": "call the dentist",
             "area_id": _area_id(conn)},
        ]}))
        handle_inbound_text(conn, "call the dentist", TODAY, model)
        assert _only_source(conn, "item") == "bot"

    def test_a_captured_entry_records_bot(self, conn: sqlite3.Connection):
        allowance_id = create_allowance(
            conn, _area_id(conn), "Takeout", Direction.CAP,
            AllowancePeriod.WEEK, Unit.USD, 5000, TODAY,
        )
        model = _Model(json.dumps({"operations": [
            {"type": "entry", "amount": "12.00", "unit": "USD",
             "occurred_on": TODAY.isoformat(), "allowance_ids": [allowance_id]},
        ]}))
        handle_inbound_text(conn, "$12 on dinner", TODAY, model)
        assert _only_source(conn, "entry") == "bot"

    def test_a_ticked_habit_records_bot(self, conn: sqlite3.Connection):
        habit_id = create_habit(
            conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=3
        )
        model = _Model(json.dumps({"operations": [
            {"type": "completion", "habit_id": habit_id, "habit_name": "Gym",
             "completed_on": TODAY.isoformat()},
        ]}))
        handle_inbound_text(conn, "went to the gym", TODAY, model)
        assert _only_source(conn, "habit_completion") == "bot"

    def test_a_goal_reading_records_bot(self, conn: sqlite3.Connection):
        goal_id = create_goal(
            conn, _area_id(conn), "Cut to 180", GoalKind.DATED,
            target_date=date(2026, 12, 31), unit=Unit.POUNDS,
            measure_kind=MeasureKind.LEVEL, start_value=2000, target_value=1800,
        )
        model = _Model(json.dumps({"operations": [
            {"type": "reading", "goal_id": goal_id, "goal_name": "Cut to 180",
             "amount": "195.0", "occurred_on": TODAY.isoformat()},
        ]}))
        handle_inbound_text(conn, "weighed 195 today", TODAY, model)
        assert _only_source(conn, "goal_reading") == "bot"

    def test_freezing_a_day_from_telegram_records_bot(self, conn: sqlite3.Connection):
        """⚠️ A freeze is confirmation-gated (LVTM-0029), so the write
        happens on the ✅, not on the message. This drives both halves --
        the point is that the *confirmed* path sets `source` too, which a
        test that only drove typed capture would never notice."""
        from bot_ops.execute import confirm_operation

        model = _Model(json.dumps({"operations": [
            {"type": "freeze", "day": TODAY.isoformat(), "freeze": True, "reason": None},
        ]}))
        outcome = handle_inbound_text(conn, "freeze today", TODAY, model)
        assert outcome.result is not None
        pending = outcome.result.pending
        assert len(pending) == 1, "a freeze must arrive as a confirmation, not a write"

        confirm_operation(conn, pending[0].operation, TODAY)
        assert _only_source(conn, "day_freeze") == "bot"


# --------------------------------------------------------------------------
# Wiring: the script surface
# --------------------------------------------------------------------------
class TestScriptsWriteScript:
    def test_tasks_add_records_script(self, conn: sqlite3.Connection):
        from scripts.tasks import cmd_add

        cmd_add(conn, argparse.Namespace(
            body="reconcile the books", area="Fitness", due=None, kind="task",
        ))
        assert _only_source(conn, "item") == "script"

    def test_habits_done_records_script(self, conn: sqlite3.Connection):
        from scripts.habits import cmd_done

        habit_id = create_habit(
            conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=3
        )
        cmd_done(conn, argparse.Namespace(id=habit_id, on=None, date=TODAY.isoformat()))
        assert _only_source(conn, "habit_completion") == "script"


# --------------------------------------------------------------------------
# The invariant: nothing folds over source
# --------------------------------------------------------------------------
class TestNothingFoldsOverSource:
    """`source` is queryable metadata, never an input.

    ⚠️ This test is a tripwire, and a tripwire with nothing at stake is
    not coverage (CONTEXT.md). So it asserts up front that every figure it
    compares is actually non-trivial *before* rewriting the column --
    an earlier draft compared a Level that was 0 on both sides and a
    streak fold that a mutant could not reach, and passed while a fold
    genuinely did read `source`.
    """

    # Late enough that the n_per_week week (Sep 1-7) has closed, so the
    # XP high-water mark has actually moved and `level` is non-zero.
    FOLD_TODAY = date(2026, 9, 10)

    def _snapshot(self, conn: sqlite3.Connection, habit_id: int, allowance_id: int, goal_id: int):
        from core.allowance_log import remaining
        from core.day_freeze import is_frozen
        from core.economy.fold import growth
        from core.economy.level import level
        from core.entries import list_entries_on
        from core.goal_readings import current_value, progress
        from core.habit_log import current_streak
        from core.economy.heatmap import mark_for_day
        from core.items import count_unsorted_items, list_open_loop

        # ⚠️ `growth` is included because it is the live windowed XP fold.
        # `level` alone cannot catch a fold that starts reading `source`:
        # it is a *stored* high-water mark (LVTM-0027), so it does not
        # re-derive and would hold its value through the mutation.
        return (
            current_streak(conn, habit_id, self.FOLD_TODAY),
            level(conn, self.FOLD_TODAY),
            growth(conn, date(2026, 9, 1), self.FOLD_TODAY, self.FOLD_TODAY),
            remaining(conn, allowance_id, self.FOLD_TODAY),
            current_value(conn, goal_id, today=date(2026, 12, 9)),
            progress(conn, goal_id, today=date(2026, 12, 9)),
            is_frozen(conn, date(2026, 9, 12)),
            [mark_for_day(conn, date(2026, 9, 1) + timedelta(days=i)) for i in range(12)],
            # Listings, not folds -- but `source` must be invisible to
            # what the user sees, not merely to the derived numbers.
            len(list_entries_on(conn, date(2026, 9, 8))),
            len(list_open_loop(conn)),
            count_unsorted_items(conn),
        )

    def test_rewriting_every_source_moves_no_derived_figure(
        self, conn: sqlite3.Connection
    ):
        from core.day_freeze import freeze_day
        from core.entries import create_entry
        from core.goal_readings import add_reading
        from core.habit_log import log_completion
        from core.economy.heatmap import MarkState

        habit_id = create_habit(
            conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK,
            date(2026, 9, 1), n_per_week=3,
        )
        for day in (date(2026, 9, 1), date(2026, 9, 2), date(2026, 9, 3)):
            log_completion(conn, habit_id, day, self.FOLD_TODAY, source=Source.BOT)

        allowance_id = create_allowance(
            conn, _area_id(conn), "Takeout", Direction.CAP,
            AllowancePeriod.WEEK, Unit.USD, 5000, date(2026, 9, 1),
        )
        create_entry(
            conn, 1200, Unit.USD, date(2026, 9, 8), [allowance_id],
            self.FOLD_TODAY, source=Source.BOT,
        )

        # A measured Goal with a Reading, and a frozen day -- so the
        # `goal_reading` and `day_freeze` folds have stake too. Without
        # these, a fold reading `source` in either table went undetected.
        goal_id = create_goal(
            conn, _area_id(conn), "Cut to 180", GoalKind.DATED,
            target_date=date(2026, 12, 31), unit=Unit.POUNDS,
            measure_kind=MeasureKind.LEVEL, start_value=2000, target_value=1800,
        )
        add_reading(conn, goal_id, 1950, date(2026, 9, 4), self.FOLD_TODAY, source=Source.BOT)
        freeze_day(conn, date(2026, 9, 12), self.FOLD_TODAY, source=Source.BOT)

        # An Open Loop, so the `item_live` listing has stake too.
        create_item(conn, Kind.TASK, "ring the bank", _area_id(conn), source=Source.BOT)

        before = self._snapshot(conn, habit_id, allowance_id, goal_id)
        streak, lvl, grown, rem, current, pct, frozen, marks, n_entries, n_loop, n_unsorted = before
        assert streak > 0, "streak must be non-zero or nothing is at stake"
        assert lvl > 0, "Level must be non-zero or the XP axis has nothing at stake"
        assert grown > 0, "windowed XP must be non-zero or the live XP fold has no stake"
        assert rem != 5000, "Remaining must have moved or the Entry fold has nothing at stake"
        # ⚠️ The mark lands on the week-closing day, not on the days the
        # completions were logged -- a period is the unit of verdict
        # (LVTM-0022), so the range must span the boundary.
        assert MarkState.ALL_SATISFIED in marks, "the heatmap must carry a real mark"
        assert current == 1950, "the Reading fold must have moved or it has no stake"
        assert pct > 0, "Goal progress must be non-zero or it has no stake"
        assert frozen is True, "the freeze fold must be live or it has no stake"
        assert n_entries > 0, "the Entry listing must be non-empty or it has no stake"
        assert n_loop > 0, "the Open Loop listing must be non-empty or it has no stake"

        # Every row now claims a different surface wrote it.
        for table in EVENT_TABLES:
            conn.execute(f"UPDATE {table} SET source = 'script'")
        conn.commit()

        assert self._snapshot(conn, habit_id, allowance_id, goal_id) == before
