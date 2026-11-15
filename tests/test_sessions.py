"""Session lifecycle and the freeze (ticket 107b; LVTM-0032) --
`core.training.sessions`. The ring-advancement side of this is covered in
`tests/test_ring.py`; the logged-set/RIR side lives in
`tests/test_session_log.py`."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.training.programs import create_card, create_program
from core.training.session_log import session_detail
from core.training.sessions import finish_session, get_session, open_session, void_session
from core.training.slots import create_slot, delete_slot, edit_slot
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


def _program_with_one_slot(conn: sqlite3.Connection) -> tuple[int, int, int]:
    """`(program_id, card_id, slot_id)` -- a single-card, single-slot
    Program: 3x8-12 @ 135."""
    exercise_id = _make_exercise(conn)
    program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
    card_id = create_card(conn, program_id, "Push")
    slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
    return program_id, card_id, slot_id


class TestOpenSessionFreezesTheCard:
    def test_open_session_copies_live_slots_onto_prescribed_set(
        self, conn: sqlite3.Connection
    ):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)

        session = get_session(conn, session_id)
        assert session["card_id"] == card_id
        assert session["occurred_on"] == "2026-01-01"
        assert session["finished_at"] is None

        detail = session_detail(conn, session_id)
        assert detail["prescribed_sets"] == 3  # target_sets from the one slot
        assert len(detail["exercises"]) == 1
        prescribed = detail["exercises"][0]["prescribed_set"]
        assert prescribed["rep_lo"] == 8
        assert prescribed["rep_hi"] == 12
        assert prescribed["load"] == 135

    def test_open_session_copies_each_slots_own_position_not_a_constant(
        self, conn: sqlite3.Connection
    ):
        """M3: `prescribed_set.position` was never asserted -- writing a
        constant `0` for every row survived the whole suite. Uses two
        Slots so a constant would visibly collide the two copied rows'
        positions instead of just happening to match."""
        exercise_id = _make_exercise(conn)
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        create_slot(conn, card_id, _make_exercise(conn, "row"), 4, 6, 10, 225)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)

        rows = conn.execute(
            "SELECT exercise_id, position FROM prescribed_set WHERE session_id = ? "
            "ORDER BY position",
            (session_id,),
        ).fetchall()
        assert [r["position"] for r in rows] == [0, 1]


class TestTheFreezeHolds:
    """The freeze test named explicitly in the ticket: open, finish, then
    mutate the Card's Slot every way possible -- load, exercise, and
    soft-delete -- and confirm the already-frozen Session is untouched.

    Every assertion below runs against the REAL `session_detail` -- the
    class used to also carry a monkeypatch-the-name "mutant" test
    claiming to prove these bite, but that test called the monkeypatched
    name it had just installed rather than the production function,
    which never actually ran (M1, fix pass). It has been removed rather
    than replaced with another instance of the same anti-pattern; the
    tests below are what actually bite -- proven by having reproduced the
    `session -> card -> slot` join mutant against the real
    `core.training.session_log.session_detail` directly and watched each one fail
    (see the fix-pass report), not by monkeypatching a name and calling
    it back.
    """

    def test_editing_the_slots_load_after_finish_does_not_touch_the_frozen_session(
        self, conn: sqlite3.Connection
    ):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        finish_session(conn, session_id, today=date(2030, 1, 1))

        edit_slot(conn, slot_id, load=999)

        detail = session_detail(conn, session_id)
        assert detail["exercises"][0]["prescribed_set"]["load"] == 135

    def test_editing_the_slots_exercise_after_finish_does_not_touch_the_frozen_session(
        self, conn: sqlite3.Connection
    ):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        original_exercise_id = conn.execute(
            "SELECT exercise_id FROM slot WHERE id = ?", (slot_id,)
        ).fetchone()["exercise_id"]
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        finish_session(conn, session_id, today=date(2030, 1, 1))

        new_exercise_id = _make_exercise(conn, "overhead_press")
        edit_slot(conn, slot_id, exercise_id=new_exercise_id)

        detail = session_detail(conn, session_id)
        assert detail["exercises"][0]["prescribed_set"]["exercise_id"] == original_exercise_id

    def test_soft_deleting_the_slot_after_finish_does_not_touch_the_frozen_session(
        self, conn: sqlite3.Connection
    ):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        finish_session(conn, session_id, today=date(2030, 1, 1))
        create_slot(conn, card_id, _make_exercise(conn, "row"), 3, 8, 12, 135)  # 153 D6

        delete_slot(conn, slot_id)

        detail = session_detail(conn, session_id)
        assert detail["prescribed_sets"] == 3
        assert len(detail["exercises"]) == 1
        assert detail["exercises"][0]["prescribed_set"]["load"] == 135

    def test_the_freeze_holds_even_editing_all_three_at_once(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        finish_session(conn, session_id, today=date(2030, 1, 1))

        new_exercise_id = _make_exercise(conn, "incline_bench")
        edit_slot(conn, slot_id, load=1, exercise_id=new_exercise_id, rep_lo=1, rep_hi=1)
        create_slot(conn, card_id, _make_exercise(conn, "row"), 3, 8, 12, 135)  # 153 D6
        delete_slot(conn, slot_id)

        detail = session_detail(conn, session_id)
        prescribed = detail["exercises"][0]["prescribed_set"]
        assert prescribed["load"] == 135
        assert prescribed["rep_lo"] == 8
        assert prescribed["rep_hi"] == 12

class TestOneOpenSessionPerDay:
    def test_a_second_open_for_the_same_day_returns_the_same_session(
        self, conn: sqlite3.Connection
    ):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        s1 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        s2 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        assert s1 == s2

        rows = conn.execute(
            "SELECT COUNT(*) AS n FROM session WHERE program_id = ? AND occurred_on = ?",
            (program_id, "2026-01-01"),
        ).fetchone()
        assert rows["n"] == 1

        prescribed_count = conn.execute(
            "SELECT COUNT(*) AS n FROM prescribed_set WHERE session_id = ?", (s1,)
        ).fetchone()["n"]
        assert prescribed_count == 1  # not doubled

    def test_a_different_day_gets_its_own_session(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        s1 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        s2 = open_session(conn, program_id, date(2026, 1, 2), source=Source.SCRIPT)
        assert s1 != s2

    def test_the_partial_unique_index_itself_refuses_a_second_open_row(
        self, conn: sqlite3.Connection
    ):
        """Bypass `open_session`'s own pre-check entirely and hit raw SQL
        directly, to prove the DB-level guarantee exists independent of
        the Python check -- `ux_session_one_open_per_program_day`
        (migration 0030). If this index were ever dropped, this is the
        test that would catch it even if `open_session`'s own guard logic
        were also accidentally removed."""
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO session (program_id, card_id, occurred_on, source) "
                "VALUES (?, ?, ?, ?)",
                (program_id, card_id, "2026-01-01", "script"),
            )
        conn.rollback()

    def test_an_abandoned_sessions_day_is_reused_by_a_finished_ones_reopen(
        self, conn: sqlite3.Connection
    ):
        """Finishing the day's Session frees the unique index (finished_at
        is no longer NULL), so a caller could open a *second* Session the
        same calendar day only after the first one closes -- not tested
        as a requirement, just documenting the index's actual boundary."""
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        s1 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        finish_session(conn, s1, today=date(2030, 1, 1))
        # No second Card to rotate to would matter here; this only checks
        # that finishing does NOT itself block a later same-day insert at
        # the index level.
        s2 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        assert s2 != s1


