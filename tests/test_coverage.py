"""`core.training.coverage.audit_program` against the seeded Program (ticket
112a). The headline regression test: every banded muscle must clear MEV
on the Program as seeded -- the pre-tuning template famously does not
(quadriceps/chest/glutes below MEV, abdominals below even MV; see
`updates/backlog/112-the-ramp-in-and-the-first-program.md`)."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from core.training.coverage import BANDED_MUSCLES, MAV, MEV, MV, audit_program
from core.training.exercises_import import import_exercises
from core.habits import ScheduleKind, create_habit
from core.training.program_seed import seed_full_body_program

DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "exercises.json"
TODAY = date(2026, 1, 1)


@pytest.fixture
def seeded_program_id(conn: sqlite3.Connection) -> int:
    with open(DATASET_PATH) as handle:
        rows = json.load(handle)
    import_exercises(conn, rows)
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    create_habit(conn, area_id, "Gym", ScheduleKind.N_PER_WEEK, date(2025, 1, 1), n_per_week=3)
    return seed_full_body_program(conn, today=TODAY)


class TestAuditPassesOnTheSeededProgram:
    """⚠️ The target is **MV**, not MEV. An earlier draft of ticket 112
    demanded MEV on every banded muscle; tuning to it produced a 13-exercise,
    35-set, 80-115 minute beginner session -- roughly double the Fundamentals
    template this feature cites as its model. Two things were wrong with the
    criterion, and both matter more than the number:

    1. It made the band **generate** the Program instead of auditing it, which
       is precisely what LVTM-0035 forbids.
    2. MEV is the lowest volume that grows a *developed* trainee. A beginner
       grows on far less, so the gate optimised the metric against the thing
       the metric is for.

    MEV is what the user grows into -- ticket 108 adds load, ticket 110's
    audit surfaces a muscle that falls behind. The seed owes only: nothing at
    zero, nothing below MV, and a session someone will actually finish.
    """

    def test_every_banded_muscle_is_at_or_above_mv(
        self, conn: sqlite3.Connection, seeded_program_id: int
    ):
        audit = audit_program(conn, seeded_program_id, today=TODAY)
        failures = [
            f"{muscle} = {float(info['weekly_sets'])} (MV {MV})"
            for muscle, info in audit.items()
            if muscle in BANDED_MUSCLES and info["weekly_sets"] < MV
        ]
        assert not failures, "muscles below MV: " + ", ".join(failures)

    def test_no_banded_muscle_is_trained_zero_times(
        self, conn: sqlite3.Connection, seeded_program_id: int
    ):
        """The failure this whole ticket exists to prevent: a muscle the
        Program silently never trains."""
        audit = audit_program(conn, seeded_program_id, today=TODAY)
        untrained = [m for m in BANDED_MUSCLES if audit[m]["weekly_sets"] == 0]
        assert not untrained, f"never trained: {untrained}"

    def test_a_session_is_one_a_person_will_actually_finish(
        self, conn: sqlite3.Connection, seeded_program_id: int
    ):
        """⚠️ The ceiling that stops the MV/MEV target being gamed by volume.

        Without it, "every muscle above a band" is satisfiable by stacking
        accessories until the session is two hours long -- which is how the
        first tuning pass reached 13 exercises and 35 sets. At ~2.5 min per
        working set including rest, 27 sets is ~75 min with a warm-up.
        """
        from core.training.programs import live_cards_for_program
        from core.training.slots import live_slots_for_card

        for card in live_cards_for_program(conn, seeded_program_id):
            slots = live_slots_for_card(conn, card["id"])
            sets = sum(s["target_sets"] for s in slots)
            assert len(slots) <= 9, f"{card['name']}: {len(slots)} exercises"
            assert sets <= 27, f"{card['name']}: {sets} working sets"

    def test_every_banded_muscle_is_present_in_the_audit(
        self, conn: sqlite3.Connection, seeded_program_id: int
    ):
        """A muscle the Program never trains must still show up as a gap
        (`weekly_sets = 0`, `status = "below_mev"`), not silently vanish
        from the result -- the dropped-slot failure this ticket exists to
        prevent, one level up from slug resolution."""
        audit = audit_program(conn, seeded_program_id, today=TODAY)
        assert BANDED_MUSCLES <= audit.keys()


class TestSupportMusclesAreReportedNeverFlagged:
    def test_forearms_appears_but_is_never_below_mv(
        self, conn: sqlite3.Connection, seeded_program_id: int
    ):
        audit = audit_program(conn, seeded_program_id, today=TODAY)
        assert "forearms" in audit
        assert audit["forearms"]["status"] == "unbanded"
        assert float(audit["forearms"]["weekly_sets"]) > 0

    def test_no_support_muscle_is_classified_below_mev_or_above_mav(
        self, conn: sqlite3.Connection, seeded_program_id: int
    ):
        audit = audit_program(conn, seeded_program_id, today=TODAY)
        for muscle, info in audit.items():
            if muscle not in BANDED_MUSCLES:
                assert info["status"] == "unbanded", (
                    f"{muscle} is a support muscle but was classified {info['status']!r}"
                )


class TestMevGuardCatchesARegression:
    def test_a_program_missing_direct_ab_work_fails_the_audit(
        self, conn: sqlite3.Connection, seeded_program_id: int
    ):
        """Mutation-shaped regression test: delete the `abs` row (the
        single largest correction this ticket made -- 3.0 to 12.0 weekly
        sets) and confirm the audit catches exactly the regression it was
        written to catch, with the muscle named in the failure."""
        from core.training.programs import live_cards_for_program
        from core.training.slots import delete_slot, live_slots_for_card

        ab_exercise_ids = {
            row["id"]
            for row in conn.execute(
                "SELECT id FROM exercise WHERE slug IN "
                "('Hanging_Leg_Raise', 'Plank', 'Cable_Crunch')"
            ).fetchall()
        }
        for card in live_cards_for_program(conn, seeded_program_id):
            for slot in live_slots_for_card(conn, card["id"]):
                if slot["exercise_id"] in ab_exercise_ids:
                    delete_slot(conn, slot["id"])

        audit = audit_program(conn, seeded_program_id, today=TODAY)
        assert audit["abdominals"]["status"] == "below_mev"
        assert float(audit["abdominals"]["weekly_sets"]) == pytest.approx(0.0)


class TestBandConstants:
    def test_mev_below_mav(self):
        assert MEV < MAV
