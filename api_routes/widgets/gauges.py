"""`RemainingGauge` and `StreakPanel` (ticket 27).

Both ask their scope for *every* live, currently-due Allowance (and, for
`StreakPanel`, every live Habit too) rather than being told a specific id
up front -- "every Allowance in this Area", per the ticket's own words --
which is what makes the Area #7 test meaningful: a brand-new Area with no
Allowances/Habits yet returns a real, empty-but-correct list, never a 404
for "which one did you mean."

⚠️ **`StreakPanel` is one endpoint for both Habits and Allowances**
(`entity_kind` query param) -- both fold over `core.period_outcomes`-shaped
sequences, so one response shape serves either, matching ticket 27's
explicit instruction not to build two near-identical widgets.

⚠️ **A widget never multiplies for a time horizon** (LVTM-0018): the
identical Allowance is reachable as a `RemainingGauge` (always "as of
today" -- a live gauge has no other window that means anything) and,
separately, as a `StreakPanel` at `window=today` (a compact current-state
snapshot: current streak, shields, best streak) or `window=30d` (the last
up to 30 *folded periods*, not a literal 30-calendar-day slice -- an
Allowance's periods may be daily, weekly or monthly, so "30 periods" is
the one definition that means the same thing regardless of period length;
this is a deliberate, documented simplification, not a literal calendar
window). Both windows read the identical fold; nothing here is a second
widget type.

Goal absorption (LVTM-0019, per-surface via `api.goal_absorption`):
an Allowance/Habit linked to a Goal tagged with one of this scope's Areas
is excluded from these standalone lists and rendered instead inside that
Goal's `GoalProgress` block -- but only when `scope.all_areas` is
`False` (an area-scoped surface). An all-Areas request (`Today`) renders
no Goal block anywhere, so nothing is ever excluded there.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from api_routes.as_of import resolve_as_of
from api_routes.deps import get_conn, get_today
from api_routes.empty_state import (
    EmptyReason,
    broken_view_state,
    empty_state,
    list_envelope,
)
from api_routes.goal_absorption import absorbed_entity_ids
from api_routes.scope import BrokenViewError, ScopeError, ScopeParams, resolve_scope
from core.allowances import has_started_by
from core.pause_visibility import (
    pause_cause_on,
    pause_days_in_month,
    pause_days_in_window,
)
from core.habit_streak import (
    current_period,
    current_period_progress,
    live_completion_dates,
)
from core.habit_streak import is_paused_on as habit_is_paused_on
from core.periods import format_day
from core.allowance_log import current_period as allowance_current_period
from core.allowance_log import best_streak as allowance_best_streak
from core.allowance_log import check_breach
from core.allowance_log import current_bound as allowance_current_bound
from core.allowance_log import current_buffer as allowance_current_buffer
from core.allowance_log import current_streak as allowance_current_streak
from core.allowance_log import pace as allowance_pace
from core.allowance_log import period_outcomes_for as allowance_period_outcomes_for
from core.allowance_log import is_paused_on as allowance_is_paused_on
from core.allowance_log import remaining as allowance_remaining
from core.allowance_log import shields_held as allowance_shields_held
from core.habit_log import best_streak as habit_best_streak
from core.habit_log import current_streak as habit_current_streak
from core.habit_log import period_outcomes_for as habit_period_outcomes_for
from core.habit_log import shields_held as habit_shields_held
from core.period_outcomes import fold_period_outcomes
from core.views import Scope

router = APIRouter(prefix="/widgets", tags=["widgets"])

_VALID_WINDOWS = {"today", "30d"}


def _pause_cause_fields(
    conn: sqlite3.Connection, entity_kind: str, entity_id: int, day: date
) -> dict[str, object]:
    """The pause reason, flattened for the widget payload (ticket 119).

    ⚠️ `pause_undoable_here` is the one the UI acts on, and it is
    deliberately computed in `core` rather than left to the client to
    derive from the three flags. A client re-deriving it would be a
    second copy of the rule, and the two would drift — the shape of bug
    this project keeps finding."""
    cause = pause_cause_on(conn, entity_kind, entity_id, day)
    return {
        "pause_id": cause.own_pause_id,
        "pause_day_frozen": cause.day_frozen,
        "pause_rest_day": cause.rest_day,
        "pause_undoable_here": cause.undoable_here,
    }


def _fraction_to_json(value: Fraction | None) -> dict[str, int] | None:
    if value is None:
        return None
    return {"numerator": value.numerator, "denominator": value.denominator}


def _live_rows_in_scope(conn: sqlite3.Connection, table: str, scope: Scope) -> list[sqlite3.Row]:
    if scope.all_areas:
        return conn.execute(f"SELECT * FROM {table} WHERE deleted_at IS NULL").fetchall()
    placeholders = ",".join("?" for _ in scope.area_ids)
    return conn.execute(
        f"SELECT * FROM {table} WHERE deleted_at IS NULL AND area_id IN ({placeholders})",
        tuple(scope.area_ids),
    ).fetchall()


def _resolve_or_broken(
    conn: sqlite3.Connection, params: ScopeParams
) -> tuple[Scope | None, dict[str, Any] | None]:
    try:
        return resolve_scope(conn, params), None
    except BrokenViewError as exc:
        return None, list_envelope([], broken_view_state(str(exc)))
    except ScopeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/remaining-gauge")
def remaining_gauge(
    area_id: list[int] | None = Query(default=None),
    all_areas: bool = Query(default=False),
    view_id: int | None = Query(default=None),
    as_of: str | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    # ⚠️ Ticket 104. `viewing` is the day being REPORTED ON; `today` stays
    # the day real history has reached. Every fold below wants `viewing`
    # -- "what was true at the end of that day" -- and passing `today` to
    # any of them would render a historical day with today's figures,
    # which looks entirely plausible and is wrong.
    viewing = resolve_as_of(as_of, today)
    scope, broken = _resolve_or_broken(conn, ScopeParams(area_id, all_areas, view_id))
    if broken is not None:
        return broken
    assert scope is not None

    absorbed = absorbed_entity_ids(conn, scope)
    all_rows = [
        r
        for r in _live_rows_in_scope(conn, "allowance", scope)
        if r["id"] not in absorbed.allowance_ids
        and (r["archived_from"] is None or r["archived_from"] > viewing.isoformat())
    ]

    # Track which Allowances haven't started (for message in empty state)
    not_started = []
    rows = []
    for r in all_rows:
        # ⚠️ Symmetric with `archived_from` above: an Allowance whose first
        # bound Version starts in the future is not due yet, exactly as an
        # archived one is no longer due. Without this, `remaining` raises
        # out of `resolve_as_of` and 500s the whole widget -- see
        # `core.allowances.has_started_by`.
        if has_started_by(conn, r["id"], viewing):
            rows.append(r)
        else:
            not_started.append(r)

    items = []
    for row in rows:
        breached = check_breach(conn, row["id"], viewing)
        remaining_amount = allowance_remaining(conn, row["id"], viewing)
        items.append(
            {
                "allowance_id": row["id"],
                "name": row["name"],
                "area_id": row["area_id"],
                "direction": row["direction"],
                "period": row["period"],
                "unit": row["unit"],
                "remaining": remaining_amount,
                # The bound *in force right now* -- added alongside
                # `remaining` so a caller can compute a real fill
                # fraction (`remaining / bound`) instead of overloading
                # `pace` for it, which is `None` for every `day` Allowance
                # (`core.allowance_log.pace`'s own docstring).
                "bound": allowance_current_bound(conn, row["id"], viewing),
                # ⚠️ Ticket 69. The daily buffer for what never gets
                # logged -- 0 for every Allowance except the one(s) it is
                # actually set on. Drawn as a band *before* the bound,
                # never folded into `bound` itself: the Cap stays 2500
                # and says so (`VersionManager` below reads `bound`
                # unchanged); `remaining` already has the buffer
                # subtracted (`core.allowance_log.remaining`), so this
                # field exists purely so the UI can draw the band rather
                # than back-compute it from two numbers that have
                # already been combined.
                "buffer": allowance_current_buffer(conn, row["id"], viewing),
                "pace": _fraction_to_json(allowance_pace(conn, row["id"], viewing)),
                "breached": breached,
                # ⚠️ Whether it is OWED today, independent of whether it was
                # met — a paused period that was satisfied anyway still
                # folds to MET (LVTM-0024). The bar says what you did;
                # this says whether it counted (ticket 87).
                "paused": allowance_is_paused_on(conn, row["id"], viewing),
                # ⚠️ Ticket 98 — see the streak panel's twin. A gauge
                # that can be frozen must show how often it has been.
                "frozen_days_30d": pause_days_in_window(
                    conn, "allowance", row["id"], viewing - timedelta(days=29), viewing
                ).days,
                # ⚠️ Ticket 117. The rolling window never RESETS — it just
                # drops days off the back — so "when does this clear?" had
                # no answer. The calendar month answers it, and the
                # history beside it is what keeps a clean slate on the 1st
                # from softening the count ticket 98 put there on purpose.
                "frozen_days_this_month": pause_days_in_month(
                    conn, "allowance", row["id"], viewing.year, viewing.month
                ).days,
                # ⚠️ Ticket 119. WHY it is paused, not just that it is.
                # Three different things pause a period and only one — its
                # own pause — can be undone from this row; offering
                # "unfreeze" while a rest-day rule also covered the day
                # would void the pause, change nothing visible, and look
                # broken.
                **_pause_cause_fields(conn, "allowance", row["id"], viewing),
                # ⚠️ The same boundary a weekly Habit row got in 116. An
                # Allowance week is a FIXED Sunday-start calendar week
                # while a Habit week anchors to its own start day
                # (LVTM-0008); on a Sunday the two are maximally out of
                # phase, and saying so on both is the only way that reads
                # as design rather than as a bug.
                "period_end": allowance_current_period(conn, row["id"], viewing).end.isoformat(),
                "period_resets_on": (
                    allowance_current_period(conn, row["id"], viewing).end + timedelta(days=1)
                ).isoformat(),
                "pinned": bool(row["pinned"]),
            }
        )

    items.sort(key=lambda entry: (not entry["pinned"], not entry["breached"], entry["remaining"]))

    if items:
        return list_envelope(items, None)

    # If we have live Allowances that just haven't started yet, say when they begin
    if not_started:
        from core.allowances import bound_versions_for

        starts = sorted(
            date.fromisoformat(bound_versions_for(conn, a["id"])[0]["effective_from"])
            for a in not_started
        )
        if starts:
            earliest = starts[0]
            # ⚠️ Count only the Allowances that start on the date being
            # named. Counting *all* of them against the earliest date reads
            # "2 Allowances start Mon 7 Sep" when the second starts a week
            # later -- a sentence that is simply false. When the dates
            # differ, name the number scheduled and when the first arrives,
            # which is both true and the more useful thing to know.
            on_earliest = sum(1 for s in starts if s == earliest)
            start_text = format_day(earliest)
            if on_earliest == len(starts):
                # ⚠️ Number and verb must agree, and the verb belongs to the
                # noun. Floated after "start" this rendered
                # "1 Allowance start sMon 7 Sep."
                message = (
                    f"1 Allowance starts {start_text}."
                    if on_earliest == 1
                    else f"{len(starts)} Allowances start {start_text}."
                )
            else:
                message = (
                    f"{len(starts)} Allowances scheduled — "
                    f"the first starts {start_text}."
                )
            return list_envelope(
                [], empty_state(EmptyReason.EMPTY_AND_CORRECT, message)
            )

    # Allowances are configuration, not a queue -- a fresh Area with none
    # yet is neutral, never framed as a "win".
    return list_envelope(
        [], empty_state(EmptyReason.EMPTY_AND_CORRECT, "No Allowances in this scope yet.")
    )


@router.get("/streak-panel")
def streak_panel(
    entity_kind: str = Query(...),
    window: str = Query(default="today"),
    area_id: list[int] | None = Query(default=None),
    all_areas: bool = Query(default=False),
    view_id: int | None = Query(default=None),
    as_of: str | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_conn),
    today: date = Depends(get_today),
) -> dict[str, object]:
    # ⚠️ Ticket 104 — see `remaining_gauge` above. `viewing` is the day
    # reported on; `today` is how far history has run.
    viewing = resolve_as_of(as_of, today)
    if entity_kind not in {"habit", "allowance"}:
        raise HTTPException(status_code=400, detail=f"unknown entity_kind {entity_kind!r}")
    if window not in _VALID_WINDOWS:
        raise HTTPException(status_code=400, detail=f"unknown window {window!r}")

    scope, broken = _resolve_or_broken(conn, ScopeParams(area_id, all_areas, view_id))
    if broken is not None:
        return broken
    assert scope is not None

    absorbed = absorbed_entity_ids(conn, scope)
    if entity_kind == "habit":
        excluded = absorbed.habit_ids
        rows = [r for r in _live_rows_in_scope(conn, "habit", scope) if r["id"] not in excluded]
    else:
        excluded = absorbed.allowance_ids
        # ⚠️ `has_started_by` for the same reason as `RemainingGauge` above:
        # an Allowance that has not begun has no bound to fold a period
        # verdict against, and `period_outcomes_for` raises rather than
        # returning an empty streak. A Habit needs no equivalent guard --
        # its own fold returns an empty period grid for a future start
        # instead of raising, which is why only this branch broke.
        rows = [
            r
            for r in _live_rows_in_scope(conn, "allowance", scope)
            if r["id"] not in excluded and has_started_by(conn, r["id"], viewing)
        ]

    items = []
    for row in rows:
        entity_id = row["id"]
        breached = False if entity_kind == "habit" else check_breach(conn, entity_id, viewing)
        entry: dict[str, object] = {
            "entity_kind": entity_kind,
            "entity_id": entity_id,
            "name": row["name"],
            "area_id": row["area_id"],
            "pinned": bool(row["pinned"]),
            "breached": breached,
            "paused": (
                habit_is_paused_on(conn, entity_id, viewing)
                if entity_kind == "habit"
                else allowance_is_paused_on(conn, entity_id, viewing)
            ),
            # ⚠️ Ticket 98 — the honesty half of the freeze button. A
            # streak protected by freezes must SHOW them: 13 days with 6
            # frozen is not a 13-day streak, and the only thing that makes
            # that legible is the count sitting beside the number it
            # protected. Folded on every read (LVTM-0006), so it cannot
            # drift from the pauses it counts.
            "frozen_days_30d": pause_days_in_window(
                conn, entity_kind, entity_id, viewing - timedelta(days=29), viewing
            ).days,
            # ⚠️ Ticket 117 — see the gauge's twin above.
            "frozen_days_this_month": pause_days_in_month(
                conn, entity_kind, entity_id, viewing.year, viewing.month
            ).days,
            # ⚠️ Ticket 119 — see the gauge's twin above.
            **_pause_cause_fields(conn, entity_kind, entity_id, viewing),
        }
        if window == "today":
            if entity_kind == "habit":
                entry["current_streak"] = habit_current_streak(conn, entity_id, viewing)
                entry["shields_held"] = habit_shields_held(conn, entity_id, viewing)
                entry["best_streak"] = habit_best_streak(conn, entity_id, viewing)
                # Cadence + this period's progress (ticket 48). "streak 0"
                # is true but useless for a 3-per-week Habit you have just
                # done once; `cadence` is also what lets Today group daily
                # and weekly commitments apart.
                cadence, done, required = current_period_progress(conn, entity_id, viewing)
                entry["cadence"] = cadence
                entry["period_done"] = done
                entry["period_required"] = required
                # ⚠️ Ticket 102. "This PERIOD is satisfied" and "I did one
                # TODAY" are different facts, and for a daily Habit they
                # coincide -- which is exactly why the UI got away with
                # deriving the tick from `period_done >= period_required`
                # for so long. For a 3-per-week Habit already at 3/3 that
                # derivation made the tick read as done on a day nothing
                # had been logged, and flipped its click to *untick*, so a
                # fourth gym session could never be recorded at all.
                # Overshoot is legal (`log_completion` refuses only a
                # second completion on the SAME day) and the economy
                # already prices it at `min(actual, target)` -- LVTM-0014's
                # "recorded and displayed but never priced".
                entry["done_today"] = viewing.isoformat() in live_completion_dates(conn, entity_id)
                # ⚠️ Ticket 116. The boundary, not just the progress. An
                # n-per-week Habit's week is anchored to its own
                # start_date (LVTM-0008), so two Habits created on
                # different weekdays reset on different days — and
                # neither matches the Sunday-start week that weekly
                # Allowances and the heatmap use. All deliberate, and
                # none of it was on screen: the row read `4/3` with no
                # hint of when the 3 resets, which is what made a
                # considered difference look like a bug.
                period = current_period(conn, entity_id, viewing)
                if period is not None:
                    entry["period_end"] = period.end.isoformat()
                    entry["period_resets_on"] = (period.end + timedelta(days=1)).isoformat()
            else:
                entry["current_streak"] = allowance_current_streak(conn, entity_id, viewing)
                entry["shields_held"] = allowance_shields_held(conn, entity_id, viewing)
                entry["best_streak"] = allowance_best_streak(conn, entity_id, viewing)
        else:  # "30d" -- last up to 30 folded periods, see module docstring
            raw = (
                # ⚠️ `viewing`, so `window=30d` on a historical day shows
                # the 30 periods ending THERE rather than the 30 ending
                # now -- otherwise the two windows on one page would
                # describe different days.
                habit_period_outcomes_for(conn, entity_id, viewing)
                if entity_kind == "habit"
                else allowance_period_outcomes_for(conn, entity_id, viewing)
            )
            fold = fold_period_outcomes(raw)
            entry["period_outcomes"] = [o.value for o in fold.outcomes[-30:]]
        items.append(entry)

    items.sort(key=lambda e: (not e["pinned"], not e["breached"], e["entity_id"]))

    if items:
        return list_envelope(items, None)
    return list_envelope(
        [],
        empty_state(
            EmptyReason.EMPTY_AND_CORRECT,
            f"No {entity_kind.capitalize()}s in this scope yet.",
        ),
    )
