"""Freezing one commitment, and being seen doing it (ticket 98).

> *"Thinking about a pause or skip UI button for each of the habits and
> allowances so that I can easily freeze it for that day along with an
> explanation or note, i think that keeps it honest otherwise it can
> become a save from slip up button."*

The worry is exactly right. The proposed mechanism is not the one that
answers it.

⚠️ **A note cannot be the gate.** It is self-reported justification,
written by the only reader, at the moment of maximum motivation to
justify. LVTM-0014 already refuses to let a self-reported *magnitude*
price anything; a self-reported *reason* is the same class of input.

The exploit is narrower than it looks, and measurable. A paused period is
skipped entirely by the economy (`core.economy_habit_units`), and `banked`
is not reset:

    freeze a day you WOULD have completed -> you lose that day's earn
    freeze a day you were going to FAIL   -> costs nothing, saves the
                                             shield, keeps the streak

Only the second is abuse, and it is only reachable once you already know
which case you are in — i.e. late. So the gate is the **clock**, which
ticket 84 already settled, and the deterrent is **visibility**.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.allowance_log import AllowancePeriod, Direction
from core.allowances import create_allowance
from core.habit_log import ScheduleKind, add_pause
from core.habits import create_habit
from core.pause_visibility import pause_days_in_window
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 9, 20)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


@pytest.fixture
def habit(conn: sqlite3.Connection) -> int:
    return create_habit(
        conn, _area(conn), "Morning skincare", ScheduleKind.WEEKDAY_SET,
        date(2026, 9, 1), weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


@pytest.fixture
def allowance(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area(conn), "Fruit servings", Direction.FLOOR, AllowancePeriod.DAY,
        Unit.COUNT, 2, date(2026, 9, 1),
    )


class TestTheClockIsTheGate:
    """⚠️ The actual honesty mechanism. Ticket 84: *"'Freeze last
    Tuesday' and 'freeze today' are the same sentence and two different
    acts."*"""

    def test_today_can_be_frozen(self, conn, habit, client_factory):
        r = client_factory(today=TODAY).post(
            f"/habits/{habit}/pause", json={"day": "2026-09-20", "reason": "travelling"}
        )
        assert r.status_code == 201, r.text
        assert r.json()["frozen"] is True

    def test_a_future_day_can_be_frozen(self, conn, habit, client_factory):
        """A freeze is a PREDICTION — planning ahead is its best use."""
        r = client_factory(today=TODAY).post(
            f"/habits/{habit}/pause", json={"day": "2026-09-25", "reason": "flying"}
        )
        assert r.status_code == 201, r.text

    def test_a_past_day_is_refused(self, conn, habit, client_factory):
        r = client_factory(today=TODAY).post(
            f"/habits/{habit}/pause", json={"day": "2026-09-19", "reason": "forgot"}
        )
        assert r.status_code == 400
        assert "already closed" in r.json()["detail"]
        assert "Correction" in r.json()["detail"]

    def test_an_allowance_past_day_is_refused_too(self, conn, allowance, client_factory):
        r = client_factory(today=TODAY).post(
            f"/allowances/{allowance}/pause", json={"day": "2026-09-19"}
        )
        assert r.status_code == 400

    def test_unfreezing_a_past_day_is_refused(self, conn, habit, client_factory):
        """⚠️ The symmetry is load-bearing (83). Without it a day could be
        frozen today and un-frozen next week, re-introducing the
        retroactive verdict change through the back door."""
        client = client_factory(today=TODAY)
        pause_id = client.post(f"/habits/{habit}/pause", json={"day": "2026-09-20"}).json()["id"]
        later = client_factory(today=date(2026, 9, 25))
        assert later.delete(f"/habits/{habit}/pause/{pause_id}").status_code == 400

    def test_unfreezing_today_is_allowed(self, conn, habit, client_factory):
        """Changing your mind while the day is still winnable is not a
        Correction — nothing has closed."""
        client = client_factory(today=TODAY)
        pause_id = client.post(f"/habits/{habit}/pause", json={"day": "2026-09-20"}).json()["id"]
        assert client.delete(f"/habits/{habit}/pause/{pause_id}").status_code == 204


