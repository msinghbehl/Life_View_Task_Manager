"""Review-due candidates (Stake's `prevent` tier) and Overdue-Goal
candidates (`exit` tier) -- LVTM-0023, ticket 14 D1/D3/D5.

⚠️ **Review-window arithmetic is reconstructed here, not imported from
`core.goal_reviews`.** That module's own window walk
(`_closed_review_windows`) is a leading-underscore internal computing
only *closed* windows; this phase needs the still-**open** window
containing `today` as well, to decide whether a Review is due right now.
Rather than reach into a phase-3 file's private helper for a *different*
question than it answers, this module rebuilds the same simple
cadence-window arithmetic from the same public primitives
(`goal.created_at`, `goal.review_cadence_days`) that module already
uses -- mirroring `core.economy.habit_units`'s own "reconstruct the grid
from public primitives, never re-derive the outcome logic" convention.
The actual "was a Review logged in this window" question still goes
through `core.goal_reviews.reviews_for`, unchanged.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.goal_extensions import days_until_due, is_overdue, slip_count
from core.goal_reviews import reviews_for
from notifier_ops.goal_verdict import day_label, verdict_for, verdict_sentence
from notifier_ops.stake import Candidate, Tier

REVIEW_KIND = "review"
OVERDUE_GOAL_KIND = "overdue_goal"

_MAX_EXTENSIONS = 3


def _created_date(goal: sqlite3.Row) -> date:
    return date.fromisoformat(str(goal["created_at"])[:10])


def _review_windows_through_today(goal: sqlite3.Row, today: date) -> list[tuple[date, date]]:
    """Every cadence-length window from the Goal's creation through the
    one still open today, oldest first -- the last entry is always the
    currently open window."""
    cadence_days = int(goal["review_cadence_days"])
    windows: list[tuple[date, date]] = []
    cursor = _created_date(goal)
    while True:
        window_end = cursor + timedelta(days=cadence_days - 1)
        windows.append((cursor, window_end))
        if window_end >= today:
            return windows
        cursor = window_end + timedelta(days=1)


def review_candidates(conn: sqlite3.Connection, today: date) -> list[Candidate]:
    """One `Candidate` per Open-ended Goal whose currently open review
    window has not yet had a Review logged in it -- tier `PREVENT`
    (07/14: "prevents a state change -- 2nd miss -> Stalled").

    Ranked (14 D4) by `missed_reviews DESC` (proximity to `Stalled` --
    1 if the *previous* closed window also had no Review, else 0), then
    by due date (the current window's own end, sooner first)."""
    candidates: list[Candidate] = []
    for goal in conn.execute(
        "SELECT * FROM goal_live WHERE kind = 'open_ended' "
        "AND achieved_at IS NULL AND missed_at IS NULL ORDER BY id"
    ).fetchall():
        windows = _review_windows_through_today(goal, today)
        current_start, current_end = windows[-1]

        reviewed_dates = [date.fromisoformat(r["reviewed_on"]) for r in reviews_for(conn, goal["id"])]
        current_has_review = any(current_start <= d <= current_end for d in reviewed_dates)
        if current_has_review:
            continue

        missed_prior = 0
        if len(windows) >= 2:
            prior_start, prior_end = windows[-2]
            prior_has_review = any(prior_start <= d <= prior_end for d in reviewed_dates)
            missed_prior = 0 if prior_has_review else 1

        candidates.append(
            Candidate(
                kind=REVIEW_KIND,
                tier=Tier.PREVENT,
                entity_table="goal",
                entity_id=int(goal["id"]),
                entity_name=str(goal["name"]),
                question_text=(
                    f'Review "{goal["name"]}" -- log progress, set a date, or abandon?'
                ),
                secondary_sort=(missed_prior, -current_end.toordinal()),
                dedupe_kind=REVIEW_KIND,
                dedupe_entity_id=int(goal["id"]),
                dedupe_period_start=current_start.isoformat(),
            )
        )
    return candidates


def _overdue_text(conn: sqlite3.Connection, goal: sqlite3.Row, days_overdue: int, today: date) -> str:
    """States the verdict when the data has one (ticket 163 D1); no verdict
    word is preselected and no button is hidden (LVTM-0011)."""
    verdict = verdict_for(conn, goal, today)
    if verdict is None:
        return f'"{goal["name"]}" is {days_overdue} day(s) overdue -- Achieved, Extend, or Missed?'
    due = day_label(date.fromisoformat(goal["target_date"]))
    return f'"{goal["name"]}" was due {due}. {verdict_sentence(verdict)}\nAchieved, Extend, or Missed?'


def overdue_goal_candidates(conn: sqlite3.Connection, today: date) -> list[Candidate]:
    """One `Candidate` per Dated Goal past its `target_date` and still
    unsettled -- tier `EXIT` (nothing is getting worse; day 40 == day
    4). Ordering reuses 12 D6 verbatim: `slips_exhausted DESC,
    days_overdue DESC` -- so the push and `Today`'s alert zone can never
    name a different worst Goal."""
    candidates: list[Candidate] = []
    for goal in conn.execute(
        "SELECT * FROM goal_live WHERE kind = 'dated' "
        "AND achieved_at IS NULL AND missed_at IS NULL ORDER BY id"
    ).fetchall():
        goal_id = int(goal["id"])
        if not is_overdue(conn, goal_id, today):
            continue

        days_overdue = -days_until_due(conn, goal_id, today)
        slips_exhausted = 1 if slip_count(conn, goal_id) >= _MAX_EXTENSIONS else 0

        candidates.append(
            Candidate(
                kind=OVERDUE_GOAL_KIND,
                tier=Tier.EXIT,
                entity_table="goal",
                entity_id=goal_id,
                entity_name=str(goal["name"]),
                question_text=_overdue_text(conn, goal, days_overdue, today),
                secondary_sort=(slips_exhausted, days_overdue),
                dedupe_kind=OVERDUE_GOAL_KIND,
                dedupe_entity_id=goal_id,
                dedupe_period_start=str(goal["target_date"]),
            )
        )
    return candidates
