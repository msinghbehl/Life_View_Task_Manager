# 104 — A past day, in full

Status: **shipped**
Asked for by: the user, 2026-09-27

> *"A snapshot of the past, to be able to view the today page with weekly
> and monthly too for a past date ... I want to see how i did and what i
> did on sept 20th."*

## What already existed

More than it looked like. The heatmap gave one **mark** per day, and
`/entries?on=` and `/entries/nutrition?on=` were already day-scoped. What
was missing was the *view* — and a way to point the Today widgets at a
past date, since `get_today()` is the real wall clock with no override.

Proving the data was all there came first: Sept 20 reconstructed cleanly
from the live database using only existing `core` folds, no new domain
code. Every fold already takes an explicit date, which is a deliberate
property of this codebase (*"no wall-clock calls anywhere in this
module"*). **So this was a read-surface problem, not a domain one.**

## ⚠️ `as_of` and `today` are two different parameters

This is the whole risk of the feature, and the reason the tests were
written first.

```
as_of  -- which day am I LOOKING AT
today  -- how far real history has actually RUN
```

They are equal on the live page and differ on every historical read, and
the folds already depend on the distinction. `current_streak`,
`remaining` and `current_period_progress` all want **as_of**;
`_fold_everything` wants **today**, because it decides which periods have
CLOSED and a period closing today must not yet be priced as a failure.

Not hypothetical: comparing economy folds across database backups with a
single shared `today` once reported a `forgone` of 70–80 XP against a
true 50, because every in-progress day was judged as a closed,
entirely-unmet one. The number looked entirely plausible. Same trap, one
layer down.

Pinned by `TestTheStreakPanelReportsTheDayItWasAsked` with a fixture
whose streak is 7 on the viewed day and 0 today — so a route that passed
`today` to the streak fold returns a reasonable-looking wrong answer and
fails loudly.

## Where it lives, and why not on `Today`

LVTM-0020 is explicit: **`Today` acts**, fixed at `window=today` with no
range control; **`Growth` reviews**. A date picker bolted onto `Today`
would quietly make it Growth.

So the way in is a **heatmap cell** — LVTM-0022's Mark drilling into what
produced it, on the one surface that already has exactly one cell per
day. `MonthCalendar` and `Heatmap` both already carried an unused
`onSelectDay` prop; the design had anticipated this.

The route is `/growth/day/:date`, under `/growth` so the URL says which
half of LVTM-0020 it belongs to.

## ⚠️ It is a fold, not a snapshot

The request said "snapshot" and this deliberately is not one
(LVTM-0006). It shows the day **as it stands now** — after any Backfill
or Correction since — not as it looked at the time. Visible in the probe:
`Caffeine at home` appears in Sept 20's log although that food row was not
created until that evening, and Gym reads 4/3 because of completions
logged later.

That is the right answer to *"how did I do"*, and it is the only one that
can never contradict the heatmap, which is the same economy drawn a
second way (LVTM-0026). A stored snapshot would drift the moment a
Backfill landed. The page says so in a line rather than letting the
reader assume otherwise.

## Read-mostly

A past day's verdict is closed, so writing there is a **Backfill** or a
**Correction** (LVTM-0025), not the same act as ticking today. The freeze
control does not render at all — it refuses past days anyway (ticket 84),
and a button that always refuses is worse than no button.

## Proof

```
MUTANT as_of silently clamped to today      9 failed
MUTANT streak fold given today not viewing  1 failed
full suite                               3288 passed
tsc + build                                  clean
```

Against the live database, one endpoint, two days:

```
                    2026-09-20                    today
Eat a salad   done=True   1/1  streak=13    done=False  0/1  streak=16
Log weight        done=True   1/1  streak=14    done=True   1/1  streak=21
Gym             done=False  4/3  streak= 2    done=False  4/3  streak= 3
```

## Left open

`window=30d` on a past day now ends at the viewed day, so "weekly and
monthly" reads correctly — but the day page renders only the `today`
window. Adding the 30d strip to it is small and was left out to keep this
ticket to one idea.
