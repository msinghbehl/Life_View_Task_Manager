"""Item capture, lifecycle, Promote and the Unsorted queue (ticket 23)."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.areas import get_unsorted_area, retire_area
from core.items import (
    Kind,
    complete_task,
    count_unsorted_items,
    create_item,
    create_item_from_classifier,
    delete_item,
    get_item,
    list_open_loop,
    set_due_date,
)
from core.promote import PromotedToKind, promote
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute(
        "SELECT id FROM area WHERE label = ?", (label,)
    ).fetchone()["id"]


# ---------------------------------------------------------------------------
# create_item
# ---------------------------------------------------------------------------


class TestCreateItem:
    def test_creates_an_open_item_with_the_given_fields(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "Renew passport", fitness_id, source=Source.SCRIPT)

        row = get_item(conn, item_id)
        assert row["kind"] == "Task"
        assert row["body"] == "Renew passport"
        assert row["area_id"] == fitness_id
        assert row["status"] == "Open"
        assert row["due_date"] is None
        assert row["promoted_to_kind"] is None
        assert row["promoted_to_id"] is None
        assert row["created_at"] is not None
        assert row["deleted_at"] is None

    @pytest.mark.parametrize("kind", [Kind.TASK, Kind.IDEA, Kind.NOTE])
    def test_accepts_every_kind(self, conn: sqlite3.Connection, kind: Kind):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, kind, "something captured", fitness_id, source=Source.SCRIPT)
        assert get_item(conn, item_id)["kind"] == kind.value

    def test_rejects_empty_body(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        with pytest.raises(ValueError):
            create_item(conn, Kind.TASK, "   ", fitness_id, source=Source.SCRIPT)

    def test_rejects_missing_area(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_item(conn, Kind.TASK, "no area", None, source=Source.SCRIPT)  # type: ignore[arg-type]

    def test_rejects_unknown_area_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_item(conn, Kind.TASK, "ghost area", 999_999, source=Source.SCRIPT)

    def test_rejects_a_retired_area_id(self, conn: sqlite3.Connection):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        retire_area(conn, leisure_id, reassign_to_id=fitness_id)
        with pytest.raises(ValueError):
            create_item(conn, Kind.TASK, "retired area", leisure_id, source=Source.SCRIPT)

    def test_rejects_unsorted_by_default(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        with pytest.raises(ValueError):
            create_item(conn, Kind.TASK, "bad path", unsorted_id, source=Source.SCRIPT)

    def test_rejects_unsorted_even_with_allow_unsorted_false_explicit(
        self, conn: sqlite3.Connection
    ):
        unsorted_id = get_unsorted_area(conn)["id"]
        with pytest.raises(ValueError):
            create_item(conn, Kind.TASK, "bad path", unsorted_id, allow_unsorted=False, source=Source.SCRIPT)

    def test_accepts_a_date_object_due_date(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(
            conn, Kind.TASK, "dated task", fitness_id, due_date=date(2026, 9, 1), source=Source.SCRIPT
        )
        assert get_item(conn, item_id)["due_date"] == "2026-09-01"

    def test_accepts_an_iso_string_due_date(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(
            conn, Kind.TASK, "dated task", fitness_id, due_date="2026-09-01", source=Source.SCRIPT
        )
        assert get_item(conn, item_id)["due_date"] == "2026-09-01"

    def test_rejects_a_garbage_due_date_string(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        with pytest.raises(ValueError):
            create_item(conn, Kind.TASK, "bad date", fitness_id, due_date="not-a-date", source=Source.SCRIPT)


class TestCreateItemFromClassifier:
    def test_accepts_unsorted(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        item_id = create_item_from_classifier(conn, Kind.NOTE, "machine filed", unsorted_id)
        assert get_item(conn, item_id)["area_id"] == unsorted_id

    def test_still_accepts_a_real_area(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item_from_classifier(conn, Kind.NOTE, "machine filed", fitness_id)
        assert get_item(conn, item_id)["area_id"] == fitness_id

    def test_still_rejects_an_unknown_area_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_item_from_classifier(conn, Kind.NOTE, "machine filed", 999_999)

    def test_still_rejects_a_retired_area_id(self, conn: sqlite3.Connection):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        retire_area(conn, leisure_id, reassign_to_id=fitness_id)
        with pytest.raises(ValueError):
            create_item_from_classifier(conn, Kind.NOTE, "machine filed", leisure_id)


# ---------------------------------------------------------------------------
# complete_task
# ---------------------------------------------------------------------------


class TestSetDueDate:
    def test_sets_a_due_date_on_an_open_task(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "do the thing", fitness_id, source=Source.SCRIPT)
        set_due_date(conn, item_id, "2026-12-25", date(2026, 8, 1))
        assert get_item(conn, item_id)["due_date"] == "2026-12-25"

    def test_rejects_setting_a_due_date_on_a_deleted_item(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "will be deleted", fitness_id, source=Source.SCRIPT)
        delete_item(conn, item_id)
        with pytest.raises(ValueError):
            set_due_date(conn, item_id, "2026-12-25", date(2026, 8, 1))
        # The rejected write left the row exactly as delete_item left it.
        assert get_item(conn, item_id)["due_date"] is None

    def test_rejects_setting_a_due_date_on_a_promoted_item(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn, "Fitness")
        idea_id = create_item(conn, Kind.IDEA, "will be promoted", fitness_id, source=Source.SCRIPT)
        promote(conn, idea_id, PromotedToKind.GOAL, 1)
        with pytest.raises(ValueError):
            set_due_date(conn, idea_id, "2026-12-25", date(2026, 8, 1))

    def test_rejects_setting_a_due_date_on_a_done_task(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "already done", fitness_id, source=Source.SCRIPT)
        complete_task(conn, item_id)
        with pytest.raises(ValueError):
            set_due_date(conn, item_id, "2026-12-25", date(2026, 8, 1))


class TestCompleteTask:
    def test_moves_an_open_task_to_done(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "do the thing", fitness_id, source=Source.SCRIPT)
        complete_task(conn, item_id)
        assert get_item(conn, item_id)["status"] == "Done"

    def test_rejects_completing_an_idea(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.IDEA, "might do this", fitness_id, source=Source.SCRIPT)
        with pytest.raises(ValueError):
            complete_task(conn, item_id)

    def test_rejects_completing_a_note(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.NOTE, "just a fact", fitness_id, source=Source.SCRIPT)
        with pytest.raises(ValueError):
            complete_task(conn, item_id)

    def test_rejects_completing_an_already_done_task(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "do the thing", fitness_id, source=Source.SCRIPT)
        complete_task(conn, item_id)
        with pytest.raises(ValueError):
            complete_task(conn, item_id)

    def test_rejects_completing_a_deleted_task(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "do the thing", fitness_id, source=Source.SCRIPT)
        delete_item(conn, item_id)
        with pytest.raises(ValueError):
            complete_task(conn, item_id)

    def test_rejects_completing_a_promoted_task(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "will become a habit", fitness_id, source=Source.SCRIPT)
        promote(conn, item_id, PromotedToKind.HABIT, 42)
        with pytest.raises(ValueError):
            complete_task(conn, item_id)

    def test_rejects_an_unknown_item_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            complete_task(conn, 999_999)


# ---------------------------------------------------------------------------
# delete_item — soft-delete only, every kind/status, nothing hard-deleted
# ---------------------------------------------------------------------------


class TestDeleteItem:
    @pytest.mark.parametrize("kind", [Kind.TASK, Kind.IDEA, Kind.NOTE])
    def test_soft_deletes_any_kind(self, conn: sqlite3.Connection, kind: Kind):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, kind, "to be deleted", fitness_id, source=Source.SCRIPT)
        delete_item(conn, item_id)
        row = get_item(conn, item_id)
        assert row["status"] == "Deleted"
        assert row["deleted_at"] is not None

    def test_deleted_item_drops_out_of_item_live(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "to be deleted", fitness_id, source=Source.SCRIPT)
        delete_item(conn, item_id)
        live_ids = {
            row["id"] for row in conn.execute("SELECT id FROM item_live").fetchall()
        }
        assert item_id not in live_ids

    def test_deleted_item_still_readable_via_get_item(self, conn: sqlite3.Connection):
        """Soft-delete never hard-deletes — the row must stay fetchable
        directly, mirroring `core.areas.get_area`'s treatment of a
        retired Area."""
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "to be deleted", fitness_id, source=Source.SCRIPT)
        delete_item(conn, item_id)
        row = get_item(conn, item_id)
        assert row is not None
        assert row["body"] == "to be deleted"

    def test_deleting_a_done_task_is_allowed(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "finished then deleted", fitness_id, source=Source.SCRIPT)
        complete_task(conn, item_id)
        delete_item(conn, item_id)
        assert get_item(conn, item_id)["status"] == "Deleted"

    def test_deleting_a_promoted_item_is_allowed(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.IDEA, "promoted then deleted", fitness_id, source=Source.SCRIPT)
        promote(conn, item_id, PromotedToKind.GOAL, 7)
        delete_item(conn, item_id)
        row = get_item(conn, item_id)
        assert row["status"] == "Deleted"
        # The Promote link survives the delete — deleting never rewrites
        # any other column.
        assert row["promoted_to_kind"] == "Goal"
        assert row["promoted_to_id"] == 7

    def test_rejects_deleting_an_already_deleted_item(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "double delete", fitness_id, source=Source.SCRIPT)
        delete_item(conn, item_id)
        with pytest.raises(ValueError):
            delete_item(conn, item_id)

    def test_rejects_an_unknown_item_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            delete_item(conn, 999_999)

    def test_row_count_never_shrinks(self, conn: sqlite3.Connection):
        """Proves nothing is hard-deleted: the raw `item` table's row
        count only ever grows."""
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.TASK, "count me", fitness_id, source=Source.SCRIPT)
        before = conn.execute("SELECT COUNT(*) FROM item").fetchone()[0]
        delete_item(conn, item_id)
        after = conn.execute("SELECT COUNT(*) FROM item").fetchone()[0]
        assert after == before

    def test_module_never_issues_a_hard_delete(self):
        """Static regression guard: core/items.py must never contain a
        `DELETE FROM item` statement anywhere."""
        import inspect

        import core.items as items_module

        source = inspect.getsource(items_module)
        assert "DELETE FROM item" not in source.upper().replace("\n", " ")


# ---------------------------------------------------------------------------
# promote — the single most important behaviour in this phase
# ---------------------------------------------------------------------------


class TestPromote:
    def test_idea_to_task_preserves_and_links_source(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        idea_id = create_item(conn, Kind.IDEA, "learn to swim", fitness_id, source=Source.SCRIPT)
        before = get_item(conn, idea_id)

        # The web form creates the real target Task first (phase 8's
        # mechanism); promote() only performs the link.
        task_id = create_item(conn, Kind.TASK, "learn to swim", fitness_id, source=Source.SCRIPT)

        promote(conn, idea_id, PromotedToKind.TASK, task_id)

        after = get_item(conn, idea_id)
        assert after["status"] == "Promoted"
        assert after["promoted_to_kind"] == "Task"
        assert after["promoted_to_id"] == task_id
        # Never rewritten: body, kind, created_at are untouched.
        assert after["body"] == before["body"]
        assert after["kind"] == before["kind"]
        assert after["created_at"] == before["created_at"]
        # Never deleted.
        assert after["deleted_at"] is None

    def test_idea_to_goal_preserves_and_links_source(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        idea_id = create_item(conn, Kind.IDEA, "run a marathon", fitness_id, source=Source.SCRIPT)
        before = get_item(conn, idea_id)

        # Goal table does not exist yet (phase 3) — the target id is a
        # synthetic opaque int, per ticket 23.
        synthetic_goal_id = 101
        promote(conn, idea_id, PromotedToKind.GOAL, synthetic_goal_id)

        after = get_item(conn, idea_id)
        assert after["status"] == "Promoted"
        assert after["promoted_to_kind"] == "Goal"
        assert after["promoted_to_id"] == synthetic_goal_id
        assert after["body"] == before["body"]
        assert after["kind"] == before["kind"]
        assert after["created_at"] == before["created_at"]
        assert after["deleted_at"] is None

    def test_idea_to_habit_preserves_and_links_source(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        idea_id = create_item(conn, Kind.IDEA, "stretch daily", fitness_id, source=Source.SCRIPT)
        before = get_item(conn, idea_id)

        synthetic_habit_id = 202
        promote(conn, idea_id, PromotedToKind.HABIT, synthetic_habit_id)

        after = get_item(conn, idea_id)
        assert after["status"] == "Promoted"
        assert after["promoted_to_kind"] == "Habit"
        assert after["promoted_to_id"] == synthetic_habit_id
        assert after["body"] == before["body"]
        assert after["kind"] == before["kind"]
        assert after["created_at"] == before["created_at"]
        assert after["deleted_at"] is None

    def test_task_to_habit_preserves_and_links_source(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(conn, Kind.TASK, "gym", fitness_id, source=Source.SCRIPT)
        before = get_item(conn, task_id)

        synthetic_habit_id = 303
        promote(conn, task_id, PromotedToKind.HABIT, synthetic_habit_id)

        after = get_item(conn, task_id)
        assert after["status"] == "Promoted"
        assert after["promoted_to_kind"] == "Habit"
        assert after["promoted_to_id"] == synthetic_habit_id
        assert after["body"] == before["body"]
        assert after["kind"] == before["kind"]
        assert after["created_at"] == before["created_at"]
        assert after["deleted_at"] is None

    @pytest.mark.parametrize(
        "source_kind,target_kind",
        [
            (Kind.NOTE, PromotedToKind.TASK),
            (Kind.NOTE, PromotedToKind.GOAL),
            (Kind.NOTE, PromotedToKind.HABIT),
            (Kind.TASK, PromotedToKind.GOAL),
        ],
    )
    def test_rejects_illegal_transitions(
        self, conn: sqlite3.Connection, source_kind: Kind, target_kind: PromotedToKind
    ):
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, source_kind, "source item", fitness_id, source=Source.SCRIPT)
        with pytest.raises(ValueError):
            promote(conn, item_id, target_kind, 1)

    def test_rejects_promoting_an_already_promoted_item(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        idea_id = create_item(conn, Kind.IDEA, "already promoted", fitness_id, source=Source.SCRIPT)
        promote(conn, idea_id, PromotedToKind.GOAL, 1)
        with pytest.raises(ValueError):
            promote(conn, idea_id, PromotedToKind.GOAL, 2)

    def test_rejects_promoting_a_deleted_item(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        idea_id = create_item(conn, Kind.IDEA, "deleted then promoted", fitness_id, source=Source.SCRIPT)
        delete_item(conn, idea_id)
        with pytest.raises(ValueError):
            promote(conn, idea_id, PromotedToKind.GOAL, 1)

    def test_rejects_an_unknown_source_item_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            promote(conn, 999_999, PromotedToKind.GOAL, 1)

    def test_task_target_must_be_a_real_task(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        idea_id = create_item(conn, Kind.IDEA, "wants a task target", fitness_id, source=Source.SCRIPT)
        # A Note is not a legal Promote target for anything.
        note_id = create_item(conn, Kind.NOTE, "not a task", fitness_id, source=Source.SCRIPT)
        with pytest.raises(ValueError):
            promote(conn, idea_id, PromotedToKind.TASK, note_id)

    def test_task_target_must_exist(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        idea_id = create_item(conn, Kind.IDEA, "wants a task target", fitness_id, source=Source.SCRIPT)
        with pytest.raises(ValueError):
            promote(conn, idea_id, PromotedToKind.TASK, 999_999)

    def test_task_target_must_be_open(self, conn: sqlite3.Connection):
        """A Task that is already Done, Promoted or Deleted cannot become
        the destination of a fresh Promote link — it is no longer a
        fresh, unclaimed target."""
        fitness_id = _area_id(conn, "Fitness")
        idea_id = create_item(conn, Kind.IDEA, "wants a task target", fitness_id, source=Source.SCRIPT)
        done_task_id = create_item(conn, Kind.TASK, "already done", fitness_id, source=Source.SCRIPT)
        complete_task(conn, done_task_id)
        with pytest.raises(ValueError):
            promote(conn, idea_id, PromotedToKind.TASK, done_task_id)

    def test_task_target_cannot_be_claimed_twice(self, conn: sqlite3.Connection):
        """Two different sources cannot both promote onto the same Task
        — a target can only be what one source became."""
        fitness_id = _area_id(conn, "Fitness")
        idea_one = create_item(conn, Kind.IDEA, "first idea", fitness_id, source=Source.SCRIPT)
        idea_two = create_item(conn, Kind.IDEA, "second idea", fitness_id, source=Source.SCRIPT)
        shared_task_id = create_item(conn, Kind.TASK, "shared target", fitness_id, source=Source.SCRIPT)

        promote(conn, idea_one, PromotedToKind.TASK, shared_task_id)
        with pytest.raises(ValueError):
            promote(conn, idea_two, PromotedToKind.TASK, shared_task_id)


# ---------------------------------------------------------------------------
# list_open_loop — a derived query, not a stored flag
# ---------------------------------------------------------------------------


class TestOpenLoop:
    def test_returns_only_dateless_open_tasks(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        dateless_id = create_item(conn, Kind.TASK, "long standing", fitness_id, source=Source.SCRIPT)
        create_item(conn, Kind.TASK, "has a date", fitness_id, due_date="2026-12-25", source=Source.SCRIPT)
        create_item(conn, Kind.IDEA, "an idea, not a task", fitness_id, source=Source.SCRIPT)

        loop = list_open_loop(conn)
        ids = [row["id"] for row in loop]
        assert ids == [dateless_id]

    def test_excludes_done_promoted_and_deleted_tasks(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        done_id = create_item(conn, Kind.TASK, "done", fitness_id, source=Source.SCRIPT)
        complete_task(conn, done_id)

        promoted_id = create_item(conn, Kind.TASK, "promoted", fitness_id, source=Source.SCRIPT)
        promote(conn, promoted_id, PromotedToKind.HABIT, 1)

        deleted_id = create_item(conn, Kind.TASK, "deleted", fitness_id, source=Source.SCRIPT)
        delete_item(conn, deleted_id)

        loop = list_open_loop(conn)
        assert loop == []

    def test_setting_due_date_moves_a_task_out_of_the_open_loop(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(conn, Kind.TASK, "will get a date", fitness_id, source=Source.SCRIPT)

        assert task_id in [row["id"] for row in list_open_loop(conn)]

        set_due_date(conn, task_id, date(2026, 10, 1), date(2026, 8, 1))
        assert task_id not in [row["id"] for row in list_open_loop(conn)]

    def test_clearing_due_date_moves_a_task_back_into_the_open_loop(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(
            conn, Kind.TASK, "starts dated", fitness_id, due_date="2026-10-01", source=Source.SCRIPT
        )
        assert task_id not in [row["id"] for row in list_open_loop(conn)]

        set_due_date(conn, task_id, None, date(2026, 8, 1))
        assert task_id in [row["id"] for row in list_open_loop(conn)]

    def test_setting_due_date_touches_no_other_column(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        task_id = create_item(conn, Kind.TASK, "unchanged elsewhere", fitness_id, source=Source.SCRIPT)
        before = get_item(conn, task_id)

        set_due_date(conn, task_id, date(2026, 10, 1), date(2026, 8, 1))

        after = get_item(conn, task_id)
        assert after["body"] == before["body"]
        assert after["kind"] == before["kind"]
        assert after["status"] == before["status"]
        assert after["created_at"] == before["created_at"]
        assert after["area_id"] == before["area_id"]

    def test_orders_oldest_first_by_created_at_not_insertion_order(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn, "Fitness")
        first_created_id = create_item(conn, Kind.TASK, "first", fitness_id, source=Source.SCRIPT)
        second_created_id = create_item(conn, Kind.TASK, "second", fitness_id, source=Source.SCRIPT)

        # Force the second-created row to have an earlier `created_at`
        # than the first, proving the ORDER BY is on created_at (not
        # merely on insertion/id order, which would coincidentally agree
        # if this override weren't here).
        conn.execute(
            "UPDATE item SET created_at = '2000-01-01T00:00:00.000Z' WHERE id = ?",
            (second_created_id,),
        )
        conn.commit()

        loop = list_open_loop(conn)
        assert [row["id"] for row in loop] == [second_created_id, first_created_id]


# ---------------------------------------------------------------------------
# Unsorted — machine-reachable only, and its count
# ---------------------------------------------------------------------------


class TestUnsortedCount:
    def test_zero_when_nothing_is_unsorted(self, conn: sqlite3.Connection):
        assert count_unsorted_items(conn) == 0

    def test_counts_open_items_filed_by_the_classifier(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        create_item_from_classifier(conn, Kind.NOTE, "one", unsorted_id)
        create_item_from_classifier(conn, Kind.TASK, "two", unsorted_id)
        assert count_unsorted_items(conn) == 2

    def test_does_not_count_items_in_real_areas(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        fitness_id = _area_id(conn, "Fitness")
        create_item_from_classifier(conn, Kind.NOTE, "unsorted one", unsorted_id)
        create_item(conn, Kind.NOTE, "filed correctly", fitness_id, source=Source.SCRIPT)
        assert count_unsorted_items(conn) == 1

    def test_drops_once_the_unsorted_item_is_deleted(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        item_id = create_item_from_classifier(conn, Kind.NOTE, "one", unsorted_id)
        assert count_unsorted_items(conn) == 1
        delete_item(conn, item_id)
        assert count_unsorted_items(conn) == 0

    def test_drops_once_the_unsorted_item_is_promoted(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        idea_id = create_item_from_classifier(conn, Kind.IDEA, "one", unsorted_id)
        assert count_unsorted_items(conn) == 1
        promote(conn, idea_id, PromotedToKind.GOAL, 1)
        assert count_unsorted_items(conn) == 0

    def test_drops_once_the_unsorted_task_is_completed(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        task_id = create_item_from_classifier(conn, Kind.TASK, "one", unsorted_id)
        assert count_unsorted_items(conn) == 1
        complete_task(conn, task_id)
        assert count_unsorted_items(conn) == 0
