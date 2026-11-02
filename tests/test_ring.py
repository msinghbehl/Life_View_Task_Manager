"""`core.training.ring.next_card` -- the Program rotation fold (ticket 107b;
LVTM-0032). No stored cursor, no date arithmetic; see that module's
docstring."""
from __future__ import annotations

import inspect
import sqlite3
from datetime import date, timedelta

import pytest

from core.training.programs import create_card, create_program, delete_program
from core.training.ring import next_card
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot
from core.sources import Source

# Establishment date for test Programs: deliberately earlier than every
# date any test in this file uses, so `resolve_active_as_of` always finds a
# version in force. Tests that care about establishment pass their own.
_ESTABLISHED = date(2020, 1, 1)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, slug: str) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title()),
    )
    conn.commit()
    return cursor.lastrowid


def _three_card_program(conn: sqlite3.Connection) -> tuple[int, int, int, int]:
    """A Program with three Cards (A/B/C, each with one Slot), returned as
    `(program_id, card_a, card_b, card_c)`."""
    exercise_id = _make_exercise(conn, "bench_press")
    program_id = create_program(conn, _area_id(conn), "PPL", today=_ESTABLISHED)
    card_a = create_card(conn, program_id, "A")
    card_b = create_card(conn, program_id, "B")
    card_c = create_card(conn, program_id, "C")
    for card_id in (card_a, card_b, card_c):
        create_slot(conn, card_id, exercise_id, 3, 8, 12, 100)
    return program_id, card_a, card_b, card_c


class TestRingIsAFold:
    def test_ring_starts_at_the_first_card(self, conn: sqlite3.Connection):
        program_id, card_a, _, _ = _three_card_program(conn)
        assert next_card(conn, program_id)["id"] == card_a

    def test_finishing_sessions_rotates_through_the_cards(self, conn: sqlite3.Connection):
        program_id, card_a, card_b, card_c = _three_card_program(conn)
        day = date(2026, 1, 1)

        s1 = open_session(conn, program_id, day, source=Source.SCRIPT)
        assert next_card(conn, program_id)["id"] == card_a  # not yet finished
        finish_session(conn, s1, today=date(2030, 1, 1))
        assert next_card(conn, program_id)["id"] == card_b

        s2 = open_session(conn, program_id, day + timedelta(days=1), source=Source.SCRIPT)
        finish_session(conn, s2, today=date(2030, 1, 1))
        assert next_card(conn, program_id)["id"] == card_c

        s3 = open_session(conn, program_id, day + timedelta(days=2), source=Source.SCRIPT)
        finish_session(conn, s3, today=date(2030, 1, 1))
        assert next_card(conn, program_id)["id"] == card_a  # wraps

        s4 = open_session(conn, program_id, day + timedelta(days=3), source=Source.SCRIPT)
        finish_session(conn, s4, today=date(2030, 1, 1))
        assert next_card(conn, program_id)["id"] == card_b

    def test_voiding_a_finished_session_rewinds_the_ring(self, conn: sqlite3.Connection):
        """Finish A, B, C, A, B (five Sessions); void the SECOND Session
        (the first B) -- the ring returns to B -- ticket 107's own worked
        example ("Finish A, B, C, A. Void the second Session; next card
        returns to B").

        Mutant this proves dead: a stored cursor advanced by
        `finish_session` (`cursor = (cursor + 1) % len(cards)`) and never
        touched by `void_session` reproduces the fold exactly as long as
        nothing is ever voided -- after these five finishes it also reads
        C, matching the true fold. Only the void step tells them apart: a
        stored cursor has no way to "give back" the step voiding session 2
        should undo, so it stays at C; the true fold recomputes
        `finished_sessions` (now 4, since one of the five no longer
        counts) and returns `cards[4 % 3] == B`.
        """
        program_id, card_a, card_b, card_c = _three_card_program(conn)
        day = date(2026, 1, 1)

        sessions = []
        for offset in range(5):  # finishes A, B, C, A, B in that order
            sid = open_session(conn, program_id, day + timedelta(days=offset), source=Source.SCRIPT)
            finish_session(conn, sid, today=date(2030, 1, 1))
            sessions.append(sid)
        assert next_card(conn, program_id)["id"] == card_c  # 5 finished -> index 2 -> C

        # Void the SECOND session (the first B).
        void_session(conn, sessions[1], today=date(2030, 1, 1))
        # 4 live-finished sessions now count -> index 4 % 3 == 1 -> B.
        assert next_card(conn, program_id)["id"] == card_b

    def test_voiding_the_most_recent_finished_session_rewinds_by_one(
        self, conn: sqlite3.Connection
    ):
        program_id, card_a, card_b, card_c = _three_card_program(conn)
        day = date(2026, 1, 1)
        s1 = open_session(conn, program_id, day, source=Source.SCRIPT)
        finish_session(conn, s1, today=date(2030, 1, 1))
        assert next_card(conn, program_id)["id"] == card_b

        void_session(conn, s1, today=date(2030, 1, 1))
        assert next_card(conn, program_id)["id"] == card_a

    def test_an_abandoned_session_does_not_advance_the_ring(self, conn: sqlite3.Connection):
        program_id, card_a, card_b, _ = _three_card_program(conn)
        day = date(2026, 1, 1)
        open_session(conn, program_id, day, source=Source.SCRIPT)  # never finished
        assert next_card(conn, program_id)["id"] == card_a

    def test_no_live_cards_raises(self, conn: sqlite3.Connection):
        program_id = create_program(conn, _area_id(conn), "Empty", today=_ESTABLISHED)
        with pytest.raises(ValueError):
            next_card(conn, program_id)

    def test_next_card_refuses_a_soft_deleted_program_even_with_live_cards(
        self, conn: sqlite3.Connection
    ):
        """M2: `delete_program` does not cascade to Cards, so a
        soft-deleted Program can still have live Cards. Checking `cards`
        BEFORE validating the Program let `next_card` silently answer for
        a dead Program instead of raising -- 107c/108 call `next_card`
        directly, so this would have handed them a real Card id for a
        Program that no longer exists."""
        program_id, card_a, _, _ = _three_card_program(conn)
        delete_program(conn, program_id)
        with pytest.raises(ValueError):
            next_card(conn, program_id)


