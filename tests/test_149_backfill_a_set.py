"""Ticket 149: a set you did but didn't log can be added to a FINISHED Session.

`backfill_set` is LVTM-0025's Backfill ("the past was incomplete"): it appends
at the next `set_no`, stamps `logged_at` (migration 0042), raises Completeness,
and routes `on_backfill`, never `on_correction` (LVTM-0027). `log_set` keeps
refusing a finished Session.
"""
from __future__ import annotations

import sqlite3
import time
from datetime import date
from fractions import Fraction

import pytest

from core.db import connect, run_migrations
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training import session_backfill
from core.training.completeness import habit_day_completeness
from core.training.programs import create_card, create_program
from core.training.session_backfill import backfill_set
from core.training.session_correction import correct_set
from core.training.session_log import log_set, session_detail, void_set
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot
from tests.old_schema_seed import seed_session

_ESTABLISHED = date(2020, 1, 1)
_DAY = date(2026, 3, 2)
_TODAY = date(2030, 1, 1)


def _program(conn: sqlite3.Connection) -> tuple[int, int]:
    """`(habit_id, program_id)`: a Habit-linked Program with one 5x8-12@135 Slot."""
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES ('press', 'Press', 'beginner', '[]', '[]')"
    ).lastrowid
    conn.commit()
    habit_id = create_habit(
        conn, area_id, "Gym", ScheduleKind.WEEKDAY_SET, _ESTABLISHED, weekdays=frozenset(range(7))
    )
    program_id = create_program(conn, area_id, "PPL", habit_id=habit_id, today=_ESTABLISHED)
    card_id = create_card(conn, program_id, "Push")
    create_slot(conn, card_id, exercise_id, 5, 8, 12, 135)
    return habit_id, program_id


def _session(conn: sqlite3.Connection, program_id: int) -> tuple[int, int]:
    session_id = open_session(conn, program_id, _DAY, source=Source.SCRIPT)
    ps_id = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]["id"]
    return session_id, ps_id


def _finished_with_one_set(conn: sqlite3.Connection) -> tuple[int, int, int, int]:
    habit_id, program_id = _program(conn)
    session_id, ps_id = _session(conn, program_id)
    log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
    finish_session(conn, session_id, today=_TODAY)
    return habit_id, program_id, session_id, ps_id


def _backfill(conn, session_id, ps_id, reps=10, load=135, rir=None) -> int:
    return backfill_set(
        conn, session_id, ps_id, reps, load, rir=rir, source=Source.WEB, today=_TODAY
    )


def _live(conn: sqlite3.Connection, ps_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM logged_set WHERE prescribed_set_id = ? AND voided_at IS NULL ORDER BY set_no",
        (ps_id,),
    ).fetchall()


class TestBackfillAppends:
    def test_appends_at_the_next_set_no_with_the_values_given(self, conn):
        _, _, session_id, ps_id = _finished_with_one_set(conn)
        new_id = _backfill(conn, session_id, ps_id, reps=9, load=140, rir=1)
        rows = _live(conn, ps_id)
        assert [r["set_no"] for r in rows] == [1, 2]
        added = rows[1]
        assert (added["id"], added["reps"], added["load"], added["rir"], added["source"]) == (
            new_id, 9, 140, 1, "web",
        )

    def test_set_no_never_reuses_a_voided_number(self, conn):
        _, _, session_id, ps_id = _finished_with_one_set(conn)
        second = _backfill(conn, session_id, ps_id)
        void_set(conn, session_id, second, today=_TODAY)
        third = _backfill(conn, session_id, ps_id)
        assert conn.execute("SELECT set_no FROM logged_set WHERE id = ?", (third,)).fetchone()[0] == 3

    def test_stamps_logged_at_after_finished_at(self, conn):
        _, _, session_id, ps_id = _finished_with_one_set(conn)
        time.sleep(0.01)
        new_id = _backfill(conn, session_id, ps_id)
        finished_at = conn.execute(
            "SELECT finished_at FROM session WHERE id = ?", (session_id,)
        ).fetchone()[0]
        logged_at = conn.execute("SELECT logged_at FROM logged_set WHERE id = ?", (new_id,)).fetchone()[0]
        assert logged_at is not None
        assert logged_at > finished_at

    def test_a_set_logged_before_finishing_is_stamped_before_finished_at(self, conn):
        _, _, session_id, ps_id = _finished_with_one_set(conn)
        finished_at = conn.execute(
            "SELECT finished_at FROM session WHERE id = ?", (session_id,)
        ).fetchone()[0]
        first = _live(conn, ps_id)[0]
        assert first["logged_at"] is not None
        assert first["logged_at"] <= finished_at

    def test_a_correction_keeps_its_originals_logged_at(self, conn):
        _, _, session_id, ps_id = _finished_with_one_set(conn)
        time.sleep(0.01)
        added = _backfill(conn, session_id, ps_id)
        stamp = conn.execute("SELECT logged_at FROM logged_set WHERE id = ?", (added,)).fetchone()[0]
        replacement = correct_set(
            conn, session_id, added, reps=11, load=135, rir=None, today=_TODAY, source=Source.WEB
        )
        assert conn.execute(
            "SELECT logged_at FROM logged_set WHERE id = ?", (replacement,)
        ).fetchone()[0] == stamp

    def test_log_set_still_refuses_a_finished_session(self, conn):
        _, _, session_id, ps_id = _finished_with_one_set(conn)
        with pytest.raises(ValueError, match="already finished"):
            log_set(conn, session_id, ps_id, 10, 135, source=Source.WEB)


