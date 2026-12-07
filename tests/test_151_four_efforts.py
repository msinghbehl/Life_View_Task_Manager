"""Ticket 151: a set's effort has four answers, coded hardest first.

`0` Failed, `1` 0-1 left, `2` 1-2 left, `3` 3+ left. Integer order is
hardness order, so the hardest set is still the `min`. Migration 0043 widens
`logged_set.rir`'s CHECK and rewrites the old `1` (which meant 1-2 left) to
`2`. The legacy `session_rir` table is not rebuilt: its `1` is read as `2`.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import pytest

from core.db import MIGRATIONS_DIR, connect, run_migrations
from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.progression import progress_for_slot, session_progression
from core.training.progression_reads import logged_reps_and_rir
from core.training.progression_rule import progress_from_log
from core.training.session_backfill import backfill_set
from core.training.session_correction import correct_set
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot
from tests.old_schema_seed import seed_session

_ESTABLISHED = date(2020, 1, 1)
_DAY = date(2026, 3, 2)
_TODAY = date(2030, 1, 1)
_BAD = [4, -1, 5, True, False, 1.0, "2"]


def _program(conn: sqlite3.Connection, slug: str = "press") -> tuple[int, int]:
    """`(program_id, slot_id)`: one 3x8-12 @ 135 barbell Slot."""
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, level, equipment, cues_json, images_json) "
        "VALUES (?, 'Press', 'beginner', 'barbell', '[]', '[]')",
        (slug,),
    ).lastrowid
    conn.commit()
    program_id = create_program(conn, area_id, "PPL", today=_ESTABLISHED)
    card_id = create_card(conn, program_id, "Push")
    return program_id, create_slot(conn, card_id, exercise_id, 3, 8, 12, 1350)


def _session(conn: sqlite3.Connection, program_id: int) -> tuple[int, int]:
    session_id = open_session(conn, program_id, _DAY, source=Source.SCRIPT)
    return session_id, session_detail(conn, session_id)["exercises"][0]["prescribed_set"]["id"]


def _log(conn, session_id, ps_id, rir, reps=12) -> int:
    return log_set(conn, session_id, ps_id, reps, 1350, source=Source.SCRIPT, rir=rir)


class TestFourCodes:
    @pytest.mark.parametrize("rir", [0, 1, 2, 3, None])
    def test_log_set_stores_each_effort_as_given(self, conn, rir):
        program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        logged = _log(conn, session_id, ps_id, rir)
        assert conn.execute("SELECT rir FROM logged_set WHERE id = ?", (logged,)).fetchone()[0] == rir

    @pytest.mark.parametrize("rir", _BAD)
    def test_every_writer_refuses_a_code_outside_0_to_3_or_a_bool(self, conn, rir):
        program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        with pytest.raises(ValueError, match="rir"):
            _log(conn, session_id, ps_id, rir)
        logged = _log(conn, session_id, ps_id, None)
        with pytest.raises(ValueError, match="rir"):
            correct_set(conn, session_id, logged, reps=11, load=1350, rir=rir,
                        today=_TODAY, source=Source.SCRIPT)
        finish_session(conn, session_id, today=_TODAY)
        with pytest.raises(ValueError, match="rir"):
            backfill_set(conn, session_id, ps_id, 12, 1350, rir=rir, source=Source.SCRIPT, today=_TODAY)
        with pytest.raises(ValueError, match="rir"):
            progress_from_log(rep_lo=8, rep_hi=12, load=1350, equipment="barbell",
                              logged_reps=[12], rir=rir, target_sets=1)
        assert [tuple(r) for r in conn.execute("SELECT rir FROM logged_set")] == [(None,)]

    def test_the_hardest_set_decides_and_0_1_is_harder_than_1_2(self, conn):
        program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        _log(conn, session_id, ps_id, 2)
        _log(conn, session_id, ps_id, 1)
        assert logged_reps_and_rir(conn, ps_id) == ([12, 12], 1)


class TestOneIncrementBelowThreePlus:
    @pytest.fixture(autouse=True)
    def _past_calibration(self, no_calibration_window):
        pass

    @pytest.mark.parametrize(("rir", "increments"), [(0, 1), (1, 1), (2, 1), (3, 2), (None, 1)])
    def test_only_3_plus_left_takes_two_increments(self, conn, rir, increments):
        program_id, slot_id = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        for _ in range(3):
            _log(conn, session_id, ps_id, rir)
        finish_session(conn, session_id, today=_TODAY)
        verdict = progress_for_slot(conn, slot_id)
        assert (verdict["increments"], verdict["next_load"]) == (increments, 1350 + 50 * increments)
        assert session_progression(conn, session_id)["exercises"][0]["basis"]["rir"] == rir


class TestLegacySessionRir:
    """`session_rir` keeps the old codes: its `1` meant 1-2 left."""

    @pytest.mark.parametrize(("stored", "read"), [(0, 0), (1, 2), (3, 3)])
    def test_reads_in_the_new_codes(self, conn, stored, read):
        program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        _log(conn, session_id, ps_id, None)
        conn.execute(
            "INSERT INTO session_rir (session_id, prescribed_set_id, rir) VALUES (?, ?, ?)",
            (session_id, ps_id, stored),
        )
        conn.commit()
        assert logged_reps_and_rir(conn, ps_id) == ([12], read)


def _at_0042(tmp_path: Path) -> sqlite3.Connection:
    db = connect(tmp_path / "old.db")
    scratch = tmp_path / "migrations"
    scratch.mkdir()
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name < "0043":
            (scratch / path.name).write_text(path.read_text())
    run_migrations(db, scratch)
    return db


def _insert(db, session_id, ps_id, set_no, rir, *, voided=None, replaces=None, at=None) -> int:
    return db.execute(
        "INSERT INTO logged_set (session_id, prescribed_set_id, set_no, reps, load, source, "
        "voided_at, rir, replaces_id, logged_at) VALUES (?, ?, ?, 10, 1350, 'web', ?, ?, ?, ?)",
        (session_id, ps_id, set_no, voided, rir, replaces, at),
    ).lastrowid


class TestMigration0043:
    @pytest.fixture
    def migrated(self, tmp_path):
        """A DB at 0042 holding every effort, a correction chain, a write
        instant and a sequence ahead of `max(id)`, then migrated to 0043."""
        db = _at_0042(tmp_path)
        session_id, ps_id = seed_session(db)
        wrong = _insert(db, session_id, ps_id, 1, 1, voided="2026-03-02T10:00:00.000Z")
        _insert(db, session_id, ps_id, 1, 1, replaces=wrong, at="2026-03-02T10:01:00.000Z")
        for set_no, rir in [(2, 0), (3, 3), (4, None)]:
            _insert(db, session_id, ps_id, set_no, rir)
        db.execute("UPDATE sqlite_sequence SET seq = 40 WHERE name = 'logged_set'")
        db.commit()
        before = [tuple(r) for r in db.execute("SELECT * FROM logged_set ORDER BY id")]
        columns = [r["name"] for r in db.execute("PRAGMA table_info(logged_set)")]
        # Later migrations run too; 0043 must be the first one this DB lacked.
        assert run_migrations(db)[0] == "0043_logged_set_four_efforts.sql"
        return db, before, columns, session_id, ps_id

    def test_old_1_becomes_2_and_nothing_else_moves(self, migrated):
        db, before, columns, _, _ = migrated
        rir = columns.index("rir")
        expected = [row[:rir] + ((2 if row[rir] == 1 else row[rir]),) + row[rir + 1:] for row in before]
        assert [tuple(r) for r in db.execute("SELECT * FROM logged_set ORDER BY id")] == expected
        assert [r["rir"] for r in db.execute("SELECT rir FROM logged_set ORDER BY id")] == [2, 2, 0, 3, None]
        assert [r["name"] for r in db.execute("PRAGMA table_info(logged_set)")] == columns

    def test_ids_are_never_reused(self, migrated):
        db, _, _, session_id, ps_id = migrated
        assert db.execute("SELECT seq FROM sqlite_sequence WHERE name = 'logged_set'").fetchone()[0] == 40
        assert _insert(db, session_id, ps_id, 5, 2) == 41

    def test_the_check_takes_0_to_3_only(self, migrated):
        db, _, _, session_id, ps_id = migrated
        _insert(db, session_id, ps_id, 5, 2)
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            _insert(db, session_id, ps_id, 6, 4)

    def test_constraints_indexes_and_the_live_view_survive(self, migrated):
        db, _, _, session_id, ps_id = migrated
        indexes = {r["name"]: r["partial"] for r in db.execute("PRAGMA index_list(logged_set)")}
        assert indexes == {
            "ux_logged_set_prescribed_set_no": 1,
            "ix_logged_set_prescribed_set_id": 0,
            "ix_logged_set_session_id": 0,
        }
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            _insert(db, session_id, ps_id, 3, None)
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            _insert(db, session_id, ps_id, 9, None, replaces=9999)
        assert [r["id"] for r in db.execute("SELECT id FROM logged_set_live ORDER BY id")] == [2, 3, 4, 5]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
