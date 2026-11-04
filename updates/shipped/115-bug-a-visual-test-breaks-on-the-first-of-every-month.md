# 115 — Bug: a visual test breaks on the first of every month

Status: **shipped** (fix in `833b862`, verified 2026-11-03) — found 2026-10-01
Found by: the 107d review, while confirming an E2E failure was not a regression
Severity: MEDIUM — it breaks no product code, but it makes the suite lie

## The defect

`web/tests/e2e/heatmap-greyscale.visual.spec.ts` renders the heatmap's month
calendar and compares it to a committed baseline PNG. **The calendar shows the
current month**, so the baseline is only valid for the month it was captured
in.

Captured 2026-10-01:

```
baseline  heatmap-greyscale-chromium-darwin.png   -> "September 2026"
actual                                            -> "October 2026"
3104 pixels (ratio 0.06 of all image pixels) are different
```

The baseline was committed in
[78 — get the E2E suite green again](../shipped/78-chore-get-the-e2e-suite-green-again.md)
(`4606756`), in September. It passed every day until the month rolled over.

⚠️ **The 6% diff is what makes this expensive.** It is far too large to dismiss
as antialiasing drift, so it reads exactly like a real regression — during the
107d review it had to be chased down (scoped-selector check on the new
stylesheet, `git status` on `growth/` and `styles/`, then reading the diff
image) before it could be ruled out. A test that cries wolf at 6% costs real
time on every unrelated phase that follows it.

## Why this is the test's fault, not the clock's

Every other date-sensitive surface in this repo takes an **injected `today`**
rather than reading a wall clock — `api_routes/deps.py` does it for the API,
`bot.py:290` calls `today_pacific()` once and describes itself as "the one
legitimate wall-clock call site", and `core` takes the date as an argument
everywhere. ⚠️ Two separate wall-clock bugs were already found in this very
build (`program_active_version` establishing in UTC; `core/items.py:319`
dating completions in UTC — ticket 114). This test is the same mistake in the
test layer.

## The fix

Pin the clock, the way the fixtures already can:

- Freeze the page clock for this spec — `page.clock.setFixedTime(...)` (or the
  project's existing fixture mechanism; see `web/tests/e2e/fixtures.ts`) to a
  date inside the month the baseline was captured.
- ⚠️ **Then re-capture the baseline under the frozen clock**, so the committed
  PNG and the test agree by construction rather than by coincidence.
- Audit every other `*.visual.spec.ts` for the same dependency. `area.visual`,
  and anything rendering a date, heading or "today" marker, is suspect.

## Tests

1. **The spec passes with the system clock set to a different month.** This is
   the regression test, and it is the whole point — ⚠️ a fix verified only on
   the day it was written cannot fail, and so proves nothing. Run it against at
   least two simulated dates in different months.
2. No remaining visual spec renders an unpinned current date. Assert by
   grepping the specs for a clock-freezing call, so a new unpinned visual spec
   fails the suite rather than silently waiting for the next month boundary.


## Fixed

The pin was already in the tree (`833b862`): `heatmap-greyscale.visual.spec.ts` calls
`page.clock.setFixedTime(FIXED_INSTANT)` (2026-09-15T12:00Z) before `goto` in both
tests, and its fixtures derive from the same constant. This ticket was left in
backlog. Verified 2026-11-03 (real date November, baseline September):

- Pin removed (mutation): both tests fail, `toHaveCount(6)` receives 0 and the
  screenshot differs by 1997 pixels (ratio 0.04).
- Pin restored: both pass against the unchanged September baseline.

Not done: the "grep every visual spec for a clock pin" enforcer (test 2). Eleven other
`*.visual.spec.ts` files have no clock call and several are fine without one; making
the grep meaningful needs a per-spec audit, which is its own ticket. The system clock
was not set to a 1st-of-month (macOS, no faketime); the pin's independence from the
real date is shown by the Nov-vs-Sep pass above.
