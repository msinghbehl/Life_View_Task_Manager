"""Ticket 107b's test 10: nothing in the economy or the heatmap folds over
the training tables yet (`program`/`card`/`slot`/`session`/
`prescribed_set`/`logged_set`/`session_rir`). Pricing `Completeness`
against `prescribed_set`/`logged_set` is ticket 109 (LVTM-0034); this
phase must leave `core/economy_price.py` and every existing fold
untouched.

⚠️ Read `updates/shipped/58-event-rows-record-their-surface.md` first
(per the phase brief): its equivalent test passed against a real mutant
because it compared a `Level` that was 0 on both sides (a stored
high-water mark, LVTM-0027, that a fold starting to read a new column
cannot move) and used a heatmap range that missed the week-closing day.
This suite instead uses:

- an **n_per_week Habit fold** (`core.economy_habit_units
  .fold_habit_economy`) with real completions logged, so the XP figure
  compared is non-zero and can actually move if training data were ever
  wired into it by mistake;
- `core.heatmap.mark_for_day` evaluated on the WEEK-CLOSING day itself
  (the last day of the anchored week), not some day safely inside it; and
- `core.habit_log.current_streak`, a genuine fold, not the stored
  `best_streak` high-water column.

Building a full Program/Session/logged_set/RIR fixture on TOP of the
Habit fixture and re-asserting all three figures identical is what
would catch a future accidental join from any economy or heatmap module
into the training tables.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.economy_habit_units import fold_habit_economy
from core.habit_log import current_streak, log_completion
from core.habits import ScheduleKind, create_habit
from core.heatmap import MarkState, mark_for_day
from core.programs import create_card, create_program
from core.session_log import log_set, set_rir
from core.sessions import finish_session, open_session
from core.slots import create_slot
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


def _figures(conn: sqlite3.Connection, habit_id: int, week_end: date, as_of: date) -> dict:
    fold = fold_habit_economy(conn, habit_id, as_of)
    return {
        "earned_xp": sum(e.xp for e in fold.earned),
        "forgone_xp": sum(f.xp for f in fold.forgone),
        "mark": mark_for_day(conn, week_end),
        "streak": current_streak(conn, habit_id, as_of),
    }


class TestNothingFoldsOverTrainingYet:
    def test_building_a_full_session_leaves_every_existing_fold_byte_identical(
        self, conn: sqlite3.Connection
    ):
        area_id = _area_id(conn)
        start = date(2026, 8, 3)  # Monday, anchors the week [Mon..Sun]
        week_end = start + timedelta(days=6)  # Sunday -- the week-closing day
        as_of = week_end + timedelta(days=1)  # the week must be CLOSED to fold

        habit_id = create_habit(
            conn, area_id, "Gym", ScheduleKind.N_PER_WEEK, start, n_per_week=3
        )
        # 3 of 3 required completions this week -- a MET week, non-zero XP
        # both earned (met) and capable of being forgone (if this broke).
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)  # Mon
        log_completion(
            conn, habit_id, start + timedelta(days=2), start + timedelta(days=2), source=Source.SCRIPT
        )  # Wed
        log_completion(
            conn, habit_id, start + timedelta(days=4), start + timedelta(days=4), source=Source.SCRIPT
        )  # Fri

        before = _figures(conn, habit_id, week_end, as_of)
        # Sanity: this fixture actually has something at stake -- a fold
        # comparing 0 to 0 proves nothing (ticket 58's own trap).
        assert before["earned_xp"] > 0
        assert before["mark"] in (MarkState.ALL_SATISFIED, MarkState.SHIELDED)
        assert before["streak"] > 0

        # Now build a full, unrelated Program/Session/logged_set/RIR
        # fixture -- NOT linked to this Habit's id in any fold-reachable
        # way (a Program MAY carry a habit_id per the schema, but nothing
        # in this phase's core layer ever reads it back into a fold).
        exercise_id = _make_exercise(conn)
        program_id = create_program(conn, area_id, "PPL", habit_id=habit_id, today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        session_id = open_session(conn, program_id, start, source=Source.SCRIPT)
        detail_ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        log_set(conn, session_id, detail_ps_id, 10, 135, source=Source.SCRIPT)
        log_set(conn, session_id, detail_ps_id, 9, 135, source=Source.SCRIPT)
        log_set(conn, session_id, detail_ps_id, 8, 135, source=Source.SCRIPT)
        set_rir(conn, session_id, detail_ps_id, 1)
        finish_session(conn, session_id)

        after = _figures(conn, habit_id, week_end, as_of)
        assert after == before

    def test_a_failed_week_with_training_data_still_matches_without_it(
        self, conn: sqlite3.Connection
    ):
        """Mirror of the ticket's own instruction to compare a fixture
        WITH training data against an equivalent one WITHOUT it -- this
        time on a FAILED (forgone-XP-bearing) week, so a fold that
        accidentally started reading `logged_set` to "help" Completeness
        would have an actual forgone figure to corrupt."""
        area_id = _area_id(conn)
        start = date(2026, 8, 3)  # Monday
        week_end = start + timedelta(days=6)
        as_of = week_end + timedelta(days=1)

        habit_id = create_habit(
            conn, area_id, "Gym", ScheduleKind.N_PER_WEEK, start, n_per_week=3
        )
        # Only 1 of 3 required completions -- a FAILED week.
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)

        before = _figures(conn, habit_id, week_end, as_of)
        assert before["forgone_xp"] > 0
        assert before["mark"] in (MarkState.NONE_MET, MarkState.PARTIAL)

        exercise_id = _make_exercise(conn)
        program_id = create_program(conn, area_id, "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        create_slot(conn, card_id, exercise_id, 5, 5, 5, 500)
        session_id = open_session(conn, program_id, start + timedelta(days=1), source=Source.SCRIPT)
        detail_ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        for _ in range(5):
            log_set(conn, session_id, detail_ps_id, 5, 500, source=Source.SCRIPT)
        finish_session(conn, session_id)

        after = _figures(conn, habit_id, week_end, as_of)
        assert after == before
