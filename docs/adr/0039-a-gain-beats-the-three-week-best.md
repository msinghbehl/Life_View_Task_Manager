# LVTM-0039 — A Gain beats the 3-week best; a Stall is two Sessions without one

Decided 2026-11-14 in the grilling session for
[147](../../updates/backlog/147-make-the-gym-commitment-loud.md).
**Amends [LVTM-0033](./0033-progression-is-a-fold-not-a-coach.md)'s Stall**;
the prescription rule (what the next Session opens at) is untouched.

The user's standard of progressive overload is *every exercise gains every 2
weeks*, where a gain is more reps at the same weight or more weight. Made
precise: **a Gain is a set at least as heavy as the bar (the exercise's best
set of the last 3 weeks), with 3+ reps, and a higher estimated 1-rep max**
(bodyweight compares reps, holds compare seconds). A **Stall** is now two
consecutive finished Sessions of a Slot with no Gain, replacing "load held
twice", which called more reps at the same weight a stall.

## Why the estimate is allowed here

LVTM-0033 keeps e1RM out of progression because an estimate must never pick
the weight you lift. A Gain does not pick anything: it judges whether a set
beat a real set. The user rejected both a flat rep floor ("moving up weights
is hard ... reps can drop a lot") and "at most 2 reps lost"; the estimate is
what lets a 20% jump lose 6 reps and still count. The 3-rep floor is where
the estimate stops being trustworthy.

## Considered options

- **A 3-week moving average** (the user's first proposal): needs an estimate
  to average, counts one step up as several Gains while the average lags, and
  one easy session lowers it. Its useful property, forgetting old peaks, is
  kept by the 3-week window on the best set.
- **Previous session** as the bar: a dip and a recovery manufactures a Gain.
- **All-time best**: a peak from before a break stays the bar forever.

## Consequence

`deload_candidate` now reads Gains, so the estimate influences the deload
flag (not any load). A missed gym week cannot fake a Stall: it is counted in
Sessions.
