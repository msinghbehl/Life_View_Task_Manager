# 124 — Growth, month by month

**Status:** shipped 2026-11-02

## The ask

> "i want to see the xp also broken up by months, so how much xp i earned in
> each month and also a further view of broken down by areas like fitness,
> financial, work etc and similarly for lost and forgone xp, too broken down
> by months and areas."

## Decided (2026-10-25, with the user)

- **Layout: month cards, tap for Areas.** A new `Month by month` section on
  `Growth`, after `Lost & Forgone`. One row per month, newest first; tapping
  a month expands its per-Area rows. The current month opens by default.
- **Headline figure: net growth**, the same figure as the page headline
  (`core.economy_fold.growth`: earned minus streak-break losses), with
  `Lost` and `Forgone` beside it. A month row is therefore exactly the
  existing panel read at that month's window, so the two can never
  disagree (LVTM-0018: a different horizon is a different `window`, never
  a different widget).

## Rules this must keep

- **Every cell reconciles to its month.** Each cell rounds separately, so
  naive per-Area figures drift from the month's own figure by one XP or so
  (seen on real data: Areas summing to a different `lost` than the month).
  Per-Area figures are apportioned by **largest remainder** from exact
  `Fraction`s so they always add up to the month figure — the promise
  `forgone-detail` already makes for its rows.
- **No figure summed across months.** A total of every month since launch
  is a lifetime total by another name (LVTM-0012). Each month carries its
  own `since`/`until`; the current one reads *to date*, the launch month
  reads *since* its first day.
- **Lost and Forgone stay separate** and are never added together.
- **One fold walk per request**, never `growth()` per cell — that would
  re-walk all of history once per month per Area.
- Area is inherited live (LVTM-0026): re-filing a Habit re-files its
  history here too, as it already does in `AreaShare`.

## Scope

- `core/economy_monthly.py` — the grouped fold and apportionment.
- `GET /economy/monthly?since=&until=`.
- `web/src/components/growth/MonthByMonth.tsx`, its own small API + hook
  module (`gapApi.ts` is already 440 lines).
- Independent of the window picker, like the heatmap calendar: it answers
  "what did each month look like", not "how much since when".

## Built and verified (2026-10-25) — uncommitted

- `core/economy_monthly.py` (`monthly_by_area`, `apportion`), `GET
  /economy/monthly`, `MonthByMonth.tsx` + `month-by-month.css`, its own
  `monthlyApi.ts` / `useMonthlyBreakdown.ts`.
- **Python:** 20 new tests; full suite green. **11/11 mutants killed** —
  two survived the first pass and each exposed a vacuous test, not a code
  gap: "within one XP of exact" holds for floor+1 in *either* direction,
  so it could not tell largest-remainder from smallest-remainder (now
  asserted on who receives the XP); and no fixture produced an all-zero
  Area cell, so the guard dropping it was untested.
- **e2e:** 6 behaviour tests + a phone-width geometry test; full suite
  green on Chromium, Firefox, WebKit and the iPhone 13 project. **6/6 UI
  mutants killed.**
- **Visual:** the existing Growth snapshots passed unchanged, because they
  are viewport-only and this section is below the fold — they never drew
  it. Added section-scoped snapshots (2 themes x 4 breakpoints). Looking
  at them found what no assertion had: at 320px the month names cut to
  "Oct 2…", the coverage note disappeared entirely, and "Financial" cut to
  "Fina…". Fixed by moving the note to its own line and resizing the
  number columns; re-checked by eye in both themes.
- **Live:** API restarted (no migration); the real endpoint reconciles in
  every month, and the launch month shows apportionment moving a single
  XP to the Area nearest the next whole number.

## Landed (2026-11-02)

Built and verified on 10-25 but never committed, so from then until the
ticket 126 cutover the live app ran it from the dev tree's uncommitted
files. The cutover switched the live app to committed `main`, which
did not have it, and `/economy/monthly` went to 404 on the phone. It was
committed and shipped the next day to restore it.

Changes at landing: `growth.spec.ts`'s section-order test used a one-shot
`$$eval` that raced the data on a cold dev server (the same race fixed in
`inbox.spec.ts`), so it now uses an auto-retrying `toHaveText`. Two stale
references followed 126's moves (`core.training.completeness`,
`web/src/lib/economyApi.ts`). Re-verified on merged `main`: Python suite
3962 passed; Playwright 647 passed across all four projects, visual
snapshots included; the growth spec 189/189 over three repeats.
