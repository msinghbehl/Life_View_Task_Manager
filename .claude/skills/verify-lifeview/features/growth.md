# Growth

Growth is the cross-Area **review** screen (LVTM-0020): a window picker and the sections Level, Growth (XP plus Area share), Lost & Forgone, Month by month, Consistency (the heatmap) and the Coaching note archive. Every XP figure is windowed and carries a `since` date. The only all-time figure is the Level (LVTM-0012).

## Sub-features

- `window` sets the range for every windowed section through the `radiogroup "Growth window"` (`30d`, `6mo`, `1yr`, `All`). The default is `30d`.
- `since` renders a since-date on every windowed section, clamped at the launch date on a young DB.
- `level` shows the Level as a milestone marker with no progress bar.
- `lost-forgone` shows realized loss and the counterfactual, differentiated by words.
- `heatmap` marks each day by **shape** (dot, outline, half, solid, enclosed core, flat) as `satisfied ÷ required`.
- `month-by-month` is a diverging bar chart, one bar per month from launch on one shared scale, independent of the window picker. `radiogroup "Chart view"` switches `Growth` (net, a bar below the line lost more than it earned), `Earned & lost` and `Lost`. `group "Jump to year"` has a chip per year (`aria-pressed`). Each month is `button.mbm-slot` (`aria-pressed`, the newest selected by default) and tapping one fills `getByTestId('month-detail')` with Net, Lost, Forgone and its per-Area rows. A visually hidden `month-table` (`XP by month`) is the screen-reader copy. Nothing is summed across months (LVTM-0012).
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
- **Month by month.** In `radiogroup "Chart view"` click each radio with `exact: true` (`Lost` is a substring of `Earned & lost`) and expect `aria-checked`. Click a `getByTestId('month-plot').locator('.mbm-slot')`, expect `aria-pressed` and `month-detail` text `Net`. Runnable: `journeys/dusk-shell-growth.mjs`.
- **Cross-check.** A heatmap day and the XP economy are the same fold drawn two ways (LVTM-0022). After backfilling a completion on day D, D's cell changes shape and the 30d XP rises, both in the same run.

## Gotchas

- The section renders nothing at all until the server returns at least one month, so assert it only after seeding history.
- The chart is `aria-hidden` bars inside labelled buttons; drive the buttons, not coordinates.
- Seeded completions on *today* do not prove anything about a closed period. Backfill past days to exercise closed-period folds.
- The heatmap encodes states by shape, not hue. Screenshot both themes (`colorScheme: 'dark'`) when a change touches it.
- Visual baselines already live in `web/tests/e2e/growth.visual.spec.ts` against mocked data. This journey proves the real fold renders, not pixel equality.
