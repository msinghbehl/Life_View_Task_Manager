# Growth

Growth is the cross-Area **review** screen (LVTM-0020): a window picker and the sections Level, Growth (XP plus Area share), Lost & Forgone, Month by month, Consistency (the heatmap) and the Coaching note archive. Every XP figure is windowed and carries a `since` date. The only all-time figure is the Level (LVTM-0012).

## Sub-features

- `window` sets the range for every windowed section through the `radiogroup "Growth window"` (`30d`, `6mo`, `1yr`, `All`). The default is `30d`.
- `since` renders a since-date on every windowed section, clamped at the launch date on a young DB.
- `level` shows the Level as a milestone marker with no progress bar.
- `lost-forgone` shows realized loss and the counterfactual, differentiated by words.
- `heatmap` marks each day by **shape** (dot, outline, half, solid, enclosed core, flat) as `satisfied ÷ required`.
- `month-by-month` breaks XP down per month. This section is uncommitted work-in-progress (ticket 124) as of 2026-11-01.
- `day` drills into a heatmap cell at `/growth/day/<YYYY-MM-DD>`.

## How to get to it (user POV)

- `Growth` in the bottom bar, which opens `/growth`.
- Tapping a heatmap day opens `/growth/day/<date>`.

## Driving it with pw.mjs

Preconditions:

- A fresh DB has no XP, so every figure is zero or empty, and that state is worth verifying for the empty-state design. To get non-zero figures, seed a Habit and backfill completions: `seed('habits.py', 'done', id, '--on', '<YYYY-MM-DD>')` for past days. A Backfill re-folds history.

- **Open.** `navigation "Primary"` then `link /Growth/`. `heading "Growth" level 1` appears.
- **Sections.** Expect each `h2`: `Level`, `Growth`, `Lost & Forgone`, `Month by month`, `Consistency`, `Coaching note`.
- **Window.** In `radiogroup "Growth window"`, click `radio "6mo"`. It gets `aria-checked="true"` and the windowed sections' since-dates move back.
- **Cross-check.** A heatmap day and the XP economy are the same fold drawn two ways (LVTM-0022). After backfilling a completion on day D, D's cell changes shape and the 30d XP rises, both in the same run.

## Gotchas

- Seeded completions on *today* do not prove anything about a closed period. Backfill past days to exercise closed-period folds.
- The heatmap encodes states by shape, not hue. Screenshot both themes (`colorScheme: 'dark'`) when a change touches it.
- Visual baselines already live in `web/tests/e2e/growth.visual.spec.ts` against mocked data. This journey proves the real fold renders, not pixel equality.
