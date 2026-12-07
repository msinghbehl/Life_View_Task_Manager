"""Ticket 175 (LVTM-0043): migration 0049's CHECKs, the cardio import, the
user-added cardio Exercise, and the strength paths refusing cardio."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from core.sources import Source
from core.training.coverage_logged import suggest_swap
from core.training.exercises import add_cardio_exercise, get_exercise, list_live_exercises
from core.training.exercises_import import import_exercises
from core.training.programs import create_card, create_program
from core.training.session_log import session_detail
from core.training.sessions import open_session
from core.training.slot_swap import swap_exercise
from core.training.slots import create_slot, edit_slot

DATASET = Path(__file__).resolve().parent.parent / "data" / "exercises.json"
DAY = date(2026, 3, 2)


def _exercise(conn: sqlite3.Connection, slug: str, kind: str = "strength") -> int:
    eid = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, kind) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.title(), kind),
    ).lastrowid
    conn.commit()
    return eid


def _card(conn: sqlite3.Connection) -> tuple[int, int]:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "P", today=date(2020, 1, 1))
    return program, create_card(conn, program, "A")


def _session(conn: sqlite3.Connection) -> tuple[int, int]:
    program, card = _card(conn)
    create_slot(conn, card, _exercise(conn, "bench"), 3, 8, 12, 1350)
    session = open_session(conn, program, DAY, source=Source.SCRIPT)
    return session, card


class TestMigrationChecks:
    def _insert(self, conn, sql, params):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql, params)

    def test_exercise_kind_and_added_by_default_and_are_enums(self, conn):
        eid = conn.execute(
            "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
            "VALUES ('x', 'X', 'beginner', '[]', '[]')"
        ).lastrowid
        row = get_exercise(conn, eid)
        assert (row["kind"], row["added_by"]) == ("strength", "dataset")
        self._insert(conn, "UPDATE exercise SET kind = 'yoga' WHERE id = ?", (eid,))
        self._insert(conn, "UPDATE exercise SET added_by = 'bot' WHERE id = ?", (eid,))

    @pytest.mark.parametrize(
        "column, bad",
        [("min_lo", 0), ("min_hi", 4), ("zone", 0), ("zone", 6), ("increment", -1)],
    )
    def test_cardio_slot_checks(self, conn, column, bad):
        _, card = _card(conn)
        run = _exercise(conn, "run", "cardio")
        values = {"min_lo": 5, "min_hi": 10, "zone": 2, "increment": None}
        values[column] = bad
        self._insert(
            conn,
            "INSERT INTO cardio_slot (card_id, exercise_id, position, min_lo, min_hi, zone, "
            "increment) VALUES (?, ?, 0, ?, ?, ?, ?)",
            (card, run, values["min_lo"], values["min_hi"], values["zone"], values["increment"]),
        )

    @pytest.mark.parametrize(
        "column, bad", [("min_lo", 0), ("min_hi", 4), ("zone", 0), ("zone", 6)]
    )
    def test_prescribed_bout_checks(self, conn, column, bad):
        session, _ = _session(conn)
        run = _exercise(conn, "run", "cardio")
        values = {"min_lo": 5, "min_hi": 10, "zone": 2}
        values[column] = bad
        self._insert(
            conn,
            "INSERT INTO prescribed_bout (session_id, exercise_id, position, min_lo, min_hi, "
            "zone) VALUES (?, ?, 0, ?, ?, ?)",
            (session, run, values["min_lo"], values["min_hi"], values["zone"]),
        )

    @pytest.mark.parametrize(
        "column, bad",
        [
            ("duration_s", 0),
            ("distance_m", 0),
            ("zone", 0),
            ("zone", 6),
            ("avg_hr", 29),
            ("avg_hr", 251),
            ("source", "watch"),
        ],
    )
    def test_bout_checks(self, conn, column, bad):
        run = _exercise(conn, "run", "cardio")
        values = {"duration_s": 60, "distance_m": None, "zone": 2, "avg_hr": None,
                  "source": "web"}
        values[column] = bad
        self._insert(
            conn,
            "INSERT INTO bout (exercise_id, performed_on, duration_s, distance_m, zone, "
            "avg_hr, source) VALUES (?, '2026-03-02', ?, ?, ?, ?, ?)",
            (run, values["duration_s"], values["distance_m"], values["zone"],
             values["avg_hr"], values["source"]),
        )

    def test_bout_session_and_prescription_come_as_a_pair(self, conn):
        session, _ = _session(conn)
        run = _exercise(conn, "run", "cardio")
        self._insert(
            conn,
            "INSERT INTO bout (session_id, exercise_id, performed_on, duration_s, zone, "
            "source) VALUES (?, ?, '2026-03-02', 60, 2, 'web')",
            (session, run),
        )

    def test_the_live_views_hide_voided_and_deleted_rows(self, conn):
        _, card = _card(conn)
        run = _exercise(conn, "run", "cardio")
        conn.execute(
            "INSERT INTO cardio_slot (card_id, exercise_id, position, min_lo, min_hi, zone, "
            "deleted_at) VALUES (?, ?, 0, 5, 10, 2, 'x')",
            (card, run),
        )
        conn.execute(
            "INSERT INTO bout (exercise_id, performed_on, duration_s, zone, source, voided_at) "
            "VALUES (?, '2026-03-02', 60, 2, 'web', 'x')",
            (run,),
        )
        assert conn.execute("SELECT COUNT(*) FROM cardio_slot_live").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM bout_live").fetchone()[0] == 0


class TestImport:
    def test_cardio_rows_import_as_cardio_and_strength_stays_strength(self, conn):
        rows = json.loads(DATASET.read_text())
        summary = import_exercises(conn, rows)
        assert summary.added == 598
        kinds = dict(
            conn.execute("SELECT kind, COUNT(*) FROM exercise GROUP BY kind").fetchall()
        )
        assert kinds == {"strength": 584, "cardio": 14}
        treadmill = conn.execute(
            "SELECT kind, added_by FROM exercise WHERE slug = 'Running_Treadmill'"
        ).fetchone()
        assert tuple(treadmill) == ("cardio", "dataset")
        assert conn.execute(
            "SELECT COUNT(*) FROM exercise WHERE slug = 'Box_Jump_Multiple_Response'"
        ).fetchone()[0] == 0

    def test_a_row_whose_category_changes_is_an_update(self, conn):
        row = {"id": "Thing", "name": "Thing", "level": "beginner", "category": "strength",
               "primaryMuscles": ["quadriceps"]}
        import_exercises(conn, [row])
        summary = import_exercises(conn, [{**row, "category": "cardio"}])
        assert summary.updated == 1
        assert conn.execute("SELECT kind FROM exercise").fetchone()[0] == "cardio"


class TestAddCardioExercise:
    def test_writes_a_user_cardio_row_with_no_muscles(self, conn):
        eid = add_cardio_exercise(conn, "  Outdoor Run! ", None)
        row = get_exercise(conn, eid)
        assert row["slug"] == "user-outdoor-run"
        assert row["name"] == "Outdoor Run!"
        assert (row["kind"], row["added_by"], row["level"]) == ("cardio", "user", "beginner")
        assert (row["cues_json"], row["images_json"]) == ("[]", "[]")
        assert conn.execute(
            "SELECT COUNT(*) FROM exercise_muscle WHERE exercise_id = ?", (eid,)
        ).fetchone()[0] == 0

    def test_a_taken_slug_is_refused(self, conn):
        add_cardio_exercise(conn, "Swim", "other")
        with pytest.raises(ValueError, match="already"):
            add_cardio_exercise(conn, "swim", None)

    @pytest.mark.parametrize("name, equipment", [("", None), ("!!", None), ("Row", "rope")])
    def test_bad_input_is_refused(self, conn, name, equipment):
        with pytest.raises(ValueError):
            add_cardio_exercise(conn, name, equipment)


class TestStrengthPathsRefuseCardio:
    def test_create_slot_refuses_cardio(self, conn):
        _, card = _card(conn)
        with pytest.raises(ValueError, match="is cardio; it goes in a cardio Slot"):
            create_slot(conn, card, _exercise(conn, "run", "cardio"), 3, 8, 12, 0)

    def test_edit_slot_refuses_swapping_to_cardio(self, conn):
        _, card = _card(conn)
        slot = create_slot(conn, card, _exercise(conn, "bench"), 3, 8, 12, 0)
        with pytest.raises(ValueError, match="is cardio"):
            edit_slot(conn, slot, exercise_id=_exercise(conn, "run", "cardio"))

    @pytest.mark.parametrize("for_good", [False, True])
    def test_swap_exercise_refuses_cardio(self, conn, for_good):
        session, _ = _session(conn)
        ps = session_detail(conn, session)["exercises"][0]["prescribed_set"]
        run = _exercise(conn, "run", "cardio")
        with pytest.raises(ValueError, match="is cardio"):
            swap_exercise(conn, session, ps["id"], run, for_good=for_good, today=DAY)
        assert conn.execute(
            "SELECT exercise_id FROM prescribed_set WHERE id = ?", (ps["id"],)
        ).fetchone()[0] == ps["exercise_id"]

    def test_list_live_exercises_defaults_to_strength(self, conn):
        bench = _exercise(conn, "bench")
        run = _exercise(conn, "run", "cardio")
        assert [r["id"] for r in list_live_exercises(conn)] == [bench]
        assert [r["id"] for r in list_live_exercises(conn, kind="cardio")] == [run]
        assert [r["id"] for r in list_live_exercises(conn, kind=None)] == [bench, run]
        with pytest.raises(ValueError):
            list_live_exercises(conn, kind="yoga")

    def test_suggest_swap_offers_no_cardio(self, conn):
        squat = _exercise(conn, "squat")
        run = _exercise(conn, "run", "cardio")
        conn.executemany(
            "INSERT INTO exercise_muscle (exercise_id, muscle, role) "
            "VALUES (?, 'quadriceps', 'primary')",
            [(squat,), (run,)],
        )
        assert [r["id"] for r in suggest_swap(conn, "quadriceps")] == [squat]
