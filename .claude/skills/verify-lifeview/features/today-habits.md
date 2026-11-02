# Today: habits

Today lists every Habit due today with a tick box. Ticking records today's completion, the streak figure beside it updates, and un-ticking voids the completion. That is a Correction (LVTM-0025), so it may lower `best_streak` where a tick never can.

## Sub-features

- `tick` marks a due Habit done for today.
- `untick` voids today's completion, leaving the row soft-deleted.
- `persist` keeps a tick across a hard reload.
- `not-due` shows a non-interactive placeholder, not a button, for a Habit that isn't due today.

## How to get to it (user POV)

- Open the app, or choose `Today` in the bottom bar. It is the root route `/`.

## Driving it with pw.mjs

Preconditions:

- A Habit due today: `seed('habits.py', 'add', name, '--area', 'Fitness', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun')`.

- **Tick.** Click `button "Mark \"<name>\" done"`, wrapped in `waitForResponse` for the `POST /habits/<id>/completions`. The button becomes `Un-mark "<name>" done` with `aria-pressed="true"`. `db()` shows exactly one `habit_completion` for the Habit with `voided_at` null and `source = 'web'`.
- **Persist.** `page.reload()`. `Un-mark "<name>" done` is still shown.
- **Untick.** Click `Un-mark "<name>" done`, wrapped in `waitForResponse` for the `DELETE /habits/<id>/completions/<today>`. The button returns to `Mark "<name>" done` with `aria-pressed="false"`. The same single row now has `voided_at` set, and no row was deleted.
- **Not due.** Seed with `--weekdays` excluding today. No `Mark "<name>" done` button exists for it.
- **Runnable:** `node .claude/skills/verify-lifeview/journeys/tick-habit.mjs` covers tick, persist and untick.

## Gotchas

- The button flips optimistically, so checking `db()` straight after the click races the write. Wait on the response.
- Chromium reports the 204 DELETE as `requestfailed net::ERR_ABORTED` even though it succeeded. `pw.mjs` files it under notes, and the server log shows `204`.
- "Today" is the server's wall clock in `America/Los_Angeles`. Around midnight PT, the date in the DELETE URL and the date your journey computes can differ.
- `habit_completion` has a unique live row per (habit, day). A second tick on the same day is refused, not duplicated.
