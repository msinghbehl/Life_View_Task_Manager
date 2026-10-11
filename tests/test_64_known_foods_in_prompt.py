"""The classifier is given the food NAMES (ticket 64).

⚠️ Nutrition is deliberately absent. Ticket 34 D5 keeps calorie/protein
resolution at write time so the model cannot invent numbers; listing the
names does not weaken that, and it is what turns "which food is this"
from a guess into a lookup — the same move ticket 45 made for weekdays.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.classifier_prompt import build_prompt, load_context
from core.food import create_food


class TestKnownFoodsAreListed:
    def test_the_prompt_names_every_live_food(self, conn: sqlite3.Connection):
        create_food(conn, name="Bottled protein shake", portion="1 can",
                    calories=150, protein_mg=30000, aliases="nurri,nurri shake")
        create_food(conn, name="Whey protein", portion="1 scoop",
                    calories=120, protein_mg=24000, aliases="protein shake")

        prompt = build_prompt(load_context(conn), "had a shake", date(2026, 9, 8))
        assert "Bottled protein shake" in prompt
        assert "Whey protein" in prompt

    def test_the_prompt_carries_no_nutrition_figures(self, conn: sqlite3.Connection):
        """⚠️ The guard that keeps 34 D5 intact. If calories reach the
        prompt the model can invent them, which is the whole reason
        resolution happens at write time."""
        create_food(conn, name="Bottled protein shake", portion="1 can",
                    calories=150, protein_mg=30000, aliases="nurri")
        prompt = build_prompt(load_context(conn), "had a shake", date(2026, 9, 8))
        assert "30000" not in prompt
        assert "150" not in prompt.split("Known foods")[1]

    def test_a_retired_food_is_not_offered(self, conn: sqlite3.Connection):
        from core.food import delete_food

        food_id = create_food(conn, name="Old Bar", portion="1 bar",
                              calories=200, protein_mg=10000)
        delete_food(conn, food_id)
        prompt = build_prompt(load_context(conn), "had a bar", date(2026, 9, 8))
        assert "Old Bar" not in prompt

    def test_the_prompt_forbids_dropping_a_brand(self, conn: sqlite3.Connection):
        """The reported bug: "nurri protein shake" was shortened to
        "protein shake", which is a DIFFERENT food, so the wrong calories
        were logged under a name that looked right."""
        prompt = build_prompt(load_context(conn), "x", date(2026, 9, 8))
        assert "Never drop a brand or qualifier" in prompt

    def test_an_empty_food_table_is_fine(self, conn: sqlite3.Connection):
        """A fresh install has no foods, and the prompt must still build."""
        prompt = build_prompt(load_context(conn), "x", date(2026, 9, 8))
        assert "Known foods" in prompt
        assert "(none yet)" in prompt
