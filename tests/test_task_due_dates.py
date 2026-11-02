"""`core.task_due_dates` -- the due-date Version side-table (LVTM-0024)
that fixes a reproduced correctness bug: re-dating (or clearing) an
overdue, still-Open Task used to silently erase an already-CLOSED day's
Forgone XP and heatmap Mark, because `item.due_date` was a plain mutable
column both folds read directly. See migration
`0017_task_due_date_version.sql` and `core/task_due_dates.py` for the
fix's full reasoning."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from core.db import MIGRATIONS_DIR, connect, run_migrations
from core.economy.goal_task_units import fold_task_economy
from core.economy.heatmap import MarkState, mark_for_day
from core.items import Kind, complete_task, create_item, delete_item, get_item, set_due_date
from core.task_due_dates import (
    correct_due_date,
    due_date_versions_for,
    establish_or_supersede_due_date,
    resolve_due_date_as_of,
)
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


# ---------------------------------------------------------------------------
# The reproduced bug, closed: re-dating/clearing an overdue Open Task must
# not touch an already-CLOSED day's Forgone XP or heatmap Mark.
# ---------------------------------------------------------------------------


class TestReproducedBugIsFixed:
    def test_rescheduling_an_overdue_task_does_not_erase_its_forgone_xp(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "overdue thing", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )

        # Aug-1 is overdue by Aug-20 -- forgoes, priced at Aug-1.
        before = fold_task_economy(conn, task_id, date(2026, 8, 20))
        assert len(before.forgone) == 1
        assert before.forgone[0].on == date(2026, 8, 1)

        # An ordinary, fully-legal postpone -- the Task is still Open.
        set_due_date(conn, task_id, date(2026, 12, 25), date(2026, 8, 20))

        # The already-CLOSED Aug-1 Forgone must survive unchanged.
        after = fold_task_economy(conn, task_id, date(2026, 9, 2))
        assert len(after.forgone) == 1
        assert after.forgone[0].on == date(2026, 8, 1)
        assert after.forgone[0].xp == before.forgone[0].xp

    def test_rescheduling_an_overdue_task_does_not_erase_its_heatmap_mark(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "overdue thing", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )

        assert mark_for_day(conn, date(2026, 8, 1)) == MarkState.NONE_MET

        set_due_date(conn, task_id, date(2026, 12, 25), date(2026, 8, 20))

        # Aug-1 stays NONE_MET -- it must never flip back to NOTHING_DUE.
        assert mark_for_day(conn, date(2026, 8, 1)) == MarkState.NONE_MET

    def test_clearing_an_overdue_tasks_due_date_does_not_erase_its_forgone_xp(
        self, conn: sqlite3.Connection
    ):
        """The same erasure bug, via a clear instead of a re-date --
        `_all_dated_task_ids`/`all_item_ids_with_any_due_date_version`
        must keep walking a Task even after its live `due_date` goes back
        to NULL."""
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "overdue thing", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )
        assert len(fold_task_economy(conn, task_id, date(2026, 8, 20)).forgone) == 1

        set_due_date(conn, task_id, None, date(2026, 8, 20))
        assert get_item(conn, task_id)["due_date"] is None  # live column really cleared

        after = fold_task_economy(conn, task_id, date(2026, 9, 2))
        assert len(after.forgone) == 1
        assert after.forgone[0].on == date(2026, 8, 1)

    def test_clearing_an_overdue_tasks_due_date_does_not_erase_its_heatmap_mark(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "overdue thing", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )
        assert mark_for_day(conn, date(2026, 8, 1)) == MarkState.NONE_MET

        set_due_date(conn, task_id, None, date(2026, 8, 20))
        assert mark_for_day(conn, date(2026, 8, 1)) == MarkState.NONE_MET

    def test_completing_after_reschedule_still_earns_no_double_forgone(
        self, conn: sqlite3.Connection
    ):
        """A rescheduled Task that then gets done for real earns the
        ordinary way and never also carries a leftover Forgone."""
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "overdue thing", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )
        set_due_date(conn, task_id, date(2026, 9, 10), date(2026, 8, 20))

        complete_task(conn, task_id, completed_on=date(2026, 9, 5))

        fold = fold_task_economy(conn, task_id, date(2026, 9, 6))
        assert fold.forgone == ()


# ---------------------------------------------------------------------------
# Supersede lands at the next day boundary, never today (LVTM-0024).
# ---------------------------------------------------------------------------


class TestSupersedeBoundary:
    def test_supersede_lands_the_day_after_today_never_today(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "will be rescheduled", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )
        set_due_date(conn, task_id, date(2026, 12, 25), date(2026, 8, 14))

        versions = due_date_versions_for(conn, task_id)
        assert versions[-1]["effective_from"] == "2026-08-15"
        assert versions[-1]["due_date"] == "2026-12-25"

    def test_live_column_updates_immediately_even_though_the_version_waits(
        self, conn: sqlite3.Connection
    ):
        """`item.due_date` is a live convenience mirror -- it must show
        the new value right away, even though the Version protecting
        closed-period history does not take effect until tomorrow."""
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "will be rescheduled", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )
        set_due_date(conn, task_id, date(2026, 12, 25), date(2026, 8, 14))

        assert get_item(conn, task_id)["due_date"] == "2026-12-25"
        # But as of today (the edit day), the OLD due date is still what
        # a closed-period read would resolve to.
        assert resolve_due_date_as_of(conn, task_id, date(2026, 8, 14)) == date(2026, 8, 1)
        assert resolve_due_date_as_of(conn, task_id, date(2026, 8, 15)) == date(2026, 12, 25)

    def test_a_backdated_due_date_at_capture_registers_as_overdue_immediately(
        self, conn: sqlite3.Connection
    ):
        """Establishment (not Supersede) for a Task's *first* due date --
        a real "pay rent, was due last week" capture must be overdue
        right away, not merely from tomorrow."""
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn,
            Kind.TASK,
            "pay rent",
            fitness_id,
            due_date=date(2026, 8, 1),
            due_date_set_at=date(2026, 8, 10),  # captured 9 days late
            source=Source.SCRIPT,
        )
        fold = fold_task_economy(conn, task_id, date(2026, 8, 10))
        assert len(fold.forgone) == 1
        assert fold.forgone[0].on == date(2026, 8, 1)

    def test_first_ever_set_due_date_call_is_an_establishment_not_a_supersede(
        self, conn: sqlite3.Connection
    ):
        """A dateless Task getting its first-ever due date via
        `set_due_date` also establishes immediately (`min(today,
        due_date)`), not at `next_day_boundary` -- there is no
        previously-in-force value for a same-day due date to erase."""
        fitness_id = _area_id(conn)
        task_id = create_item(conn, Kind.TASK, "dateless, then dated", fitness_id, source=Source.SCRIPT)
        set_due_date(conn, task_id, date(2026, 8, 1), date(2026, 8, 10))

        versions = due_date_versions_for(conn, task_id)
        assert len(versions) == 1
        assert versions[0]["effective_from"] == "2026-08-01"

        fold = fold_task_economy(conn, task_id, date(2026, 8, 10))
        assert len(fold.forgone) == 1


# ---------------------------------------------------------------------------
# Correction: an in-place edit that CAN change a closed verdict
# (LVTM-0025) -- deliberately distinct from Supersede above.
# ---------------------------------------------------------------------------


class TestCorrection:
    def test_correction_edits_the_version_in_place(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "mis-dated", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )
        version_id = due_date_versions_for(conn, task_id)[0]["id"]

        correct_due_date(conn, task_id, version_id, "2026-08-02", date(2026, 8, 20))

        versions = due_date_versions_for(conn, task_id)
        assert len(versions) == 1  # in place -- no new row appended
        assert versions[0]["due_date"] == "2026-08-02"

    def test_correction_can_flip_an_already_closed_forgone_verdict(
        self, conn: sqlite3.Connection
    ):
        """The entire point of Correction, unlike Supersede: it CAN
        rewrite a CLOSED period's verdict, because it asserts the
        recorded fact was wrong, not merely retuned."""
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "mis-dated", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )
        assert len(fold_task_economy(conn, task_id, date(2026, 8, 20)).forgone) == 1

        version_id = due_date_versions_for(conn, task_id)[0]["id"]
        # It turns out this Task was never actually due until December --
        # a genuine Correction, not a re-date.
        correct_due_date(conn, task_id, version_id, "2026-12-25", date(2026, 8, 20))

        fold = fold_task_economy(conn, task_id, date(2026, 8, 20))
        assert fold.forgone == ()  # the closed Forgone is gone -- corrected away

    def test_correction_can_also_manufacture_a_closed_forgone_that_never_fired(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "under-dated", fitness_id, due_date=date(2026, 12, 25), source=Source.SCRIPT
        )
        assert fold_task_economy(conn, task_id, date(2026, 8, 20)).forgone == ()

        version_id = due_date_versions_for(conn, task_id)[0]["id"]
        correct_due_date(conn, task_id, version_id, "2026-08-01", date(2026, 8, 20))

        fold = fold_task_economy(conn, task_id, date(2026, 8, 20))
        assert len(fold.forgone) == 1
        assert fold.forgone[0].on == date(2026, 8, 1)

    def test_correcting_an_older_version_leaves_the_live_column_untouched(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "twice re-dated", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )
        set_due_date(conn, task_id, date(2026, 9, 1), date(2026, 8, 20))
        assert get_item(conn, task_id)["due_date"] == "2026-09-01"

        oldest_version_id = due_date_versions_for(conn, task_id)[0]["id"]
        correct_due_date(conn, task_id, oldest_version_id, "2026-07-15", date(2026, 9, 5))

        # The live column still reflects the LATEST version, unaffected
        # by a Correction to an older one.
        assert get_item(conn, task_id)["due_date"] == "2026-09-01"

    def test_correction_requires_a_real_version_id(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "no versions here", fitness_id, source=Source.SCRIPT
        )
        with pytest.raises(ValueError):
            correct_due_date(conn, task_id, 999_999, "2026-08-01", date(2026, 8, 20))

    def test_correction_has_no_open_status_gate(self, conn: sqlite3.Connection):
        """Unlike the ordinary Supersede path, Correction may fix a
        Done/Deleted/Promoted Task's historical record too -- mirroring
        `core.allowances.correct_bound`/`core.habits.correct_schedule`,
        neither of which requires the parent entity to still be live."""
        fitness_id = _area_id(conn)
        task_id = create_item(
            conn, Kind.TASK, "will be deleted", fitness_id, due_date=date(2026, 8, 1), source=Source.SCRIPT
        )
        delete_item(conn, task_id)
        version_id = due_date_versions_for(conn, task_id)[0]["id"]

        correct_due_date(conn, task_id, version_id, "2026-08-02", date(2026, 8, 20))
        assert due_date_versions_for(conn, task_id)[0]["due_date"] == "2026-08-02"


# ---------------------------------------------------------------------------
# establish_or_supersede_due_date -- direct unit coverage of the no-op /
# validation paths `core.items.set_due_date` delegates to.
# ---------------------------------------------------------------------------


class TestEstablishOrSupersedeDirectly:
    def test_clearing_an_already_dateless_task_is_a_pure_no_op(
        self, conn: sqlite3.Connection
    ):
        fitness_id = _area_id(conn)
        task_id = create_item(conn, Kind.TASK, "always dateless", fitness_id, source=Source.SCRIPT)
        establish_or_supersede_due_date(conn, task_id, None, date(2026, 8, 1))
        assert due_date_versions_for(conn, task_id) == []

    def test_rejects_a_non_open_item(self, conn: sqlite3.Connection):
        fitness_id = _area_id(conn)
        task_id = create_item(conn, Kind.TASK, "will be done", fitness_id, source=Source.SCRIPT)
        complete_task(conn, task_id, completed_on=date(2026, 8, 1))
        with pytest.raises(ValueError):
            establish_or_supersede_due_date(conn, task_id, "2026-08-02", date(2026, 8, 1))


# ---------------------------------------------------------------------------
# The migration's own backfill: existing due dates preserved exactly.
# ---------------------------------------------------------------------------


class TestBackfillMigration:
    def test_backfill_preserves_existing_due_dates_exactly(
        self, tmp_path: Path, db_path: Path
    ):
        migrations_dir = tmp_path / "migrations"
        migrations_dir.mkdir()
        pre_existing = [
            p for p in sorted(MIGRATIONS_DIR.glob("*.sql")) if int(p.name.split("_")[0]) < 17
        ]
        for path in pre_existing:
            shutil.copy(path, migrations_dir / path.name)

        connection = connect(db_path)
        try:
            run_migrations(connection, migrations_dir=migrations_dir)
            fitness_id = connection.execute(
                "SELECT id FROM area WHERE label = 'Fitness'"
            ).fetchone()["id"]

            # An ordinary already-dated Task, created well before "now".
            ordinary = connection.execute(
                "INSERT INTO item (kind, body, area_id, status, due_date, created_at) "
                "VALUES ('Task', 'ordinary', ?, 'Open', '2026-08-01', "
                "'2026-07-01T00:00:00.000Z')",
                (fitness_id,),
            ).lastrowid

            # A Task captured WITH an already-past due date -- created_at
            # is *after* due_date, the case `MIN(...)` exists to protect.
            backdated = connection.execute(
                "INSERT INTO item (kind, body, area_id, status, due_date, created_at) "
                "VALUES ('Task', 'backdated', ?, 'Open', '2026-06-01', "
                "'2026-07-01T00:00:00.000Z')",
                (fitness_id,),
            ).lastrowid

            # A dateless Task -- must get zero version rows.
            dateless = connection.execute(
                "INSERT INTO item (kind, body, area_id, status, due_date, created_at) "
                "VALUES ('Task', 'dateless', ?, 'Open', NULL, "
                "'2026-07-01T00:00:00.000Z')",
                (fitness_id,),
            ).lastrowid
            connection.commit()

            shutil.copy(
                MIGRATIONS_DIR / "0017_task_due_date_version.sql",
                migrations_dir / "0017_task_due_date_version.sql",
            )
            run_migrations(connection, migrations_dir=migrations_dir)

            ordinary_versions = connection.execute(
                "SELECT * FROM task_due_date_version WHERE item_id = ?", (ordinary,)
            ).fetchall()
            assert len(ordinary_versions) == 1
            assert ordinary_versions[0]["due_date"] == "2026-08-01"
            assert ordinary_versions[0]["effective_from"] == "2026-07-01"  # created_at wins

            backdated_versions = connection.execute(
                "SELECT * FROM task_due_date_version WHERE item_id = ?", (backdated,)
            ).fetchall()
            assert len(backdated_versions) == 1
            assert backdated_versions[0]["due_date"] == "2026-06-01"
            assert backdated_versions[0]["effective_from"] == "2026-06-01"  # due_date wins

            dateless_versions = connection.execute(
                "SELECT * FROM task_due_date_version WHERE item_id = ?", (dateless,)
            ).fetchall()
            assert dateless_versions == []

            # The live columns are untouched by the migration itself.
            assert connection.execute(
                "SELECT due_date FROM item WHERE id = ?", (ordinary,)
            ).fetchone()["due_date"] == "2026-08-01"
        finally:
            connection.close()
