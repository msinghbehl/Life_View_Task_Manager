"""The view grammar: scope storage, ad-hoc scope resolution, and
referential integrity through Area retire/merge (ticket 27; LVTM-0010)."""
from __future__ import annotations

import sqlite3

import pytest

from core.areas import get_unsorted_area, retire_area
from core.views import (
    Scope,
    build_scope,
    create_view,
    delete_view,
    get_view,
    list_views,
    resolve_view_scope,
)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


class TestScopeDataclass:
    def test_all_areas_scope_carries_no_area_ids(self):
        scope = Scope(all_areas=True, area_ids=frozenset())
        assert scope.area_ids == frozenset()

    def test_cannot_be_both_all_areas_and_pin_specific_ids(self):
        with pytest.raises(ValueError):
            Scope(all_areas=True, area_ids=frozenset({1}))

    def test_cannot_be_neither(self):
        with pytest.raises(ValueError):
            Scope(all_areas=False, area_ids=frozenset())


class TestBuildScope:
    def test_all_areas_true_yields_all_areas_scope(self, conn: sqlite3.Connection):
        scope = build_scope(conn, None, all_areas=True)
        assert scope.all_areas is True
        assert scope.area_ids == frozenset()

    def test_specific_area_ids_yields_pinned_scope(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        scope = build_scope(conn, [fitness_id], all_areas=False)
        assert scope.all_areas is False
        assert scope.area_ids == frozenset({fitness_id})

    def test_multi_area_scope(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        work_id = _area_id(conn, "Work")
        scope = build_scope(conn, [fitness_id, work_id], all_areas=False)
        assert scope.area_ids == frozenset({fitness_id, work_id})

    def test_empty_list_is_rejected_as_ambiguous_not_all_areas(
        self, conn: sqlite3.Connection
    ):
        with pytest.raises(ValueError):
            build_scope(conn, [], all_areas=False)

    def test_neither_all_areas_nor_area_ids_is_rejected(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            build_scope(conn, None, all_areas=False)

    def test_all_areas_with_specific_ids_is_rejected(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        with pytest.raises(ValueError):
            build_scope(conn, [fitness_id], all_areas=True)

    def test_unsorted_cannot_be_named_as_a_scope_value(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        with pytest.raises(ValueError):
            build_scope(conn, [unsorted_id], all_areas=False)

    def test_a_retired_area_cannot_be_named_as_a_scope_value(
        self, conn: sqlite3.Connection
    ):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        retire_area(conn, leisure_id, reassign_to_id=fitness_id)
        with pytest.raises(ValueError):
            build_scope(conn, [leisure_id], all_areas=False)

    def test_duplicate_area_ids_are_deduplicated(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        scope = build_scope(conn, [fitness_id, fitness_id], all_areas=False)
        assert scope.area_ids == frozenset({fitness_id})


class TestCreateAndReadView:
    def test_create_view_with_no_area_ids_means_all_areas(self, conn: sqlite3.Connection):
        view_id = create_view(conn, "Everything")
        row = get_view(conn, view_id)
        assert row["all_areas"] == 1
        assert conn.execute(
            "SELECT COUNT(*) AS n FROM view_area WHERE view_id = ?", (view_id,)
        ).fetchone()["n"] == 0

    def test_create_view_with_empty_list_is_rejected(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_view(conn, "Ambiguous", area_ids=[])

    def test_create_view_with_area_ids_stores_the_pins(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        work_id = _area_id(conn, "Work")
        view_id = create_view(conn, "Fitness + Work", area_ids=[fitness_id, work_id])
        row = get_view(conn, view_id)
        assert row["all_areas"] == 0
        stored_ids = {
            r["area_id"]
            for r in conn.execute(
                "SELECT area_id FROM view_area WHERE view_id = ?", (view_id,)
            ).fetchall()
        }
        assert stored_ids == {fitness_id, work_id}

    def test_create_view_rejects_empty_name(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_view(conn, "   ")

    def test_create_view_rejects_unsorted(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        with pytest.raises(ValueError):
            create_view(conn, "Bad", area_ids=[unsorted_id])

    def test_resolve_view_scope_all_areas(self, conn: sqlite3.Connection):
        view_id = create_view(conn, "Everything")
        scope = resolve_view_scope(conn, view_id)
        assert scope.all_areas is True
        assert scope.area_ids == frozenset()

    def test_resolve_view_scope_specific_areas(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        view_id = create_view(conn, "Fitness only", area_ids=[fitness_id])
        scope = resolve_view_scope(conn, fitness_id if False else view_id)
        assert scope.all_areas is False
        assert scope.area_ids == frozenset({fitness_id})

    def test_resolve_view_scope_raises_for_unknown_view(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            resolve_view_scope(conn, 999_999)

    def test_resolve_view_scope_raises_for_deleted_view(self, conn: sqlite3.Connection):
        view_id = create_view(conn, "Temp")
        delete_view(conn, view_id)
        with pytest.raises(ValueError):
            resolve_view_scope(conn, view_id)

    def test_list_views_excludes_deleted(self, conn: sqlite3.Connection):
        keep_id = create_view(conn, "Keep")
        gone_id = create_view(conn, "Gone")
        delete_view(conn, gone_id)
        ids = {row["id"] for row in list_views(conn)}
        assert keep_id in ids
        assert gone_id not in ids

    def test_delete_view_twice_raises(self, conn: sqlite3.Connection):
        view_id = create_view(conn, "Once")
        delete_view(conn, view_id)
        with pytest.raises(ValueError):
            delete_view(conn, view_id)


class TestAdHocScopeNeedsNoViewRow:
    """"The URL carries the whole question" -- an unsaved scope must work
    with zero persisted state (ticket 27)."""

    def test_build_scope_persists_nothing(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        before = conn.execute("SELECT COUNT(*) AS n FROM view").fetchone()["n"]
        build_scope(conn, [fitness_id], all_areas=False)
        after = conn.execute("SELECT COUNT(*) AS n FROM view").fetchone()["n"]
        assert before == after == 0


class TestReferentialIntegrityOnRetire:
    def test_retiring_an_area_repoints_a_saved_view_in_the_same_call(
        self, conn: sqlite3.Connection
    ):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        view_id = create_view(conn, "Leisure watch", area_ids=[leisure_id])

        retire_area(conn, leisure_id, reassign_to_id=fitness_id)

        scope = resolve_view_scope(conn, view_id)
        assert scope.area_ids == frozenset({fitness_id})
        assert leisure_id not in scope.area_ids

    def test_retire_repoint_deduplicates_when_view_already_scoped_to_both(
        self, conn: sqlite3.Connection
    ):
        """A view already scoped to both the retired Area AND the
        reassignment target must end up with exactly one row for the
        target -- never a crash, never a duplicate."""
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        view_id = create_view(conn, "Both", area_ids=[leisure_id, fitness_id])

        retire_area(conn, leisure_id, reassign_to_id=fitness_id)

        rows = conn.execute(
            "SELECT area_id FROM view_area WHERE view_id = ?", (view_id,)
        ).fetchall()
        area_ids = [r["area_id"] for r in rows]
        assert area_ids == [fitness_id]  # exactly one row, no duplicate

        scope = resolve_view_scope(conn, view_id)
        assert scope.area_ids == frozenset({fitness_id})

    def test_retiring_an_area_no_view_referenced_is_a_no_op_for_views(
        self, conn: sqlite3.Connection
    ):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        work_id = _area_id(conn, "Work")
        view_id = create_view(conn, "Work only", area_ids=[work_id])

        retire_area(conn, leisure_id, reassign_to_id=fitness_id)

        scope = resolve_view_scope(conn, view_id)
        assert scope.area_ids == frozenset({work_id})


class TestNoWidgetListStored:
    """Schema-inspecting proof, mirroring `test_no_stored_counters.py`:
    `view`/`view_area` carry only scope columns -- LVTM-0010."""

    def test_view_table_has_only_scope_and_bookkeeping_columns(
        self, conn: sqlite3.Connection
    ):
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(view)").fetchall()}
        assert columns == {"id", "name", "all_areas", "created_at", "deleted_at"}

    def test_view_area_table_has_only_the_join_columns(self, conn: sqlite3.Connection):
        columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(view_area)").fetchall()
        }
        assert columns == {"id", "view_id", "area_id"}

    def test_no_table_anywhere_looks_like_a_stored_widget_list(
        self, conn: sqlite3.Connection
    ):
        forbidden = ["widget", "layout", "widget_order", "widget_id"]
        tables = [
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        ]
        for table in tables:
            columns = [
                row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
            ]
            for column in columns:
                lowered = column.lower()
                for bad in forbidden:
                    assert bad not in lowered, f"{table}.{column} looks like a stored widget list"
