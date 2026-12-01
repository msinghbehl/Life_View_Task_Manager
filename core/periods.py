"""Period-boundary arithmetic — the single module every streak fold, the
heatmap and the notifier read, so they cannot disagree about which day a
period closed (LVTM-0008, LVTM-0024).

Answers one question for four cases: *which period does this date fall
in, and when does that period close?*

| Case                        | Alignment                              |
|------------------------------|-----------------------------------------|
| Weekday-set Habit             | the scheduled day only                  |
| N-per-week Habit              | anchored 7-day week, fixed at creation  |
| Allowance                     | calendar day / week / month             |
| Fixed weeks (Allowance weeks, the heatmap) | start Sunday                |

All boundaries are computed in `America/Los_Angeles`, fixed and recorded,
so "midnight" cannot drift across a DST change.

⚠️ **The `zoneinfo` DST trap.** Never write `later - earlier` on two aware
`datetime` objects built from the same `ZoneInfo` instance (e.g. two
calls to `local_midnight`) — Python's datetime module special-cases
same-`tzinfo`-attribute subtraction to compare naive wall-clock fields,
which silently discards the UTC-offset change a DST transition causes and
always reports 24h. Use `duration_between`, which converts to UTC first.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")


def format_day(d: date) -> str:
    """A date as a person reads it: "Tue 15 Sep".

    One implementation, because there was briefly a second: a receipt used
    `%a %-d %b` while a widget used `%a %d %b` with the leading zero
    stripped by string replacement, which is the same output reached by a
    more fragile route. `%-d` is a glibc/BSD extension (fine on this Mac
    and on Linux, absent on Windows), so the zero-strip is done explicitly
    here rather than relying on it."""
    return d.strftime("%a %d %b").replace(" 0", " ", 1)


def today_pacific(now: datetime | None = None) -> date:
    """Today's date in Pacific timezone (America/Los_Angeles), fixed and
    recorded per LVTM-0008. The one legitimate wall-clock call site for
    the bot, read once and in the right zone.

    Used in `bot.py` to derive the day for all message handling, replacing
    naive `date.today()`, which reads the *machine's* timezone. That
    agrees with Pacific only by accident of where this host happens to be
    configured: on a UTC host every capture between 5pm and midnight
    Pacific would be dated to tomorrow, breaking streaks and marking
    heatmap days that have not begun.

    `now` exists so the conversion can be tested against a fixed instant
    rather than against the clock -- a test that reads the real time can
    only ever confirm the host's own timezone, which is the very thing
    this function must not depend on. Pass an aware datetime; a naive one
    is assumed UTC rather than silently taking the host's zone."""
    if now is None:
        now = datetime.now(UTC)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    return now.astimezone(PACIFIC).date()


def local_midnight(d: date) -> datetime:
    """The Pacific-timezone instant of local midnight (00:00) at the
    start of calendar day `d`.

    Safe across both DST transitions: Pacific always changes clocks at
    2am local time, and midnight is never the skipped or repeated hour,
    so this instant is never ambiguous.
    """
    return datetime(d.year, d.month, d.day, tzinfo=PACIFIC)


def duration_between(start: datetime, end: datetime) -> timedelta:
    """The true elapsed time between two aware instants, safe across a
    DST transition. See the module docstring's `zoneinfo` warning for why
    a plain `end - start` on two `local_midnight` results is wrong."""
    return end.astimezone(UTC) - start.astimezone(UTC)


@dataclass(frozen=True)
class Period:
    """One closed range of calendar days, inclusive on both ends."""

    start: date
    end: date

    @property
    def length_days(self) -> int:
        return (self.end - self.start).days + 1

    def contains(self, d: date) -> bool:
        return self.start <= d <= self.end

    def closes_at(self) -> datetime:
        """The exact Pacific instant this period closes: local midnight
        at the start of the day after `end`."""
        return local_midnight(self.end + timedelta(days=1))


# ---------------------------------------------------------------------------
# Weekday-set Habit — the period is the scheduled day itself, or nothing.
# ---------------------------------------------------------------------------


def weekday_period(d: date, scheduled_weekdays: frozenset[int]) -> Period | None:
    """The Period for a weekday-set Habit on date `d`, or `None` if `d`
    is not one of the scheduled weekdays at all.

    A non-scheduled day is not a period, so a weekday Habit can never be
    broken by a day it was never due (LVTM-0008). `scheduled_weekdays`
    uses `date.weekday()` numbering: Monday=0 .. Sunday=6.
    """
    if d.weekday() not in scheduled_weekdays:
        return None
    return Period(start=d, end=d)


# ---------------------------------------------------------------------------
# N-per-week Habit — anchored 7-day week, fixed at creation.
# ---------------------------------------------------------------------------


def anchored_week_period(d: date, start_date: date) -> Period:
    """The 7-day period containing `d`, anchored to `start_date` — the
    day the Habit itself started.

    Reconciles against nothing outside the app, so it never squeezes a
    mid-week start into a short first period: the first period is always
    exactly `[start_date, start_date + 6]`, and every later 7-day block
    follows from it (LVTM-0008). The anchor is set once and never moves.
    """
    if d < start_date:
        raise ValueError(
            f"date {d} precedes the habit's anchor start_date {start_date}"
        )
    offset_days = (d - start_date).days
    period_index = offset_days // 7
    period_start = start_date + timedelta(days=period_index * 7)
    period_end = period_start + timedelta(days=6)
    return Period(start=period_start, end=period_end)


# ---------------------------------------------------------------------------
# Allowance — calendar day / week / month.
# ---------------------------------------------------------------------------


def calendar_day_period(d: date) -> Period:
    """A daily Allowance's period: the calendar day itself."""
    return Period(start=d, end=d)


def calendar_week_period(d: date) -> Period:
    """The fixed, Sunday-start week containing `d` — used for weekly
    Allowances and the heatmap alike."""
    # date.weekday(): Monday=0 .. Sunday=6. Days since the most recent
    # Sunday (0 if `d` itself is a Sunday):
    days_since_sunday = (d.weekday() + 1) % 7
    start = d - timedelta(days=days_since_sunday)
    return Period(start=start, end=start + timedelta(days=6))


def monday_week_period(d: date) -> Period:
    """The Monday-Sunday calendar week containing `d` -- the week a `level`
    Goal averages its Readings over (LVTM-0041). Not `calendar_week_period`,
    which starts Sunday for Allowances and the heatmap."""
    start = d - timedelta(days=d.weekday())
    return Period(start=start, end=start + timedelta(days=6))


def calendar_month_period(d: date) -> Period:
    """The calendar month containing `d`, resetting on the 1st —
    reconciles against paychecks, rent and statements (LVTM-0008)."""
    start = d.replace(day=1)
    if start.month == 12:
        next_month_start = start.replace(year=start.year + 1, month=1)
    else:
        next_month_start = start.replace(month=start.month + 1)
    end = next_month_start - timedelta(days=1)
    return Period(start=start, end=end)
