# 98 — Freeze one commitment, and be seen doing it

Status: **shipped**
Asked for by: the user, 2026-09-20

> *"Thinking about a pause or skip UI button for each of the habits and
> allowances so that I can easily freeze it for that day along with an
> explanation or note, i think that keeps it honest otherwise it can
> become a save from slip up button."*

The worry is exactly right. **The proposed mechanism is not the one that
answers it**, and that disagreement is the whole design.

## A note cannot be the gate

A reason is self-reported justification, written by the only reader, at
the moment of maximum motivation to justify. LVTM-0014 already refuses to
let a self-reported **magnitude** price anything — *"overshoot is
recorded and displayed but never priced, because that would pay you to
log it smaller"* — and a self-reported **reason** is the same class of
input. Requiring one would guarantee a sentence, not an honest one, and
would train the habit of typing something to clear the dialog.

So the reason is stored, displayed, and **never folded**.

## The exploit is narrower than it looks

A paused period is skipped outright by the economy
(`core/economy_habit_units.py:160`) and `banked` is not reset. Measured
on the real `Morning skincare` freeze earlier the same day:

| you freeze a day you… | cost |
|---|---|
| **would have completed** | you lose that day's earn — a real, self-limiting trade |
| **were going to fail** | nothing; saves the shield, keeps the streak |

```
without the freeze   09-20 -> shielded   streak 13   shields 0
with the freeze      09-20 -> paused     streak 13   shields 1
```

Only the second row is abuse, and it is **only reachable once you already
know which row you are in** — i.e. late in the day. That is the entire
attack surface, and it is a question of *timing*.

## So the gate is the clock, and it already existed

[84](../backlog/84-design-freezing-a-day-that-has-already-closed.md)
settled this for the whole-day freeze and the reasoning transfers
verbatim: *"'Freeze last Tuesday' and 'freeze today' are the same
sentence and two different acts; shipping one button for both is exactly
the conflation it forbids."*

A freeze of a still-winnable day is a **prediction**. One taken after the
day closed is a **Correction** (LVTM-0025) and stays on its own surface.
`api_routes/pauses.py` refuses any day before `today` — for un-freezing
too, and that symmetry is load-bearing: without it a day could be frozen
today and un-frozen next week, re-introducing the retroactive verdict
change through the back door.

## And the deterrent is visibility

`core/pause_visibility.py` folds the freeze count out of the pause log —
nothing stored (LVTM-0006), so it cannot drift or be edited. It renders
**beside the streak it protected**, because a 13-day streak with 6 frozen
days in it is not a 13-day streak and the count is the only thing that
says so. A freeze button whose use is invisible *is* the
save-from-slip-up button.

⚠️ It counts distinct **days**, not pause rows — two pauses over one day
is one frozen day. Counting rows would inflate the very number meant to
be honest.

The control raises its voice once at `VISIBLE_AT = 3`, surfacing
`n/30d` on the button itself. ⚠️ That is **disclosure, not a tuned
urgency threshold** of the kind LVTM-0021 forbids: nothing is blocked,
nothing is priced, and the number it reveals was always true.

## The alternative that was rejected

A monthly freeze budget, like shields. It self-limits without relying on
honesty at all — but a hard cap blocks a **legitimate** freeze, and
LVTM-0025 is explicit that honest logging must never be penalised
(*"a penalty there means honest late logging costs you"*). Visibility
costs honesty nothing.

## What shipped

- `migrations/0025_pause_reason.sql` — `reason` + `source` on both pause
  tables. `day_freeze` has had both since 0022; freezing ONE commitment
  was strictly *less* accountable than freezing the whole day, which was
  backwards. Nullable, so pre-existing pauses carry NULL honestly.
- `core.habit_log.add_pause` / `core.allowance_log.add_pause` — take a
  `reason`, and `source` keyword-only with no default (ticket 58's
  convention).
- `core/pause_visibility.py` — the count fold.
- `api_routes/pauses.py` — `POST`/`DELETE /habits/{id}/pause`, the
  Allowance twin, and `GET /{kind}/{id}/pause-history`.
- `frozen_days_30d` on both the streak panel and the gauges widget.
- `web/src/components/today/FreezeButton.tsx`, wired into the Habit row
  and into `GaugeRow` via a presentational `freeze` slot.

## Proof

```
MUTANT clock gate removed        3 failed (TestTheClockIsTheGate)
MUTANT count rows not days       4 failed (TestVisibilityIsTheDeterrent)
restored                        18 passed
full suite                    3195 passed
```

Verified against the live server after migration:

```
POST /habits/16/pause {"day":"2026-09-18"}  -> 400 "already closed … Correction"
POST /habits/16/pause {"day":"2026-09-27"}  -> 201, DELETE -> 204
streak-panel  Morning skincare  paused=True  frozen_days_30d=1
```
