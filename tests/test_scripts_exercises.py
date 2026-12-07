"""The `scripts/exercises.py` CLI surface (ticket 107) -- calls the
`cmd_*` functions directly, the same way `tests/test_58_event_source.py`
drives `scripts/tasks.py`/`scripts/habits.py`, rather than shelling out."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

import pytest

DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "exercises.json"


@pytest.fixture
def small_json_file(tmp_path: Path) -> Path:
    """A tiny synthetic dataset file, so these tests don't pay for
    parsing/importing the full 876-row vendored file."""
    rows = [
        {
            "id": "Test_Bench_Press",
            "name": "Test Bench Press",
            "force": "push",
            "level": "intermediate",
            "mechanic": "compound",
            "equipment": "barbell",
            "primaryMuscles": ["chest"],
            "secondaryMuscles": ["triceps", "shoulders"],
            "instructions": ["Lie back.", "Press up."],
            "category": "strength",
            "images": ["Test_Bench_Press/0.jpg"],
        },
        {
            "id": "Test_Hamstring_Stretch",
            "name": "Test Hamstring Stretch",
            "force": None,
            "level": "beginner",
            "mechanic": None,
            "equipment": None,
            "primaryMuscles": ["hamstrings"],
            "secondaryMuscles": [],
            "instructions": ["Reach for your toes."],
            "category": "stretching",
            "images": [],
        },
    ]
    path = tmp_path / "exercises.json"
    path.write_text(json.dumps(rows))
    return path


class TestCmdImport:
    def test_imports_strength_rows_and_skips_others(
        self, conn: sqlite3.Connection, small_json_file: Path, capsys: pytest.CaptureFixture
    ):
        from scripts.exercises import cmd_import

        cmd_import(conn, argparse.Namespace(path=str(small_json_file)))
        output = capsys.readouterr().out
        assert "1 added" in output
        assert "1 skipped" in output

        row = conn.execute(
            "SELECT * FROM exercise WHERE slug = ?", ("Test_Bench_Press",)
        ).fetchone()
        assert row is not None
        assert conn.execute(
            "SELECT * FROM exercise WHERE slug = ?", ("Test_Hamstring_Stretch",)
        ).fetchone() is None

    def test_defaults_to_the_vendored_dataset(
        self, conn: sqlite3.Connection, capsys: pytest.CaptureFixture
    ):
        from scripts.exercises import DEFAULT_EXERCISES_JSON, cmd_import

        assert DEFAULT_EXERCISES_JSON == DATASET_PATH
        cmd_import(conn, argparse.Namespace(path=None))
        output = capsys.readouterr().out
        assert "598 added" in output  # 584 strength + 14 cardio (ticket 175)

    def test_rerun_is_idempotent_at_the_cli_layer(
        self, conn: sqlite3.Connection, small_json_file: Path, capsys: pytest.CaptureFixture
    ):
        from scripts.exercises import cmd_import

        cmd_import(conn, argparse.Namespace(path=str(small_json_file)))
        capsys.readouterr()
        cmd_import(conn, argparse.Namespace(path=str(small_json_file)))
        output = capsys.readouterr().out
        assert "0 added" in output
        assert "1 unchanged" in output


class TestCmdImportFileErrors:
    """L-c: `scripts/_common.run` converts only a `ValueError` into a clean
    "refused: ..." line -- a missing file or malformed JSON must not
    escape as a raw traceback."""

    def test_missing_file_is_refused_not_a_traceback(
        self, conn: sqlite3.Connection, tmp_path: Path
    ):
        from scripts.exercises import cmd_import

        missing = tmp_path / "does-not-exist.json"
        with pytest.raises(ValueError, match="no such file"):
            cmd_import(conn, argparse.Namespace(path=str(missing)))

    def test_malformed_json_is_refused_not_a_traceback(
        self, conn: sqlite3.Connection, tmp_path: Path
    ):
        from scripts.exercises import cmd_import

        bad = tmp_path / "bad.json"
        bad.write_text("{not valid json")
        with pytest.raises(ValueError, match="not valid JSON"):
            cmd_import(conn, argparse.Namespace(path=str(bad)))


class TestCmdList:
    def test_lists_imported_exercises(
        self, conn: sqlite3.Connection, small_json_file: Path, capsys: pytest.CaptureFixture
    ):
        from scripts.exercises import cmd_import, cmd_list

        cmd_import(conn, argparse.Namespace(path=str(small_json_file)))
        capsys.readouterr()
        cmd_list(conn, argparse.Namespace(muscle=None, equipment=None))
        output = capsys.readouterr().out
        assert "Test_Bench_Press" in output

    def test_filters_by_muscle(
        self, conn: sqlite3.Connection, small_json_file: Path, capsys: pytest.CaptureFixture
    ):
        from scripts.exercises import cmd_import, cmd_list

        cmd_import(conn, argparse.Namespace(path=str(small_json_file)))
        capsys.readouterr()
        cmd_list(conn, argparse.Namespace(muscle="chest", equipment=None))
        output = capsys.readouterr().out
        assert "Test_Bench_Press" in output

        cmd_list(conn, argparse.Namespace(muscle="calves", equipment=None))
        output = capsys.readouterr().out
        assert "nothing here yet" in output


class TestCmdShow:
    def test_shows_one_exercise_with_its_muscles(
        self, conn: sqlite3.Connection, small_json_file: Path, capsys: pytest.CaptureFixture
    ):
        from scripts.exercises import cmd_import, cmd_show

        cmd_import(conn, argparse.Namespace(path=str(small_json_file)))
        capsys.readouterr()
        cmd_show(conn, argparse.Namespace(slug="Test_Bench_Press"))
        output = capsys.readouterr().out
        assert "Test Bench Press" in output
        assert "chest" in output
        assert "triceps" in output and "shoulders" in output

    def test_show_raises_for_unknown_slug(self, conn: sqlite3.Connection):
        from scripts.exercises import cmd_show

        with pytest.raises(ValueError, match="No_Such_Slug"):
            cmd_show(conn, argparse.Namespace(slug="No_Such_Slug"))
