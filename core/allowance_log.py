"""Allowance Pauses and the read-side folds: `Remaining`, `Pace`,
`Breach`, streak/shields (ticket 24).

Split out of `core.allowances` purely to keep each file under this
project's ~300-line convention. Nothing here stores `Remaining`, `Pace`,
a streak or a shield count (LVTM-0006); every read folds over the Entry
log, the bound Versions and the pause intervals fresh. The single stored
exception, `allowance.best_streak` (LVTM-0027), is moved only by
`_advance_best_streak` (ordinary progress and Backfill: `max(stored,
fold)`, held-never-lowered) and `_apply_correction_best_streak` (a pure
re-fold, may fall -- called from `core.allowances.correct_bound`,
LVTM-0025).

⚠️ **Coaching-note regeneration (ticket 30), no xp_high_water hook.**
`add_pause`/`void_pause` call `core.repair_hooks.on_pause_change`, which
queues a regeneration but deliberately never touches xp_high_water:
`core.economy_allowance_units.fold_allowance_economy` `continue`s on a
PAUSED period before it ever builds an earned `PricedEvent`, so pausing
(or un-pausing) can never move `_all_time_positive_xp`.

⚠️ **The buffer (ticket 69) is read in exactly two places here.**
`remaining`/`current_buffer` read it unblended ("in force right now",
mirroring `current_bound`); `period_outcomes_for`'s `met` test reads it
blended across the window a change spans, exactly like the bound itself
(LVTM-0024). Every other fold (streaks, shields, Pace) derives from one
of those two, never re-reading the buffer directly.

⚠️ No wall-clock calls anywhere in this module -- every function that
needs "today" takes it as an explicit `today`/`as_of_date` parameter.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from core.allowance_buffer import buffer_version_pairs, resolve_buffer_as_of
from core.week_start import is_clipped, week_period_for
from core.allowances import (
    AllowancePeriod,
    Direction,
    bound_versions_for,
    get_allowance_or_raise,
    get_live_allowance_or_raise,
)
from core.period_outcomes import RawOutcome, fold_period_outcomes
from core.periods import (
    Period,
    calendar_day_period,
    calendar_month_period,
    calendar_week_period,
)
from core.sources import Source
from core.repair_hooks import on_pause_change
from core.day_freeze import frozen_day_intervals
from core.rest_days import period_is_rest, rest_weekdays_on
from core.versions import any_pause_covers, blended_value_for_period

# ---------------------------------------------------------------------------
# Pauses
# ---------------------------------------------------------------------------


def add_pause(
    conn: sqlite3.Connection,
    allowance_id: int,
    paused_from: date,
    paused_until: date | None,
    today: date,
    reason: str | None = None,
    *,
    source: Source,
) -> int:
    """Append a Pause interval -- never a column, so a second holiday
    never erases the first. `paused_until is None` pauses indefinitely.

    ⚠️ See `core.habit_log.add_pause` for why `reason` is recorded but
    never folded, and why `source` is keyword-only with no default."""
    get_live_allowance_or_raise(conn, allowance_id)
    if paused_until is not None and paused_until < paused_from:
        raise ValueError("paused_until must not precede paused_from")

    cursor = conn.execute(
        "INSERT INTO allowance_pause (allowance_id, paused_from, paused_until, reason, source) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            allowance_id,
            paused_from.isoformat(),
            paused_until.isoformat() if paused_until else None,
            reason.strip() if reason and reason.strip() else None,
            source.value,
        ),
    )
    pause_id = cursor.lastrowid
    if pause_id is None:
        raise RuntimeError("INSERT into allowance_pause did not produce a row id")
    conn.commit()

    _advance_best_streak(conn, allowance_id, today)
    on_pause_change(
        conn, today, paused_from, (paused_until + timedelta(days=1)) if paused_until else today
    )
    return pause_id


def void_pause(conn: sqlite3.Connection, allowance_id: int, pause_id: int, today: date) -> None:
    """Void a Pause interval -- never hard-deleted.

    Routed through the Correction path, not `_advance_best_streak`: see
    `core.habit_log.void_completion`'s docstring for the general
    argument. Voiding a Pause asserts the interval should never have
    covered these periods at all, which can turn a previously `paused`
    period into `failed` and must be allowed to lower `best_streak`."""
    row = conn.execute(
        "SELECT * FROM allowance_pause WHERE id = ? AND allowance_id = ?",
        (pause_id, allowance_id),
    ).fetchone()
    if row is None:
        raise ValueError(f"pause id={pause_id} not found for allowance {allowance_id}")
    if row["voided_at"] is not None:
        raise ValueError(f"pause id={pause_id} is already voided")

    conn.execute(
        "UPDATE allowance_pause SET voided_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
        "WHERE id = ?",
        (pause_id,),
    )
    conn.commit()
    _apply_correction_best_streak(conn, allowance_id, today)

    paused_from = date.fromisoformat(row["paused_from"])
    paused_until = date.fromisoformat(row["paused_until"]) if row["paused_until"] else None
    on_pause_change(
        conn, today, paused_from, (paused_until + timedelta(days=1)) if paused_until else today
    )


def _live_pauses(conn: sqlite3.Connection, allowance_id: int) -> list[tuple[date, date | None]]:
    """Every live pause interval covering this entity -- its own pauses,
    plus every frozen day (ticket 83).

    ⚠️ A day freeze is folded in HERE, at the one place pauses are
    loaded, rather than taught to every consumer. A frozen day *is* a
    one-day pause covering everything, so the streak fold, the economy
    fold and the heatmap's six Mark states all inherit it unchanged, and
    `core.versions.any_pause_covers` -- the single interval-overlap test
    both entity kinds already share -- did not need touching at all.
    """
    rows = conn.execute(
        "SELECT paused_from, paused_until FROM allowance_pause "
        "WHERE allowance_id = ? AND voided_at IS NULL",
        (allowance_id,),
    ).fetchall()
    own = [
        (
            date.fromisoformat(r["paused_from"]),
            date.fromisoformat(r["paused_until"]) if r["paused_until"] else None,
        )
        for r in rows
    ]
    return own + frozen_day_intervals(conn)


# ---------------------------------------------------------------------------
# Period helpers
# ---------------------------------------------------------------------------


def _period_for(conn: sqlite3.Connection, allowance: sqlite3.Row, d: date) -> Period:
    """⚠️ Takes `conn` since ticket 122: the WEEK boundary is versioned
    (`core.week_start`), so it can no longer be computed from the date
    alone."""
    kind = AllowancePeriod(allowance["period"])
    if kind is AllowancePeriod.DAY:
        return calendar_day_period(d)
    if kind is AllowancePeriod.WEEK:
        return week_period_for(conn, d)
    return calendar_month_period(d)


def current_period(conn: sqlite3.Connection, allowance_id: int, day: date) -> Period:
    """The period `day` falls in for this Allowance.

    ⚠️ Ticket 117. Public so the gauge can show **when it resets**, the
    same way a weekly Habit row now does (116). The two genuinely differ
    — an Allowance week is a fixed Sunday-start calendar week while an
    n-per-week Habit anchors to its own start day (LVTM-0008) — and on a
    Sunday they are maximally out of phase: the Habit week is closing
    while the Allowance week has just opened. That is correct and it was
    invisible, which is what made it read as a bug.

    ⚠️ Delegates to `_period_for`, the existing single statement of the
    rule, rather than restating it."""
    return _period_for(conn, get_allowance_or_raise(conn, allowance_id), day)


def is_paused_on(conn: sqlite3.Connection, allowance_id: int, day: date) -> bool:
    """Whether the period containing `day` is covered by a pause — this
    Allowance's own, or a whole-day freeze (ticket 87).

    ⚠️ Asks about the **period**, not the day, because that is what the
    fold asks. A one-day pause inside a *weekly* Allowance pauses the
    whole week (`any_pause_covers` tests overlap), so reporting "paused
    today" for the day alone would describe a different rule from the one
    actually applied.

    ⚠️ Says nothing about whether the thing was *met*. A paused period
    that was satisfied anyway still folds to MET (LVTM-0024, "met wins
    over paused") — the two facts are independent, and the UI shows both:
    the bar says what you did, this says whether it was owed.
    """
    allowance = get_allowance_or_raise(conn, allowance_id)
    period = _period_for(conn, allowance, day)
    # ⚠️ Ticket 103 — see `core.habit_streak.is_paused_on` for why this
    # is ORed in here rather than added to the pause intervals.
    if period_is_rest(period, rest_weekdays_on(conn, period.start)):
        return True
    return any_pause_covers(period, _live_pauses(conn, allowance_id))


def _consumed_in_period(conn: sqlite3.Connection, allowance_id: int, period: Period) -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(e.amount), 0) AS total FROM entry e "
        "JOIN entry_allowance ea ON ea.entry_id = e.id "
        "WHERE ea.allowance_id = ? AND e.voided_at IS NULL "
        "AND e.occurred_on >= ? AND e.occurred_on <= ?",
        (allowance_id, period.start.isoformat(), period.end.isoformat()),
    ).fetchone()
    return int(row["total"])


def current_bound(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> int:
    """The bound *in force right now* (not blended -- the blend only
    ever judges a *closed* period's verdict). Public so callers building
    a fill-fraction display (`remaining / bound`) have a real
    denominator instead of guessing one -- see `api_routes.widgets.gauges`."""
    from core.versions import resolve_as_of

    versions = bound_versions_for(conn, allowance_id)
    return int(resolve_as_of(versions, as_of_date)["amount"])


def current_buffer(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> int:
    """The buffer *in force right now* (not blended -- mirrors
    `current_bound`). 0 for an Allowance with no buffer Version ever
    (ticket 69) -- unlike `current_bound`, this never raises, since a
    bound always has a real first Version and a buffer usually does
    not."""
    return resolve_buffer_as_of(conn, allowance_id, as_of_date)


# ---------------------------------------------------------------------------
# Remaining, Pace, Breach -- the live gauges
# ---------------------------------------------------------------------------


def remaining(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> int:
    """`bound - consumed - buffer` for the current, still-open period,
    using the bound/buffer *in force right now* (not blended -- the
    blend only judges a *closed* period). Reads correctly for both
    directions: negative-and-still-counting once a Cap is breached, and
    "still needed" for a Floor.

    ⚠️ Ticket 69: `buffer` is 0 for every Allowance that has never had
    one established, so this is byte-identical to the pre-ticket
    `bound - consumed` except where a buffer is actually set. A 2500 Cap
    with 2180 logged and a 150 buffer reads 170 here, not 320 -- the
    buffer counts toward the verdict rather than merely decorating the
    gauge (ticket 69 Q1)."""
    allowance = get_allowance_or_raise(conn, allowance_id)
    period = _period_for(conn, allowance, as_of_date)
    bound = current_bound(conn, allowance_id, as_of_date)
    consumed = _consumed_in_period(conn, allowance_id, period)
    buffer = current_buffer(conn, allowance_id, as_of_date)
    return bound - consumed - buffer


def pace(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> Fraction | None:
    """`Remaining / days left in the period` -- absent for a `day`
    Allowance, where elapsed hours are noise (CONTEXT.md "Pace").
    Returned as an exact `Fraction`, never a `float`; purely
    informational and never read by `check_breach` or
    `period_outcomes_for`."""
    allowance = get_allowance_or_raise(conn, allowance_id)
    if AllowancePeriod(allowance["period"]) is AllowancePeriod.DAY:
        return None
    period = _period_for(conn, allowance, as_of_date)
    days_left = (period.end - as_of_date).days + 1
    return Fraction(remaining(conn, allowance_id, as_of_date), days_left)


def check_breach(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> bool:
    """Whether the current, still-open period has crossed a Cap. A
    Floor never breaches mid-period -- it can only settle at close,
    since you can always still contribute more (CONTEXT.md "Floor")."""
    allowance = get_allowance_or_raise(conn, allowance_id)
    if Direction(allowance["direction"]) is not Direction.CAP:
        return False
    return remaining(conn, allowance_id, as_of_date) < 0


# ---------------------------------------------------------------------------
# Read-side folds
# ---------------------------------------------------------------------------


def period_outcomes_for(
    conn: sqlite3.Connection, allowance_id: int, as_of_date: date
) -> list[RawOutcome]:
    """Every **closed** period's raw outcome, oldest first, up to (but
    never including) `as_of_date`'s own still-open period.

    A period spanning a bound change is judged against the day-weighted
    blend (`core.versions.blended_value_for_period`), so it yields
    exactly one verdict (LVTM-0024). A period starting on or after
    `archived_from` is not due at all and is skipped entirely, mirroring
    a Habit's non-scheduled day.

    ⚠️ **Deliberate, flagged interpretation for a weekly/monthly
    Allowance created mid-period.** Allowances stay calendar-aligned
    (LVTM-0008), so the *period itself* is genuinely the full calendar
    week/month containing `creation_date` -- unlike a Habit's anchored
    week, there is no reconciliation reason to shrink it. But the bound
    and consumed amount judged against it are restricted to the window
    `[max(period.start, creation_date), period.end]`: no bound Version
    is in force before `creation_date` and no Entry could reference the
    Allowance before it existed, so asking `resolve_as_of` about an
    earlier date would raise. This judges the partial first period
    against the *full* bound over its *shortened* span, never a smaller
    prorated bound -- the spec is silent on proration, and inventing one
    would be guessing. A period created exactly on a boundary trims to
    nothing and behaves exactly as before.

    ⚠️ **Ticket 69: the verdict reads the buffer too.** `met` is
    `consumed + buffer <= bound` for a `cap` (refused outright for a
    `floor`, `core.allowance_buffer._refuse_floor`), blended across the
    identical window the bound is blended across -- an Allowance with no
    buffer Version yields `buffer == 0` for every period
    (`buffer_version_pairs`' synthetic baseline), so this is
    byte-identical to the pre-ticket formula except where a buffer is
    actually set."""
    allowance = get_allowance_or_raise(conn, allowance_id)
    direction = Direction(allowance["direction"])
    bound_versions = bound_versions_for(conn, allowance_id)
    version_pairs = [
        (date.fromisoformat(v["effective_from"]), int(v["amount"])) for v in bound_versions
    ]
    buffer_pairs = buffer_version_pairs(conn, allowance_id)
    creation_date = min(effective_from for effective_from, _ in version_pairs)
    archived_from = (
        date.fromisoformat(allowance["archived_from"]) if allowance["archived_from"] else None
    )
    pauses = _live_pauses(conn, allowance_id)

    outcomes: list[RawOutcome] = []
    period = _period_for(conn, allowance, creation_date)
    while period.end < as_of_date:
        if archived_from is not None and period.start >= archived_from:
            break

        # ⚠️ Ticket 122. A period CLIPPED by a week-start change is not a
        # week and must not be judged as one. Freezing it does not help:
        # LVTM-0024's "met wins over paused" means a Cap with nothing
        # logged closes MET regardless, so a one-day remnant would book
        # a free week and inflate the streak. The honest answer is no
        # verdict at all -- those days belong to no judgeable period.
        if is_clipped(allowance, period):
            period = _period_for(conn, allowance, period.end + timedelta(days=1))
            continue

        # Trims only the first period, when the Allowance was created
        # mid-period -- every later period already starts at or after
        # `creation_date` by construction, so this is a no-op for them.
        window_start = max(period.start, creation_date)
        window = period if window_start == period.start else Period(start=window_start, end=period.end)

        bound = blended_value_for_period(version_pairs, window)
        buffer = blended_value_for_period(buffer_pairs, window)
        consumed = _consumed_in_period(conn, allowance_id, window)
        met = (
            consumed + buffer <= bound if direction is Direction.CAP else consumed >= bound
        )

        if met:
            outcomes.append(RawOutcome.MET)
        elif any_pause_covers(period, pauses):
            outcomes.append(RawOutcome.PAUSED)
        elif period_is_rest(period, rest_weekdays_on(conn, period.start)):
            # ⚠️ Ticket 103. Excuses a DAY-period Allowance (Calories,
            # Fruit portions) on a rest day, and deliberately not a
            # week/month one -- every week contains a Saturday, so a
            # standing rule would otherwise excuse them all forever.
            outcomes.append(RawOutcome.PAUSED)
        else:
            outcomes.append(RawOutcome.FAILED)

        period = _period_for(conn, allowance, period.end + timedelta(days=1))

    return outcomes


def current_streak(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> int:
    raw = period_outcomes_for(conn, allowance_id, as_of_date)
    return fold_period_outcomes(raw).current_streak


def shields_held(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> int:
    raw = period_outcomes_for(conn, allowance_id, as_of_date)
    return fold_period_outcomes(raw).shields_held


def best_streak(conn: sqlite3.Connection, allowance_id: int, today: date) -> int:
    """The Allowance's *live* high-water mark (LVTM-0006's/LVTM-0027's
    stored exception) -- self-healing against the fold, never trusting
    the stored column alone.

    Answers exactly one question: "the best streak ever reached,
    evaluated live, right now." `today` MUST be the caller's actual
    current date, matching the convention `log_completion`/
    `create_entry`/`supersede_bound` already use -- never an arbitrary
    past query horizon. `max(stored, folded-as-of(today))` self-heals
    two cache gaps (a Cap earning `met` purely by absence of Entries;
    a same-day write that can't see its own period close yet) -- but
    only for the *live* case: a genuinely past `today` would wrongly
    return today's stored peak even though far fewer periods had
    closed by then, so no "as of a past date" mode is supported here.

    For a real historical best-streak-as-of-a-past-date (nothing here
    needs one), call `period_outcomes_for` at that date and fold it
    yourself with `core.period_outcomes.fold_period_outcomes` -- that
    reads only the log as it stood then, with no live cache."""
    allowance = get_allowance_or_raise(conn, allowance_id)
    return max(int(allowance["best_streak"]), _folded_best(conn, allowance_id, today))


def _folded_best(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> int:
    raw = period_outcomes_for(conn, allowance_id, as_of_date)
    return fold_period_outcomes(raw).best_streak


def _advance_best_streak(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> None:
    """`max(stored, fold)` -- ordinary forward progress and a Backfill
    both use this path: `best_streak` may rise, never falls."""
    allowance = get_allowance_or_raise(conn, allowance_id)
    fresh = _folded_best(conn, allowance_id, as_of_date)
    new_best = max(int(allowance["best_streak"]), fresh)
    if new_best != allowance["best_streak"]:
        conn.execute("UPDATE allowance SET best_streak = ? WHERE id = ?", (new_best, allowance_id))
        conn.commit()


def _apply_correction_best_streak(conn: sqlite3.Connection, allowance_id: int, as_of_date: date) -> None:
    """The pure re-fold `core.allowances.correct_bound` uses --
    `best_streak` is overwritten outright and may FALL."""
    fresh = _folded_best(conn, allowance_id, as_of_date)
    conn.execute("UPDATE allowance SET best_streak = ? WHERE id = ?", (fresh, allowance_id))
    conn.commit()
