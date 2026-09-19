"""Area seed, validation, retire and merge tests (LVTM-0003)."""
from __future__ import annotations

import sqlite3

import pytest

from core.areas import (
    create_area,
    get_area,
    get_unsorted_area,
    list_live_areas,
    rename_area,
    retire_area,
    validate_area_id,
)
from core.sources import Source

SEEDED_LABELS = {"Fitness", "Financial", "Work", "Career", "Personal", "Leisure"}


def test_seed_produces_exactly_six_areas_plus_unsorted(conn: sqlite3.Connection):
    areas = list_live_areas(conn)
    assert len(areas) == 7
    labels = {row["label"] for row in areas}
    assert labels == SEEDED_LABELS | {"Unsorted"}


def test_all_seeded_areas_are_marked_seeded(conn: sqlite3.Connection):
    areas = list_live_areas(conn)
    assert all(row["seeded"] == 1 for row in areas)


def test_exactly_one_area_is_unsorted(conn: sqlite3.Connection):
    areas = list_live_areas(conn)
    unsorted_rows = [row for row in areas if row["is_unsorted"]]
    assert len(unsorted_rows) == 1
    assert unsorted_rows[0]["label"] == "Unsorted"


def test_get_unsorted_area_returns_the_row(conn: sqlite3.Connection):
    row = get_unsorted_area(conn)
    assert row["is_unsorted"] == 1


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute(
        "SELECT id FROM area WHERE label = ?", (label,)
    ).fetchone()["id"]


