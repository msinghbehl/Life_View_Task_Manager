"""Logged sets, RIR and `session_detail`'s completeness counts (ticket
107b) -- `core.training.session_log`."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail, set_rir, void_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot
from core.sources import Source

# Establishment date for test Programs: deliberately earlier than every
# date any test in this file uses, so `resolve_active_as_of` always finds a
# version in force. Tests that care about establishment pass their own.
_ESTABLISHED = date(2020, 1, 1)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, slug: str = "bench_press") -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title()),
    )
    conn.commit()
    return cursor.lastrowid


_exercise_slug_counter = 0


def _open_session_with_one_slot(conn: sqlite3.Connection) -> tuple[int, int]:
    """`(session_id, prescribed_set_id)` for a fresh, still-open Session
    against a single 3x8-12@135 Slot."""
    global _exercise_slug_counter
    _exercise_slug_counter += 1
    exercise_id = _make_exercise(conn, f"bench_press_{_exercise_slug_counter}")
    program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
    card_id = create_card(conn, program_id, "Push")
    create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
    session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
    prescribed_set_id = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]["id"]
    return session_id, prescribed_set_id


class TestLogSet:
    def test_log_set_increments_set_no(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        log_set(conn, session_id, ps_id, 9, 135, source=Source.SCRIPT)
        rows = conn.execute(
            "SELECT set_no FROM logged_set WHERE prescribed_set_id = ? ORDER BY set_no", (ps_id,)
        ).fetchall()
        assert [r["set_no"] for r in rows] == [1, 2]

    def test_log_set_rejects_a_prescribed_set_from_another_session(
        self, conn: sqlite3.Connection
    ):
        session_id, _ = _open_session_with_one_slot(conn)
        _, other_ps_id = _open_session_with_one_slot(conn)
        with pytest.raises(ValueError):
            log_set(conn, session_id, other_ps_id, 10, 135, source=Source.SCRIPT)

    def test_log_set_rejects_negative_reps(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        with pytest.raises(ValueError):
            log_set(conn, session_id, ps_id, -1, 135, source=Source.SCRIPT)

    def test_log_set_rejects_a_float_load(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        with pytest.raises(ValueError):
            log_set(conn, session_id, ps_id, 10, 13.5, source=Source.SCRIPT)

    def test_log_set_is_refused_once_the_session_is_finished(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        finish_session(conn, session_id, today=date(2030, 1, 1))
        with pytest.raises(ValueError):
            log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)


class TestVoidSet:
    def test_a_voided_set_does_not_count_toward_logged_sets(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        logged_id_1 = log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        log_set(conn, session_id, ps_id, 9, 135, source=Source.SCRIPT)

        detail_before = session_detail(conn, session_id)
        assert detail_before["logged_sets"] == 2

        void_set(conn, session_id, logged_id_1, today=date(2030, 1, 1))

        detail_after = session_detail(conn, session_id)
        assert detail_after["logged_sets"] == 1

    def test_voiding_is_reversible_by_record_the_row_survives(
        self, conn: sqlite3.Connection
    ):
        session_id, ps_id = _open_session_with_one_slot(conn)
        logged_id = log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        void_set(conn, session_id, logged_id, today=date(2030, 1, 1))

        row = conn.execute("SELECT * FROM logged_set WHERE id = ?", (logged_id,)).fetchone()
        assert row is not None  # never hard-deleted
        assert row["voided_at"] is not None
        assert row["reps"] == 10  # the original record is untouched, only flagged

    def test_voiding_an_already_voided_set_is_refused(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        logged_id = log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        void_set(conn, session_id, logged_id, today=date(2030, 1, 1))
        with pytest.raises(ValueError):
            void_set(conn, session_id, logged_id, today=date(2030, 1, 1))

    def test_void_set_is_allowed_once_the_session_is_finished(self, conn: sqlite3.Connection):
        """⚠️ Ticket 109 (LVTM-0034) reverses this: voiding a logged set
        can only ever LOWER a graded day's Completeness, never inflate
        it, so it is safe -- and necessary -- to allow post-finish, as the
        one lowers-only Correction (LVTM-0025) `void_set` itself
        implements. `log_set`/`set_rir` are unaffected and still refuse a
        finished Session (see their own classes below) -- only voiding an
        *existing* set is carved out."""
        session_id, ps_id = _open_session_with_one_slot(conn)
        logged_id = log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        finish_session(conn, session_id, today=date(2030, 1, 1))
        void_set(conn, session_id, logged_id, today=date(2030, 1, 1))
        row = conn.execute("SELECT voided_at FROM logged_set WHERE id = ?", (logged_id,)).fetchone()
        assert row["voided_at"] is not None

    def test_void_set_still_refuses_against_a_voided_session(self, conn: sqlite3.Connection):
        from core.training.sessions import void_session

        session_id, ps_id = _open_session_with_one_slot(conn)
        logged_id = log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        void_session(conn, session_id, today=date(2030, 1, 1))
        with pytest.raises(ValueError):
            void_set(conn, session_id, logged_id, today=date(2030, 1, 1))


class TestSetNoStaysMonotonicAfterAVoid:
    """H1: `set_no` used to be `COUNT(live rows) + 1`, which REUSES a
    set_no the instant a middle set is voided -- log 3, void #2, log
    again used to give live set_nos [1, 3, 3]. Every test in the suite
    passed against both the bug and the fix, which was the real defect
    the validator flagged. This is the test that actually distinguishes
    them."""

    def test_voiding_a_middle_set_then_logging_again_never_repeats_a_set_no(
        self, conn: sqlite3.Connection
    ):
        session_id, ps_id = _open_session_with_one_slot(conn)
        log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)  # set_no 1
        middle_id = log_set(conn, session_id, ps_id, 9, 135, source=Source.SCRIPT)  # set_no 2
        log_set(conn, session_id, ps_id, 8, 135, source=Source.SCRIPT)  # set_no 3

        void_set(conn, session_id, middle_id, today=date(2030, 1, 1))
        log_set(conn, session_id, ps_id, 7, 135, source=Source.SCRIPT)  # must be set_no 4

        live_set_nos = [
            r["set_no"]
            for r in conn.execute(
                "SELECT set_no FROM logged_set WHERE prescribed_set_id = ? "
                "AND voided_at IS NULL ORDER BY set_no",
                (ps_id,),
            ).fetchall()
        ]
        assert live_set_nos == [1, 3, 4]
        assert len(set(live_set_nos)) == len(live_set_nos)  # no duplicate, ever

    def test_the_unique_index_itself_refuses_a_duplicate_set_no(
        self, conn: sqlite3.Connection
    ):
        """Belt-and-braces (migration `0031`): bypass `log_set` entirely
        and hit raw SQL, proving the DB-level guarantee holds independent
        of the Python-side computation."""
        session_id, ps_id = _open_session_with_one_slot(conn)
        log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)  # set_no 1
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO logged_set (session_id, prescribed_set_id, set_no, reps, load, "
                "source) VALUES (?, ?, 1, 5, 100, 'script')",
                (session_id, ps_id),
            )
        conn.rollback()


class TestSourceIsActuallyWired:
    """H2: mirrors `tests/test_sessions.py::TestSourceIsActuallyWired` --
    the pre-existing keyword-only tests below only proved `log_set`
    REQUIRES `source`, never that the stored value is the one passed.
    Hardcoding `logged_set.source` to `'bot'` survived the full 3428-test
    suite."""

    @pytest.mark.parametrize("source", [Source.WEB, Source.SCRIPT])
    def test_log_set_persists_the_source_it_was_given(
        self, conn: sqlite3.Connection, source: Source
    ):
        session_id, ps_id = _open_session_with_one_slot(conn)
        logged_id = log_set(conn, session_id, ps_id, 10, 135, source=source)
        row = conn.execute(
            "SELECT source FROM logged_set WHERE id = ?", (logged_id,)
        ).fetchone()
        assert row["source"] == source.value


class TestSetRir:
    def test_set_rir_records_the_value(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        set_rir(conn, session_id, ps_id, 1)
        detail = session_detail(conn, session_id)
        assert detail["exercises"][0]["rir"] == 1

    def test_set_rir_overwrites_rather_than_appending(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        set_rir(conn, session_id, ps_id, 3)
        set_rir(conn, session_id, ps_id, 0)
        rows = conn.execute(
            "SELECT rir FROM session_rir WHERE prescribed_set_id = ?", (ps_id,)
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["rir"] == 0

    @pytest.mark.parametrize("bad_rir", [2, 4, -1, 5])
    def test_set_rir_rejects_off_list_values(self, conn: sqlite3.Connection, bad_rir: int):
        session_id, ps_id = _open_session_with_one_slot(conn)
        with pytest.raises(ValueError):
            set_rir(conn, session_id, ps_id, bad_rir)

    def test_set_rir_is_refused_once_the_session_is_finished(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        finish_session(conn, session_id, today=date(2030, 1, 1))
        with pytest.raises(ValueError):
            set_rir(conn, session_id, ps_id, 1)

    @pytest.mark.parametrize("rir", [0, 3])
    def test_set_rirs_first_ever_insert_stores_the_given_value(
        self, conn: sqlite3.Connection, rir: int
    ):
        """M7: the INSERT branch (no existing row yet) was only ever
        exercised with `rir=1` -- hardcoding the inserted value to `1`
        survived the suite. `test_set_rir_overwrites_rather_than_appending`
        above only exercises the UPDATE branch's second call."""
        session_id, ps_id = _open_session_with_one_slot(conn)
        set_rir(conn, session_id, ps_id, rir)
        row = conn.execute(
            "SELECT rir FROM session_rir WHERE prescribed_set_id = ?", (ps_id,)
        ).fetchone()
        assert row["rir"] == rir


