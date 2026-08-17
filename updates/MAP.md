# Wayfinder Map: Life View Task Manager

## Destination

A complete, build-ready spec for Life View Task Manager v1 — covering the
new backend & data model (replacing Google Sheets), the categorization
scheme (tasks vs. long-standing to-dos vs. goals vs. habits/streaks), the
streaks & urgency-countdown mechanics, the **daily limits/allowances gauge**
(calories, discretionary spend, leisure time — "how much am I still allowed
today"), the **XP/levelling progression economy**, the domain-specific views (Fitness,
Financial, Professional, Daily) plus a main dashboard, the calendar/heatmap
completion view, the evolved notifications/motivational-nudge system, and
the phased migration/cutover plan from Task_IQ — **including UI mockups for
each view** as part of "done." Ready to hand off to implementation.

## Notes

- **Single personal use only.** No multi-user, collaboration, or sharing
  features — confirmed out of scope for this effort (see below).
- **This repo is self-contained.** Everything a session needs lives here:
  [CONTEXT.md](../CONTEXT.md) for the vocabulary and
  [docs/adr/README.md](../docs/adr/README.md) for every inherited Task_IQ
  decision with its status (carried forward / superseded / reopened). Read
  those, not `../Task_IQ`. The single exception is
  [08 — Migration](./backlog/08-migration-phased-cutover-plan.md), which needs
  the live Sheet's shape and the bot's code.
- **Port, don't import.** Where Task_IQ code is worth reusing (classifier
  prompts, Telegram plumbing, Google auth), copy it into this repo and own it
  here — never import across the repo boundary. Task_IQ keeps *running*
  during the phased cutover, so a code dependency would couple two live
  systems and make either one unsafe to change.
- **Predecessor**: Task_IQ (sibling repo, `../Task_IQ`) — a working Telegram
  bot that captures tasks/ideas/notes into a Google Sheet. Provenance for
  much of the vocabulary and four ADRs; see the index above for where each
  stands.
- **Capture surface stays split**: Telegram bot remains the primary fast
  capture channel (text/voice); the web UI is for viewing, organizing, and
  managing what's captured, plus manual entry where a form beats a chat
  message (e.g. setting up a new goal with a target date).
- **Migration is a phased cutover**, not a big-bang rewrite. Task_IQ keeps
  running until each phase is trusted.
- **Stack default** (per workspace conventions, confirm/override via the
  Backend & Data Architecture ticket): Python backend, TypeScript/JavaScript
  frontend.
- Skills every session should consult: `/grilling` + `/domain-modeling` for
  the grilling tickets; `/prototype` for the mockups ticket (and the
  anti-template design-quality standard in the user's global web rules —
  avoid generic dashboard-by-numbers layouts).

## Decisions so far

- [01 — Domain model: Task vs. To-do vs. Goal vs. Habit/Streak](./shipped/01-domain-model-task-goal-habit.md)
  — Four entities: `Item` (Task/Idea/Note, carried forward unchanged) stays
  the capture primitive; `Goal` and `Habit` are first-class with their own
  shapes; a global XP `Ledger` is the economy layer. "Long-standing to-do" is
  a *derived* view over dateless Open Tasks, not a type. Goals come in two
  kinds — Dated (countdown, Overdue state, extensions capped at 3 with a
  permanent slip count) and Open-ended (a 30-day review cadence replaces the
  deadline). Habits schedule by weekday-set or N-per-week and streak in their
  *own period*, so weekends need no exemption; strict reset, permanent best,
  explicit Pause, plus **earned shields** (10/25/50/100, hold max 2,
  auto-spent, streak held not advanced). Streaks and XP are both *derived
  from append-only logs*, never stored counters. `Promote` generalises to
  reach Goals and Habits while preserving the source Item. The glossary form
  lives in [CONTEXT.md](../CONTEXT.md).

## Not yet specified

- Exact per-view widget/interaction depth (specific dashboard metrics,
  exact heatmap interactions) — graduates once
  [02-web-ui-views-spec](../updates/backlog/05-web-ui-views-spec.md) resolves.
- Data-migration script mechanics (Sheets → new DB) — graduates once
  [03-backend-data-architecture](../updates/backlog/03-backend-data-architecture.md)
  resolves; will likely fold into the Migration & Phased Cutover ticket.
- Whether/how the Task_IQ repo itself is archived or kept after full
  cutover — low priority, revisit once migration is underway.
- Whether the progression economy (XP, level, shields) is exposed on the
  Telegram bot as well as the web UI, and how loudly — graduates once
  [09 — Progression system](./backlog/09-progression-xp-levels.md) fixes the
  economy and [07 — Notifications](./backlog/07-notifications-motivational-nudges.md)
  fixes the nudge surface.
- Whether Goal `current_value` is ever updated automatically (e.g. a
  finance number pulled from somewhere) or is always entered by hand —
  touches both the bot and the backend; revisit after
  [03 — Backend & data architecture](./backlog/03-backend-data-architecture.md).

## Out of scope

- Multi-user / collaboration / sharing features — this stays single
  personal use only (confirmed by the user while charting this map).
