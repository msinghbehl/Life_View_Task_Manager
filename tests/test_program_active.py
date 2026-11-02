"""`program.active`'s Version side-table (H3, migration `0031`) --
`core.training.program_active`, wired through `core.training.programs.create_program`/
`edit_program`. Mirrors `tests/test_habits.py`'s schedule-version
coverage in shape: establishment at creation, Supersede at the next day
boundary (never today), and `resolve_as_of`'s same-day tiebreak toward
whichever version was written LAST.

⚠️ `create_program` establishes its first version at the REAL wall-clock
date (`strftime('now')`, mirroring `deleted_at` elsewhere in
`core/training/programs.py`, and `core.task_due_dates`'s own identical
`strftime('%Y-%m-%d', 'now')` establishment default) -- there is no
`start_date` concept for a Program the way `core.habits.create_habit` has
one. That `'now'` is SQLite's own (UTC), which can disagree with Python's
`date.today()` (local) by a day near midnight UTC -- these tests never
assume the two match. Instead, every test reads the REAL establishment
date back via `active_versions_for` and anchors every later `today` to
IT, so nothing here depends on which real day or hour the suite runs."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.training.program_active import active_versions_for, resolve_active_as_of, supersede_active
from core.training.programs import create_program, delete_program, edit_program, get_program

# Establishment date for test Programs: deliberately earlier than every
# date any test in this file uses, so `resolve_active_as_of` always finds a
# version in force. Tests that care about establishment pass their own.
_ESTABLISHED = date(2020, 1, 1)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _established_on(conn: sqlite3.Connection, program_id: int) -> date:
    return date.fromisoformat(active_versions_for(conn, program_id)[0]["effective_from"])


class TestEstablishment:
    def test_create_program_establishes_exactly_one_version(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", active=True, today=_ESTABLISHED)
        versions = active_versions_for(conn, program_id)
        assert len(versions) == 1
        assert versions[0]["active"] == 1

    def test_create_program_active_false_establishes_that_value(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", active=False, today=_ESTABLISHED)
        versions = active_versions_for(conn, program_id)
        assert len(versions) == 1
        assert versions[0]["active"] == 0

    def test_resolve_active_as_of_reads_the_establishment(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", active=True, today=_ESTABLISHED)
        established = _established_on(conn, program_id)
        assert resolve_active_as_of(conn, program_id, established) is True

    def test_active_versions_for_raises_for_a_program_with_none(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            active_versions_for(conn, 999_999)


class TestSupersede:
    def test_supersede_lands_on_the_next_day_boundary_not_today(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", active=True, today=_ESTABLISHED)
        today = _established_on(conn, program_id) + timedelta(days=10)
        edit_program(conn, program_id, active=False, today=today)

        # `today` itself still resolves to the OLD value -- the Supersede
        # has not taken effect yet.
        assert resolve_active_as_of(conn, program_id, today) is True
        # The next day is when it actually applies.
        assert resolve_active_as_of(conn, program_id, today + timedelta(days=1)) is False

    def test_supersede_syncs_the_plain_column_immediately(self, conn: sqlite3.Connection):
        """The plain `program.active` column reflects an edit the instant
        it's made -- even though the Version itself only takes effect at
        the next boundary -- mirroring `core.task_due_dates
        ._sync_current_columns`'s identical reasoning for `item.due_date`."""
        program_id = create_program(conn, _area_id(conn), "PPL", active=True, today=_ESTABLISHED)
        today = _established_on(conn, program_id) + timedelta(days=10)
        edit_program(conn, program_id, active=False, today=today)
        assert get_program(conn, program_id)["active"] == 0
        # But the fold-facing resolver still says True for `today`.
        assert resolve_active_as_of(conn, program_id, today) is True

    def test_supersede_rejects_a_deleted_program(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        established = _established_on(conn, program_id)
        delete_program(conn, program_id)
        with pytest.raises(ValueError):
            supersede_active(conn, program_id, established + timedelta(days=10), False)

    def test_a_second_supersede_further_out_layers_correctly(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", active=True, today=_ESTABLISHED)
        established = _established_on(conn, program_id)
        first_today = established + timedelta(days=10)
        second_today = established + timedelta(days=40)
        edit_program(conn, program_id, active=False, today=first_today)
        edit_program(conn, program_id, active=True, today=second_today)

        assert resolve_active_as_of(conn, program_id, established) is True  # before 1st
        assert resolve_active_as_of(conn, program_id, first_today + timedelta(days=5)) is False
        assert resolve_active_as_of(conn, program_id, second_today + timedelta(days=5)) is True


class TestSameDayTiebreak:
    def test_two_supersedes_on_one_day_tie_toward_the_one_written_last(
        self, conn: sqlite3.Connection
    ):
        """`resolve_as_of`'s own documented (and previously wrong-shipped)
        tiebreak: among versions sharing the latest applicable
        `effective_from`, the LAST one supplied wins -- never a plain
        `max()`'s first-wins default. Two Supersedes landing on the same
        `next_day_boundary` (retuning `active` twice in one sitting) is
        exactly the scenario CLAUDE.md calls out as reachable from
        ordinary use, not a hypothetical."""
        program_id = create_program(conn, _area_id(conn), "PPL", active=True, today=_ESTABLISHED)
        today = _established_on(conn, program_id) + timedelta(days=10)
        edit_program(conn, program_id, active=False, today=today)
        edit_program(conn, program_id, active=True, today=today)  # same today -> same boundary

        boundary = today + timedelta(days=1)
        assert resolve_active_as_of(conn, program_id, boundary) is True
        assert get_program(conn, program_id)["active"] == 1

    def test_active_versions_for_orders_by_effective_from_then_id(
        self, conn: sqlite3.Connection
    ):
        """Static proof the tiebreak's precondition holds: rows must
        arrive at `resolve_as_of` in `(effective_from, id)` order, since
        that ordering is what makes 'last supplied' mean 'highest id'."""
        program_id = create_program(conn, _area_id(conn), "PPL", active=True, today=_ESTABLISHED)
        today = _established_on(conn, program_id) + timedelta(days=10)
        edit_program(conn, program_id, active=False, today=today)
        edit_program(conn, program_id, active=True, today=today)

        versions = active_versions_for(conn, program_id)
        pairs = [(v["effective_from"], v["id"]) for v in versions]
        assert pairs == sorted(pairs)


class TestEstablishmentUsesTheInjectedDateNotTheWallClock:
    """⚠️ A reproduced bug, fixed in the 107b fix pass.

    `create_program` established the first `program_active_version` row via
    SQL `strftime('%Y-%m-%d', 'now')`, mirroring this module's `deleted_at`
    default. But SQLite's `'now'` is **UTC**, while every boundary in this
    system is `America/Los_Angeles` (`core.periods`, LVTM-0008). Between
    17:00 and midnight Pacific the two disagree by a day, so a Program
    created in the evening established on TOMORROW and

        resolve_active_as_of(program, <its own creation date>)

    raised `ValueError: no version in force` -- which, once ticket 109's fold
    reads `active` to decide whether an un-Sessioned gym day grades 0 or 1,
    is a 500 on `Growth` for that day.

    `today_pacific()` is an ENTRYPOINT call (`bot.py:290` calls it "the one
    legitimate wall-clock call site"); `core` takes the date as an argument.

    ⚠️ These tests deliberately use a date **years in the past**, so the
    mutation fails at any hour. Asserting against "yesterday" would make the
    test pass for the 17 hours a day when UTC and Pacific agree -- a test
    that cannot fail most of the time is not coverage.
    """

    def test_establishment_lands_on_the_injected_date(self, conn: sqlite3.Connection):
        established = date(2020, 6, 15)
        program_id = create_program(conn, _area_id(conn), "Old", today=established)

        versions = active_versions_for(conn, program_id)
        assert len(versions) == 1
        assert versions[0]["effective_from"] == established.isoformat()

    def test_the_program_resolves_active_on_its_own_creation_date(
        self, conn: sqlite3.Connection
    ):
        established = date(2020, 6, 15)
        program_id = create_program(conn, _area_id(conn), "Old", today=established)

        # The bug made this raise ValueError: no version in force.
        assert resolve_active_as_of(conn, program_id, established) is True

    def test_an_inactive_program_also_establishes_on_the_injected_date(
        self, conn: sqlite3.Connection
    ):
        established = date(2020, 6, 15)
        program_id = create_program(
            conn, _area_id(conn), "Retired", today=established, active=False
        )

        assert resolve_active_as_of(conn, program_id, established) is False