class TestSourceIsKeywordOnlyWithNoDefault:
    def test_log_set_requires_source_as_a_keyword(self, conn: sqlite3.Connection):
        session_id, ps_id = _open_session_with_one_slot(conn)
        with pytest.raises(TypeError):
            log_set(conn, session_id, ps_id, 10, 135)  # type: ignore[call-arg]

    def test_log_set_rejects_source_as_a_positional_argument(
        self, conn: sqlite3.Connection
    ):
        session_id, ps_id = _open_session_with_one_slot(conn)
        with pytest.raises(TypeError):
            log_set(conn, session_id, ps_id, 10, 135, Source.SCRIPT)  # type: ignore[misc]


class TestSessionDetailCompleteness:
    def test_prescribed_sets_is_the_sum_of_target_sets(self, conn: sqlite3.Connection):
        exercise_id = _make_exercise(conn)
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        create_slot(conn, card_id, exercise_id, 4, 6, 10, 225)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)

        detail = session_detail(conn, session_id)
        assert detail["prescribed_sets"] == 7  # 3 + 4
        assert detail["logged_sets"] == 0

    def test_logged_sets_counts_only_live_sets_across_all_exercises(
        self, conn: sqlite3.Connection
    ):
        session_id, ps_id = _open_session_with_one_slot(conn)
        log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        log_set(conn, session_id, ps_id, 9, 135, source=Source.SCRIPT)
        voided_id = log_set(conn, session_id, ps_id, 8, 135, source=Source.SCRIPT)
        void_set(conn, session_id, voided_id, today=date(2030, 1, 1))

        detail = session_detail(conn, session_id)
        assert detail["logged_sets"] == 2