class TestAnAbandonedSessionDoesNotAdvance:
    def test_reopening_without_finishing_returns_the_same_session_and_card(
        self, conn: sqlite3.Connection
    ):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        s1 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        s2 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        assert s1 == s2
        assert get_session(conn, s1)["card_id"] == get_session(conn, s2)["card_id"] == card_id

    def test_an_abandoned_session_on_one_day_does_not_move_a_multi_card_ring(
        self, conn: sqlite3.Connection
    ):
        """A single-card Program can never expose a ring-advancement bug
        (index modulo 1 is always 0), so this uses a two-card Program and
        two DIFFERENT days -- opening (never finishing) day 1, then
        opening day 2, must still land on the SAME first Card both times."""
        exercise_id = _make_exercise(conn, "row")
        program_id = create_program(conn, _area_id(conn), "Upper/Lower", today=_ESTABLISHED)
        card_a = create_card(conn, program_id, "Upper")
        card_b = create_card(conn, program_id, "Lower")
        create_slot(conn, card_a, exercise_id, 3, 8, 12, 100)
        create_slot(conn, card_b, exercise_id, 3, 8, 12, 100)

        s1 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        assert get_session(conn, s1)["card_id"] == card_a  # never finished

        s2 = open_session(conn, program_id, date(2026, 1, 2), source=Source.SCRIPT)
        assert get_session(conn, s2)["card_id"] == card_a  # still card A, not B


