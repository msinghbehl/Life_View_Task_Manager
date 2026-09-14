# 79 — Bug: a future-dated Habit 500'd the streak panel

Status: **shipped**
Found while doing the user's Brushing migration, 2026-09-13

> *"I also think we should change brushing from allowance to habit, I
> think we split it like skincare, morning brush and night brush."*

## The migration itself

`Brushing` was an **Allowance** — `floor 2/day, COUNT` — not a Habit,
which is why the habit check the night before missed it entirely.

`direction` and `period` are **not editable** (CLAUDE.md: *"archive and
create anew, because they change what a period is and a streak spanning
both is not a number"*), and an Allowance can never become a Habit at all.
So the only path is archive-and-recreate:

```
allowance #11 Brushing      archived_from 2026-09-14
habit     #21 Morning brush weekday_set 0-6, from 2026-09-14
habit     #22 Night brush   weekday_set 0-6, from 2026-09-14
```

Mirrors `Morning skincare`/`Night skincare` (#15/#16) exactly — same Area
(Personal), same `weekday_set 0,1,2,3,4,5,6`.

⚠️ **Dated tomorrow, deliberately.** The user still had one brush
outstanding that evening (`1 of 2`). Archiving from *today* would have
withdrawn the floor mid-day and thrown away the morning brush already
logged against it; starting the Habits today would have made both due with
no way to credit that same brush. Tomorrow is the only boundary where
nothing is lost on either side.

## ⚠️ Which is how the real bug surfaced

Rehearsing that on a copy — always, before live data — the streak-panel
widget returned an unhandled **500**:

```
ValueError: no version in force as of 2026-09-13
  core/habit_streak.py::is_open_period_settled
  → core/versions.py::resolve_as_of
```

A Habit created with a **future** `start_date` has no schedule Version in
force before it. `resolve_as_of` raises rather than resolving to nothing —
correctly, since silently resolving to nothing is how a wrong price gets
looked up. But the open-period readers are called with *today* for **every
live Habit**, so one future-dated Habit took the whole widget down:
`Today`'s entire habit section would have been gone until the start date
arrived.

⚠️ **The trigger is an ordinary, documented operation.** "Archive and
create anew" is the escape hatch every refused edit in `core/allowances.py`
points at. Anyone following that advice and starting the replacement on a
clean boundary hit this. It was found only because the rehearsal ran the
real HTTP route rather than stopping at the `core` functions that had
already answered happily.

## The fix

`has_started_by` in `core/habit_streak.py`, applied at the two readers
that take an `as_of_date` directly.

**"Not started yet" is *nothing due*** — which this module already models
as `required = 0`, and which
[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md) keeps
deliberately distinct from due-and-unmet. It is not an error, and a
not-yet-existing obligation must never be drawn as an outstanding one.

⚠️ The cadence still comes from the real schedule (`day` vs `week`), so
the row groups under the heading it will actually live in rather than
defaulting everything to `day`.

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| Remove the guards (the original 500) | 8 failures |
| Guard always true — never due, even after the start date | 3 failures |

The second matters as much as the first: a guard that returned "nothing
due" *forever* would silence the Habit permanently, which is a far worse
bug than the 500 it replaces. Three tests pin the start-date boundary from
both sides, including the ordinary case of a Habit starting **today**
(`start_date` is inclusive).

⚠️ The route test is separate from the `core` tests on purpose: every
`core` assertion here passes against a fix that guards only one of the
call sites. Only `GET /widgets/streak-panel` proves the thing that
actually broke is fixed, and it is checked at **both** windows — LVTM-0018
makes `today` and `30d` different shapes through different code paths, so
one passing says nothing about the other.

- 2978 Python tests pass (11 new), ruff clean.
- Confirmed live after restart: the widget serves 200 with
  `required = 0` for both new Habits today, and `required = 1` from
  2026-09-14.

## What the migration costs, stated plainly

- **Streaks restart at zero.** Brushing's `best_streak` of 6 stays with
  the archived Allowance; the two Habits begin fresh. Inherent to
  archive-and-recreate — there is no continuity to carry across, which is
  exactly why the field is refused rather than versioned.
- **History is preserved.** The archived Allowance keeps every Entry,
  Mark and XP event it ever produced; `archived_from` stops it being
  *due*, it does not erase it.
- **Daily XP roughly doubles for brushing.** One floor-2 Allowance met =
  one priced unit per day; two Habits = two. That is LVTM-0013 pricing
  per required completion, working as designed.
