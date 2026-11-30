"""`core.training.exercise_search.rank` (ticket 154): `GET /exercises?q=`
matches words, not one exact run of letters.

The acceptance cases run against the real vendored catalogue (the same
`data/exercises.json` import `tests/test_api_training_exercises.py` uses),
so a name that is spelled differently in the dataset than in a hand-typed
fixture cannot slip past. The small-list cases pin each rule on its own."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from core.db import connect, run_migrations
from core.training.exercise_search import rank
from core.training.exercises import list_live_exercises
from core.training.exercises_import import import_exercises

DATASET_PATH = Path(__file__).resolve().parent.parent / "data" / "exercises.json"


@pytest.fixture(scope="module")
def catalogue(tmp_path_factory: pytest.TempPathFactory) -> list[sqlite3.Row]:
    conn = connect(tmp_path_factory.mktemp("catalogue") / "catalogue.db")
    run_migrations(conn)
    with open(DATASET_PATH) as handle:
        import_exercises(conn, json.load(handle))
    rows = list_live_exercises(conn)
    yield rows
    conn.close()


def _names(rows, q: str, n: int | None = None) -> list[str]:
    return [row["name"] for row in rank(rows, q)][:n]


def _rows(*names: str) -> list[dict]:
    return [{"id": i, "name": name} for i, name in enumerate(names, start=1)]


class TestRealCatalogue:
    def test_every_word_in_any_order_finds_the_exercise(self, catalogue):
        assert "Incline Dumbbell Press" in _names(catalogue, "incline dumbbell bench press", 3)

    def test_inclined_matches_incline_by_prefix(self, catalogue):
        assert _names(catalogue, "inclined dumbbell press", 1) == ["Incline Dumbbell Press"]

    def test_db_expands_to_dumbbell(self, catalogue):
        assert _names(catalogue, "db shoulder press", 1) == ["Dumbbell Shoulder Press"]

    def test_hyphenated_name_is_split_into_words(self, catalogue):
        assert _names(catalogue, "chin up", 1) == ["Chin-Up"]

    def test_a_plural_name_matches_a_singular_query(self, catalogue):
        assert _names(catalogue, "seated cable row", 1) == ["Seated Cable Rows"]

    def test_a_plural_query_finds_a_two_letter_name_word(self, catalogue):
        assert _names(catalogue, "chin ups", 1) == ["Chin-Up"]

    def test_nonsense_matches_nothing(self, catalogue):
        assert rank(catalogue, "zzqx flurbo") == []


class TestWords:
    def test_split_on_anything_that_is_not_a_letter_or_digit(self):
        rows = _rows("Chin-Up", "Lunge")
        assert _names(rows, "chin/up") == ["Chin-Up"]

    def test_expansion_map_covers_db_bb_kb(self):
        rows = _rows("Dumbbell Row", "Barbell Row", "Kettlebell Row")
        assert _names(rows, "db") == ["Dumbbell Row"]
        assert _names(rows, "bb") == ["Barbell Row"]
        assert _names(rows, "kb") == ["Kettlebell Row"]

    def test_expansion_applies_to_the_query_only(self):
        assert rank(_rows("DB Row"), "dumbbell") == []

    def test_one_letter_query_words_are_dropped(self):
        rows = _rows("A Press", "Squat")
        assert [r["name"] for r in rank(rows, "x squat")] == ["Squat"]

    def test_query_of_only_dropped_words_returns_everything_unfiltered(self):
        rows = _rows("Squat", "Curl")
        assert rank(rows, "x") == rows
        assert rank(rows, "  ") == rows
        assert rank(rows, "") == rows


class TestMatching:
    def test_prefix_in_either_direction(self):
        rows = _rows("Dumbbell Curl", "Incline Press")
        assert _names(rows, "dumb") == ["Dumbbell Curl"]
        assert _names(rows, "inclined") == ["Incline Press"]
        assert _names(rows, "presses") == ["Incline Press"]

    def test_a_prefix_shorter_than_three_characters_does_not_match(self):
        rows = _rows("Upright Row", "Chin-Up")
        assert _names(rows, "up") == ["Chin-Up"]

    def test_a_substring_that_is_not_a_prefix_does_not_match(self):
        assert rank(_rows("Dumbbell Curl"), "bell") == []


class TestRanking:
    def test_more_matched_query_words_rank_first(self):
        rows = _rows("Cable Row", "Seated Cable Row")
        assert _names(rows, "seated cable row") == ["Seated Cable Row", "Cable Row"]

    def test_fewer_unmatched_name_words_break_the_tie(self):
        rows = _rows("Alternating Cable Row", "Cable Row")
        assert _names(rows, "cable row") == ["Cable Row", "Alternating Cable Row"]

    def test_name_breaks_the_last_tie(self):
        rows = _rows("Zebra Press", "Apple Press")
        assert _names(rows, "press") == ["Apple Press", "Zebra Press"]

    def test_one_matching_word_is_enough_to_keep_a_row(self):
        assert _names(_rows("Dumbbell Curl", "Cable Fly"), "barbell curl") == ["Dumbbell Curl"]

    def test_a_repeated_query_word_counts_once(self):
        rows = _rows("Press Press Machine", "Seated Row Press")
        assert _names(rows, "press press row") == ["Seated Row Press", "Press Press Machine"]
