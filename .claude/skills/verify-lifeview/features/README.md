# Life View verification map

The maintained list of what a user can do in the Life View web app and how to prove each thing against the scratch instance. Read this index first, then use the matching feature file as the recipe.

## Baseline preconditions

- `lv-verify up` reported ready, and `lv-verify doctor` shows `worth driving`.
- `eval "$(.claude/skills/verify-lifeview/scripts/lv-verify env)"` has run in the shell that drives.
- The DB starts empty except for the six seeded Areas (Fitness, Financial, Work, …). Instance state accumulates across journeys within one `up`, so every journey names its own entities uniquely (with a `Date.now()` suffix) and never assumes a count.
- Nothing points at :8000, `lifeview.db` or `web/dist`; see SKILL.md's warning.

## Driving conventions

- Use ARIA roles and accessible names. The bottom bar is `navigation "Primary"` with links `Today`, `Growth` and `Areas`. Each page has an `h1`, and sections are labelled by an `h2` eyebrow.
- The journeys that vary by width read `LV_DEVICE` (`'iPhone 13'` or `'Desktop Chrome'`) and `LV_SCHEME` (`light` or `dark`). The nav is one `navigation "Primary"` on both: a floating pill on a phone, a sidebar on the Mac.
- Journeys are not idempotent on a reused instance. Those that tick a seeded Habit (`streaks-shields-linking`) need a fresh `up`; the others suffix their names, so they re-run.
- Default viewport is iPhone 13, light. Re-run with `{ colorScheme: 'dark' }` when a change touches tokens or colour. The two themes are solved separately (LVTM-0028), so one passing says nothing about the other.
- Set up preconditions with `seed('<script>.py', ...)` and never with SQL.
- Every `step()` fails the journey if a visible input, textarea, select or button lays out under 24 x 24 CSS px (`scripts/probe.mjs`). The Train journeys each need a fresh `up`; `scripts/run-journeys` gives them one.
- Prove the action under test through the UI, and its side effect with `db()` (SELECT only).

## Proof and skip reporting

- Screenshot the action and the resulting state with `step()`, not just the end.
- Mutation proof is the log row (`habit_completion`, `item`, `entry`, …), including `voided_at`/`deleted_at` for removals.
- Report an unreachable path with the attempted step and the unmet precondition. Never report a feature verified through a different entry point than the one named.

## Feature entry contract

Each feature file starts with an H1 and a one-paragraph description, then four H2s in this order: `Sub-features`, `How to get to it (user POV)`, `Driving it with pw.mjs` (beginning with `Preconditions:`), `Gotchas`.

## Features

- [Today: habits](./today-habits.md) covers ticking a Habit, the hero ring, the streak ring and Shield sheet, the `⋯` row menu (freeze, link), whole-day freeze, the theme toggle and the Countdown block. Journeys: `journeys/tick-habit.mjs` (**PASS**, 2026-11-09), `journeys/today-countdown.mjs` (**PASS**, 2026-11-15), `journeys/streaks-shields-linking.mjs` and `journeys/dusk-shell-growth.mjs` (every assertion held at phone and Mac widths on 2026-11-09, but both **FAIL** the control-size probe; see the findings below).
- [Create a commitment](./create-entity.md) covers the `/create` form for Habit, Allowance, Goal and Task. Journey: `journeys/create-habit.mjs` (**PASS**, 2026-11-09).
- Today: tasks covers completing a Task due today in place, with no reload (ticket 73). Journey: `journeys/complete-task.mjs` (**PASS**, 2026-11-09). It also guards the rule that Today shows a due Task even with no Habits or Allowances.
- [Area page](./area-page.md) covers the Areas hub summaries, Goal blocks with "What serves it", planning a Goal into monthly Checkpoints, loose Habits and Allowances, goal linking and the Area-scoped heatmap. Journeys: `journeys/area-page-redesign.mjs`, `journeys/streaks-shields-linking.mjs`, `journeys/link-task-to-goal.mjs` (**PASS**, 2026-11-09), `journeys/goal-plan.mjs` (**PASS**, 2026-11-15); `area-page-redesign` and `streaks-shields-linking` hold every assertion but **FAIL** the probe (findings below).
- [Train](./train.md) covers `/train` and `/train/sessions/:id`: the preview, the live Session, the set sheet (typed weight and reps, per-set effort), editing and removing sets, correcting a finished Session, the form-cues sheet, calibration and bodyweight target lines, and the smallest-jump prompt. Journeys: `journeys/train-*.mjs`. On 2026-11-09 every assertion in all of them held, and every one **FAILs** the control-size probe on the `Back` button (`train-info-sheet` also on `No demo linked`); see the findings below.
- Change set review (ticket 167) covers the Inbox's "A Change set awaits review" item, `/changes` (per-line deselect, "Approve in Telegram", Discard). No bot runs on a scratch instance, so the ✅ is answered with `seed('change_sets.py', 'answer', <request id>, 'approve')`; `propose` seeds the set. Journey: `journeys/change-set-review.mjs` (**PASS**, 2026-12-07).
- [Growth](./growth.md) covers the window picker, Level, Growth, Lost & Forgone, Month by month, Consistency heatmap and coaching archive. Journey: `journeys/dusk-shell-growth.mjs` (month chart section).

Not yet mapped: Inbox (`/inbox`, which needs Unclassified rows that only the bot writes), Block review (`/block-review`, whose generate needs OpenRouter), Curation (`/curate/sweep`, `/curate/motivation`), Growth day drill-in (`/growth/day/:date`), offline/PWA (only reachable on a built preview with the service worker).

## Open product findings from the control-size probe (2026-11-09)

The probe fails a journey when a visible control lays out under 24 x 24 CSS px. These are the controls it found on the real app, each a product bug to fix in the app, never in the probe. A journey that lists only these has otherwise passed every assertion (its report has no `error:`).

- `Back` (`.header__back`, 20 x 28, `web/src/components/ui/layout.css`): on `/train`, `/train/sessions/:id`, `/block-review`, `/inbox` and the curation pages. Every `train-*` journey meets it.
- `History` (46 x 21): the `VersionManager` toggle (`web/src/components/forms/VersionManager.tsx`) on Habit and Allowance rows of the Area page. Found by `streaks-shields-linking` and `area-page-redesign`.
- `Pin <Area>` / `Unpin <Area>` (23 x 26): the star on each Areas hub row. Found by `area-page-redesign` and `dusk-shell-growth`.
- `What caused this?` (107 x 18): the Forgone expander on Growth, shown once forgone XP is above 0. Found by `dusk-shell-growth`.
- `No demo linked` (98 x 20, a disabled button): in the exercise info sheet. Found by `train-info-sheet`. It is disabled, so it is arguably not a tap target; that is a call for the probe's owner, and the probe still flags it.
