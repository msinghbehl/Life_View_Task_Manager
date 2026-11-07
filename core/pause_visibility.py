"""How often a commitment was frozen, folded from the pause log (ticket 98).

⚠️ **This module is the honesty mechanism.** A per-commitment freeze
button is only corrosive when pressing it disappears -- a 40-day streak
with 12 freezes in it is visibly not a 40-day streak, and the only thing
that makes that visible is counting them next to the number they
protected.

The alternatives were both worse:

  - **A note as the gate.** Self-reported justification, written by the
    only reader, at the moment of maximum motivation to justify.
    LVTM-0014 already refuses to let a self-reported magnitude price
    anything; a self-reported reason is the same class of input.
  - **A monthly freeze budget**, like shields. A hard cap blocks a
    *legitimate* freeze, and LVTM-0025 is explicit that honest logging
    must never be penalised ("a penalty there means honest late logging
    costs you"). Visibility costs honesty nothing.

⚠️ **Nothing here is stored** (LVTM-0006). This is a fold over
`habit_pause` / `allowance_pause` on every read, so it cannot drift from
the pauses it counts and cannot be gamed by editing a cached number.

⚠️ **Nothing folds over `reason`.** It rides along for display only --
six freezes reading "travelling" is a schedule problem, six reading "too
tired" is a commitment problem, and that distinction is for a human to
draw, never for the economy to price.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

from core.periods import Period

_TABLE = {
    "habit": ("habit_pause", "habit_id"),
    "allowance": ("allowance_pause", "allowance_id"),
}


@dataclass(frozen=True)
class PauseWindow:
    """Frozen days inside one window, with the reasons given.

    `days` counts distinct calendar DAYS, not pause rows -- two pauses
    covering the same day are one frozen day, and one pause covering a
    week is seven. Counting rows would let the same day read as two."""

    days: int
    window_days: int
    reasons: tuple[str, ...]

    @property
    def any_frozen(self) -> bool:
        return self.days > 0


def pause_days_in_window(
    conn: sqlite3.Connection,
    entity_kind: str,
    entity_id: int,
    since: date,
    until: date,
) -> PauseWindow:
    """Distinct days in `[since, until]` covered by a live (non-voided)
    Pause, plus every reason recorded on the pauses that touched them.

    An open-ended pause (`paused_until IS NULL`) is clipped to `until`
    rather than counted as infinite -- it is "still paused", and a window
    can only ever report on days inside itself."""
    if since > until:
        raise ValueError("since must not be after until")
    try:
        table, column = _TABLE[entity_kind]
    except KeyError:
        raise ValueError(
            f"entity_kind must be one of {sorted(_TABLE)}, not {entity_kind!r}"
        ) from None

    rows = conn.execute(
        f"""
        SELECT paused_from, paused_until, reason
        FROM {table}
        WHERE {column} = ? AND voided_at IS NULL
        ORDER BY id
        """,
        (entity_id,),
    ).fetchall()

    frozen: set[date] = set()
    reasons: list[str] = []
    for row in rows:
        start = max(date.fromisoformat(row["paused_from"]), since)
        raw_end = row["paused_until"]
        end = min(date.fromisoformat(raw_end) if raw_end else until, until)
        if start > end:
            continue
        day = start
        while day <= end:
            frozen.add(day)
            day += timedelta(days=1)
        if row["reason"]:
            reasons.append(row["reason"])

    return PauseWindow(
        days=len(frozen),
        window_days=(until - since).days + 1,
        reasons=tuple(reasons),
    )


@dataclass(frozen=True)
class PauseMonth:
    """One calendar month's frozen days, for the trend (ticket 117)."""

    month: str
    """`YYYY-MM`."""

    days: int
    reasons: tuple[str, ...]


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    end = (
        date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    ) - timedelta(days=1)
    return start, end


def pause_days_in_month(
    conn: sqlite3.Connection, entity_kind: str, entity_id: int, year: int, month: int
) -> PauseWindow:
    """Frozen days inside one calendar month.

    ⚠️ A calendar month is **not** the trailing-30-day window
    `pause_days_in_window` computes, and the difference matters at the
    decision moment. A rolling window never resets — it just drops days
    off the back — so "when does this clear?" has no answer. A calendar
    month answers it, at the cost of a clean slate on the 1st: eight
    freezes on 30 September read as zero on 1 October.

    That cost is why `pause_month_history` exists and why the confirm
    step shows last month beside this one (ticket 117). A count that
    resets without the previous bucket in view is the
    save-from-slip-up softening ticket 98 refused."""
    start, end = _month_bounds(year, month)
    return pause_days_in_window(conn, entity_kind, entity_id, start, end)


