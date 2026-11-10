"""The `scripts/training.py` CLI (ticket 142 D1).

⚠️ Every test drives the real command line (`python scripts/training.py ...`)
against a temp database file, so `--date`, `--rir` and the load scaling are
exercised by the argument parser that sets them, not handed in by the test.
"""
from __future__ import annotations

import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from core.training.programs import create_card, create_program
from core.training.slots import create_slot

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "training.py"
TODAY = date(2026, 11, 9)


@pytest.fixture
def program_id(conn: sqlite3.Connection) -> int:
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    exercise_ids = [
        conn.execute(
            "INSERT INTO exercise (slug, name, level, cues_json, images_json) VALUES (?, ?, 'beginner', '[]', '[]')",
            (slug, name),
        ).lastrowid
        for slug, name in (("goblet", "Goblet Squat"), ("press", "Arnold Dumbbell Press"), ("row", "Seated Cable Rows"))
    ]
    conn.commit()
    program = create_program(conn, area_id, "Full Body", today=TODAY)
    for card_name, exercise_id in zip(("A", "B", "C"), exercise_ids, strict=True):
        card = create_card(conn, program, card_name)
        create_slot(conn, card, exercise_id, 3, 8, 10, 0)
    return program


def cli(db_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--db", str(db_path), *args], capture_output=True, text=True, check=False
    )


def rows(db_path: Path, sql: str) -> list[sqlite3.Row]:
    with sqlite3.connect(db_path) as c:
        c.row_factory = sqlite3.Row
        return c.execute(sql).fetchall()


class TestOpen:
    def test_opens_the_next_card_on_the_given_date_as_a_script_write(self, program_id, db_path):
        result = cli(db_path, "--date", "2026-11-06", "open")
        assert result.returncode == 0, result.stderr
        assert "Session #1  A  on 2026-11-06" in result.stdout
        [row] = rows(db_path, "SELECT occurred_on, source, finished_at FROM session")
        assert (row["occurred_on"], row["source"], row["finished_at"]) == ("2026-11-06", "script", None)

    def test_the_ring_advances_only_when_a_session_is_finished(self, program_id, db_path):
        cli(db_path, "--date", "2026-11-05", "open")
        cli(db_path, "--date", "2026-11-05", "finish", "1")
        result = cli(db_path, "--date", "2026-11-06", "open")
        assert "Session #2  B  on 2026-11-06" in result.stdout


class TestLog:
    def test_logs_a_set_with_pounds_scaled_and_its_own_effort(self, program_id, db_path):
        cli(db_path, "open")
        result = cli(db_path, "log", "1", "goblet squat", "8", "47.5", "--rir", "1")
        assert result.returncode == 0, result.stderr
        [row] = rows(db_path, "SELECT set_no, reps, load, rir, source FROM logged_set")
        assert tuple(row) == (1, 8, 475, 1, "script")

    def test_a_set_with_no_effort_stores_none(self, program_id, db_path):
        cli(db_path, "open")
        cli(db_path, "log", "1", "Goblet Squat", "12", "120")
        assert rows(db_path, "SELECT rir FROM logged_set")[0]["rir"] is None

    def test_an_exercise_not_in_the_session_is_refused_and_names_what_is(self, program_id, db_path):
        cli(db_path, "open")
        result = cli(db_path, "log", "1", "Bench Press", "8", "100")
        assert result.returncode == 1
        assert "no exercise named 'Bench Press'" in result.stdout
        assert "Goblet Squat" in result.stdout
        assert rows(db_path, "SELECT id FROM logged_set") == []

    def test_a_finished_session_refuses_a_new_set(self, program_id, db_path):
        cli(db_path, "open")
        cli(db_path, "finish", "1")
        result = cli(db_path, "log", "1", "Goblet Squat", "8", "100")
        assert result.returncode == 1
        assert "already finished" in result.stdout

    def test_more_precision_than_a_pound_tenth_is_refused(self, program_id, db_path):
        cli(db_path, "open")
        result = cli(db_path, "log", "1", "Goblet Squat", "8", "47.55")
        assert result.returncode == 1
        assert rows(db_path, "SELECT id FROM logged_set") == []


class TestFinish:
    def test_finishing_twice_is_refused(self, program_id, db_path):
        cli(db_path, "open")
        assert cli(db_path, "finish", "1").returncode == 0
        again = cli(db_path, "finish", "1")
        assert again.returncode == 1
        assert "already finished" in again.stdout
