"""`core.training.coverage_logged` -- ticket 110's real surface: a fold over
**actually logged** sets (never the Program's unexecuted prescription),
classified against an editable volume band, plus the never-writes swap
suggestion. Split from `tests/test_coverage.py`, which keeps 112a's own
seeded-Program regression suite against the unchanged `core.training.coverage`
module -- see that file's and `core/training/coverage_logged.py`'s own docstrings
for why the two folds are deliberately kept apart.

Every test here builds its own single-Card Program with hand-placed
`exercise_muscle` rows (rather than importing the full 584-row dataset)
so a role weighting can be asserted exactly, independent of any seed
tuning.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.training.coverage import BANDED_MUSCLES, MAV, MEV, MV
from core.training.coverage_logged import (
    WINDOW_DAYS,
    audit_coverage,
    get_band,
    logged_coverage,
    reset_band,
    set_band,
    suggest_swap,
)
from core.training.equipment import set_available
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, void_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot
from core.sources import Source

TODAY = date(2026, 2, 1)


@pytest.fixture(autouse=True)
def _clean_band_overrides():
    """`core.training.coverage_logged._band_overrides` is a module-level dict
    (ticket 110's own in-process-only band, see that module's docstring)
    -- without this, a `set_band` call in one test would leak into every
    test that runs after it in the same process."""
    reset_band()
    yield
    reset_band()


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(
    conn: sqlite3.Connection,
    slug: str,
    muscles: list[tuple[str, str]],
    *,
    equipment: str | None = None,
) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, equipment) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    exercise_id = cursor.lastrowid
    for muscle, role in muscles:
        conn.execute(
            "INSERT INTO exercise_muscle (exercise_id, muscle, role) VALUES (?, ?, ?)",
            (exercise_id, muscle, role),
        )
    conn.commit()
    return exercise_id


def _one_card_program(conn: sqlite3.Connection, name: str = "Test Program") -> int:
    program_id = create_program(conn, _area_id(conn), name, today=TODAY)
    create_card(conn, program_id, "Only Card")
    return program_id


def _only_card_id(conn: sqlite3.Connection, program_id: int) -> int:
    return conn.execute(
        "SELECT id FROM card WHERE program_id = ? AND deleted_at IS NULL", (program_id,)
    ).fetchone()["id"]


def _log_finished_session(
    conn: sqlite3.Connection,
    program_id: int,
    occurred_on: date,
    *,
    sets_logged: int,
    void_one: bool = False,
    finish: bool = True,
) -> int:
    """Open a Session on `occurred_on` against `program_id`'s one Card,
    log `sets_logged` real sets against its (single) prescribed_set, then
    finish it (unless `finish=False`, for the unfinished-Session test).
    `void_one` voids the first logged set before finishing -- the only
    thing `void_set`/`finish_session` can both act on, since
    `core.training.session_log` refuses to void a set once a Session is
    finished."""
    session_id = open_session(conn, program_id, occurred_on, source=Source.SCRIPT)
    prescribed = conn.execute(
        "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
    ).fetchall()
    assert len(prescribed) == 1, "helper assumes a one-Slot Card"
    prescribed_set_id = prescribed[0]["id"]
    logged_ids = [
        log_set(conn, session_id, prescribed_set_id, reps=10, load=0, source=Source.SCRIPT)
        for _ in range(sets_logged)
    ]
    if void_one and logged_ids:
        void_set(conn, session_id, logged_ids[0], today=date(2030, 1, 1))
    if finish:
        finish_session(conn, session_id, today=date(2030, 1, 1))
    return session_id


class TestRoleWeighting:
    def test_a_primary_counts_1_0_and_a_secondary_counts_0_5(self, conn: sqlite3.Connection):
        program_id = _one_card_program(conn)
        exercise_id = _make_exercise(
            conn, "bench_press", [("chest", "primary"), ("triceps", "secondary")]
        )
        create_slot(conn, _only_card_id(conn, program_id), exercise_id, 3, 8, 12, 0)
        _log_finished_session(conn, program_id, TODAY, sets_logged=2)

        totals = logged_coverage(conn, program_id, window="7d", today=TODAY)
        assert totals["chest"] == 2
        assert totals["triceps"] == 1  # 2 sets * 0.5

    def test_three_secondaries_contribute_1_5_across_them_not_3_or_0(
        self, conn: sqlite3.Connection
    ):
        """One set of an exercise with three secondary muscles and no
        primary: 0.5 lands on each of three muscles, summing to 1.5
        across them -- never 3.0 (secondaries weighted as primaries) and
        never 0 (secondaries ignored)."""
        program_id = _one_card_program(conn)
        exercise_id = _make_exercise(
            conn,
            "farmers_carry",
            [("forearms", "secondary"), ("traps", "secondary"), ("abdominals", "secondary")],
        )
        create_slot(conn, _only_card_id(conn, program_id), exercise_id, 3, 8, 12, 0)
        _log_finished_session(conn, program_id, TODAY, sets_logged=1)

        totals = logged_coverage(conn, program_id, window="7d", today=TODAY)
        contributed = totals["forearms"] + totals["traps"] + totals["abdominals"]
        assert contributed == pytest.approx(1.5)
        assert totals["forearms"] == pytest.approx(0.5)


class TestAMuscleNoSlotTrains:
    def test_reads_zero_and_is_listed_not_absent(self, conn: sqlite3.Connection):
        program_id = _one_card_program(conn)
        exercise_id = _make_exercise(conn, "bench_press", [("chest", "primary")])
        create_slot(conn, _only_card_id(conn, program_id), exercise_id, 3, 8, 12, 0)
        _log_finished_session(conn, program_id, TODAY, sets_logged=2)

        totals = logged_coverage(conn, program_id, window="7d", today=TODAY)
        assert "glutes" in totals
        assert totals["glutes"] == 0
        assert BANDED_MUSCLES <= totals.keys()


class TestVoidedAndUnfinishedAreExcluded:
    def test_a_voided_set_does_not_count(self, conn: sqlite3.Connection):
        program_id = _one_card_program(conn)
        exercise_id = _make_exercise(conn, "bench_press", [("chest", "primary")])
        create_slot(conn, _only_card_id(conn, program_id), exercise_id, 3, 8, 12, 0)
        _log_finished_session(conn, program_id, TODAY, sets_logged=3, void_one=True)

        totals = logged_coverage(conn, program_id, window="7d", today=TODAY)
        assert totals["chest"] == 2  # 3 logged, 1 voided

    def test_an_unfinished_session_does_not_count(self, conn: sqlite3.Connection):
        program_id = _one_card_program(conn)
        exercise_id = _make_exercise(conn, "bench_press", [("chest", "primary")])
        create_slot(conn, _only_card_id(conn, program_id), exercise_id, 3, 8, 12, 0)
        _log_finished_session(conn, program_id, TODAY, sets_logged=5, finish=False)

        totals = logged_coverage(conn, program_id, window="7d", today=TODAY)
        assert totals["chest"] == 0


class TestTheBandIsEditableAndNotVersioned:
    def test_set_band_changes_what_get_band_returns(self, conn: sqlite3.Connection):
        assert get_band("chest") == {"mv": MV, "mev": MEV, "mav": MAV}
        set_band("chest", mv=8)
        assert get_band("chest") == {"mv": 8, "mev": MEV, "mav": MAV}

    def test_the_fold_reads_the_edit(self, conn: sqlite3.Connection):
        program_id = _one_card_program(conn)
        exercise_id = _make_exercise(conn, "bench_press", [("chest", "primary")])
        create_slot(conn, _only_card_id(conn, program_id), exercise_id, 3, 8, 12, 0)
        _log_finished_session(conn, program_id, TODAY, sets_logged=12)  # in_band by default

        before = audit_coverage(conn, program_id, window="7d", today=TODAY)
        assert before["chest"]["status"] == "in_band"

        set_band("chest", mv=15, mev=18, mav=25)  # 12 < 15 now
        after = audit_coverage(conn, program_id, window="7d", today=TODAY)
        assert after["chest"]["status"] == "below_mv"

    def test_set_band_refuses_a_write_that_changes_nothing(self):
        with pytest.raises(ValueError):
            set_band("chest")

    def test_set_band_refuses_an_inverted_band(self):
        with pytest.raises(ValueError):
            set_band("chest", mv=30)  # now mv (30) > mev (10)

    def test_no_version_side_table_backs_the_band(self, conn: sqlite3.Connection):
        """LVTM-0024's test: `mark(day)` never reads the band at all, so
        it is -- at most -- a plain column, never a version side-table
        like `habit_schedule_version`/`task_due_date_version`. This
        ticket adds no migration at all (see `core/training/coverage_logged.py`'s
        own docstring), so the assertion holds by construction; this test
        pins that down against the live schema rather than leaving it an
        unchecked claim in a docstring."""
        tables = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert not any("band" in t.lower() for t in tables)


class TestWindowIsOneCodePath:
    @pytest.mark.parametrize(
        "window,expected_recent_and_mid_range",
        [("7d", 1), ("30d", 2)],
    )
    def test_7d_and_30d_resolve_from_the_same_fold(
        self, conn: sqlite3.Connection, window: str, expected_recent_and_mid_range: int
    ):
        """One Session today, one 10 days ago: `7d` sees only the first,
        `30d` sees both -- both windows go through `logged_coverage`'s one
        `_window_range` lookup (`WINDOW_DAYS`), not a second code path per
        window. Parameterised over the ticket's own two legal windows."""
        program_id = _one_card_program(conn)
        exercise_id = _make_exercise(conn, "bench_press", [("chest", "primary")])
        create_slot(conn, _only_card_id(conn, program_id), exercise_id, 3, 8, 12, 0)
        _log_finished_session(conn, program_id, TODAY, sets_logged=1)
        _log_finished_session(conn, program_id, TODAY - timedelta(days=10), sets_logged=1)

        totals = logged_coverage(conn, program_id, window=window, today=TODAY)
        assert totals["chest"] == expected_recent_and_mid_range

    def test_an_off_list_window_is_refused(self, conn: sqlite3.Connection):
        program_id = _one_card_program(conn)
        with pytest.raises(ValueError):
            logged_coverage(conn, program_id, window="14d", today=TODAY)

    def test_window_days_has_exactly_the_tickets_two_legal_values(self):
        assert WINDOW_DAYS == {"7d": 7, "30d": 30}