def pause_month_history(
    conn: sqlite3.Connection, entity_kind: str, entity_id: int, until: date, months: int = 6
) -> list[PauseMonth]:
    """The last `months` calendar months, oldest first, including any
    with zero — a trend with the empty months removed is not a trend, it
    is a list of bad months."""
    if months < 1:
        raise ValueError("months must be at least 1")
    out: list[PauseMonth] = []
    year, month = until.year, until.month
    for _ in range(months):
        window = pause_days_in_month(conn, entity_kind, entity_id, year, month)
        out.append(
            PauseMonth(month=f"{year:04d}-{month:02d}", days=window.days, reasons=window.reasons)
        )
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return list(reversed(out))


@dataclass(frozen=True)
class PauseCause:
    """Why a commitment is not owed on a day, and whether that can be
    undone from its own row (ticket 119).

    ⚠️ Three different things make a period "paused" and they are NOT
    interchangeable:

      - its **own pause** — voidable here, and the only undoable one;
      - a **whole-day freeze** (`day_freeze`, ticket 83) — undone for the
        whole day, not for one commitment;
      - a **rest-day rule** (ticket 103) — a standing weekday rule, undone
        by changing the rule.

    All three are reported, not just the first match. A row that offered
    "unfreeze" while a rest-day rule ALSO covered the day would void the
    pause, leave the row still frozen, and look broken — the control
    would have done exactly what it said and nothing would have changed.
    """

    own_pause_id: int | None
    day_frozen: bool
    rest_day: bool

    @property
    def paused(self) -> bool:
        return self.own_pause_id is not None or self.day_frozen or self.rest_day

    @property
    def undoable_here(self) -> bool:
        """⚠️ Only when its own pause is the SOLE cause. Otherwise voiding
        it changes nothing visible, which is worse than offering no
        control at all (CLAUDE.md: a false success asserts a change that
        never happened)."""
        return self.own_pause_id is not None and not self.day_frozen and not self.rest_day


def pause_cause_on(
    conn: sqlite3.Connection, entity_kind: str, entity_id: int, day: date
) -> PauseCause:
    """Every reason `day` is not owed for this commitment."""
    from core.day_freeze import frozen_days, period_is_frozen
    from core.periods import Period
    from core.rest_days import period_is_rest, rest_weekdays_on

    try:
        table, column = _TABLE[entity_kind]
    except KeyError:
        raise ValueError(
            f"entity_kind must be one of {sorted(_TABLE)}, not {entity_kind!r}"
        ) from None

    row = conn.execute(
        f"""
        SELECT id FROM {table}
        WHERE {column} = ? AND voided_at IS NULL
          AND paused_from <= ?
          AND (paused_until IS NULL OR paused_until >= ?)
        ORDER BY id DESC LIMIT 1
        """,
        (entity_id, day.isoformat(), day.isoformat()),
    ).fetchone()

    return PauseCause(
        own_pause_id=int(row["id"]) if row else None,
        # ⚠️ Ticket 127: a freeze excuses only a period it covers whole,
        # so a weekly item on one frozen day is NOT frozen.
        day_frozen=period_is_frozen(_period_on(conn, entity_kind, entity_id, day), set(frozen_days(conn))),
        # ⚠️ A rest day excuses only a period that IS that day (ticket
        # 103), so the single-day period is the right thing to test.
        rest_day=period_is_rest(Period(start=day, end=day), rest_weekdays_on(conn, day)),
    )


def _period_on(conn: sqlite3.Connection, entity_kind: str, entity_id: int, day: date) -> Period:
    """This commitment's period containing `day`. A Habit with nothing due
    that day (unscheduled, or not yet started) falls back to the day."""
    from core.allowance_log import current_period as allowance_period
    from core.habit_streak import current_period as habit_period

    if entity_kind == "allowance":
        return allowance_period(conn, entity_id, day)
    return habit_period(conn, entity_id, day) or Period(start=day, end=day)
