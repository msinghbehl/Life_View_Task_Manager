"""`bot_ops.dispatch`/`bot_ops.unclassified_ops`: the whole classify ->
execute (-> hold-on-failure, -> retry) pipeline, model mocked throughout."""
from __future__ import annotations

import json
import sqlite3
from datetime import date

from bot_ops.dispatch import handle_inbound_text
from bot_ops.unclassified_ops import retry_unclassified
from core.unclassified import get_unclassified_or_raise, list_live_unclassified


class _Model:
    def __init__(self, responses: list[str]):
        self._responses = list(responses)
        self.calls = 0

    def __call__(self, prompt: str) -> str:
        self.calls += 1
        return self._responses.pop(0)


class TestHandleInboundText:
    def test_successful_classification_executes_and_holds_nothing(self, conn: sqlite3.Connection):
        model = _Model([json.dumps({"operations": []})])
        outcome = handle_inbound_text(conn, "nothing much", date(2026, 8, 10), model)

        assert outcome.unclassified_id is None
        assert outcome.result is not None
        assert list_live_unclassified(conn) == []

    def test_failed_classification_holds_unclassified_never_dropped(self, conn: sqlite3.Connection):
        model = _Model(["garbage", "still garbage"])
        outcome = handle_inbound_text(conn, "gibberish thought", date(2026, 8, 10), model)

        assert outcome.result is None
        assert outcome.unclassified_id is not None
        row = get_unclassified_or_raise(conn, outcome.unclassified_id)
        assert row["raw_text"] == "gibberish thought"
        assert row["resolved_at"] is None


class TestRetryUnclassified:
    def test_successful_retry_resolves_the_row(self, conn: sqlite3.Connection):
        held = handle_inbound_text(conn, "gym done", date(2026, 8, 10), _Model(["garbage", "garbage"]))
        assert held.unclassified_id is not None

        model = _Model([json.dumps({"operations": []})])
        outcome = retry_unclassified(conn, held.unclassified_id, date(2026, 8, 10), model)

        assert outcome.still_unclassified is False
        assert outcome.result is not None
        row = get_unclassified_or_raise(conn, held.unclassified_id)
        assert row["resolved_at"] is not None
        assert row["resolved_via"] == "retried"
        assert list_live_unclassified(conn) == []

    def test_failed_retry_leaves_the_same_row_live_with_no_duplicate(self, conn: sqlite3.Connection):
        held = handle_inbound_text(conn, "gym done", date(2026, 8, 10), _Model(["garbage", "garbage"]))
        assert held.unclassified_id is not None

        model = _Model(["still garbage", "still garbage"])
        outcome = retry_unclassified(conn, held.unclassified_id, date(2026, 8, 10), model)

        assert outcome.still_unclassified is True
        live = list_live_unclassified(conn)
        assert [row["id"] for row in live] == [held.unclassified_id]
        assert live[0]["failure_reason"] == "retry failed again -- model unreachable or unparseable"
