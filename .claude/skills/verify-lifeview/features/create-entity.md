# Create a commitment

The `/create` form creates a Habit, Allowance, Goal or Task in an Area. Habits and Allowances have permanent fields (schedule kind, direction, period), so saving them requires ticking an "I understand … can't be changed later" box. A successful save shows a `Saved` screen with `Add another <kind>` and `Go to <Area>`.

## Sub-features

- `habit-weekdays` creates a Habit with a weekday set.
- `habit-per-week` creates a Habit with N times per week.
- `allowance` creates a Cap or Floor with a bound, unit and period.
- `goal` and `task` cover the kinds with no permanent fields, so no acknowledgement box appears.
- `ack-gate` keeps `Create <kind>` disabled until the name, the Area and (for Habit/Allowance) the acknowledgement are set. It does **not** check weekdays, an Allowance's amount or a times-per-week range: a Habit saved with no days picked is a 400, and the form then shows the alert `Couldn't save yet — try again from Telegram shortly.`, which is the wrong wording for an in-app save (product gap, not fixed here).
- `return` makes the new entity visible on the Area page and on Today straight after save.

## How to get to it (user POV)

- `Areas` in the bottom bar, then an Area, then the dashed `+ Add a Habit` / `+ Add an Allowance` / `+ Add a Goal` link. This opens `/create?kind=<kind>&area_id=<id>` with the Area pre-filled.
- A Telegram "promote" link opens `/create?from=<item id>&kind=<habit|goal|task>`. It is out of scope here because it needs the bot.

## Driving it with pw.mjs

Preconditions:

- No entity with the chosen name exists. Use a `Date.now()` suffix.

- **Open.** On the Fitness page click `link /Add a Habit/`. `getByTestId('create-entity-form')` is visible and `getByLabel('Area')` has a numeric value.
- **Fill.** `getByLabel('Name').fill(name)`. For weekdays, click each `button "Mon"`…`"Sun"` inside `group "Which days"` (`aria-pressed` toggles). For N per week, run `getByLabel(/Schedule kind/).selectOption('n_per_week')` and then fill `getByLabel('Times per week')`. For an Allowance, fill `#entity-direction`, `#entity-period`, `getByLabel('Bound amount')` and `getByLabel('Unit')`. Do not use `getByLabel(/direction/i)` or `/period/i`: the acknowledgement checkbox's label contains both words, so the locator matches two elements.
- **Acknowledge.** `getByLabel(/I understand direction, period and schedule/).check()`.
- **Save.** Click `button "Create habit"` (the label is `Create <kind>`). `heading "Saved"` appears. `db()` shows the `habit` row in the chosen Area and its `habit_schedule_version` (`weekdays` `0,…,6` with Mon=0, or `n_per_week`).
- **Return.** Click `button "Go to Fitness"`, wait for `heading "Fitness" level 1`, then expect `getByText(name, { exact: true })`. Then `Today` in the bottom bar and expect `Mark "<name>" done`.
- **Runnable:** `node .claude/skills/verify-lifeview/journeys/create-habit.mjs` covers open, fill, acknowledge, save and return.

## Gotchas

- **Fixed 2026-11-01:** the new entity used to be missing on return, because the form invalidated no queries and the cache keeps lists for 10s. Every write now refreshes every query from `web/src/lib/queryClient.ts`. If `create-habit.mjs` fails at `back-on-fitness` again, look there first, and never weaken the journey with a reload.
- The `Saved` screen's sentence contains the entity name. Wait for the Area `h1` before looking for the name, or the check matches the Saved screen and passes falsely.
- A Task has no `+ Add a Task` link anywhere: reach it by choosing `Kind` = Task on the form (or `/create?kind=task&area_id=`). A Goal is always created open-ended and unmeasured.
- `/create` is a standalone page with no bottom bar. Its only exit is the `Saved` screen's buttons, or browser back.
- `schedule_kind`, `direction` and `period` are permanent (LVTM-0024). There is no edit path for them, so a wrong value means deleting through `scripts/habits.py rm` and creating again.