class TestFinishSession:
    def test_finish_sets_finished_at(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        finish_session(conn, session_id, today=date(2030, 1, 1))
        assert get_session(conn, session_id)["finished_at"] is not None

    def test_a_second_finish_is_refused(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        finish_session(conn, session_id, today=date(2030, 1, 1))
        with pytest.raises(ValueError):
            finish_session(conn, session_id, today=date(2030, 1, 1))

    def test_finishing_a_voided_session_is_refused(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        void_session(conn, session_id, today=date(2030, 1, 1))
        with pytest.raises(ValueError):
            finish_session(conn, session_id, today=date(2030, 1, 1))


class TestVoidSession:
    def test_voiding_twice_is_refused(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        void_session(conn, session_id, today=date(2030, 1, 1))
        with pytest.raises(ValueError):
            void_session(conn, session_id, today=date(2030, 1, 1))

    def test_voiding_survives_as_a_record(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        void_session(conn, session_id, today=date(2030, 1, 1))
        row = get_session(conn, session_id)
        assert row is not None
        assert row["deleted_at"] is not None


class TestSourceIsKeywordOnlyWithNoDefault:
    def test_open_session_requires_source_as_a_keyword(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        with pytest.raises(TypeError):
            open_session(conn, program_id, date(2026, 1, 1))  # type: ignore[call-arg]

    def test_open_session_rejects_source_as_a_positional_argument(
        self, conn: sqlite3.Connection
    ):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        with pytest.raises(TypeError):
            open_session(conn, program_id, date(2026, 1, 1), Source.SCRIPT)  # type: ignore[misc]


class TestSourceIsActuallyWired:
    """H2: the keyword-only tests above only ever proved `open_session`
    REQUIRES a `source` argument, never that the value it stores is the
    one the caller actually passed. A mutation that hardcoded `'bot'` for
    every write survived the entire 3428-test suite. These assert the
    persisted value for at least two distinct sources, through the real
    call path -- exactly CLAUDE.md's own named trap ("every test handed
    `from_voice=True` in by hand rather than exercising the wiring")."""

    @pytest.mark.parametrize("source", [Source.WEB, Source.SCRIPT])
    def test_open_session_persists_the_source_it_was_given(
        self, conn: sqlite3.Connection, source: Source
    ):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=source)
        assert get_session(conn, session_id)["source"] == source.value


class TestOpenSessionRefusesAnEmptyCard:
    """M4: opening a Session against a Card with zero live Slots would
    freeze `prescribed_sets = 0`, which makes ticket 109's
    `Completeness = min(1, logged/prescribed)` divide by zero --
    CLAUDE.md's own `goal_readings.progress` tripwire, reproduced on the
    training side. `open_session` must refuse this outright."""

    def test_open_session_rejects_a_card_with_no_live_slots(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        create_card(conn, program_id, "Push")  # no create_slot call at all
        with pytest.raises(ValueError):
            open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)

    def test_open_session_rejects_a_card_whose_only_slot_was_deleted(
        self, conn: sqlite3.Connection
    ):
        """`delete_slot` refuses a Card's last Slot since ticket 153 (D6), so the
        state is written directly: a Card emptied before that refusal existed."""
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        conn.execute("UPDATE slot SET deleted_at = '2026-01-01T00:00:00.000Z' WHERE id = ?", (slot_id,))
        conn.commit()
        with pytest.raises(ValueError):
            open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)

    def test_a_refused_open_leaves_no_partial_session_behind(self, conn: sqlite3.Connection):
        """The empty-Card check runs BEFORE any row is written -- a
        refusal must not leave a half-open Session with zero
        prescribed_sets sitting in the table."""
        program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
        create_card(conn, program_id, "Push")
        with pytest.raises(ValueError):
            open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        count = conn.execute("SELECT COUNT(*) AS n FROM session").fetchone()["n"]
        assert count == 0


class TestOpenSessionIntegrityErrorRecovery:
    """M5: `open_session`'s `except sqlite3.IntegrityError` branch (a lost
    race between two writers) had zero coverage -- lines that exist only
    to protect a real race were never exercised by anything."""

    def test_a_lost_race_recovers_the_winning_sessions_id(
        self, conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
    ):
        import core.training.sessions as sessions_module

        program_id, card_id, slot_id = _program_with_one_slot(conn)
        existing_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)

        # Simulate a lost race: the pre-insert check misses the row that
        # actually exists (as if another writer's commit hadn't landed
        # yet when this check ran), forcing the real INSERT to hit
        # `ux_session_one_open_per_program_day` and fall into the
        # IntegrityError recovery branch.
        real_check = sessions_module._open_session_for_day
        calls = {"n": 0}

        def _fake_check(conn: sqlite3.Connection, program_id: int, occurred_on: date):
            calls["n"] += 1
            if calls["n"] == 1:
                return None
            return real_check(conn, program_id, occurred_on)

        monkeypatch.setattr(sessions_module, "_open_session_for_day", _fake_check)

        result = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        assert result == existing_id
        # Still exactly one session row for that day -- the race did not
        # create a duplicate.
        count = conn.execute(
            "SELECT COUNT(*) AS n FROM session WHERE program_id = ? AND occurred_on = ?",
            (program_id, "2026-01-01"),
        ).fetchone()["n"]
        assert count == 1


class TestVoidThenReopenSameDay:
    """M6: dropping `deleted_at IS NULL` from `_open_session_for_day`
    survived the suite -- under that mutant, re-opening after voiding a
    Session hands back the VOIDED row instead of creating a fresh one."""

    def test_reopening_after_voiding_creates_a_fresh_session(self, conn: sqlite3.Connection):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        s1 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        void_session(conn, s1, today=date(2030, 1, 1))

        s2 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        assert s2 != s1
        assert get_session(conn, s2)["deleted_at"] is None


class TestFreezeCopyRevalidatesDefenceInDepth:
    """L4: the freeze copy in `open_session` did not re-validate what it
    copies from `slot` -- a float forced into `slot.load` via raw SQL
    (bypassing `create_slot`/`edit_slot`'s own guards) would silently
    propagate into `prescribed_set`, permanent, un-editable history."""

    def test_a_float_load_forced_via_raw_sql_is_refused_at_open(
        self, conn: sqlite3.Connection
    ):
        program_id, card_id, slot_id = _program_with_one_slot(conn)
        # Bypass core.training.slots entirely -- exactly what a real caller
        # accidentally using raw SQL (or a future migration script) could
        # do; `edit_slot` itself refuses a float, so this simulates the
        # one path that doesn't go through it.
        conn.execute("UPDATE slot SET load = 22.5 WHERE id = ?", (slot_id,))
        conn.commit()
        with pytest.raises(ValueError):
            open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
