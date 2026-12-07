# 127 — Bug: a frozen day excused every weekly and monthly commitment

Status: shipped 2026-11-06 (merged to `main`; run `scripts/deploy.sh ship`)
Raised by: the user, 2026-11-06, from real use

> *"when i try to freeze today, the weekly habits and allowances also
> freeze but for the whole week it seems, i set a freeze today yesterday
> and the weekly items are still frozen"*

## Cause

Ticket 83 folded a frozen day in as a one-day pause on **every** entity,
and `core.versions.any_pause_covers` tests **overlap**. So one frozen day
excused the whole period containing it: every n-per-week Habit's week and
every weekly/monthly Allowance's period. Nobody chose that; 83 reused the
pause machinery as it stood. Ticket 103 noticed it and refused it for rest
days (*"a rest day removes that DAY's obligation, never that WEEK's"*),
but left the freeze as "fine for a one-off". Real use says it isn't.

Live, the single freeze (2026-11-05) was excusing 7 n-per-week Habits,
3 weekly Allowances and 5 monthly Allowances, the last for all of November.

## Decision (with the user)

**A freeze excuses a period only when it covers every day of it.**
- Daily periods: unchanged, since the day is the period.
- Weekly/monthly: one frozen day does nothing. A wholly frozen week (a
  holiday frozen day by day) still excuses that week.
- A weekly or monthly item is let off **on its own** with its `⋯` Freeze,
  a per-item pause, which (by the same overlap rule, deliberately) lets its
  whole period off. The label now says so: `Freeze this week`.
- Rejected: proration (3/week becoming 2.57 for a 6-day week). Counts
  become fractions, and a Cap would shrink for a day you said not to count.

**Not versioned**, and the reason is checked: the live DB has exactly one
freeze, inside a week and month that are still open, so no closed verdict
moves. Verified on a copy of the live DB: every closed period's outcome is
identical under the old and new rule; only the 15 items above change, and
only for the open period.

## What changed
- `core/day_freeze.py`: `frozen_period_intervals(conn, period_of)` replaces
  `frozen_day_intervals`; it emits a period only when every day of it is
  frozen. Both pause loaders pass their own period function: an anchored
  week for a Habit, the versioned calendar period for an Allowance.
- `core/pause_visibility.py`: a row's `day_frozen` cause asks the same
  question of the row's own period, so a weekly row is not labelled frozen.
- Copy: the Today banner, its control's tooltip and the bot's freeze
  prompt/receipt say "every **daily** Habit and Allowance" and that weekly
  and monthly ones still count. The per-item Freeze says "Freeze this
  week/month" for those.
- `tests/test_88_…`: a frozen day no longer silences a **weekly** Floor's
  Pace line. 88's principle is "nothing nags about a paused thing", and
  that Floor is no longer paused.

## Proof
- `tests/test_127_a_freeze_excuses_only_a_period_it_covers.py`: 10 tests.
  Reintroducing the old one-day intervals fails 5; reverting the row cause
  fails 2.
- e2e `streaks.spec.ts`: a weekly Habit offers "Freeze this week"; pinning
  the label to "day" fails it on all 3 browsers.
