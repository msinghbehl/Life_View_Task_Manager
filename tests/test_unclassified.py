"""`unclassified`: raw text held after classification failed twice
(phase 8, ticket 29; CONTEXT.md "Unclassified"). Every test is shaped
(rows inserted) -> read/write result -- no model, no bot_ops involved."""
from __future__ import annotations

import sqlite3

import pytest

from core.unclassified import (
    get_unclassified_or_raise,
    hold_unclassified,
    list_live_unclassified,
    mark_resolved,
)


class TestHoldUnclassified:
    def test_holds_raw_text_with_a_reason(self, conn: sqlite3.Connection):
        row_id = hold_unclassified(conn, "gym dun??", failure_reason="invalid JSON")
        row = get_unclassified_or_raise(conn, row_id)
        assert row["raw_text"] == "gym dun??"
        assert row["failure_reason"] == "invalid JSON"
        assert row["resolved_at"] is None
        assert row["resolved_via"] is None

    def test_holds_raw_text_with_no_reason(self, conn: sqlite3.Connection):
        row_id = hold_unclassified(conn, "asdkjf")
        row = get_unclassified_or_raise(conn, row_id)
        assert row["failure_reason"] is None

    def test_rejects_empty_raw_text(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            hold_unclassified(conn, "   ")


class TestListLiveUnclassified:
    def test_lists_only_unresolved_rows_oldest_first(self, conn: sqlite3.Connection):
        first = hold_unclassified(conn, "first")
        second = hold_unclassified(conn, "second")
        mark_resolved(conn, first, via="retried")

        live = list_live_unclassified(conn)
        assert [row["id"] for row in live] == [second]

    def test_empty_when_nothing_held(self, conn: sqlite3.Connection):
        assert list_live_unclassified(conn) == []


class TestMarkResolved:
    def test_marks_retried(self, conn: sqlite3.Connection):
        row_id = hold_unclassified(conn, "text")
        mark_resolved(conn, row_id, via="retried")
        row = get_unclassified_or_raise(conn, row_id)
        assert row["resolved_via"] == "retried"
        assert row["resolved_at"] is not None

    def test_marks_sorted_manually(self, conn: sqlite3.Connection):
        row_id = hold_unclassified(conn, "text")
        mark_resolved(conn, row_id, via="sorted_manually")
        row = get_unclassified_or_raise(conn, row_id)
        assert row["resolved_via"] == "sorted_manually"

    def test_rejects_double_resolve(self, conn: sqlite3.Connection):
        row_id = hold_unclassified(conn, "text")
        mark_resolved(conn, row_id, via="retried")
        with pytest.raises(ValueError):
            mark_resolved(conn, row_id, via="retried")

    def test_rejects_unknown_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            mark_resolved(conn, 999_999, via="retried")


class TestGetUnclassifiedOrRaise:
    def test_rejects_unknown_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            get_unclassified_or_raise(conn, 999_999)

    def test_never_hard_deleted_stays_fetchable_after_resolve(self, conn: sqlite3.Connection):
        row_id = hold_unclassified(conn, "text")
        mark_resolved(conn, row_id, via="retried")
        # Still fetchable directly, even though it drops out of the live
        # list -- LVTM-0002's soft-delete convention applied to "resolved"
        # rather than "deleted".
        row = get_unclassified_or_raise(conn, row_id)
        assert row["raw_text"] == "text"