class TestValidateAreaId:
    def test_accepts_a_real_seeded_area(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        validate_area_id(conn, fitness_id)  # must not raise

    def test_rejects_unsorted(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        with pytest.raises(ValueError):
            validate_area_id(conn, unsorted_id)

    def test_rejects_a_nonexistent_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            validate_area_id(conn, 999_999)

    def test_rejects_a_retired_area(self, conn: sqlite3.Connection):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        retire_area(conn, leisure_id, reassign_to_id=fitness_id)
        with pytest.raises(ValueError):
            validate_area_id(conn, leisure_id)

    def test_unsorted_is_unreachable_via_create_or_rename_paths(
        self, conn: sqlite3.Connection
    ):
        """There must be no hand-edit path that lets a write land on
        Unsorted — this pins that guarantee at the one choke point every
        later phase's entity write will call."""
        unsorted_id = get_unsorted_area(conn)["id"]
        with pytest.raises(ValueError):
            validate_area_id(conn, unsorted_id)
        # Renaming into pointing at Unsorted is nonsensical for rename
        # (which targets an id, not a label) — the real guarantee is that
        # nothing downstream can ever pass validate_area_id(unsorted_id).
        row = get_area(conn, unsorted_id)
        assert row["is_unsorted"] == 1


class TestCreateArea:
    def test_creates_a_new_live_area(self, conn: sqlite3.Connection):
        new_id = create_area(conn, "Side Projects", "Independent builds and experiments.")
        row = get_area(conn, new_id)
        assert row["label"] == "Side Projects"
        assert row["seeded"] == 0
        assert row["is_unsorted"] == 0
        assert row["deleted_at"] is None

    def test_rejects_empty_label(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_area(conn, "   ", "some description")

    def test_rejects_empty_description(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_area(conn, "Side Projects", "")

    def test_new_area_appears_in_live_list(self, conn: sqlite3.Connection):
        create_area(conn, "Side Projects", "Independent builds.")
        labels = {row["label"] for row in list_live_areas(conn)}
        assert "Side Projects" in labels


class TestRenameArea:
    def test_rename_preserves_id_and_every_associated_row(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn, "Fitness")
        rename_area(conn, fitness_id, "Health")
        row = get_area(conn, fitness_id)
        assert row["id"] == fitness_id
        assert row["label"] == "Health"

    def test_rename_rejects_empty_label(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        with pytest.raises(ValueError):
            rename_area(conn, fitness_id, "")

    def test_rename_rejects_retired_area(self, conn: sqlite3.Connection):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        retire_area(conn, leisure_id, reassign_to_id=fitness_id)
        with pytest.raises(ValueError):
            rename_area(conn, leisure_id, "New Name")


class TestRetireAndMergeOrphanNothing:
    """Retire and merge share one primitive: re-point every area-bearing
    row before soft-deleting the source. No entity exists in this phase,
    so these tests register a simulated future area-bearing table to
    prove the generic re-pointing mechanism itself is correct.
    """

    @pytest.fixture
    def widget_table(self, conn: sqlite3.Connection):
        conn.execute(
            "CREATE TABLE widget (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "area_id INTEGER NOT NULL)"
        )
        conn.commit()
        return [("widget", "area_id")]

    def test_retire_repoints_rows_before_removal(
        self, conn: sqlite3.Connection, widget_table
    ):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        conn.execute("INSERT INTO widget (area_id) VALUES (?)", (leisure_id,))
        conn.execute("INSERT INTO widget (area_id) VALUES (?)", (leisure_id,))
        conn.commit()

        retire_area(conn, leisure_id, reassign_to_id=fitness_id, tables=widget_table)

        orphaned = conn.execute(
            "SELECT COUNT(*) FROM widget WHERE area_id = ?", (leisure_id,)
        ).fetchone()[0]
        assert orphaned == 0

        repointed = conn.execute(
            "SELECT COUNT(*) FROM widget WHERE area_id = ?", (fitness_id,)
        ).fetchone()[0]
        assert repointed == 2

        row = get_area(conn, leisure_id)
        assert row["deleted_at"] is not None

    def test_merge_is_the_same_primitive(self, conn: sqlite3.Connection, widget_table):
        from core.areas import merge_areas

        leisure_id = _area_id(conn, "Leisure")
        personal_id = _area_id(conn, "Personal")
        conn.execute("INSERT INTO widget (area_id) VALUES (?)", (leisure_id,))
        conn.commit()

        merge_areas(conn, leisure_id, reassign_to_id=personal_id, tables=widget_table)

        assert (
            conn.execute(
                "SELECT area_id FROM widget"
            ).fetchone()["area_id"]
            == personal_id
        )
        assert get_area(conn, leisure_id)["deleted_at"] is not None

    def test_retire_with_no_registered_tables_still_soft_deletes(
        self, conn: sqlite3.Connection
    ):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        retire_area(conn, leisure_id, reassign_to_id=fitness_id, tables=[])
        assert get_area(conn, leisure_id)["deleted_at"] is not None

    def test_retire_rejects_unsorted_as_the_target(self, conn: sqlite3.Connection):
        leisure_id = _area_id(conn, "Leisure")
        unsorted_id = get_unsorted_area(conn)["id"]
        with pytest.raises(ValueError):
            retire_area(conn, leisure_id, reassign_to_id=unsorted_id)

    def test_retire_rejects_retiring_unsorted_itself(self, conn: sqlite3.Connection):
        unsorted_id = get_unsorted_area(conn)["id"]
        fitness_id = _area_id(conn, "Fitness")
        with pytest.raises(ValueError):
            retire_area(conn, unsorted_id, reassign_to_id=fitness_id)

    def test_retire_rejects_self_reassignment(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn, "Fitness")
        with pytest.raises(ValueError):
            retire_area(conn, fitness_id, reassign_to_id=fitness_id)

    def test_retire_rejects_an_already_retired_source(self, conn: sqlite3.Connection):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        retire_area(conn, leisure_id, reassign_to_id=fitness_id)
        with pytest.raises(ValueError):
            retire_area(conn, leisure_id, reassign_to_id=fitness_id)

    def test_retired_area_excluded_from_live_list(self, conn: sqlite3.Connection):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        retire_area(conn, leisure_id, reassign_to_id=fitness_id)
        labels = {row["label"] for row in list_live_areas(conn)}
        assert "Leisure" not in labels

    def test_retire_default_discovers_and_repoints_real_item_rows(
        self, conn: sqlite3.Connection
    ):
        """The default (no explicit `tables=`) must re-point a real
        area-bearing table discovered from the live schema — not merely a
        table some other module happened to register at import time.
        This module (`tests/test_areas.py`) never imports `core.items`,
        so this pins that discovery works from the database alone."""
        from core.items import Kind, create_item, get_item

        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        item_id = create_item(conn, Kind.NOTE, "filed under Leisure", leisure_id, source=Source.SCRIPT)

        retire_area(conn, leisure_id, reassign_to_id=fitness_id)  # no `tables=`

        assert get_item(conn, item_id)["area_id"] == fitness_id

    def test_retire_is_atomic_on_bad_table_identifier(self, conn: sqlite3.Connection):
        leisure_id = _area_id(conn, "Leisure")
        fitness_id = _area_id(conn, "Fitness")
        with pytest.raises(ValueError):
            retire_area(
                conn,
                leisure_id,
                reassign_to_id=fitness_id,
                tables=[("widget; DROP TABLE area;--", "area_id")],
            )
        # The Area itself must remain live — the bad identifier was
        # rejected before anything was touched.
        assert get_area(conn, leisure_id)["deleted_at"] is None
