# 78 — Chore: get the E2E suite green again

Status: **shipped**
Raised by: the user, 2026-09-13, after
[77](./77-bug-refreshing-on-areas-showed-raw-json.md) noted the suite had
been failing for days

The suite stood at **156 passed / 29 failed**, and had been for long
enough that three separate real bugs
([73](./73-bug-completing-a-task-never-refreshed-the-page.md),
[77](./77-bug-refreshing-on-areas-showed-raw-json.md), and the one below)
reached production behind it. A suite that always fails is one nobody
reads.

## ⚠️ Only 17 of the 29 were snapshot drift

The whole job was refusing to treat "make it green" as "update the
snapshots". `--update-snapshots` would have turned all 29 green and
**laundered a real regression into a baseline**. So the failures were
sorted first, by error kind:

| Kind | Count | Disposition |
|---|---|---|
| Screenshot mismatch | 17 | re-baselined, after reviewing each diff |
| Assertion failure | 4 | **investigated** — one real bug, one stale test |
| Timeout | 8 | stale fixture |

## The real regression: `Today` could fail silently

`CommitmentsByPeriod` ended its loading guard with:

```tsx
if (!gauges || !habits) return null;
```

So when the gauges request failed, `Today`'s **largest section rendered
nothing at all** — no error, no empty state, just a page quietly missing
its main block. The server's own `empty` envelope (which distinguishes
`empty-and-broken` from `unreachable`) was never read.

Ticket 21 settled the four empty/failure states as a required shared
component precisely so a failure can never render as absence. Ticket 57's
regrouping dropped that branch when it replaced `GaugesSection`, and the
three `empty-states.spec.ts` failures were the suite correctly reporting
it — for days, into a list nobody was reading.

⚠️ **A failure envelope now surfaces even when the other half loaded
fine.** Half a section rendering normally is exactly how a failure
disguises itself as absence: the user sees their habits and never learns
the gauges are missing. `empty-and-correct`/`empty-and-complete` are the
opposite case — legitimate states — so those take over the section only
when there is genuinely nothing else in it.

## The stale test that had stopped testing anything

`heatmap-greyscale.visual.spec.ts` asserts LVTM-0022's load-bearing
invariant: the six states are encoded by **shape**, never hue alone. It
was failing `expected 6, received 0` — and `0` was the tell. Not a shape
regression: `.mk--cell` matched **nothing**.

Two independent drifts, both of which had to be fixed for the test to
mean anything again:

1. Ticket 67 replaced Growth's flat strip with a real `MonthCalendar`,
   which opens on the **current** month. The fixture's hard-coded August
   dates rendered as `.cal__out` numbers, not Marks.
2. The fixture sent the **UI's** state names (`none`, `miss`, `part`…)
   where the server sends its own (`nothing_due`, `none_met`,
   `partial`…). `HEATMAP_STATE_TO_MARK` maps those to `undefined`, so
   every cell would render with no `data-s` and all six shapes would
   collapse into one — *the exact production bug ticket 66 found*. The
   guard against it was speaking the wrong dialect.

Fixed, and the invariant re-verified: six distinct shape signatures. The
test now also exercises the real server→UI translation, which it never
did before. ⚠️ It gained an explicit `toHaveCount(6)` **before** the
signature comparison, so a future zero-match reports "nothing rendered"
instead of masquerading as a shape regression.

## The eight timeouts

`forms.visual.spec.ts`'s LogEntry sheet tests, all eight, on the same
cause already fixed in `forms.spec.ts` and `accessibility.spec.ts`
(ticket 73): `DEFAULT_GAUGE_ITEM` is `period: 'week'`, ticket 57 opens
only the `day` group, so `.gauge-row__add` sat inside a collapsed
section. ⚠️ They **timed out** rather than failing with a message naming
the cause — which is why they sat unexamined. Now on the shared
`DAY_USD_GAUGE` fixture.

## The 17 re-baselined snapshots — each diff reviewed, not bulk-accepted

| Snapshots | Why it changed |
|---|---|
| Growth × 8 | ticket 67's month calendar, plus ticket 76's "What caused this?" control |
| Version-history × 4, Area populated × 2 | ticket 55's gauge rework (logged vs remaining), which shifts everything below it |
| Today alert-zone × 2 | ticket 57's cadence regrouping (`What's left/Tasks/Habits` → `Today/This week/Anytime`) |
| heatmap greyscale × 1 | this ticket's own fixture fix — a month grid is taller than a six-cell strip |

⚠️ Exactly **17 snapshot files changed** after the re-baseline, matching
the 17 reviewed diffs. That count is the integrity check: a wider diff
would have meant something was rewritten that nobody looked at.

## Verified

- **325 passed, 0 failed** across Chromium, Firefox and WebKit (2 skipped
  — the documented WebKit focus-restore and SW-reload gaps).
- Chromium alone: 185/185, up from 156/185.
- 2967 Python tests, ruff clean, `tsc --noEmit` clean.

⚠️ One WebKit flake seen once (`growth.spec.ts` section order) under
combined firefox+webkit parallel load; passed in isolation and on two
further full WebKit runs (69/69 each). Recorded rather than silently
re-run, since a flake that is never written down is a flake nobody
investigates later.