class TestRingIgnoresDates:
    def test_a_nine_day_gap_advances_the_ring_by_exactly_one_step(
        self, conn: sqlite3.Connection
    ):
        program_id, card_a, card_b, _ = _three_card_program(conn)
        s1 = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)
        finish_session(conn, s1, today=date(2030, 1, 1))
        # Skip nine days -- the ring must not care.
        s2 = open_session(conn, program_id, date(2026, 1, 10), source=Source.SCRIPT)
        detail_card = conn.execute(
            "SELECT card_id FROM session WHERE id = ?", (s2,)
        ).fetchone()["card_id"]
        assert detail_card == card_b

    def test_a_wildly_separated_gap_still_advances_by_exactly_one_step(
        self, conn: sqlite3.Connection
    ):
        program_id, card_a, card_b, _ = _three_card_program(conn)
        s1 = open_session(conn, program_id, date(2020, 1, 1), source=Source.SCRIPT)
        finish_session(conn, s1, today=date(2030, 1, 1))
        # A multi-year gap -- still exactly one ring step forward.
        s2 = open_session(conn, program_id, date(2026, 9, 29), source=Source.SCRIPT)
        detail_card = conn.execute(
            "SELECT card_id FROM session WHERE id = ?", (s2,)
        ).fetchone()["card_id"]
        assert detail_card == card_b

    def test_next_card_source_contains_no_date_arithmetic(self):
        """Static check backing the functional tests above: `next_card`'s
        own source never imports or calls anything date-shaped."""
        import core.training.ring as ring_module

        source = inspect.getsource(ring_module.next_card)
        for forbidden in (
            "timedelta",
            "date.today",
            "datetime.now",
            "strftime",
            "occurred_on",
            "weekday",
            "toordinal",
            "fromisoformat",
            "days",
        ):
            assert forbidden not in source, f"next_card must not use {forbidden!r}"
