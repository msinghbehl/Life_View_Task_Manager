# Area page

Every Area renders through one generic layout (LVTM-0017), a **review** surface, not the live gauge. Top to bottom: a back `button` (`Back to Areas`, not a link) and big `h1`, a one-line summary (`5 goals · 7 habits · 2 allowances · 10-day streak on <name>`), then two columns. One holds a **Goal block** per Goal. The other holds the loose Habits, the loose Allowances and an Area-scoped "Last 30 days" heatmap. Any Area with a live, active Program (Fitness, once seeded) carries `Train` and `Block review` links, the Coverage panel and a `Not at my gym` list; see [train.md](./train.md). Each creatable section has one dashed create affordance. There are no separate Discipline or Measured sections any more; a measured Goal's figures live in its block.

## Sub-features

- `hub` makes the Areas tab list all six seeded Areas (pinned first, each with a `Pin <name>` / `Unpin <name>` toggle), each with a summary row from `GET /areas/summary` (for example `1 goal`, `10-day streak`, a Cap's `cal left today`, or `Nothing tracked yet`), then the Curation links (Sweep preview, Motivation library) and the Appearance panel (see [today-habits.md](./today-habits.md) for the theme toggle).
- `goal-block` renders, per Goal, the name and sub-line (`Measured · lose to 175.0 lb`, `Measured · running total`, or `Goal · open-ended`), a progress pill (`53%`, `✓ 117%`), the server's current value (`getByTestId('goal-current')`), `−7.9 lb since start` where a start exists, `.goal-ends` (start, progress, target) and a time-spaced chart with a `group "Chart grain"` of `D`, `W`, `M`. A `sum` Goal draws a running total and shows no delta only while its start is 0. A Goal with no measure shows the sub-line (`Goal · dated`, `Goal · open-ended`, `Goal · share of its tasks done`) and a status pill (`Active`; a task-share Goal shows `N%` and a bar), not a `53%` figure. A target above the start reads `gain to`.
- `serves` is "What serves it" inside the block: linked Habits, Allowances and Tasks, each rendered once and nowhere else on the page (LVTM-0019). A Task row carries its due date in `.num`.
- `link` is the `+ Link a habit or allowance` button on a block. It opens a `dialog` titled `Link to <goal>` with a `checkbox` per candidate (its accessible name is the title, a sub-line and, for another Area, an Area tag, so match with a regex) (Habits, Allowances and open Tasks, across Areas) and `button "Save links"`. Ticking POSTs `/goals/<id>/links` (201) and unticking DELETEs `/goals/<id>/links/<kind>/<id>` (200, `unlinked: true`). A row-menu entry on Today does the same from the other side (see today-habits).
- `plan` is `button "Plan it"` on an active Open-ended Goal with no Readings (ticket 147b). It opens a `dialog` with `Target date`, `Today's weight (lb)`, `End weight (lb)`, one editable weight per month end (labelled `Dec 31` and so on; the last row is the end weight, read-only), a `+ strength` tag per month, and the checkbox `I understand the date and measure are permanent`. `Save plan` stays disabled, with the reason in a hint, until all of it is valid. Saving POSTs `/goals/<id>/plan` (201): the Goal turns Dated and Measured (POUNDS, level) in place, today's weight becomes its first Reading, and it owns one weight and one strength `goal_checkpoint` per month end.
- `close` is `button "Close this goal…"` on an active Dated Goal (ticket 161). It opens a `dialog` with radios `Achieved` and `Missed` (neither preselected), the consequence under each, "This can’t be undone." and `Close goal`, disabled until a choice. Saving POSTs `/goals/<id>/achieved` or `/missed` (200); the block then shows a `.goal__pill` reading `Achieved · <date>` or `Missed · <date>` and loses Close, the countdown switch and Plan it. On Today, an Overdue Goal row in `alert-zone` is a link to its Area page.
- `checkpoints` render inside a planned Goal's block (`section[aria-label="Checkpoints"]`): the current month in `.cp-now` (month heading, days left, `getByTestId('cp-weight')` with `current → target` and the pace line, `getByTestId('cp-strength')` with `on-time/judged` and `list "Gains due soonest"`), then `list "Past months"` with `Met`/`Missed` pills (`data-verdict`), then `list "Months to come"`. Read from `GET /goals/<id>/checkpoints`.
- `loose` lists Habits and Allowances no Goal absorbed, with `+ Add a Habit` / `+ Add an Allowance`.
- `heatmap` is "Last 30 days" with the caption `Everything in <Area>`, scoped to this Area (`area_id=`), so it differs from Growth's all-Areas one.
- `missing`: a non-numeric id (`/areas/abc`) and a numeric id with no Area (`/areas/9999`) both render `h1 "No such Area"`.

## How to get to it (user POV)

- `Areas` in the bottom bar, then the Area's row (`link "<Name> Area"`). It opens `/areas/<id>`, and Fitness is id 1 on a fresh DB.

## Driving it with pw.mjs

Preconditions:

- Goals need `seed('goals.py', 'add', name, '--area', 'Fitness', '--open-ended', '--unit', 'POUNDS', '--measure', 'level', '--start', '190.0', '--target', '175.0')` (or `--measure sum`) and `seed('goals.py', 'reading', id, '--value', v, '--on', date)`. Look up ids with `db()` by name, never assume `1`.
- Linking is a precondition via `POST /goals/<id>/links` with `{entity_kind, entity_id}` (`page.request.post`), or is itself the action under test through the sheet.

- **Open.** `navigation "Primary"`, `link /Areas/`, then `link "Fitness Area"`. `getByTestId('area-page')` and `heading "Fitness" level 1` appear.
- **Goal block.** `locator('section.goal', { hasText: name })`. Check `goal-current`, `.goal__pill`, `.goal-ends`, and tap `D`/`W`/`M` in `group "Chart grain"`: the `.measure-chart__label` and point count change, the headline does not.
- **Link a Habit.** Click `button "+ Link a habit or allowance"` on the block, `checkbox` the entity, wrap `Save links` in `waitForResponse` for the 201. The row appears inside the block, and `section:not(.goal) [data-row-name]` for the same name has count 0. `db()` shows one live `goal_link` row (`entity_kind`, `entity_id`, `deleted_at` null).
- **Unlink.** Untick and save. The same row now has `deleted_at` set (soft delete).
- **Plan a Goal.** Seed an open-ended Goal with no measure and the gym (`seedGym` from `scripts/train.mjs`), click `Plan it`, fill the dialog, tick the checkbox, wrap `Save plan` in `waitForResponse` for the 201. `db()`: the `goal` row (`kind`, `target_date`, `unit`, `measure_kind`, `start_value`, `target_value`, `review_cadence_days` null), one `goal_reading_live` row with `source` `web`, and 2 × N `goal_checkpoint_live` rows. A seeded Reading and a finished Session then move `.cp-now`.
- **Close a Goal.** Seed a Dated measured Goal with a past `--target-date` (it shows in Today's alert zone), click its row link, `Close this goal…`, pick `Missed`, wrap `Close goal` in `waitForResponse` for the 200. `db()`: `goal.missed_at` is today (Pacific), `achieved_at` null; Today's alert zone is gone. Journey: `journeys/close-goal.mjs`.
- **Create affordance.** `link /Add a Habit/` points at `/create?kind=habit&area_id=1`. Continue in [create-entity.md](./create-entity.md).
- **Missing.** `page.goto('/areas/abc')` and `page.goto('/areas/9999')`. `heading "No such Area"` appears for both.
- **Runnable:** `journeys/area-page-redesign.mjs` (goal blocks, grains, serves, loose rows, hub summaries), `journeys/streaks-shields-linking.mjs` (link and unlink a Habit and an Allowance, scoped heatmap) `journeys/link-task-to-goal.mjs` (link a Task, due date shown) `journeys/goal-plan.mjs` (plan an open-ended Goal into months; the current month moves after a weigh-in and a Session) and `journeys/close-goal.mjs` (an Overdue row leads to the Area page, where the Goal is closed as Missed).

## Gotchas

- `/areas` is both a SPA route and a JSON API route. A hard navigation is served `index.html` because the browser sends `Accept: text/html` (ticket 77). `curl` without that header gets JSON, so do not use curl to "check the page".
- A numeric id with no Area (`/areas/9999`) rendered "Area 9999" over empty sections until 2026-11-04. AreaPage now waits for the Area list and shows "No such Area". Covered by `web/tests/e2e/area.spec.ts`.
- A non-measured Goal has no `.goal-ends` or chart. A journey that iterates every `section.goal` on a shared instance must scope to the Goals it seeded (name suffix), or it times out on someone else's.
- The Goals column is empty-state-aware: with no Goals, `Goals 0` plus `+ Add a Goal` renders instead of blocks.
- The page reads through React Query with a 10s `staleTime`, but every write invalidates all queries (see create-entity's Gotchas).
