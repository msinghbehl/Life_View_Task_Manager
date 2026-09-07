# 48 — UI: group Today by cadence, and stop showing "streak 0" to someone who just went to the gym

Status: shipped 2026-09-07
Reported by: the user, first day of real use

## Two complaints, one cause

> *"I had updated that I went to gym and a separate message for 5000
> steps, the classifier caught it properly but didn't increase the
> streak"*

> *"I feel the current UI is quite cumbersome... I want proper separation
> between things that are due or done daily be it habits or allowances
> and things that are weekly and then monthly"*

Both come from the page organising by **what a thing is** (a Gauge, a
Habit) rather than **when it is due**. Fourteen gauges and fifteen habits
in two flat lists is a wall, a daily calorie cap sat beside a monthly
savings floor, and a daily habit was in a different section from the
daily allowance it belongs next to.

## The streak was correct, and that was the problem

`Gym` and `Walk 5,000+ steps` are both **3× per week**. One completion
does not settle the week, so
[37](37-ux-the-streak-receipt-is-always-one-short.md) D2 correctly leaves
the streak at 0 until the third:

```
habit                  schedule   done wk  settled  streak
Walk 5,000+ steps      3x/week    1        False    0
Gym                    3x/week    1        False    0
Weigh in               daily      1        True     1
Morning skincare       daily      1        True     1
```

Nothing is broken. But "streak 0" is a true and useless thing to tell
someone who has just been to the gym — it reads as *that did not
register*. The number that is actually moving is `1 of 3 this week`, and
that is what a weekly Habit now shows.

⚠️ This is not a change to the streak itself. 37's rule stands: a
partially-done week settles nothing, and the streak still counts settled
periods only. Only the *displayed figure* differs by cadence.

## D1 — the API carries cadence

`core.habit_streak.current_period_progress` returns
`(cadence, done, required)`, exposed on `streak-panel` at `window=today`
as `cadence` / `period_done` / `period_required`.

⚠️ `required == 0` means **nothing is due today** — a `weekday_set` Habit
on an unscheduled day. That is not the same as due-and-unmet
([LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)'s
own distinction) and renders as `—`, never as an outstanding obligation.

It lives in `core/habit_streak.py` rather than the route because
`api_routes/widgets/gauges.py` was already at 288 lines.

## D2 — Today groups by day / week / month

`CommitmentsByPeriod` replaces `GaugesSection` + `HabitsSection` (both
deleted; nothing else referenced them). Habits and Allowances sit
together inside each cadence, because the question the page answers is
*what do I still owe today*, and the entity type is not what decides
that.

A group with nothing in it renders nothing — no heading over a void.
Habits have no `month` cadence, so that group is Allowances only.

⚠️ Unchanged: one scope, `window=today`, no range control.
[LVTM-0020](../../docs/adr/0020-today-acts-growth-reviews.md) keeps
`Today` acting and `Growth` reviewing; this reorders the same live
figures and adds no new one.

## Verified

```
TODAY       15   daily habits + daily allowances
THIS WEEK    9   Gym 1/3, Walk 5,000+ steps 1/3, + weekly allowances
THIS MONTH   5   monthly allowances only
```

Daily habits read `✓ 1d` when done and `0d` when not; weekly ones read
`1/3`.