class TestSupportMusclesAreNeverFlagged:
    def test_a_support_muscle_is_never_below_mv_however_small(self, conn: sqlite3.Connection):
        """`forearms` here folds to 0.5 (one secondary-weighted set) --
        far below `MV` (6) -- yet must never read `"below_mv"`: a support
        muscle is reported, never scored, at any value including a tiny
        one (ADR 0035's amendment)."""
        program_id = _one_card_program(conn)
        exercise_id = _make_exercise(conn, "farmers_carry", [("forearms", "secondary")])
        create_slot(conn, _only_card_id(conn, program_id), exercise_id, 3, 8, 12, 0)
        _log_finished_session(conn, program_id, TODAY, sets_logged=1)

        audit = audit_coverage(conn, program_id, window="7d", today=TODAY)
        assert audit["forearms"]["weekly_sets"] == pytest.approx(0.5)
        assert audit["forearms"]["status"] == "unbanded"
        assert audit["forearms"]["band"] is None


class TestSuggestSwap:
    def test_never_writes(self, conn: sqlite3.Connection):
        _make_exercise(conn, "standing_calf_raise", [("calves", "primary")], equipment="dumbbell")
        before = {
            row["id"]: dict(row)
            for row in conn.execute("SELECT * FROM exercise").fetchall()
        }
        suggest_swap(conn, "calves")
        after = {
            row["id"]: dict(row)
            for row in conn.execute("SELECT * FROM exercise").fetchall()
        }
        assert before == after

    def test_only_offers_the_muscles_primary_role_never_secondary(
        self, conn: sqlite3.Connection
    ):
        _make_exercise(conn, "incidental_calf", [("calves", "secondary")], equipment="dumbbell")
        assert suggest_swap(conn, "calves") == []

    def test_respects_the_equipment_inventory(self, conn: sqlite3.Connection):
        # `barbell` starts OFF by `core.training.equipment`'s own apartment-gym
        # default (migration 0032); `dumbbell` starts ON.
        _make_exercise(conn, "barbell_squat", [("quadriceps", "primary")], equipment="barbell")
        available_id = _make_exercise(
            conn, "dumbbell_squat", [("quadriceps", "primary")], equipment="dumbbell"
        )
        candidates = suggest_swap(conn, "quadriceps")
        assert [row["id"] for row in candidates] == [available_id]

    def test_an_exercise_becomes_offerable_once_its_equipment_is_marked_available(
        self, conn: sqlite3.Connection
    ):
        exercise_id = _make_exercise(
            conn, "barbell_squat_2", [("quadriceps", "primary")], equipment="barbell"
        )
        assert suggest_swap(conn, "quadriceps") == []
        set_available(conn, "barbell", True)
        assert [row["id"] for row in suggest_swap(conn, "quadriceps")] == [exercise_id]

    def test_rejects_an_off_list_muscle(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            suggest_swap(conn, "not-a-muscle")
