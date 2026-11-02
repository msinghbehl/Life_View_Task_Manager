# 125 — Design: a late Entry lowers a Best and an XP peak you were already shown

Status: needs-decision — **found, reproduced, deliberately not fixed**
Raised by: the `formal-verify-backfill-peaks` property check, 2026-11-01

LVTM-0025 and LVTM-0027 promise that only a **Correction** may lower a
peak: *"Never let a backfill lower anything. Late logging must always be
safe."* For an Allowance's Best and the XP peak behind the Level, it can.

## What happens

The stored peaks (`allowance.best_streak`, `economy_state.xp_high_water`)
move only when something is written, and each write advances them from the
fold **after** itself (`core/entries.py::create_entry` →
`_advance_best_streak`, `on_backfill`). A Cap day that closes under bound
with nothing logged raises the **shown** Best and XP, because every read is
`max(stored, fold)`, but nothing ever stores it. A later Entry that turns
that day into a Breach (14 D1) then lowers both.

Reproduced by hand on a fresh DB:

1. Log 3 Snacks each day, 2026-09-01 to 09-05 (Cap 10/day).
2. Morning of 09-06, nothing logged yet: **Best 5, XP peak 62** shown
   (stored 4 and 51).
3. Log the forgotten 8 Snacks for 09-05: **Best 4, XP peak 51**.

That is LVTM-0025's own example ("logging yesterday's forgotten dinner
costs you a … record you actually earned"), one day deep.

## The decision needed first

Hypothesis's *shortest* counterexample is a same-day one: on day one the
open Cap day's provisional XP (10) is shown, and logging 11 that day drops
it to 0. Ticket 37 deliberately shows the settled open period. Is
provisional XP in an **open** period a peak the user "has been shown"?

- **Yes:** persist what is shown before every write.
- **No:** exclude open-period XP from `level()`'s fresh fold, and persist
  only closed-period peaks.

## A fix proven in scratch, not applied

At the top of `create_entry`, before the INSERT: `_advance_best_streak` for
each named Allowance and `advance_xp_high_water`. This persists whatever is
currently shown before the write can lower the fold. With it applied to a
scratch copy, the property check passed across 300 generated histories.
Five deliberate breaks of that fix (drop either hold, ignore the stored
Best on read, route the write or the backfill hook as a Correction) each
failed it.

When this ships, delete the `pytest.mark.xfail(strict=True, …)` wrapper at
the bottom of `tests/formal/test_backfill_never_lowers_a_peak.py`. Until
then that mark keeps the suite green and fails it the moment the finding
stops reproducing.
