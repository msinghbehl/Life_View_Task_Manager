"""Ticket 140: effort is recorded per set, and a logged set can be corrected.

`log_set(rir=)`, `correct_set` (open and finished Sessions, always a
Correction), and the progression read that takes the hardest set's effort.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import pytest

from core.db import connect, run_migrations
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training import session_correction
from core.training.completeness import habit_day_completeness
from core.training.programs import create_card, create_program
from core.training.progression import progress_for_slot, session_progression
from core.training.session_correction import correct_set
from core.training.session_log import log_set, session_detail, void_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

_ESTABLISHED = date(2020, 1, 1)
_DAY = date(2026, 3, 2)
_TODAY = date(2030, 1, 1)


def _area_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _program(conn: sqlite3.Connection, slug: str = "press") -> tuple[int, int, int]:
    """`(habit_id, program_id, slot_id)`: a Habit-linked Program with one 3x8-12@135 Slot."""
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, 'Press', 'beginner', '[]', '[]')",
        (slug,),
    )
    conn.commit()
    habit_id = create_habit(
        conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK, _ESTABLISHED, n_per_week=3
    )
    program_id = create_program(conn, _area_id(conn), "PPL", habit_id=habit_id, today=_ESTABLISHED)
    card_id = create_card(conn, program_id, "Push")
    slot_id = create_slot(conn, card_id, cursor.lastrowid, 3, 8, 12, 135)
    return habit_id, program_id, slot_id


def _session(conn: sqlite3.Connection, program_id: int) -> tuple[int, int]:
    session_id = open_session(conn, program_id, _DAY, source=Source.SCRIPT)
    ps_id = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]["id"]
    return session_id, ps_id


def _log(conn, session_id, ps_id, reps, rir=None, load=135) -> int:
    return log_set(conn, session_id, ps_id, reps, load, source=Source.SCRIPT, rir=rir)


def _correct(conn, session_id, logged_set_id, *, reps, load=135, rir=None) -> int:
    return correct_set(
        conn, session_id, logged_set_id,
        reps=reps, load=load, rir=rir, today=_TODAY, source=Source.SCRIPT,
    )


def _live(conn: sqlite3.Connection, ps_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM logged_set WHERE prescribed_set_id = ? AND voided_at IS NULL "
        "ORDER BY set_no",
        (ps_id,),
    ).fetchall()


class TestLogSetRir:
    def test_stores_the_effort_on_the_set(self, conn):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        _log(conn, session_id, ps_id, 10, rir=3)
        _log(conn, session_id, ps_id, 9, rir=0)
        _log(conn, session_id, ps_id, 8)
        assert [row["rir"] for row in _live(conn, ps_id)] == [3, 0, None]

    @pytest.mark.parametrize("bad", [True, False, 5, -1, 4, "3", 1.0])
    def test_rejects_an_off_list_effort_and_writes_nothing(self, conn, bad):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        with pytest.raises(ValueError, match="rir"):
            _log(conn, session_id, ps_id, 10, rir=bad)
        assert _live(conn, ps_id) == []

    def test_the_database_itself_refuses_an_off_list_effort(self, conn):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO logged_set (session_id, prescribed_set_id, set_no, reps, load, "
                "source, rir) VALUES (?, ?, 1, 10, 135, 'script', 4)",
                (session_id, ps_id),
            )


class TestCorrectSet:
    @pytest.mark.parametrize("finish", [False, True], ids=["open", "finished"])
    def test_voids_the_old_row_and_replaces_it_at_the_same_set_no(self, conn, finish):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        _log(conn, session_id, ps_id, 12, rir=3)
        wrong = _log(conn, session_id, ps_id, 8, load=35)
        if finish:
            finish_session(conn, session_id, today=_TODAY)

        new_id = _correct(conn, session_id, wrong, reps=8, load=135, rir=1)

        old = conn.execute("SELECT * FROM logged_set WHERE id = ?", (wrong,)).fetchone()
        new = conn.execute("SELECT * FROM logged_set WHERE id = ?", (new_id,)).fetchone()
        assert old["voided_at"] is not None
        assert (old["reps"], old["load"], old["rir"]) == (8, 35, None)
        assert new["voided_at"] is None
        assert (new["prescribed_set_id"], new["set_no"]) == (ps_id, old["set_no"])
        assert new["replaces_id"] == wrong
        assert (new["reps"], new["load"], new["rir"]) == (8, 135, 1)
        assert [(r["set_no"], r["load"]) for r in _live(conn, ps_id)] == [(1, 135), (2, 135)]
        assert session_detail(conn, session_id)["logged_sets"] == 2

    def test_the_replacement_carries_the_callers_source(self, conn):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        wrong = _log(conn, session_id, ps_id, 8)
        new_id = correct_set(
            conn, session_id, wrong, reps=9, load=135, rir=None, today=_TODAY, source=Source.WEB
        )
        assert conn.execute("SELECT source FROM logged_set WHERE id = ?", (new_id,)).fetchone()[0] == "web"

    def test_the_next_logged_set_still_numbers_past_every_row(self, conn):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        _log(conn, session_id, ps_id, 12)
        wrong = _log(conn, session_id, ps_id, 8)
        _correct(conn, session_id, wrong, reps=9)
        _log(conn, session_id, ps_id, 10)
        assert [r["set_no"] for r in _live(conn, ps_id)] == [1, 2, 3]

    def test_clearing_the_effort_is_a_change(self, conn):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        wrong = _log(conn, session_id, ps_id, 8, rir=3)
        new_id = _correct(conn, session_id, wrong, reps=8, rir=None)
        assert conn.execute("SELECT rir FROM logged_set WHERE id = ?", (new_id,)).fetchone()[0] is None

    def test_progression_and_completeness_refold_as_if_logged_right_first(
        self, tmp_path: Path, conn, no_calibration_window
    ):
        def build(db: sqlite3.Connection, third_reps: int):
            habit_id, program_id, slot_id = _program(db)
            session_id, ps_id = _session(db, program_id)
            _log(db, session_id, ps_id, 12, rir=3)
            _log(db, session_id, ps_id, 12, rir=3)
            third = _log(db, session_id, ps_id, third_reps, rir=3)
            finish_session(db, session_id, today=_TODAY)
            return habit_id, slot_id, session_id, third

        habit_a, slot_a, session_a, wrong = build(conn, third_reps=7)
        other = connect(tmp_path / "right-first.db")
        run_migrations(other)
        habit_b, slot_b, session_b, _ = build(other, third_reps=12)
        try:
            assert (
                session_progression(conn, session_a)["exercises"][0]["status"]
                != session_progression(other, session_b)["exercises"][0]["status"]
            )

            _correct(conn, session_a, wrong, reps=12, rir=3)

            def view(db, session_id, slot_id, habit_id):
                progression = session_progression(db, session_id)["exercises"]
                return (
                    [{k: v for k, v in e.items() if k != "prescribed_set_id"} for e in progression],
                    progress_for_slot(db, slot_id),
                    habit_day_completeness(db, habit_id, _DAY),
                )

            assert view(conn, session_a, slot_a, habit_a) == view(other, session_b, slot_b, habit_b)
        finally:
            other.close()

    def test_the_old_row_survives_as_a_visible_mistake(self, conn):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        wrong = _log(conn, session_id, ps_id, 8, load=35)
        _correct(conn, session_id, wrong, reps=8)
        audit = session_detail(conn, session_id, include_voided=True)["exercises"][0]["logged_sets"]
        assert [(row["id"], row["load"], row["voided_at"] is not None) for row in audit][0] == (
            wrong, 35, True
        )
        assert len(audit) == 2


class TestCorrectSetRefusals:
    def test_a_voided_row(self, conn):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        logged = _log(conn, session_id, ps_id, 8)
        void_set(conn, session_id, logged, today=_TODAY)
        with pytest.raises(ValueError, match="voided"):
            _correct(conn, session_id, logged, reps=9)

    def test_a_row_from_another_session(self, conn):
        _, program_id, _ = _program(conn)
        first, first_ps = _session(conn, program_id)
        logged = _log(conn, first, first_ps, 8)
        finish_session(conn, first, today=_TODAY)
        second = open_session(conn, program_id, date(2026, 3, 9), source=Source.SCRIPT)
        with pytest.raises(ValueError, match="does not belong"):
            _correct(conn, second, logged, reps=9)
        assert conn.execute("SELECT voided_at FROM logged_set WHERE id = ?", (logged,)).fetchone()[0] is None

    def test_a_voided_session(self, conn):
        from core.training.sessions import void_session

        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        logged = _log(conn, session_id, ps_id, 8)
        void_session(conn, session_id, today=_TODAY)
        with pytest.raises(ValueError, match="voided"):
            _correct(conn, session_id, logged, reps=9)

    @pytest.mark.parametrize("finish", [False, True], ids=["open", "finished"])
    def test_a_correction_that_changes_nothing(self, conn, finish):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        logged = _log(conn, session_id, ps_id, 8, rir=1)
        if finish:
            finish_session(conn, session_id, today=_TODAY)
        with pytest.raises(ValueError, match="nothing"):
            _correct(conn, session_id, logged, reps=8, load=135, rir=1)
        assert conn.execute("SELECT COUNT(*) FROM logged_set").fetchone()[0] == 1
        assert _live(conn, ps_id)[0]["id"] == logged

    @pytest.mark.parametrize(
        ("reps", "load", "rir"),
        [(8, -1, None), (-1, 135, None), (True, 135, None), (8, True, None), (8, 135, 4), (8, 135, True)],
    )
    def test_an_invalid_value_leaves_the_row_untouched(self, conn, reps, load, rir):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        logged = _log(conn, session_id, ps_id, 8)
        with pytest.raises(ValueError):
            _correct(conn, session_id, logged, reps=reps, load=load, rir=rir)
        assert conn.execute("SELECT COUNT(*) FROM logged_set").fetchone()[0] == 1
        assert _live(conn, ps_id)[0]["id"] == logged


class TestRepairHook:
    def test_calls_on_correction_with_the_requests_today_and_the_sessions_date(
        self, conn, monkeypatch: pytest.MonkeyPatch
    ):
        calls: list[tuple[date, date]] = []

        def spy(conn_arg, today, repaired_on):
            calls.append((today, repaired_on))

        monkeypatch.setattr(session_correction, "on_correction", spy)
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        wrong = _log(conn, session_id, ps_id, 8)
        finish_session(conn, session_id, today=_TODAY)
        calls.clear()
        _correct(conn, session_id, wrong, reps=9)
        assert calls == [(_TODAY, _DAY)]

    def test_a_correction_leaves_the_level_the_fold_of_the_log(self, conn):
        """LVTM-0040 (was: "a Correction may lower the peak"). A Correction
        routes through `on_correction`, and the Level is the fold: a dead
        `xp_high_water` far above any fold props nothing up."""
        from core.economy.level import level, level_curve_floor

        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        logged = _log(conn, session_id, ps_id, 8)
        conn.execute("UPDATE economy_state SET xp_high_water = 10000 WHERE id = 1")
        conn.commit()
        _correct(conn, session_id, logged, reps=9)
        assert level(conn, _TODAY) < level_curve_floor(10000)


class TestUniqueIndex:
    def _insert(self, conn, session_id, ps_id, set_no, voided=False):
        conn.execute(
            "INSERT INTO logged_set (session_id, prescribed_set_id, set_no, reps, load, source, "
            "voided_at) VALUES (?, ?, ?, 8, 135, 'script', ?)",
            (session_id, ps_id, set_no, "2026-03-02T00:00:00.000Z" if voided else None),
        )

    def test_two_live_rows_with_one_set_no_still_violate(self, conn):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        self._insert(conn, session_id, ps_id, 1)
        with pytest.raises(sqlite3.IntegrityError):
            self._insert(conn, session_id, ps_id, 1)

    def test_a_live_replacement_beside_its_voided_original_does_not(self, conn):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        self._insert(conn, session_id, ps_id, 1, voided=True)
        self._insert(conn, session_id, ps_id, 1)
        assert len(_live(conn, ps_id)) == 1


class TestProgressionReadsPerSetEffort:
    @pytest.fixture(autouse=True)
    def _past_calibration(self, no_calibration_window):
        pass

    def _basis_rir(self, conn, session_id) -> int | None:
        return session_progression(conn, session_id)["exercises"][0]["basis"]["rir"]

    def _finished(self, conn, efforts: list[int | None]):
        _, program_id, _ = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        for rir in efforts:
            _log(conn, session_id, ps_id, 12, rir=rir)
        return session_id, ps_id

    def test_the_hardest_set_decides(self, conn):
        session_id, _ = self._finished(conn, [3, 1, 3])
        assert self._basis_rir(conn, session_id) == 1

    def test_a_hard_set_pulls_the_step_down(self, conn):
        def increments(efforts: list[int], slug: str) -> int:
            _, program_id, slot_id = _program(conn, slug)
            session_id, ps_id = _session(conn, program_id)
            for rir in efforts:
                _log(conn, session_id, ps_id, 12, rir=rir)
            finish_session(conn, session_id, today=_TODAY)
            return progress_for_slot(conn, slot_id)["increments"]

        assert increments([3, 3, 0], "hard") < increments([3, 3, 3], "easy")

    def test_voided_sets_do_not_count(self, conn):
        session_id, ps_id = self._finished(conn, [3, 1, 3])
        hard = _live(conn, ps_id)[1]["id"]
        void_set(conn, session_id, hard, today=_TODAY)
        assert self._basis_rir(conn, session_id) == 3

    def test_unrecorded_sets_fall_back_to_the_legacy_per_exercise_answer(self, conn):
        session_id, ps_id = self._finished(conn, [None, None])
        conn.execute(
            "INSERT INTO session_rir (session_id, prescribed_set_id, rir) VALUES (?, ?, 3)",
            (session_id, ps_id),
        )
        conn.commit()
        assert self._basis_rir(conn, session_id) == 3

    def test_a_per_set_answer_beats_the_legacy_one(self, conn):
        session_id, ps_id = self._finished(conn, [None, 0])
        conn.execute(
            "INSERT INTO session_rir (session_id, prescribed_set_id, rir) VALUES (?, ?, 3)",
            (session_id, ps_id),
        )
        conn.commit()
        assert self._basis_rir(conn, session_id) == 0

    def test_nothing_recorded_is_none(self, conn):
        session_id, _ = self._finished(conn, [None, None])
        assert self._basis_rir(conn, session_id) is None
