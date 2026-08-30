# LVTM-0001 — Streaks, shields and XP are derived, never stored

Decided 2026-08-16 in
[01 — Domain model](../../updates/shipped/01-domain-model-task-goal-habit.md)
(D1, D6, D13).

Every number this system motivates you with is **computed by folding an
append-only log**, not held in a mutable counter:

| Number | Folded from |
|--------|-------------|
| Habit streak (current) | `HabitLog` completions + the habit's schedule |
| Shields held | the same log + the earn thresholds (10/25/50/100) |
| XP total, level | `Ledger` rows, summing the delta priced at award time |

`best_streak` is the one stored value, because it is a high-water mark that
cannot be recovered from the log once the schedule changes.

**Why:** a mutable counter has nothing behind it. If a streak counter drifts —
a bug, a partial write, a timezone edge at period close — there is no record to
reconcile against and no way to tell what the right value was. Folding a log
makes every number explainable ("streak is 30 because these 30 weeks each hit
quota"), makes the dashboard's activity feed free, and makes a scoring bug
fixable by correcting the fold rather than by guessing at a corrupted integer.

**Why the XP delta is baked in at award time, even though the total is
derived:** pricing history at read time would mean retuning the economy
silently rewrites the past — change "task completed" from 5 XP to 3 and you
wake up two levels lower. Storing the delta as awarded means a retune affects
future events only. This is the one place we deliberately *don't* recompute
from first principles.

**Keep the two logs separate.** `HabitLog` is *domain truth* (did I go to the
gym). `Ledger` is *economy truth* (what that was worth). Same moment, two
facts. Merging them means retuning the XP economy corrupts your attendance
record, and it is the attendance record that the calendar heatmap and every
honest statistic depend on.

## For the next engineer

- Do not add a `current_streak` or `xp_total` column as a cache without a
  rebuild path and a test that the cache equals the fold. The cheap version of
  this decision is the one that rots.
- Period-close is the only moment streaks and shields change state, and a
  period breaks a streak only once it has *closed*. Whatever runs that
  evaluation must be idempotent — running it twice for the same period must
  not spend two shields.
- Timezone is load-bearing at period close. Fix a single local timezone for
  period boundaries and record it; "midnight" must not drift.
- [09 — Progression system](../../updates/shipped/09-progression-xp-levels.md)
  may add XP sources, but must not change how they are stored.