class TestBackfillRefuses:
    def test_an_open_session_is_refused_with_a_reason(self, conn):
        _, program_id = _program(conn)
        session_id, ps_id = _session(conn, program_id)
        with pytest.raises(ValueError, match="not finished"):
            _backfill(conn, session_id, ps_id)
        assert _live(conn, ps_id) == []

    def test_a_voided_session_is_refused_with_a_reason(self, conn):
        _, _, session_id, ps_id = _finished_with_one_set(conn)
        void_session(conn, session_id, today=_TODAY)
        with pytest.raises(ValueError, match="voided"):
            _backfill(conn, session_id, ps_id)

    def test_a_prescribed_set_of_another_session_is_refused(self, conn):
        _, program_id, session_id, _ = _finished_with_one_set(conn)
        other_session = open_session(conn, program_id, date(2026, 3, 3), source=Source.SCRIPT)
        other_ps = session_detail(conn, other_session)["exercises"][0]["prescribed_set"]["id"]
        with pytest.raises(ValueError, match="does not belong"):
            _backfill(conn, session_id, other_ps)

    @pytest.mark.parametrize(
        ("reps", "load", "rir"),
        [
            (-1, 135, None), (10, -1, None), (True, 135, None), (10, True, None),
            (10.0, 135, None), (10, 135.5, None), (10, 135, 4), (10, 135, True), (10, 135, 1.0),
        ],
    )
    def test_a_bad_amount_or_effort_writes_nothing(self, conn, reps, load, rir):
        _, _, session_id, ps_id = _finished_with_one_set(conn)
        with pytest.raises(ValueError):
            _backfill(conn, session_id, ps_id, reps=reps, load=load, rir=rir)
        assert len(_live(conn, ps_id)) == 1


class TestBackfillRaisesTheDay:
    def test_completeness_rises_with_each_added_set(self, conn):
        habit_id, _, session_id, ps_id = _finished_with_one_set(conn)
        assert habit_day_completeness(conn, habit_id, _DAY) == Fraction(1, 5)
        _backfill(conn, session_id, ps_id)
        assert habit_day_completeness(conn, habit_id, _DAY) == Fraction(2, 5)
        for _ in range(3):
            _backfill(conn, session_id, ps_id)
        assert habit_day_completeness(conn, habit_id, _DAY) == Fraction(1)


class TestRepairHook:
    def test_routes_on_backfill_with_todays_date_and_the_sessions_day(
        self, conn, monkeypatch: pytest.MonkeyPatch
    ):
        _, _, session_id, ps_id = _finished_with_one_set(conn)
        calls: list[tuple[date, date]] = []
        monkeypatch.setattr(
            session_backfill, "on_backfill", lambda c, today, repaired_on: calls.append((today, repaired_on))
        )
        _backfill(conn, session_id, ps_id)
        assert calls == [(_TODAY, _DAY)]

    def test_never_calls_on_correction(self, conn, monkeypatch: pytest.MonkeyPatch):
        import core.repair_hooks as hooks

        _, _, session_id, ps_id = _finished_with_one_set(conn)
        called: list[str] = []
        monkeypatch.setattr(hooks, "on_correction", lambda *a, **k: called.append("correction"))
        monkeypatch.setattr(session_backfill, "on_backfill", lambda *a, **k: called.append("backfill"))
        _backfill(conn, session_id, ps_id)
        assert called == ["backfill"]

    def test_a_backfill_leaves_the_level_the_fold_of_the_log(self, conn):
        """LVTM-0040 (was: "a Backfill never lowers the peak"). There is no
        stored peak: a dead `xp_high_water` far above any fold must not prop
        the Level up after a set Backfill."""
        from core.economy.level import level, level_curve_floor

        _, _, session_id, ps_id = _finished_with_one_set(conn)
        conn.execute("UPDATE economy_state SET xp_high_water = 10000 WHERE id = 1")
        conn.commit()
        _backfill(conn, session_id, ps_id)
        assert level(conn, _TODAY) < level_curve_floor(10000)


class TestMigration0042:
    def test_old_rows_stay_null_and_the_column_is_a_plain_add(self, tmp_path):
        """A database at 0041 with a logged set migrates to 0042 without
        inventing a `logged_at` for the existing row."""
        db = connect(tmp_path / "old.db")
        scratch = tmp_path / "migrations"
        scratch.mkdir()
        from core.db import MIGRATIONS_DIR

        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if path.name < "0042":
                (scratch / path.name).write_text(path.read_text())
        run_migrations(db, scratch)
        session_id, ps_id = seed_session(db)
        db.execute(
            "INSERT INTO logged_set (session_id, prescribed_set_id, set_no, reps, load, source) "
            "VALUES (?, ?, 1, 10, 135, 'script')",
            (session_id, ps_id),
        )
        db.commit()
        (scratch / "0042_logged_set_logged_at.sql").write_text(
            (MIGRATIONS_DIR / "0042_logged_set_logged_at.sql").read_text()
        )
        assert run_migrations(db, scratch) == ["0042_logged_set_logged_at.sql"]
        assert db.execute("SELECT logged_at FROM logged_set").fetchone()[0] is None
