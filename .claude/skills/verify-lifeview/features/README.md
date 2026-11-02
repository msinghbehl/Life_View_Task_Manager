# Life View verification map

The maintained list of what a user can do in the Life View web app and how to prove each thing against the scratch instance. Read this index first, then use the matching feature file as the recipe.

## Baseline preconditions

- `lv-verify up` reported ready, and `lv-verify doctor` shows `worth driving`.
- `eval "$(.claude/skills/verify-lifeview/scripts/lv-verify env)"` has run in the shell that drives.
- The DB starts empty except for the six seeded Areas (Fitness, Financial, Work, …). Instance state accumulates across journeys within one `up`, so every journey names its own entities uniquely (with a `Date.now()` suffix) and never assumes a count.
- Nothing points at :8000, `lifeview.db` or `web/dist`; see SKILL.md's warning.

## Driving conventions

- Use ARIA roles and accessible names. The bottom bar is `navigation "Primary"` with links `Today`, `Growth` and `Areas`. Each page has an `h1`, and sections are labelled by an `h2` eyebrow.
- Default viewport is iPhone 13, light. Re-run with `{ colorScheme: 'dark' }` when a change touches tokens or colour. The two themes are solved separately (LVTM-0028), so one passing says nothing about the other.
- Set up preconditions with `seed('<script>.py', ...)` and never with SQL.
- Prove the action under test through the UI, and its side effect with `db()` (SELECT only).

## Proof and skip reporting

- Screenshot the action and the resulting state with `step()`, not just the end.
- Mutation proof is the log row (`habit_completion`, `item`, `entry`, …), including `voided_at`/`deleted_at` for removals.
- Report an unreachable path with the attempted step and the unmet precondition. Never report a feature verified through a different entry point than the one named.

## Feature entry contract

Each feature file starts with an H1 and a one-paragraph description, then four H2s in this order: `Sub-features`, `How to get to it (user POV)`, `Driving it with pw.mjs` (beginning with `Preconditions:`), `Gotchas`.

## Features

- [Today: habits](./today-habits.md) covers ticking and un-ticking a Habit and persistence across reload. Journey: `journeys/tick-habit.mjs` (**PASS**, 2026-11-01).
- [Create a commitment](./create-entity.md) covers the `/create` form for Habit, Allowance, Goal and Task. Journey: `journeys/create-habit.mjs` (**PASS**, 2026-11-01, after the stale-list fix).
- Today: tasks covers completing a Task due today in place, with no reload (ticket 73). Journey: `journeys/complete-task.mjs` (**PASS**, 2026-11-01). It also guards the rule that Today shows a due Task even with no Habits or Allowances.
- [Area page](./area-page.md) covers the generic per-Area review surface and its create affordances.
- [Growth](./growth.md) covers the window picker, Level, Growth, Lost & Forgone, Consistency heatmap and coaching archive.

Not yet mapped: Inbox (`/inbox`, which needs Unclassified rows that only the bot writes), Train (`/train`, `/block-review`), Curation (`/curate/sweep`, `/curate/motivation`), Growth day drill-in (`/growth/day/:date`), offline/PWA (only reachable on a built preview with the service worker).
