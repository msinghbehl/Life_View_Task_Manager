# Today: habits

Today lists every Habit and Allowance due, grouped by period (`Today`, `This week`, `This month`; only `Today` is open on load, the others sit behind an `aria-expanded` heading toggle, and `This month` holds Allowances only; dateless open items live in a separate `Anytime` section), under a hero with a progress ring. A Habit row has a tick box and a **streak ring** (the count inside an arc running to the next Shield milestone). Ticking records today's completion and un-ticking voids it, which is a Correction (LVTM-0025); the Best is a fold of the log (LVTM-0040), so un-ticking lowers it exactly as far as the log says. Everything secondary lives behind each row's `⋯` menu.

## Sub-features

- `tick` marks a due Habit done for today.
- `untick` voids today's completion, leaving the row soft-deleted.
- `persist` keeps a tick across a hard reload.
- `not-due` shows a non-interactive placeholder, not a button, for a Habit that isn't due today.
- `hero` shows `N left today` (or `Day complete.` / `Nothing due today.`) and a ring `img` named `<done> of <due> done today`. It counts Habits, Allowances and Tasks of the day group, minus paused items, and moves when a Habit is ticked.
- `streak-ring` is `button` with `aria-label` `"<name>": 9-day streak, 0 Shields held. Details` on a Habit row (a streak chip on an Allowance row). Tapping opens a `dialog` named `<name>: streak and Shields` (best, next Shield, how Shields work). A weekly Habit's ring is named `"<name>": <done> of <req> this week, streak <s>, …`, not `N-day streak`. An n-per-week Habit shows `done/required` in the ring instead of a streak of 0.
- `shield` is announced the **day after** it is earned: a Shield exists only once its period closes, so ticking the 10th day shows none, and the next day the ring carries `data-new="yes"`, `shield-badges`, and `new Shield earned at 10` in its name (`shield_earned_at`). There is no toast.
- `row-menu` is `button "More for <name>"`, opening a `dialog` titled `More for <name>` with Freeze or Un-freeze (with `N this month`), `Streak & Shields`, and `Link to a goal`. Past days offer no menu.
- `freeze-row` freezes one Habit or Allowance for today (`Freeze "<name>" for <day>`, `... for this week` / `this month` on a weekly or monthly item; then a `confirm` button after an optional `Why?` field; POST `/habits/<id>/pause`). The row reads `Resting today` **in place of the streak ring**, so a `.streak-ring` locator finds nothing until it is un-frozen. `Un-freeze "<name>" for <day>` (visible text `Unfreeze today`) is offered only when the freeze can be undone from here, and voids the `habit_pause` row. A row with three or more frozen days this month (`FREEZE_VISIBLE_AT`) shows `❄N` beside it, for example `❄4`.
- `freeze-day` is the hero pill `button "Freeze today"` (POST `/days/<date>/freeze`). It swaps to a `status` banner `Today is frozen.` with an `Unfreeze` button (DELETE, voids the `day_freeze` row), and Tasks are unaffected.
- `link-from-row` is `Link to a goal` in the menu: a `dialog` titled `Link <name> to a goal`, listing Goals across Areas. See [area-page.md](./area-page.md).
- `countdown` is the switched-on Goal's block (ticket 147c), `getByTestId('countdown')`, first in the panel stack and above the Alert zone. Days left is `getByTestId('countdown-days')`, the level is `getByTestId('countdown-level')` (`on pace`, `at risk`, `missed`). It absorbs the Goal's linked Habits and Allowances: their rows render inside it (tickable as anywhere) and leave the period groups below. Switched on from the Goal block's `switch "Count down every morning"` on the Area page (Dated Goals only, PATCH `/entities/goal/<id>` `{countdown}`). Absent when no Goal is switched on.
- `appearance` is the theme control, `getByTestId('theme-toggle')` (its accessible name is `Toggle color theme`; `Auto`, `Light`, `Dark` are its visible value), cycling `Auto`, `Light`, `Dark`, then `Auto` and setting `data-theme` on `html`. On a phone it sits in the Areas hub's Appearance panel; on a wide screen it is in the left sidebar (the nav is one `navigation "Primary"` restyled by width: floating pill on a phone, sidebar on the Mac). Only one is visible at a time.

## How to get to it (user POV)

- Open the app, or choose `Today` in the bottom bar. It is the root route `/`.

## Driving it with pw.mjs

Preconditions:

- A Habit due today: `seed('habits.py', 'add', name, '--area', 'Fitness', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun')`.

- **Tick.** Click `button "Mark \"<name>\" done"`, wrapped in `waitForResponse` for the `POST /habits/<id>/completions`. The button becomes `Un-mark "<name>" done` with `aria-pressed="true"`. `db()` shows exactly one `habit_completion` for the Habit with `voided_at` null and `source = 'web'`.
- **Persist.** `page.reload()`. `Un-mark "<name>" done` is still shown.
- **Untick.** Click `Un-mark "<name>" done`, wrapped in `waitForResponse` for the `DELETE /habits/<id>/completions/<today>`. The button returns to `Mark "<name>" done` with `aria-pressed="false"`. The same single row now has `voided_at` set, and no row was deleted.
- **Not due.** Seed with `--weekdays` excluding today. No `Mark "<name>" done` button exists for it.
- **Ring and chip.** `row.locator('.streak-ring')` has `aria-label` matching `/9-day streak/`. Seed N consecutive past completions with `seed('habits.py', 'done', id, '--on', date)`. Click it, expect `dialog` text, then `button "Close"`.
- **Menu and freeze.** `button "More for <name>"`, then in the dialog `button /^Freeze "/`, then `button "confirm"`, wrapped in `waitForResponse` for `/habits/<id>/pause`. Expect `Resting today` and one `habit_pause` row with `voided_at` null. Reopen the menu and click `/^Un-freeze /` (DELETE `/pause/<id>`); the same row now has `voided_at` set.
- **Whole-day freeze.** Click `button "Freeze today"`, expect `status` `Today is frozen.` and exactly one live `day_freeze` row, then `Unfreeze`. Run it last in a journey: a frozen day changes what every other row says.
- **Runnable:** `tick-habit.mjs` covers tick, persist and untick. `streaks-shields-linking.mjs` covers the ring, detail sheet, `❄4`, the tick to 10, menu, freeze and un-freeze. `dusk-shell-growth.mjs` covers the Shield the day after, the hero ring, Freeze today and the theme toggle. `today-countdown.mjs` switches a planned Goal on, sees the block absorb a daily Habit and a Cap, and ticks the Habit from the block (at risk to on pace).

## Gotchas

- The theme toggle exists twice in the DOM (sidebar and hub); CSS hides one with `display: none`. Use `getByTestId('theme-toggle').locator('visible=true')`, not a bare `getByTestId`. Its choice persists in `localStorage` under `lvtm-theme`, per browser context.
- The button flips optimistically, so checking `db()` straight after the click races the write. Wait on the response.
- Chromium reports the 204 DELETE as `requestfailed net::ERR_ABORTED` even though it succeeded. `pw.mjs` files it under notes, and the server log shows `204`.
- "Today" is the server's wall clock in `America/Los_Angeles`. Around midnight PT, the date in the DELETE URL and the date your journey computes can differ.
- `habit_completion` has a unique live row per (habit, day). A second tick on the same day is refused, not duplicated.
