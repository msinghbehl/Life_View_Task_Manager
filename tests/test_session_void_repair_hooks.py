"""Ticket 109 (LVTM-0034) fix pass -- `core.training.sessions.void_session`'s own
repair-hook wiring (H2a) and the inactive-day laundering path it closes
(H2b). Split from `tests/test_session_repair_hooks.py` to stay under this
project's ~300-line convention, mirroring that file's own split off the
pure-fold tests -- `void_set`/`finish_session`/`correct_prescription`'s
repair-hook coverage (ticket 109's own tests 9/10) stays there unchanged.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.coaching_regen_queue import _month_start, period_key_for
from core.economy_level import xp_high_water
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.training.programs import create_card, create_program
from core.training.session_log import log_set
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot
from core.sources import Source

_ESTABLISHED = date(2020, 1, 1)
_FAR_FUTURE = date(2030, 1, 1)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


_exercise_counter = 0


def _make_exercise(conn: sqlite3.Connection) -> int:
    global _exercise_counter
    _exercise_counter += 1
    slug = f"exercise_{_exercise_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.title()),
    )
    conn.commit()
    return cursor.lastrowid


def _n_per_week_habit(conn: sqlite3.Connection, start: date, n: int = 3) -> int:
    return create_habit(conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK, start, n_per_week=n)


def _linked_program(conn: sqlite3.Connection, habit_id: int, target_sets: int) -> int:
    exercise_id = _make_exercise(conn)
    program_id = create_program(conn, _area_id(conn), "PPL", habit_id=habit_id, today=_ESTABLISHED)
    card_id = create_card(conn, program_id, "Push")
    create_slot(conn, card_id, exercise_id, target_sets, 8, 12, 135)
    return program_id


def _open_log_finish(
    conn: sqlite3.Connection, program_id: int, day: date, logged: int
) -> tuple[int, int]:
    session_id = open_session(conn, program_id, day, source=Source.SCRIPT)
    ps_id = conn.execute(
        "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
    ).fetchone()["id"]
    for _ in range(logged):
        log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
    finish_session(conn, session_id, today=_FAR_FUTURE)
    return session_id, ps_id


def _pending_regen(conn: sqlite3.Connection, repaired_on: date) -> bool:
    key = period_key_for(_month_start(repaired_on))
    row = conn.execute(
        "SELECT id FROM coaching_note_regen_queue WHERE period_key = ? AND processed_at IS NULL",
        (key,),
    ).fetchone()
    return row is not None


class TestVoidSessionLowersXpHighWater:
    """Fix pass (H2a): `void_session` had NO repair hook at all -- voiding
    a full-marks day's Session left `xp_high_water` stale-high while the
    day it was proud of silently went to zero. Routed through
    `on_correction` now, exactly like `void_set`."""

    def test_void_session_can_lower_xp_high_water(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=5)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        session_id, _ = _open_log_finish(conn, program_id, start, logged=5)  # full

        peak_before = xp_high_water(conn)
        assert peak_before > 0

        void_session(conn, session_id, today=_FAR_FUTURE)

        assert xp_high_water(conn) < peak_before

    def test_void_session_queues_a_regeneration(self, conn: sqlite3.Connection):
        """Ticket 109's test 10, extended: `void_session` is a third write
        path that must re-queue a coaching-note regeneration, not just
        `finish`/`void_set`."""
        from core.coaching_note import store_coaching_note

        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=5)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        session_id, _ = _open_log_finish(conn, program_id, start, logged=5)
        store_coaching_note(conn, period_key_for(_month_start(start)), "placeholder note")
        assert not _pending_regen(conn, start)

        void_session(conn, session_id, today=_FAR_FUTURE)
        assert _pending_regen(conn, start)


class TestVoidSessionNeverRaisesViaTheInactiveDayLaunder:
    """Fix pass (H2b): the exact laundering scenario named in the fix-pass
    brief -- a bad Session (2 of 18 sets) on a day the Program resolves
    INACTIVE used to grade partial XP for that day, and VOIDING the
    Session made it read as "no Session at all", which on an inactive
    day's OLD check order read `Fraction(1)` -- full marks, bought by
    deletion. Both directions asserted: inactive-day voiding moves
    nothing; active-day voiding lowers, exactly as `void_set` already
    does."""

    def test_voiding_on_an_inactive_day_moves_xp_high_water_not_at_all(
        self, conn: sqlite3.Connection
    ):
        from core.training.program_active import supersede_active

        start = date(2026, 8, 3)  # Monday
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=18)
        supersede_active(conn, program_id, start, False)  # inactive from the next boundary
        bad_day = start + timedelta(days=2)  # Wednesday -- inactive

        log_completion(conn, habit_id, bad_day, bad_day, source=Source.SCRIPT)
        session_id = open_session(conn, program_id, bad_day, source=Source.SCRIPT)
        ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        for _ in range(2):  # 2 of 18 -- irrelevant, the day is inactive
            log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        # ⚠️ Primes `xp_high_water` via `on_backfill` BEFORE the `peak_
        # before` read below -- without this, `xp_high_water` is still
        # its untouched initial value (no hook has ever run for this
        # Habit), and `void_session`'s own `on_correction` call would be
        # the FIRST re-fold regardless of whether voiding changes
        # anything, making `peak_before == peak_after` true for the
        # wrong reason (both sides never having been folded at all).
        finish_session(conn, session_id, today=_FAR_FUTURE)

        peak_before = xp_high_water(conn)
        assert peak_before > 0  # the inactive day's one completion still earns in full

        void_session(conn, session_id, today=_FAR_FUTURE)

        # Nothing to launder: an inactive day was already Completeness=1
        # with or without this Session, so voiding it changes nothing.
        assert xp_high_water(conn) == peak_before

    def test_voiding_on_an_active_day_lowers_and_fires_on_correction(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # Monday, Program active throughout
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=5)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        session_id, _ = _open_log_finish(conn, program_id, start, logged=5)  # full, active day

        peak_before = xp_high_water(conn)
        assert peak_before > 0

        void_session(conn, session_id, today=_FAR_FUTURE)

        assert xp_high_water(conn) < peak_before