class TestVisibilityIsTheDeterrent:
    """⚠️ The half that does the real work. A 13-day streak with 6 frozen
    days in it is visibly not a 13-day streak."""

    def test_frozen_days_are_counted(self, conn, habit):
        for day in (18, 19, 20):
            add_pause(conn, habit, date(2026, 9, day), date(2026, 9, day),
                      TODAY, "tired", source=Source.SCRIPT)
        window = pause_days_in_window(conn, "habit", habit, date(2026, 8, 22), TODAY)
        assert window.days == 3

    def test_overlapping_pauses_count_one_day_once(self, conn, habit):
        """⚠️ Counts DAYS, not rows. Counting rows would let the same day
        read as two, and inflate the very number meant to be honest."""
        add_pause(conn, habit, date(2026, 9, 20), date(2026, 9, 20), TODAY, None, source=Source.SCRIPT)
        add_pause(conn, habit, date(2026, 9, 20), date(2026, 9, 20), TODAY, None, source=Source.SCRIPT)
        assert pause_days_in_window(conn, "habit", habit, date(2026, 9, 1), TODAY).days == 1

    def test_a_multi_day_pause_counts_every_day(self, conn, habit):
        add_pause(conn, habit, date(2026, 9, 14), date(2026, 9, 20), TODAY, None, source=Source.SCRIPT)
        assert pause_days_in_window(conn, "habit", habit, date(2026, 9, 1), TODAY).days == 7

    def test_an_open_ended_pause_is_clipped_to_the_window(self, conn, habit):
        """Not counted as infinite — a window can only report on days
        inside itself."""
        add_pause(conn, habit, date(2026, 9, 19), None, TODAY, None, source=Source.SCRIPT)
        assert pause_days_in_window(conn, "habit", habit, date(2026, 9, 1), TODAY).days == 2

    def test_a_pause_outside_the_window_is_not_counted(self, conn, habit):
        add_pause(conn, habit, date(2026, 9, 2), date(2026, 9, 2), TODAY, None, source=Source.SCRIPT)
        assert pause_days_in_window(conn, "habit", habit, date(2026, 9, 10), TODAY).days == 0

    def test_a_voided_pause_stops_counting(self, conn, habit):
        from core.habit_log import void_pause
        pid = add_pause(conn, habit, date(2026, 9, 20), date(2026, 9, 20), TODAY, None, source=Source.SCRIPT)
        void_pause(conn, habit, pid, TODAY)
        assert pause_days_in_window(conn, "habit", habit, date(2026, 9, 1), TODAY).days == 0

    def test_the_streak_panel_carries_the_count(self, conn, habit, client_factory):
        """⚠️ The whole feature, end to end. If this number never reaches
        a surface the user reads, the button is exactly the
        save-from-slip-up button they were worried about."""
        client = client_factory(today=TODAY)
        client.post(f"/habits/{habit}/pause", json={"day": "2026-09-20", "reason": "sick"})
        r = client.get("/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today")
        assert r.status_code == 200, r.text
        row = next(i for i in r.json()["items"] if i["name"] == "Morning skincare")
        assert row["frozen_days_30d"] == 1
        assert row["paused"] is True


class TestTheReasonIsRecordedNeverFolded:
    def test_the_reason_is_stored(self, conn, habit, client_factory):
        client_factory(today=TODAY).post(
            f"/habits/{habit}/pause", json={"day": "2026-09-20", "reason": "travelling"}
        )
        row = conn.execute("SELECT reason, source FROM habit_pause WHERE habit_id = ?", (habit,)).fetchone()
        assert row["reason"] == "travelling"
        assert row["source"] == "web"

    def test_a_reason_is_optional_and_blank_stores_null(self, conn, habit):
        """⚠️ Deliberately NOT required at the `core` layer. A mandatory
        sentence would only guarantee a sentence, not an honest one — and
        making it mandatory here would break every pre-existing pause
        row, which carries NULL honestly (migration 0025)."""
        pid = add_pause(conn, habit, TODAY, TODAY, TODAY, "   ", source=Source.SCRIPT)
        assert conn.execute("SELECT reason FROM habit_pause WHERE id = ?", (pid,)).fetchone()["reason"] is None

    def test_the_reason_reaches_the_history_route(self, conn, habit, client_factory):
        client = client_factory(today=TODAY)
        client.post(f"/habits/{habit}/pause", json={"day": "2026-09-20", "reason": "travelling"})
        r = client.get(f"/habit/{habit}/pause-history?days=30")
        assert r.status_code == 200, r.text
        # ⚠️ Asserts the fields this test is ABOUT, not the whole
        # envelope. Ticket 117 added `this_month` and `months` and an
        # exact-dict comparison failed for a purely additive change —
        # a test that breaks when nothing it describes has changed costs
        # more than it catches.
        body = r.json()
        assert body["frozen_days"] == 1
        assert body["window_days"] == 30
        assert body["reasons"] == ["travelling"]

    def test_source_has_no_default(self, conn, habit):
        """Ticket 58's convention: a caller that has not thought about
        which surface it is must not write one by omission."""
        with pytest.raises(TypeError, match="source"):
            add_pause(conn, habit, TODAY, TODAY, TODAY)  # type: ignore[call-arg]


class TestTheFreezeStillDoesItsJob:
    def test_it_saves_the_shield_rather_than_spending_it(self, conn, habit, client_factory):
        """⚠️ The reason the button is worth having at all. Without a
        freeze an unmet day burns a shield to protect the streak; with
        one the day is simply not owed."""
        from core.habit_log import period_outcomes_for
        from core.period_outcomes import fold_period_outcomes

        tomorrow = TODAY + timedelta(days=1)
        unfrozen = fold_period_outcomes(period_outcomes_for(conn, habit, tomorrow))
        client_factory(today=TODAY).post(f"/habits/{habit}/pause", json={"day": "2026-09-20"})
        frozen = fold_period_outcomes(period_outcomes_for(conn, habit, tomorrow))

        assert unfrozen.outcomes[-1].value == "failed"
        assert frozen.outcomes[-1].value == "paused"
        assert frozen.shields_held >= unfrozen.shields_held
