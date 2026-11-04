"""A Shield is announced the day after it is earned.

`shields_held` folds CLOSED periods only, so the 10th day's Shield exists
from the moment that day closes -- never on the tick. Rather than store a
"seen" flag (CLAUDE.md forbids consumed-flags), the panel derives
`shield_earned_at`: the streak at which a Shield was earned **if the most
recently closed period earned it**, else null. It shows for exactly that
one period and disappears by itself when the next one closes.
"""
from __future__ import annotations

from datetime import date, timedelta

from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.period_outcomes import RawOutcome, fold_period_outcomes
from core.sources import Source

TODAY = date(2026, 9, 28)
URL = "/widgets/streak-panel?all_areas=true&entity_kind=habit&window=today"
MET, FAILED, PAUSED = RawOutcome.MET, RawOutcome.FAILED, RawOutcome.PAUSED


def test_the_fold_names_a_shield_earned_by_the_last_closed_period():
    assert fold_period_outcomes([MET] * 10).shield_earned_by_last_period == 10
    assert fold_period_outcomes([MET] * 25).shield_earned_by_last_period == 25


def test_the_fold_names_nothing_once_a_later_period_has_closed():
    assert fold_period_outcomes([MET] * 11).shield_earned_by_last_period is None
    # A pause after the milestone is still a later closed period.
    assert fold_period_outcomes([MET] * 10 + [PAUSED]).shield_earned_by_last_period is None
    assert fold_period_outcomes([]).shield_earned_by_last_period is None


def test_a_milestone_reached_at_the_cap_earns_nothing_to_announce():
    # Two Shields from 10 and 25, both still held at 50: no third is earned.
    assert fold_period_outcomes([MET] * 50).shields_held == 2
    assert fold_period_outcomes([MET] * 50).shield_earned_by_last_period is None


def test_a_shield_regained_after_one_was_spent_is_announced():
    # 10 MET earns one; a FAILED spends it; streak holds at 10; 15 more MET
    # reach 25 and earn again.
    raw = [MET] * 10 + [FAILED] + [MET] * 15
    assert fold_period_outcomes(raw).shield_earned_by_last_period == 25


def _daily(conn) -> int:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    return create_habit(
        conn, area, "Walk", ScheduleKind.WEEKDAY_SET, date(2026, 8, 1),
        weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


def test_the_panel_announces_the_shield_on_the_day_after_only(conn, client_factory):
    habit = _daily(conn)
    for back in range(0, 10):  # day 10 is TODAY
        log_completion(conn, habit, TODAY - timedelta(days=back), TODAY, source=Source.SCRIPT)

    on_the_day = client_factory(today=TODAY).get(URL).json()["items"][0]
    assert on_the_day["shield_earned_at"] is None

    next_day = client_factory(today=TODAY + timedelta(days=1)).get(URL).json()["items"][0]
    assert (next_day["shields_held"], next_day["shield_earned_at"]) == (1, 10)

    log_completion(conn, habit, TODAY + timedelta(days=1), TODAY + timedelta(days=1), source=Source.SCRIPT)
    day_after = client_factory(today=TODAY + timedelta(days=2)).get(URL).json()["items"][0]
    assert day_after["shield_earned_at"] is None
