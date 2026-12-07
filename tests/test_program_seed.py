"""`core.training.program_seed.seed_full_body_program` (ticket 112a) -- the one
seeded starting Program. Imports the real vendored `data/exercises.json`
because the entire point of this ticket is that every template slug
resolves against the REAL library, not a hand-built stand-in (unlike most
training tests, which deliberately avoid that cost -- see
`tests/test_api_training_exercises.py`'s header)."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from core.training.exercises_import import import_exercises
from core.habits import ScheduleKind, create_habit
from core.training.program_seed import TEMPLATE, seed_full_body_program
from core.training.programs import get_program, live_cards_for_program
from core.training.slots import live_slots_for_card

DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "exercises.json"
TODAY = date(2026, 1, 1)


@pytest.fixture
def seeded_db(conn: sqlite3.Connection) -> sqlite3.Connection:
    """A migrated database with the real Exercise library imported and a
    `Gym` Habit (n_per_week=3) in the `Fitness` Area -- the two things
    `seed_full_body_program` resolves by name before writing anything."""
    with open(DATASET_PATH) as handle:
        rows = json.load(handle)
    import_exercises(conn, rows)
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    create_habit(conn, area_id, "Gym", ScheduleKind.N_PER_WEEK, date(2025, 1, 1), n_per_week=3)
    return conn


class TestSeeding:
    def test_creates_one_program_three_cards_and_every_slot(self, seeded_db: sqlite3.Connection):
        program_id = seed_full_body_program(seeded_db, today=TODAY)
        program = get_program(seeded_db, program_id)
        assert program["name"] == "Full Body"
        assert program["habit_id"] is not None

        cards = live_cards_for_program(seeded_db, program_id)
        assert [c["name"] for c in cards] == ["Full Body A", "Full Body B", "Full Body C"]

        total_slots = sum(len(live_slots_for_card(seeded_db, c["id"])) for c in cards)
        expected = sum(len(slots) for slots in TEMPLATE.values())
        assert total_slots == expected

    def test_is_idempotent_no_second_program_no_sqlite_sequence_movement(
        self, seeded_db: sqlite3.Connection
    ):
        first_id = seed_full_body_program(seeded_db, today=TODAY)
        seq_after_first = dict(
            seeded_db.execute("SELECT name, seq FROM sqlite_sequence").fetchall()
        )

        second_id = seed_full_body_program(seeded_db, today=TODAY)
        seq_after_second = dict(
            seeded_db.execute("SELECT name, seq FROM sqlite_sequence").fetchall()
        )

        assert second_id == first_id
        assert seq_after_second == seq_after_first
        assert seeded_db.execute("SELECT COUNT(*) FROM program").fetchone()[0] == 1

    def test_bad_slug_fails_loudly_and_writes_nothing(
        self, seeded_db: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
    ):
        """Mutation test: swap one real slug for a typo. The seed must
        refuse, not silently drop that one slot."""
        import core.training.program_seed as program_seed

        broken_card_a = (("Totally_Fake_Slug_Typo", 3, 8, 10), *program_seed._CARD_A[1:])
        monkeypatch.setitem(program_seed.TEMPLATE, "Full Body A", broken_card_a)

        with pytest.raises(ValueError, match="Totally_Fake_Slug_Typo"):
            seed_full_body_program(seeded_db, today=TODAY)

        assert seeded_db.execute("SELECT COUNT(*) FROM program").fetchone()[0] == 0
        assert seeded_db.execute("SELECT COUNT(*) FROM card").fetchone()[0] == 0
        assert seeded_db.execute("SELECT COUNT(*) FROM slot").fetchone()[0] == 0

    def test_every_template_slug_resolves_against_the_real_library(
        self, seeded_db: sqlite3.Connection
    ):
        """Every slug named anywhere in the template exists as a live
        exercise -- the regression test for "pre-verify against the live
        library", run automatically rather than by hand each time the
        template changes."""
        for slots in TEMPLATE.values():
            for slug, *_rest in slots:
                row = seeded_db.execute(
                    "SELECT deleted_at FROM exercise WHERE slug = ?", (slug,)
                ).fetchone()
                assert row is not None, f"slug {slug!r} does not exist in the library"
                assert row["deleted_at"] is None, f"slug {slug!r} is soft-deleted"


class TestLoadIsUnknownNotZero:
    def test_every_slot_seeds_with_load_zero(self, seeded_db: sqlite3.Connection):
        program_id = seed_full_body_program(seeded_db, today=TODAY)
        for card in live_cards_for_program(seeded_db, program_id):
            for slot in live_slots_for_card(seeded_db, card["id"]):
                assert slot["load"] == 0

    def test_load_zero_round_trips_distinct_from_a_real_zero_pound_load(
        self, seeded_db: sqlite3.Connection
    ):
        """`load = 0` means unknown, not "zero pounds" -- this asserts the
        stored value round-trips as exactly 0 (an int, never NULL or a
        sentinel string) so the UI layer is free to render it as "pick a
        weight" rather than "0 lb"."""
        program_id = seed_full_body_program(seeded_db, today=TODAY)
        card = live_cards_for_program(seeded_db, program_id)[0]
        slot = live_slots_for_card(seeded_db, card["id"])[0]
        assert slot["load"] == 0
        assert slot["load"] is not None


class TestNoRampInFlag:
    def test_program_table_has_no_phase_or_mode_column(self, seeded_db: sqlite3.Connection):
        columns = {row["name"] for row in seeded_db.execute("PRAGMA table_info(program)")}
        forbidden = {"phase", "mode", "ramp_in", "ramp_in_flag", "state"}
        assert not (columns & forbidden), (
            f"program table has a ramp-in-shaped column: {columns & forbidden} -- "
            "ticket 112 explicitly refuses a phase enum or mode (the ramp-in is just "
            "a Program whose Slots start light)"
        )
