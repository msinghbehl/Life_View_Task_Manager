"""`GET /economy/monthly` (ticket 124) -- a thin serializer over
`core.economy.monthly.monthly_by_area`."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source


def test_months_carry_their_own_windows_and_there_is_no_cross_month_total(
    conn: sqlite3.Connection, client_factory
):
    fitness = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    start = date(2026, 9, 28)
    habit = create_habit(conn, fitness, "Habit", ScheduleKind.WEEKDAY_SET, start, weekdays=frozenset(range(7)))
    for d in (date(2026, 9, 28), date(2026, 10, 1)):
        log_completion(conn, habit, d, d, source=Source.SCRIPT)
    client = client_factory(today=date(2026, 10, 3))

    body = client.get("/economy/monthly", params={"since": "2026-09-28", "until": "2026-10-03"}).json()

    # ⚠️ LVTM-0012: a sum of every month is a lifetime total by another name.
    assert set(body) == {"since", "until", "months"}
    sep, octo = body["months"]
    assert (sep["month"], sep["since"], sep["until"], sep["partial"]) == ("2026-09", "2026-09-28", "2026-09-30", True)
    assert (octo["month"], octo["since"], octo["until"], octo["partial"]) == ("2026-10", "2026-10-01", "2026-10-03", True)
    assert sep["growth_xp"] > 0 and octo["growth_xp"] > 0
    (area,) = sep["areas"]
    assert area == {
        "area_id": fitness,
        "label": "Fitness",
        "growth_xp": sep["growth_xp"],
        "lost_xp": sep["lost_xp"],
        "forgone_xp": sep["forgone_xp"],
    }


def test_a_bad_window_is_a_400_not_a_500(conn: sqlite3.Connection, client_factory):
    client = client_factory(today=date(2026, 10, 3))
    assert client.get("/economy/monthly", params={"since": "2026-10-04", "until": "2026-10-03"}).status_code == 400
    assert client.get("/economy/monthly", params={"since": "nope", "until": "2026-10-03"}).status_code == 400
