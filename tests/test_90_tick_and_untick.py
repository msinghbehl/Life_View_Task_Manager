"""Ticking a Habit, and taking back a logged Entry (ticket 90).

> *"For habits we don't have a quick check box where I can quickly check
> that this habit was completed, or unmark if pressed by mistake. I want
> the same for allowances — we have the ability to quickly add but not to
> remove any logged entry."*

⚠️ An affordance that can only ever *increase* a number is not an
affordance for logging, it is one for regret: a mis-tap or a wrong
quantity could previously only be undone from a terminal.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowance_log import AllowancePeriod, Direction, remaining
from core.allowances import create_allowance
from core.habit_log import ScheduleKind, best_streak, current_streak, log_completion
from core.habits import create_habit
from core.units import Unit
from core.sources import Source

TODAY = date(2026, 9, 19)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area LIMIT 1").fetchone()["id"]


def _habit(conn: sqlite3.Connection) -> int:
    return create_habit(
        conn, _area(conn), "Bath", ScheduleKind.WEEKDAY_SET, date(2026, 9, 1),
        weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


def _cap(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, area_id=_area(conn), name="Caffeine", direction=Direction.CAP,
        period=AllowancePeriod.DAY, unit=Unit.COUNT, bound_amount=2,
        start_date=date(2026, 9, 1),
    )


class TestTickingAHabit:
    def test_it_completes_today(self, conn, client_factory):
        hid = _habit(conn)
        client = client_factory(today=TODAY)
        r = client.post(f"/habits/{hid}/completions", json={"occurred_on": TODAY.isoformat()})
        assert r.status_code == 201, r.text
        assert current_streak(conn, hid, TODAY) > 0

    def test_un_ticking_takes_it_back(self, conn, client_factory):
        hid = _habit(conn)
        client = client_factory(today=TODAY)
        client.post(f"/habits/{hid}/completions", json={"occurred_on": TODAY.isoformat()})
        assert client.delete(f"/habits/{hid}/completions/{TODAY}").status_code == 204
        assert current_streak(conn, hid, TODAY) == 0

    def test_un_ticking_may_lower_the_best_streak(self, conn, client_factory):
        """⚠️ The asymmetry that makes this a Correction rather than the
        inverse of a Backfill (LVTM-0027). If un-ticking could not take
        the peak back, `best_streak` would become a record of mis-taps."""
        hid = _habit(conn)
        for d in (17, 18, 19):
            log_completion(conn, hid, date(2026, 9, d), TODAY, source=Source.SCRIPT)
        peak = best_streak(conn, hid, TODAY)
        assert peak >= 3
        client_factory(today=TODAY).delete(f"/habits/{hid}/completions/{TODAY}")
        assert best_streak(conn, hid, TODAY) < peak

    def test_un_ticking_twice_is_refused_not_silently_ok(self, conn, client_factory):
        """Reachable by a double-tap on a slow link. Answering 204 to a
        call that changed nothing is a false success."""
        hid = _habit(conn)
        client = client_factory(today=TODAY)
        client.post(f"/habits/{hid}/completions", json={"occurred_on": TODAY.isoformat()})
        assert client.delete(f"/habits/{hid}/completions/{TODAY}").status_code == 204
        assert client.delete(f"/habits/{hid}/completions/{TODAY}").status_code == 400

    def test_un_ticking_a_day_that_was_never_ticked_is_refused(self, conn, client_factory):
        hid = _habit(conn)
        assert client_factory(today=TODAY).delete(f"/habits/{hid}/completions/{TODAY}").status_code == 400

    def test_a_garbage_date_is_400(self, conn, client_factory):
        hid = _habit(conn)
        assert client_factory(today=TODAY).delete(f"/habits/{hid}/completions/nope").status_code == 400

    def test_ticking_yesterday_still_works_as_a_backfill(self, conn, client_factory):
        """⚠️ The same POST serves both acts. Pinned so a future "this is
        only for today" narrowing cannot silently break Backfill."""
        hid = _habit(conn)
        r = client_factory(today=TODAY).post(
            f"/habits/{hid}/completions", json={"occurred_on": "2026-09-18"}
        )
        assert r.status_code == 201


class TestTakingBackAnEntry:
    """⚠️ `DELETE /entries/{id}` answers **200 with a body**, not 204,
    since ticket 113: one food capture writes two or three Entries and
    voiding any of them voids the whole log, so the response has to say
    how many actually went. A 204 cannot carry that, and a UI that moved
    three gauges on one tap without saying so would be the same surprise
    as the bug 113 fixed, in the other direction."""

    def _log(self, client, aid: int, amount: str) -> int:
        r = client.post(
            "/entries",
            json={"allowance_ids": [aid], "amount": amount, "occurred_on": TODAY.isoformat()},
        )
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def test_voiding_re_folds_remaining_immediately(self, conn, client_factory):
        """⚠️ No repair step: `Remaining` is a fold over the Entry log, so
        voiding one re-folds every figure it touched (LVTM-0026)."""
        aid = _cap(conn)
        client = client_factory(today=TODAY)
        eid = self._log(client, aid, "2")
        assert remaining(conn, aid, TODAY) == 0
        assert client.delete(f"/entries/{eid}").status_code == 200
        assert remaining(conn, aid, TODAY) == 2

    def test_the_row_survives(self, conn, client_factory):
        """Void, not delete (LVTM-0002) — a hard delete would pass the
        assertion above by destroying the evidence."""
        aid = _cap(conn)
        client = client_factory(today=TODAY)
        eid = self._log(client, aid, "1")
        client.delete(f"/entries/{eid}")
        assert conn.execute("SELECT COUNT(*) c FROM entry WHERE id = ?", (eid,)).fetchone()["c"] == 1
        assert conn.execute(
            "SELECT COUNT(*) c FROM entry_live WHERE id = ?", (eid,)
        ).fetchone()["c"] == 0

    def test_it_disappears_from_the_days_entries(self, conn, client_factory):
        aid = _cap(conn)
        client = client_factory(today=TODAY)
        eid = self._log(client, aid, "1")
        assert any(e["id"] == eid for e in client.get(f"/entries?on={TODAY}").json())
        client.delete(f"/entries/{eid}")
        assert not any(e["id"] == eid for e in client.get(f"/entries?on={TODAY}").json())

    def test_voiding_twice_is_refused(self, conn, client_factory):
        aid = _cap(conn)
        client = client_factory(today=TODAY)
        eid = self._log(client, aid, "1")
        assert client.delete(f"/entries/{eid}").status_code == 200
        assert client.delete(f"/entries/{eid}").status_code == 400

    def test_only_the_named_entry_goes(self, conn, client_factory):
        """⚠️ The over-correction guard: removing one logged entry must
        not clear the day."""
        aid = _cap(conn)
        client = client_factory(today=TODAY)
        keep = self._log(client, aid, "1")
        drop = self._log(client, aid, "1")
        client.delete(f"/entries/{drop}")
        ids = [e["id"] for e in client.get(f"/entries?on={TODAY}").json()]
        assert keep in ids and drop not in ids
