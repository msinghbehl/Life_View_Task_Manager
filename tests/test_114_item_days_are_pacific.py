"""Ticket 114: a domain day written by core.items is the Pacific day, never
SQLite's UTC 'now'. Covers the fallback when a caller injects no day, for
both a PDT and a PST instant that straddle the UTC rollover."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone

import pytest

import core.items as items
from core.items import Kind, complete_task, create_item, get_item
from core.periods import today_pacific
from core.sources import Source


def _fitness(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _version_start(conn: sqlite3.Connection, item_id: int) -> str:
    return conn.execute(
        "SELECT effective_from FROM task_due_date_version WHERE item_id = ?", (item_id,)
    ).fetchone()["effective_from"]


# 2026-07-15 02:30 UTC is 19:30 PDT on the 14th; 2026-01-15 02:30 UTC is 18:30 PST on the 14th.
@pytest.mark.parametrize(
    "instant, pacific_day",
    [
        (datetime(2026, 7, 15, 2, 30, tzinfo=timezone.utc), date(2026, 7, 14)),
        (datetime(2026, 1, 15, 2, 30, tzinfo=timezone.utc), date(2026, 1, 14)),
    ],
)
class TestFallbackDayIsPacific:
    def test_creating_a_dated_task_stamps_the_pacific_day(
        self, conn, monkeypatch, instant, pacific_day
    ):
        monkeypatch.setattr(items, "today_pacific", lambda: today_pacific(instant))
        item_id = create_item(
            conn, Kind.TASK, "pay rent", _fitness(conn), date(2030, 1, 1), source=Source.SCRIPT
        )
        assert get_item(conn, item_id)["due_date_set_at"] == pacific_day.isoformat()
        assert _version_start(conn, item_id) == pacific_day.isoformat()

    def test_completing_a_task_stamps_the_pacific_day(
        self, conn, monkeypatch, instant, pacific_day
    ):
        monkeypatch.setattr(items, "today_pacific", lambda: today_pacific(instant))
        item_id = create_item(conn, Kind.TASK, "call", _fitness(conn), source=Source.SCRIPT)
        complete_task(conn, item_id)
        assert get_item(conn, item_id)["completed_on"] == pacific_day.isoformat()


def test_injected_day_beats_every_clock(conn):
    item_id = create_item(
        conn, Kind.TASK, "old", _fitness(conn), date(2030, 1, 1),
        source=Source.SCRIPT, today=date(2020, 3, 5),
    )
    assert get_item(conn, item_id)["due_date_set_at"] == "2020-03-05"
    assert _version_start(conn, item_id) == "2020-03-05"


def test_the_real_clock_fallback_agrees_with_pacific_now(conn):
    """Fails for real whenever the UTC date is already tomorrow (17:00-24:00 Pacific)."""
    item_id = create_item(
        conn, Kind.TASK, "now", _fitness(conn), date(2099, 1, 1), source=Source.SCRIPT
    )
    complete_task(conn, item_id)
    pacific = today_pacific().isoformat()
    row = get_item(conn, item_id)
    assert row["due_date_set_at"] == pacific
    assert row["completed_on"] == pacific