class TestPerExerciseLoggedSetsMatchesTheTopLevelWord:
    """L3: `logged_sets` must mean ONE thing. By default, each exercise's
    own `exercises[i]["logged_sets"]` list excludes voided rows too --
    hiding voided rows from that list (while the top-level count already
    excluded them) used to survive the suite, because nothing compared
    the two. `include_voided=True` is the explicit audit escape hatch."""

    def test_per_exercise_list_excludes_voided_rows_by_default(
        self, conn: sqlite3.Connection
    ):
        session_id, ps_id = _open_session_with_one_slot(conn)
        live_id = log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        voided_id = log_set(conn, session_id, ps_id, 8, 135, source=Source.SCRIPT)
        void_set(conn, session_id, voided_id, today=date(2030, 1, 1))

        detail = session_detail(conn, session_id)
        logged_ids = [row["id"] for row in detail["exercises"][0]["logged_sets"]]
        assert logged_ids == [live_id]

    def test_include_voided_true_exposes_the_full_audit_list(
        self, conn: sqlite3.Connection
    ):
        session_id, ps_id = _open_session_with_one_slot(conn)
        live_id = log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        voided_id = log_set(conn, session_id, ps_id, 8, 135, source=Source.SCRIPT)
        void_set(conn, session_id, voided_id, today=date(2030, 1, 1))

        detail = session_detail(conn, session_id, include_voided=True)
        logged_ids = {row["id"] for row in detail["exercises"][0]["logged_sets"]}
        assert logged_ids == {live_id, voided_id}
        # The top-level count is unaffected either way -- a voided set
        # was never live to begin with.
        assert detail["logged_sets"] == 1


class TestRirRefusesABool:
    """⚠️ `True == 1` and `False == 0` in Python, so a bare membership test
    `rir in (0, 1, 3)` ACCEPTS a bool and stores `True` as `1` -- inventing
    "1-2 reps left" out of a JSON `true`. Found in ticket 107c's route review,
    in 107b's own `core` code, which already guards `reps` and `load` this way
    and had missed `rir`.

    Progression (ticket 108) sizes a load jump off RIR, so a laundered `true`
    would put real weight on the bar for a reason nobody reported.
    """

    def test_set_rir_refuses_true(self, conn: sqlite3.Connection):
        session_id, prescribed_set_id = _open_session_with_one_slot(conn)
        with pytest.raises(ValueError, match="rir must be one of"):
            set_rir(conn, session_id, prescribed_set_id, True)  # noqa: FBT003

    def test_set_rir_refuses_false(self, conn: sqlite3.Connection):
        session_id, prescribed_set_id = _open_session_with_one_slot(conn)
        with pytest.raises(ValueError, match="rir must be one of"):
            set_rir(conn, session_id, prescribed_set_id, False)  # noqa: FBT003

    def test_nothing_is_stored_when_a_bool_is_refused(self, conn: sqlite3.Connection):
        session_id, prescribed_set_id = _open_session_with_one_slot(conn)
        with pytest.raises(ValueError):
            set_rir(conn, session_id, prescribed_set_id, True)  # noqa: FBT003
        rows = conn.execute("SELECT COUNT(*) FROM session_rir").fetchone()[0]
        assert rows == 0
