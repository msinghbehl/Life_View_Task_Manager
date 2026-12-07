"""The nutrition model `bot.py` builds reaches the lookup on every capture
path, and only the lookup.

Ticket 126 moved the choice of nutrition model out of `bot_ops` (which
used to build an OpenRouter client in `_nutrition_model`) to the
entrypoint, which passes it down as `food_model`. Unpassed, it falls back
to the classifier's caller. That is what an unset `OPENROUTER_FOOD_MODEL`
means, so a dropped argument anywhere on the path would pass every other
test while silently ignoring the upgrade. Each entry point is driven here
with the lookup running for real, faking only the classifier.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any

import pytest

import bot_ops.dispatch as dispatch
from bot_ops.classifier import ClassificationResult
from bot_ops.dispatch import handle_inbound_text
from bot_ops.execute import execute_operations
from bot_ops.operations import FoodOperation
from bot_ops.unclassified_ops import retry_unclassified
from bot_transport import callbacks
from core.unclassified import hold_unclassified

TODAY = date(2026, 9, 7)
_NUTRITION = json.dumps({"portion": "1 burrito", "calories": 650, "protein_mg": 30_000})


class _Models:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def classifier(self, _prompt: str) -> str:
        self.asked.append("classifier")
        return _NUTRITION

    def food(self, _prompt: str) -> str:
        self.asked.append("food")
        return _NUTRITION


def _burrito() -> FoodOperation:
    return FoodOperation(food_name="burrito", quantity="1", occurred_on=TODAY.isoformat())


@pytest.fixture
def classified_as_burrito(monkeypatch: pytest.MonkeyPatch) -> None:
    """The classifier is the only fake: every message classifies as one
    unknown food, so the real lookup runs."""
    monkeypatch.setattr(
        dispatch, "classify_message",
        lambda conn, text, today, call_model: ClassificationResult([_burrito()], "{}"),
    )


def test_execute_uses_the_food_model_for_the_lookup(conn: sqlite3.Connection) -> None:
    models = _Models()
    result = execute_operations(conn, [_burrito()], TODAY, call_model=models.classifier, food_model=models.food)
    assert models.asked == ["food"]
    assert len(result.pending) == 1


def test_without_a_food_model_the_lookup_uses_the_classifiers(conn: sqlite3.Connection) -> None:
    models = _Models()
    execute_operations(conn, [_burrito()], TODAY, call_model=models.classifier)
    assert models.asked == ["classifier"]


@pytest.mark.usefixtures("classified_as_burrito")
def test_a_fresh_message_threads_it(conn: sqlite3.Connection) -> None:
    models = _Models()
    handle_inbound_text(conn, "a burrito", TODAY, models.classifier, food_model=models.food)
    assert models.asked == ["food"]


@pytest.mark.usefixtures("classified_as_burrito")
def test_a_retry_threads_it(conn: sqlite3.Connection) -> None:
    held = hold_unclassified(conn, "a burrito", "model unreachable")
    models = _Models()
    retry_unclassified(conn, held, TODAY, models.classifier, food_model=models.food)
    assert models.asked == ["food"]


class _FakeTelegram:
    def send_message(self, *_: Any, **__: Any) -> None: ...

    def answer_callback_query(self, *_: Any, **__: Any) -> None: ...


@pytest.mark.usefixtures("classified_as_burrito")
@pytest.mark.parametrize("text", ["a burrito", "/retry {held}"])
def test_the_bots_transport_threads_it(conn: sqlite3.Connection, text: str) -> None:
    """`bot.py` hands `food_model` to `dispatch_update`; this is that call."""
    held = hold_unclassified(conn, "a burrito", "model unreachable")
    models = _Models()
    update = {"update_id": 1, "message": {"chat": {"id": 9}, "text": text.format(held=held)}}
    callbacks.dispatch_update(conn, _FakeTelegram(), update, models.classifier, models.food)
    assert models.asked == ["food"]
