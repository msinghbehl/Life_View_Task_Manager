"""Two Supersedes on the same day land on the identical
`next_day_boundary(today)`, so their version rows share an
`effective_from`. `resolve_as_of` used to return the FIRST maximal row on
that tie, which meant the OLDER edit won and the newer one was invisible
to every fold -- last-write-LOSES.

Reachable from ordinary use in every version table, which is why this
file tests the real entities rather than only the helper: retuning a Cap
twice in an afternoon, re-dating a Task twice, or appending two `xp_rate`
rows on one day. A same-`effective_from` tie was previously untested
everywhere.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowance_log import current_bound
from core.allowances import AllowancePeriod, Direction, create_allowance, supersede_bound
from core.items import Kind, create_item
from core.task_due_dates import establish_or_supersede_due_date, resolve_due_date_as_of
from core.units import Unit
from core.versions import resolve_as_of
from core.economy.xp_rates import XpEvent, set_xp_rate, xp_rate_as_of
from core.sources import Source

TODAY = date(2026, 1, 10)
TOMORROW = date(2026, 1, 11)


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def test_helper_prefers_the_last_row_supplied_on_an_effective_from_tie():
    rows = [
        {"id": 1, "effective_from": "2026-01-11", "v": "superseded"},
        {"id": 2, "effective_from": "2026-01-11", "v": "current"},
    ]
    assert resolve_as_of(rows, date(2026, 1, 15))["v"] == "current"


def test_a_non_tied_lookup_is_unaffected():
    rows = [
        {"id": 1, "effective_from": "2026-01-01", "v": "old"},
        {"id": 2, "effective_from": "2026-01-10", "v": "current"},
        {"id": 3, "effective_from": "2026-02-01", "v": "not yet in force"},
    ]
    assert resolve_as_of(rows, date(2026, 1, 15))["v"] == "current"


def test_retuning_a_cap_twice_in_one_day_keeps_the_second_value(conn: sqlite3.Connection):
    """The realistic shape: a typo'd bound corrected minutes later."""
    area_id = _area_id(conn, "Financial")
    allowance_id = create_allowance(
        conn, area_id, "Takeout", Direction.CAP, AllowancePeriod.WEEK, Unit.USD, 10000, date(2026, 1, 1)
    )
    supersede_bound(conn, allowance_id, 500, TODAY)  # typo: $5.00
    supersede_bound(conn, allowance_id, 7500, TODAY)  # meant: $75.00

    assert current_bound(conn, allowance_id, TOMORROW) == 7500


def test_re_dating_a_task_twice_in_one_day_keeps_the_second_date(conn: sqlite3.Connection):
    # `due_date_set_at` is pinned so the establishment Version lands before
    # the Supersedes. Without it `create_item` stamps the real wall clock,
    # which would put creation *after* the edits -- an unreachable state
    # that makes this read as a bug in the code rather than in the fixture.
    area_id = _area_id(conn, "Work")
    item_id = create_item(
        conn,
        Kind.TASK,
        "File the return",
        area_id,
        due_date=date(2026, 3, 1),
        due_date_set_at=date(2026, 1, 1), source=Source.SCRIPT,
    )
    establish_or_supersede_due_date(conn, item_id, date(2026, 4, 1), today=TODAY)
    establish_or_supersede_due_date(conn, item_id, date(2026, 5, 1), today=TODAY)

    assert resolve_due_date_as_of(conn, item_id, date(2026, 6, 1)) == date(2026, 5, 1)


def test_two_xp_rates_appended_on_one_day_price_against_the_second(conn: sqlite3.Connection):
    """⚠️ The economy's own pricing tables share this helper, so the tie
    silently mis-priced realized XP -- not merely a counterfactual."""
    set_xp_rate(conn, XpEvent.HABIT_COMPLETION, 3, TOMORROW)
    set_xp_rate(conn, XpEvent.HABIT_COMPLETION, 9, TOMORROW)

    assert xp_rate_as_of(conn, XpEvent.HABIT_COMPLETION, TOMORROW) == 9
