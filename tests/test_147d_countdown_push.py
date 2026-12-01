"""Ticket 147d -- the Countdown push (LVTM-0037): its window, its one bubble and
its send through `run_nightly_checks`.

The gym Habit is 3 per week anchored on a Monday (2026-10-26), so its weeks run
Monday to Sunday. Amounts are scaled ints (LVTM-0007): 208.9 lb is 2089.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime

import pytest

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.goal_plan import plan_goal
from core.goal_progress import LinkedKind, link_to_goal
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal
from core.goals_edit import edit_goal
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot
from core.units import Unit
from notifier_ops import nightly
from notifier_ops.countdown_push import build_countdown, gain_text
from notifier_ops.messages import Keyboard
from notifier_ops.nightly import run_nightly_checks
from notifier_ops.schedule import COUNTDOWN_END, COUNTDOWN_START, due_countdown
from notifier_ops.sent import record_sent, was_sent

MON, WED, SAT = date(2026, 11, 9), date(2026, 11, 11), date(2026, 11, 14)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _goal(conn: sqlite3.Connection, target: date = date(2026, 12, 7), *, measured: bool = False, on: bool = True) -> int:
    measure = (
        {"unit": Unit.POUNDS, "measure_kind": MeasureKind.LEVEL, "start_value": 2150, "target_value": 2000}
        if measured else {}
    )
    goal_id = create_goal(conn, _area(conn), "Dated goal", GoalKind.DATED, target_date=target, **measure)
    conn.execute("UPDATE goal SET created_at = '2026-10-01T12:00:00.000Z' WHERE id = ?", (goal_id,))
    conn.commit()
    if on:
        edit_goal(conn, goal_id, countdown=True)
    return goal_id


def _gym(conn: sqlite3.Connection, goal_id: int) -> int:
    habit_id = create_habit(conn, _area(conn), "Gym", ScheduleKind.N_PER_WEEK, date(2026, 10, 26), n_per_week=3)
    link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
    return habit_id


def _tick(conn: sqlite3.Connection, habit_id: int, *days: date) -> None:
    for day in days:
        log_completion(conn, habit_id, day, day, source=Source.SCRIPT)


def _eating(conn: sqlite3.Connection, goal_id: int, name: str, direction: Direction, unit: Unit, bound: int) -> int:
    allowance_id = create_allowance(conn, _area(conn), name, direction, AllowancePeriod.DAY, unit, bound, date(2026, 10, 1))
    link_to_goal(conn, goal_id, LinkedKind.ALLOWANCE, allowance_id)
    return allowance_id


def _eat(conn: sqlite3.Connection, allowance_id: int, unit: Unit, amount: int, on: date) -> None:
    create_entry(conn, amount, unit, on, [allowance_id], on, source=Source.SCRIPT)


def _text(conn: sqlite3.Connection, today: date) -> str:
    push = build_countdown(conn, today)
    assert push is not None
    return push.text


# ---------------------------------------------------------------------------
# D2 -- the window
# ---------------------------------------------------------------------------


def test_the_window_is_six_to_seven() -> None:
    assert (COUNTDOWN_START, COUNTDOWN_END) == ((6, 0), (7, 0))


@pytest.mark.parametrize(
    ("hour", "minute", "due"),
    [(5, 59, False), (6, 0, True), (6, 59, True), (7, 0, True), (7, 1, False)],
)
def test_the_window_edges(conn: sqlite3.Connection, hour: int, minute: int, due: bool) -> None:
    _goal(conn)
    assert due_countdown(conn, datetime(2026, 11, 16, hour, minute)) is due


def test_no_switched_on_goal_is_not_due(conn: sqlite3.Connection) -> None:
    _goal(conn, on=False)
    assert due_countdown(conn, datetime(2026, 11, 16, 6, 30)) is False


def test_already_sent_today_is_not_due_but_yesterday_does_not_count(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn)
    record_sent(conn, "countdown", goal_id, "2026-11-15", "2026-11-15T06:05:00")
    assert due_countdown(conn, datetime(2026, 11, 16, 6, 30)) is True
    record_sent(conn, "countdown", goal_id, "2026-11-16", "2026-11-16T06:05:00")
    assert due_countdown(conn, datetime(2026, 11, 16, 6, 30)) is False


# ---------------------------------------------------------------------------
# D3 -- the message
# ---------------------------------------------------------------------------


def test_with_no_goal_there_is_no_push(conn: sqlite3.Connection) -> None:
    _goal(conn, on=False)
    assert build_countdown(conn, WED) is None


def test_the_push_is_one_plain_buzzing_bubble_with_no_keyboard(conn: sqlite3.Connection) -> None:
    _goal(conn)
    push = build_countdown(conn, WED)
    assert push is not None
    assert (push.keyboard, push.disable_notification) == (None, False)
    assert push.kind.value == "countdown"


def test_a_bare_goal_says_two_lines_and_omits_every_absent_one(conn: sqlite3.Connection) -> None:
    _goal(conn)
    assert _text(conn, WED) == "🟢 26 DAYS LEFT · on pace\nDated goal · target Dec 7"


@pytest.mark.parametrize(
    ("today", "ticks", "first"),
    [
        (WED, 0, "🟢 26 DAYS LEFT · on pace"),
        (SAT, 1, "🟠 23 DAYS LEFT · at risk"),
        (SAT, 0, "🔴 23 DAYS LEFT · missed"),
    ],
    ids=["on_pace", "at_risk", "missed"],
)
def test_the_first_line_is_the_levels_emoji_the_days_in_capitals_and_the_word(
    conn: sqlite3.Connection, today: date, ticks: int, first: str
) -> None:
    habit_id = _gym(conn, _goal(conn))
    _tick(conn, habit_id, *[date(2026, 11, 9 + i) for i in range(ticks)])
    assert _text(conn, today).splitlines()[0] == first


def test_one_day_left_and_due_today_read_in_the_singular_and_plainly(conn: sqlite3.Connection) -> None:
    _goal(conn, date(2026, 11, 12))
    assert _text(conn, WED).splitlines()[0] == "🟢 1 DAY LEFT · on pace"
    assert _text(conn, date(2026, 11, 12)).splitlines()[0] == "🟢 DUE TODAY · on pace"


def test_a_checkpoint_names_its_month_and_date(conn: sqlite3.Connection) -> None:
    goal_id = create_goal(conn, _area(conn), "Outcome goal", GoalKind.OPEN_ENDED)
    plan_goal(
        conn, goal_id, today=date(2026, 12, 1), target_date=date(2027, 4, 30), start_value=2150,
        target_value=1850, weight_targets=[2090, 2030, 1970, 1910, 1850],
    )
    edit_goal(conn, goal_id, countdown=True)
    lines = _text(conn, date(2026, 12, 10)).splitlines()
    assert lines[1] == "Outcome goal · December checkpoint, Dec 31"
    assert lines[0].startswith("🟠 21 DAYS LEFT") or lines[0].startswith("🟢 21 DAYS LEFT")


def test_the_weight_line_is_current_to_target_and_how_far_off_the_line(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, measured=True)
    add_reading(conn, goal_id, 2089, WED, WED, source=Source.WEB)
    lines = _text(conn, WED).splitlines()
    # The line runs Oct 1 (215.0) to Dec 7 (200.0): about 205.8 on Nov 11, so behind.
    assert lines[3].startswith("Weight 208.9 (week so far) → 200.0 lb · ")
    assert lines[3].endswith("behind the line")
    assert lines[0].startswith("🟠")


def test_a_completed_weeks_mean_is_labelled_a_week_average(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, measured=True)
    add_reading(conn, goal_id, 2100, date(2026, 11, 3), date(2026, 11, 3), source=Source.WEB)
    add_reading(conn, goal_id, 2080, date(2026, 11, 5), date(2026, 11, 5), source=Source.WEB)
    add_reading(conn, goal_id, 1990, WED, WED, source=Source.WEB)
    assert _text(conn, WED).splitlines()[3].startswith("Weight 209.0 (week avg) → 200.0 lb · ")


def test_a_weight_below_the_line_says_ahead(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, measured=True)
    add_reading(conn, goal_id, 2050, WED, WED, source=Source.WEB)
    assert "lb ahead of the line" in _text(conn, WED).splitlines()[3]
    assert _text(conn, WED).splitlines()[0].startswith("🟢")


def test_a_weekly_habit_says_done_left_and_days_to_do_it(conn: sqlite3.Connection) -> None:
    habit_id = _gym(conn, _goal(conn))
    _tick(conn, habit_id, MON, date(2026, 11, 10))
    assert "Gym 2 of 3 this week · 1 left, 5 days to do it" in _text(conn, WED).splitlines()


def test_a_finished_week_and_a_lost_week_read_as_such(conn: sqlite3.Connection) -> None:
    habit_id = _gym(conn, _goal(conn))
    _tick(conn, habit_id, MON, date(2026, 11, 10), WED)
    assert "Gym 3 of 3 this week · done" in _text(conn, WED).splitlines()
    other = create_habit(conn, _area(conn), "Swim", ScheduleKind.N_PER_WEEK, date(2026, 10, 26), n_per_week=3)
    link_to_goal(conn, _goal_id(conn), LinkedKind.HABIT, other)
    assert "Swim 0 of 3 this week · can no longer be met" in _text(conn, SAT).splitlines()


def _goal_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM goal").fetchone()[0]


@pytest.mark.parametrize(("ticked", "words"), [(False, "not yet today"), (True, "done today")])
def test_a_daily_habit_reads_done_or_not_yet_never_slack(conn: sqlite3.Connection, ticked: bool, words: str) -> None:
    goal_id = _goal(conn)
    habit_id = create_habit(
        conn, _area(conn), "Vitamins", ScheduleKind.WEEKDAY_SET, date(2026, 10, 26), weekdays=frozenset(range(7))
    )
    link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
    if ticked:
        _tick(conn, habit_id, WED)
    text = _text(conn, WED)
    assert f"Vitamins {words}" in text.splitlines()
    assert "left" not in text.splitlines()[3] and "spare" not in text
    assert text.splitlines()[0].startswith("🟢")


def _exercise(conn: sqlite3.Connection, slug: str) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, 'barbell', 'beginner', '[]', '[]')",
        (slug, slug.title()),
    )
    conn.commit()
    return cursor.lastrowid


def _lift_session(conn: sqlite3.Connection, program_id: int, on: date, exercise_id: int) -> None:
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    for exercise in session_detail(conn, session_id)["exercises"]:
        prescribed = exercise["prescribed_set"]
        if prescribed["exercise_id"] == exercise_id:
            log_set(conn, session_id, prescribed["id"], 10, 1000, source=Source.SCRIPT)
    finish_session(conn, session_id, today=on)


def _program(conn: sqlite3.Connection, habit_id: int, *slugs: str) -> tuple[int, list[int]]:
    ids = [_exercise(conn, slug) for slug in slugs]
    program_id = create_program(conn, _area(conn), "Program", today=date(2020, 1, 1), habit_id=habit_id)
    card_id = create_card(conn, program_id, "Card A")
    for i, exercise_id in enumerate(ids, start=1):
        create_slot(conn, card_id, exercise_id, i, 8, 10, 0)
    return program_id, ids


def _five_lifts(conn: sqlite3.Connection, habit_id: int) -> list[str]:
    """Each first logged Oct 28 to Nov 1, so 147a makes each due 14 days on."""
    slugs = ["squat", "bench", "row", "press", "curl"]
    program_id, ids = _program(conn, habit_id, *slugs)
    days = [date(2026, 10, 28), date(2026, 10, 29), date(2026, 10, 30), date(2026, 10, 31), date(2026, 11, 1)]
    for day, exercise_id in zip(days, ids):
        _lift_session(conn, program_id, day, exercise_id)
    return [slug.title() for slug in slugs]


def test_gains_due_lists_every_lift_never_truncated(conn: sqlite3.Connection) -> None:
    habit_id = _gym(conn, _goal(conn))
    names = _five_lifts(conn, habit_id)
    line = next(ln for ln in _text(conn, MON).splitlines() if ln.startswith("Gains due: "))
    assert all(name in line for name in names)
    assert line.count(" · ") == 4
    assert "Squat by Nov 11 (" in line and "Curl by Nov 15 (" in line


def test_a_missed_lift_says_missed_and_misses_the_countdown(conn: sqlite3.Connection) -> None:
    habit_id = _gym(conn, _goal(conn))
    _five_lifts(conn, habit_id)
    text = _text(conn, date(2026, 11, 13))
    line = next(ln for ln in text.splitlines() if ln.startswith("Gains due: "))
    assert "Squat missed" in line
    assert text.splitlines()[0].startswith("🔴")


def test_no_lift_due_omits_the_line(conn: sqlite3.Connection) -> None:
    habit_id = _gym(conn, _goal(conn))
    _program(conn, habit_id, "squat")
    assert all(not line.startswith("Gains due") for line in _text(conn, MON).splitlines())


@pytest.mark.parametrize(
    ("kind", "pair", "text"),
    [
        ("weighted", (2200, 14), "220 × 14"),
        ("weighted", (1025, 8), "102.5 × 8"),
        ("bodyweight", (0, 5), "bodyweight × 5"),
        ("timed", (0, 45), "45 s"),
    ],
)
def test_a_next_gain_reads_as_numbers(kind: str, pair: tuple[int, int], text: str) -> None:
    assert gain_text(kind, pair) == text


def _yesterday(conn: sqlite3.Connection, goal_id: int) -> tuple[int, int]:
    calories = _eating(conn, goal_id, "Calories", Direction.CAP, Unit.CALORIES, 2200)
    protein = _eating(conn, goal_id, "Protein", Direction.FLOOR, Unit.GRAMS, 150)
    return calories, protein


def test_eating_says_yesterdays_verdict_with_figures_per_allowance(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn)
    calories, protein = _yesterday(conn, goal_id)
    _eat(conn, calories, Unit.CALORIES, 1980, date(2026, 11, 10))
    _eat(conn, protein, Unit.GRAMS, 120, date(2026, 11, 10))
    assert "Eating yesterday: Calories ✓ 1,980 of 2,200 cal · Protein 🔴 short, 120 of 150 g" in _text(conn, WED).splitlines()


def test_a_breach_is_red_on_its_line_and_never_moves_the_first_line(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn)
    calories, protein = _yesterday(conn, goal_id)
    _eat(conn, calories, Unit.CALORIES, 2500, date(2026, 11, 10))
    _eat(conn, protein, Unit.GRAMS, 160, date(2026, 11, 10))
    text = _text(conn, WED)
    assert "Eating yesterday: Calories 🔴 over, 2,500 of 2,200 cal · Protein ✓ 160 of 150 g" in text.splitlines()
    assert text.splitlines()[0] == "🟢 26 DAYS LEFT · on pace"


def test_an_allowance_with_no_closed_verdict_is_left_off_the_eating_line(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn)
    weekly = create_allowance(conn, _area(conn), "Treats", Direction.CAP, AllowancePeriod.WEEK, Unit.USD, 5000, date(2026, 10, 1))
    link_to_goal(conn, goal_id, LinkedKind.ALLOWANCE, weekly)
    assert all(not ln.startswith("Eating") for ln in _text(conn, WED).splitlines())


def test_money_reads_through_the_unit_formatter(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn)
    treats = _eating(conn, goal_id, "Treats", Direction.CAP, Unit.USD, 125050)
    _eat(conn, treats, Unit.USD, 98765, date(2026, 11, 10))
    assert "Eating yesterday: Treats ✓ $987.65 of $1,250.50" in _text(conn, WED).splitlines()


# ---------------------------------------------------------------------------
# D4 -- sending
# ---------------------------------------------------------------------------


@dataclass
class FakeSender:
    sent: list[tuple[str, Keyboard | None, bool]] = field(default_factory=list)

    def send(self, text: str, *, keyboard: Keyboard | None, silent: bool) -> None:
        self.sent.append((text, keyboard, silent))


def _model(prompt: str) -> str:
    return "A short note."


def _countdowns(conn: sqlite3.Connection) -> list[tuple[int, str]]:
    return [
        (r["entity_id"], r["period_start"])
        for r in conn.execute("SELECT entity_id, period_start FROM notifications_sent WHERE kind = 'countdown'")
    ]


def test_it_sends_once_at_half_past_six_and_records_the_goal_and_day(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn)
    sender = FakeSender()
    result = run_nightly_checks(conn, datetime(2026, 11, 16, 6, 30), sender, _model)
    assert result.countdown_sent is True
    assert [(k, s) for _, k, s in sender.sent] == [(None, False)]
    assert sender.sent[0][0].splitlines()[0].startswith("🟢 21 DAYS LEFT")
    assert _countdowns(conn) == [(goal_id, "2026-11-16")]
    assert was_sent(conn, "countdown", goal_id, "2026-11-16")


def test_a_second_tick_at_twenty_to_seven_sends_nothing(conn: sqlite3.Connection) -> None:
    _goal(conn)
    sender = FakeSender()
    run_nightly_checks(conn, datetime(2026, 11, 16, 6, 30), sender, _model)
    again = run_nightly_checks(conn, datetime(2026, 11, 16, 6, 40), sender, _model)
    assert again.countdown_sent is False
    assert len(sender.sent) == 1


def test_a_missed_window_is_silent_and_replays_nothing(conn: sqlite3.Connection) -> None:
    _goal(conn)
    sender = FakeSender()
    result = run_nightly_checks(conn, datetime(2026, 11, 16, 7, 1), sender, _model)
    assert (result.countdown_sent, sender.sent) == (False, [])


def test_the_checkin_still_sends_at_half_past_eight_after_the_countdown(conn: sqlite3.Connection) -> None:
    create_goal(conn, _area(conn), "Overdue goal", GoalKind.DATED, target_date=date(2026, 7, 1))
    goal_id = _goal(conn)
    sender = FakeSender()
    run_nightly_checks(conn, datetime(2026, 11, 16, 6, 30), sender, _model)
    late = run_nightly_checks(conn, datetime(2026, 11, 16, 8, 30), sender, _model)
    assert (late.countdown_sent, late.checkin_sent) == (False, True)
    assert len(sender.sent) > 1 and "DAYS LEFT" in sender.sent[0][0]
    assert all("DAYS LEFT" not in text for text, _, _ in sender.sent[1:])
    assert _countdowns(conn) == [(goal_id, "2026-11-16")]


def test_a_send_that_fails_records_nothing(conn: sqlite3.Connection) -> None:
    _goal(conn)

    class Broken:
        def send(self, text: str, *, keyboard: Keyboard | None, silent: bool) -> None:
            raise RuntimeError("telegram is down")

    with pytest.raises(RuntimeError):
        run_nightly_checks(conn, datetime(2026, 11, 16, 6, 30), Broken(), _model)
    assert _countdowns(conn) == []


def test_a_build_that_says_nothing_sends_and_records_nothing(conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    _goal(conn)
    calls: list[date] = []

    def spy(conn: sqlite3.Connection, today: date) -> None:
        calls.append(today)
        return None

    # Patched where the function is CALLED from: `nightly` imported the name.
    monkeypatch.setattr(nightly, "build_countdown", spy)
    sender = FakeSender()
    result = run_nightly_checks(conn, datetime(2026, 11, 16, 6, 30), sender, _model)
    assert (calls, result.countdown_sent, sender.sent, _countdowns(conn)) == ([date(2026, 11, 16)], False, [], [])


def test_outside_the_window_the_builder_is_never_asked(conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    _goal(conn)
    calls: list[date] = []
    monkeypatch.setattr(nightly, "build_countdown", lambda c, today: calls.append(today))
    run_nightly_checks(conn, datetime(2026, 11, 16, 12, 0), FakeSender(), _model)
    assert calls == []
