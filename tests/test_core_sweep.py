"""`core.sweep`/`core.sweep_apply` -- the Sweep bulk re-tag operation
(ticket 18 D2; 05 D7). Exercises the core layer directly, complementing
`tests/test_api_sweep.py`'s route-level coverage of the exact contract
`web/src/lib/curationApi.ts::sweepApi` calls."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.areas import create_area, get_unsorted_area, retire_area
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.items import Kind, create_item
from core.sweep import preview_sweep
from core.sweep_apply import apply_sweep, undo_sweep
from core.sources import Source

TODAY = date(2026, 8, 20)


def _all_ids(preview) -> list[int]:
    """Every proposed row's `sweep_batch_item` id -- the "I ticked all of
    them" case. Selection is opt-IN per item, so passing `[]` now means
    "I ticked nothing" and correctly moves zero rows."""
    return [item.id for group in preview.groups for item in group.items]


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _reading_area(conn: sqlite3.Connection) -> int:
    return create_area(conn, "Reading", "Books, articles and anything read for its own sake.")


def _item_area(conn: sqlite3.Connection, item_id: int) -> int:
    return conn.execute("SELECT area_id FROM item WHERE id = ?", (item_id,)).fetchone()["area_id"]


class TestPreview:
    def test_groups_candidates_by_source_area_with_correct_counts_and_xp(
        self, conn: sqlite3.Connection
    ):
        reading_id = _reading_area(conn)
        personal_id = _area_id(conn, "Personal")
        leisure_id = _area_id(conn, "Leisure")

        create_item(conn, Kind.NOTE, "Finish reading Sapiens", personal_id, source=Source.SCRIPT)
        create_item(conn, Kind.IDEA, "Start a reading log", personal_id, source=Source.SCRIPT)
        create_item(conn, Kind.NOTE, "Weekly reading list", leisure_id, source=Source.SCRIPT)
        # A non-matching Item stays put -- it must never appear as a candidate.
        create_item(conn, Kind.NOTE, "Buy groceries", personal_id, source=Source.SCRIPT)

        result = preview_sweep(conn, reading_id, TODAY)

        assert result.total_items == 3
        by_source = {g.from_area_id: g for g in result.groups}
        assert set(by_source) == {personal_id, leisure_id}
        assert by_source[personal_id].count == 2
        assert by_source[leisure_id].count == 1
        assert by_source[personal_id].to_area_id == reading_id
        assert by_source[personal_id].to_area_name == "Reading"
        assert by_source[leisure_id].from_area_name == "Leisure"
        # Ideas/Notes never earn XP (CLAUDE.md: "captures... earn nothing").
        assert result.total_xp == 0

    def test_unsorted_is_a_legal_source_but_never_a_destination(self, conn: sqlite3.Connection):
        reading_id = _reading_area(conn)
        unsorted_id = get_unsorted_area(conn)["id"]
        create_item(
            conn, Kind.NOTE, "Reading pile", unsorted_id, allow_unsorted=True, source=Source.SCRIPT
        )

        result = preview_sweep(conn, reading_id, TODAY)
        assert result.groups[0].from_area_id == unsorted_id

        with pytest.raises(ValueError, match="Unsorted"):
            preview_sweep(conn, unsorted_id, TODAY)

    def test_rejects_unknown_destination(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            preview_sweep(conn, 999_999, TODAY)

    def test_rejects_retired_destination(self, conn: sqlite3.Connection):
        reading_id = _reading_area(conn)
        fitness_id = _area_id(conn, "Fitness")
        retire_area(conn, reading_id, reassign_to_id=fitness_id)

        with pytest.raises(ValueError):
            preview_sweep(conn, reading_id, TODAY)

    def test_habit_xp_carries_its_own_earned_growth(self, conn: sqlite3.Connection):
        """A live Habit is a sweep candidate too (LVTM-0003 D7: Habits
        carry exactly one Area), and its `xp` is its own all-time
        earned-minus-broken growth -- the same figure
        `core.economy.area.area_share` would move to the new Area."""
        reading_id = _reading_area(conn)
        personal_id = _area_id(conn, "Personal")
        start = date(2026, 8, 3)  # Monday
        habit_id = create_habit(
            conn, personal_id, "Daily reading", ScheduleKind.WEEKDAY_SET, start,
            weekdays=frozenset({0}),
        )
        log_completion(conn, habit_id, start, start + timedelta(days=1), source=Source.SCRIPT)

        result = preview_sweep(conn, reading_id, start + timedelta(days=1))
        assert result.total_items == 1
        assert result.groups[0].items[0].xp > 0
        assert result.total_xp == result.groups[0].items[0].xp


class TestApply:
    def test_only_ticked_items_move(self, conn: sqlite3.Connection):
        """Selection is opt-IN per item: an unticked proposal stays put,
        no matter which group it sat in."""
        reading_id = _reading_area(conn)
        personal_id = _area_id(conn, "Personal")
        leisure_id = _area_id(conn, "Leisure")
        personal_item = create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)
        leisure_item = create_item(conn, Kind.NOTE, "Reading nook ideas", leisure_id, source=Source.SCRIPT)

        preview = preview_sweep(conn, reading_id, TODAY)
        ticked = [
            item.id
            for group in preview.groups
            for item in group.items
            if group.from_area_id == personal_id
        ]
        outcome = apply_sweep(conn, preview.batch_id, ticked)

        assert outcome["moved"] == 1
        assert _item_area(conn, personal_item) == reading_id
        assert _item_area(conn, leisure_item) == leisure_id  # untouched

    def test_applying_twice_does_not_double_move(self, conn: sqlite3.Connection):
        reading_id = _reading_area(conn)
        personal_id = _area_id(conn, "Personal")
        create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)

        preview = preview_sweep(conn, reading_id, TODAY)
        first = apply_sweep(conn, preview.batch_id, _all_ids(preview))
        second = apply_sweep(conn, preview.batch_id, _all_ids(preview))

        assert first["moved"] == 1
        assert second["moved"] == 0
        assert second["xp"] == 0

    def test_stale_item_re_filed_since_preview_is_skipped_not_forced(
        self, conn: sqlite3.Connection
    ):
        reading_id = _reading_area(conn)
        personal_id = _area_id(conn, "Personal")
        leisure_id = _area_id(conn, "Leisure")
        item_id = create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)

        preview = preview_sweep(conn, reading_id, TODAY)
        # The human hand-corrects it to Leisure before ever clicking Apply.
        conn.execute("UPDATE item SET area_id = ? WHERE id = ?", (leisure_id, item_id))
        conn.commit()

        outcome = apply_sweep(conn, preview.batch_id, _all_ids(preview))

        assert outcome["moved"] == 0
        assert _item_area(conn, item_id) == leisure_id  # never force-moved to Reading

    def test_unknown_batch_raises(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            apply_sweep(conn, 999_999, [])


class TestUndo:
    def test_returns_each_item_to_its_own_original_area(self, conn: sqlite3.Connection):
        reading_id = _reading_area(conn)
        personal_id = _area_id(conn, "Personal")
        leisure_id = _area_id(conn, "Leisure")
        personal_item = create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)
        leisure_item = create_item(conn, Kind.NOTE, "Reading nook ideas", leisure_id, source=Source.SCRIPT)

        preview = preview_sweep(conn, reading_id, TODAY)
        apply_sweep(conn, preview.batch_id, _all_ids(preview))
        assert _item_area(conn, personal_item) == reading_id
        assert _item_area(conn, leisure_item) == reading_id

        undo_sweep(conn, preview.batch_id)

        assert _item_area(conn, personal_item) == personal_id
        assert _item_area(conn, leisure_item) == leisure_id

    def test_undoing_twice_is_safe(self, conn: sqlite3.Connection):
        reading_id = _reading_area(conn)
        personal_id = _area_id(conn, "Personal")
        item_id = create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)

        preview = preview_sweep(conn, reading_id, TODAY)
        apply_sweep(conn, preview.batch_id, _all_ids(preview))

        undo_sweep(conn, preview.batch_id)
        undo_sweep(conn, preview.batch_id)  # must not raise, must not double-flip

        assert _item_area(conn, item_id) == personal_id

    def test_undo_without_apply_is_a_safe_no_op(self, conn: sqlite3.Connection):
        reading_id = _reading_area(conn)
        personal_id = _area_id(conn, "Personal")
        item_id = create_item(conn, Kind.NOTE, "Reading list", personal_id, source=Source.SCRIPT)

        preview = preview_sweep(conn, reading_id, TODAY)
        undo_sweep(conn, preview.batch_id)  # never applied -- nothing to reverse

        assert _item_area(conn, item_id) == personal_id

    def test_unknown_batch_raises(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            undo_sweep(conn, 999_999)


class TestFalsePositiveProtection:
    """⚠️ Candidate matching is a case-insensitive substring of the
    destination Area's label, which is noisy: an adversarial review
    reproduced "Work" matching "Finish homework for class", "Workout at
    the gym", "Talk to coworker about raise" and "Pay off my network
    bill" -- none of which belong in Work. Opt-in-per-item selection is
    what keeps that noise from becoming silent bulk mis-filing on one
    tap, so it is tested against exactly those strings."""

    NOISY = [
        "Finish homework for class",
        "Workout at the gym",
        "Talk to coworker about raise",
        "Pay off my network bill",
    ]

    def test_the_noise_is_proposed_but_nothing_moves_unticked(self, conn: sqlite3.Connection):
        work_id = _area_id(conn, "Work")
        personal_id = _area_id(conn, "Personal")
        items = [create_item(conn, Kind.NOTE, body, personal_id, source=Source.SCRIPT) for body in self.NOISY]

        preview = preview_sweep(conn, work_id, TODAY)
        proposed = {item.name for group in preview.groups for item in group.items}
        # The matcher really is this loose -- that is the premise.
        assert set(self.NOISY) <= proposed

        # Ticking nothing moves nothing, and is a legitimate answer.
        outcome = apply_sweep(conn, preview.batch_id, [])
        assert outcome["moved"] == 0
        for item_id in items:
            assert _item_area(conn, item_id) == personal_id

    def test_ticking_one_moves_exactly_that_one(self, conn: sqlite3.Connection):
        work_id = _area_id(conn, "Work")
        personal_id = _area_id(conn, "Personal")
        items = [create_item(conn, Kind.NOTE, body, personal_id, source=Source.SCRIPT) for body in self.NOISY]

        preview = preview_sweep(conn, work_id, TODAY)
        coworker = next(
            item
            for group in preview.groups
            for item in group.items
            if "coworker" in item.name
        )
        outcome = apply_sweep(conn, preview.batch_id, [coworker.id])

        assert outcome["moved"] == 1
        moved = [i for i in items if _item_area(conn, i) == work_id]
        assert len(moved) == 1
