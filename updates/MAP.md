# Wayfinder Map: Life View Task Manager

## Destination

A complete, build-ready spec for Life View Task Manager v1 — covering the
new backend & data model (replacing Google Sheets), the categorization
scheme (tasks vs. long-standing to-dos vs. goals vs. habits/streaks), the
streaks & urgency-countdown mechanics, the **daily limits/allowances gauge**
(calories, discretionary spend, leisure time — "how much am I still allowed
today"), the **XP/levelling progression economy**, the six Area views (Fitness,
Financial, Work, Career, Personal, Leisure — settled by ticket 02) plus the
Daily time view and a main dashboard, the calendar/heatmap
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
  Sharpened by [04](./shipped/04-telegram-bot-evolution.md) into
  [LVTM-0009](../docs/adr/0009-bot-records-events-web-configures.md):
  **the bot records events, the web UI configures**. Note the cutover
  topology this forces — **two bots on two tokens**, since Telegram allows
  only one long-poll consumer per token.
- **Migration is a phased cutover**, not a big-bang rewrite. Task_IQ keeps
  running until each phase is trusted.
- **Stack — settled** by [03](./shipped/03-backend-data-architecture.md):
  one small always-on Linux VPS; Python `core/` package with two entrypoints
  (`bot.py`, `api.py`); SQLite in WAL mode, no ORM, hand-written SQL; Vite +
  React + TypeScript built to static files and served by FastAPI. Reachable
  **only over Tailscale** — zero public ports, and therefore no auth code
  anywhere in the repo. Google Calendar dropped; OpenRouter kept for
  classification, at a mid-tier model default fixed by
  [04](./shipped/04-telegram-bot-evolution.md) D9. ⚠️ Ongoing cost
  ~$4–5/month for the VPS plus ~$0.25–1/month for classification.
- **Mobile-first is a hard constraint**, not a preference — the iPhone is a
  primary *viewing* surface, not just a capture surface. Views are designed
  for a phone screen first and expand to the Mac.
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

- [02 — Categorization / life-domain taxonomy](./shipped/02-categorization-life-domain-taxonomy.md)
  — Task_IQ's `Category` is **replaced**, not supplemented, by a single
  axis renamed **`Area`** (the old name stays live on the Sheet through
  cutover, so sharing it would be ambiguous). Six seeded Areas —
  `Fitness, Financial, Work, Career, Personal, Leisure` — plus `Unsorted`,
  which is a *state of not having decided*, machine-reachable only, so it
  drains instead of becoming Task_IQ's `Other`. Two reframings did the
  work: **a view is a saved question, an Area is stored data** (so wanting
  many views implies nothing about the tag list), and **Daily is a time
  view, not an area**. Exactly one required Area on every Item, Goal,
  Habit and Limit; cross-area items reach a second view through their
  **Goal link**, shown as *contributing* — no second tag. Areas and views
  are **user-extensible from v1**, so Areas become seed data rather than a
  code enum ([LVTM-0003](../docs/adr/0003-areas-are-extensible-seed-data.md))
  and the classifier prompt is built at runtime and may abstain. Every
  Ledger entry **stamps its Area** at award time, keeping per-area
  progression open for 09. Migration maps seven old values by table and
  re-classifies only `Other`.

- [10 — Limits & allowances ("how much is left today")](./shipped/10-limits-and-allowances.md)
  — The entity is **`Allowance`**, a fifth entity, *not* a merged
  Habit — but streaks, best, shields and pause are shared one level down,
  over a `met / failed / shielded / paused` **period outcome** sequence
  ([LVTM-0004](../docs/adr/0004-period-outcomes-not-a-merged-entity.md)), so
  ticket 01 is untouched. Every Allowance has a **direction** — a **Cap**
  (stay under; abstinence is just `Cap 0`) or a **Floor** (reach it) —
  because minimums like protein and sleep turned out to be real, which is
  what broke the name "Limit". Its live gauge is **Remaining**, plus a
  derived **Pace** on multi-day periods. **One** calendar-aligned period
  (day/week/month), **no rollover** — so periods stay independent and a
  backdated entry can't cascade. Consumption rows are **Entries**: their own
  append-only records, never `Item`s, logged manually from both Telegram and
  web, and **many-to-many with Allowances**, which buys sub-allowances
  without nesting. A Cap **breach fires on crossing** (the gauge goes
  negative and keeps counting) but the streak verdict settles at period
  close; overshoot is recorded, the breach is binary. Shield pools are
  **per-Allowance and strictly separate** from Habits'. Allowances link to
  Goals M2M but do **not** move the progress percentage. Units are a real
  code enum (`USD/KCAL/MINUTES/GRAMS/COUNT`). The glossary form lives in
  [CONTEXT.md](../CONTEXT.md).

- [03 — Backend & data architecture](./shipped/03-backend-data-architecture.md)
  — **One small always-on VPS running SQLite over Tailscale, with zero
  public ports and no authentication code at all**
  ([LVTM-0005](../docs/adr/0005-single-vps-sqlite-tailscale.md)) — available
  only because sharing is out of scope, so it is coupled to that scope. The
  Mac became dev-only, because a web UI on a sleeping Mac would be *less*
  available from a phone than the Google Sheet was — TIQ-0001's exact
  warning. Two processes share one `core/` package so every rule has one
  implementation; `store.py` is a **rewrite**, not an adapter. The biggest
  idea: **nothing derived is stored at all** — not even period outcomes,
  since `shielded` is derivable by folding history against the earn
  thresholds — which turns the nightly job into a pure **notifier** and
  makes a missed night a non-event
  ([LVTM-0006](../docs/adr/0006-nothing-derived-is-stored.md)). Amounts are
  **scaled integers** and currency was corrected `GBP → USD` with `POUNDS`
  added ([LVTM-0007](../docs/adr/0007-amounts-are-scaled-integers.md)).
  Period alignment turned out to be **per tracked thing, not global**: a gym
  week reconciles against nothing so it is anchored to the day you started,
  a dollar month reconciles against your paycheck so it stays on the
  calendar ([LVTM-0008](../docs/adr/0008-period-alignment-follows-reconciliation.md)).
  Google Calendar dropped, closing TIQ-0002; OpenRouter kept over the
  workspace default. Backups: `VACUUM INTO`, **the Mac pulls**, kept
  daily/weekly/monthly forever.

- [04 — Telegram bot evolution](./shipped/04-telegram-bot-evolution.md)
  — The ticket asked "what new *verbs*?"; the answer is a **boundary**, not
  a list: **the bot records what happened, the web UI defines what is
  tracked**, plus answers to nudges the bot itself sent
  ([LVTM-0009](../docs/adr/0009-bot-records-events-web-configures.md)).
  That line settles every verb question and **narrows 02 D8** — correcting
  one thing's Area is *capture* and stays in chat; bulk sweeps, Area merges
  and draining `Unsorted` are *curation* and stay web. Mechanically, one LLM
  call per message returns a **mixed operation list**, so a real brain-dump
  splits into a Completion, an Entry and an Item at once; **new rows land
  immediately** with a receipt stating the resulting gauge, while anything
  naming an existing id waits for a tap. Habits are checked off **by name**
  from the runtime-injected live list (LVTM-0003's trick again), and a bare
  number stays an Item while `G/H/A/E` prefix the rest. The sharpest
  constraint found: **an Entry with no Allowance is worse than no Entry** —
  `Remaining` is a fold, so an unplaced one does not queue, it makes the
  gauge silently wrong; the bot therefore asks rather than guesses, and a
  failed classification is held as a new **Unclassified** row with a Retry
  button instead of being dropped as it is today. Model default moves up a
  tier (~$0.25–1/mo; frontier was rejected on arithmetic, not capability —
  it would triple the project's running cost). Cutover needs **two bots on
  two tokens**, because Telegram allows only one long-poll consumer per
  token — which makes rollback a chat you resume texting rather than a
  redeploy. Backdating turned out to need no mechanism at all: LVTM-0006
  stores nothing derived, so a late Completion just changes the next fold.

- [05 — View grammar & widget kit](./shipped/05-view-grammar-and-widget-kit.md)
  — The ticket asked "what *is* a view, mechanically" and expected a filter
  grammar; the answer is that **a view stores one axis pinned and nothing
  else** ([LVTM-0010](../docs/adr/0010-views-are-scopes-not-stored-layouts.md)).
  No widget list, no widget order, no ids — every widget resolves itself from
  the scope, which is what makes **Area #7 arrive with a populated page**
  rather than an empty shell. The reframing that did the work: 02's *area
  views vs time views* is not two kinds of object but **one grammar with a
  different axis pinned**, and the **Daily view** is what forced it — today's
  due Tasks and dateless **Open Loops** cannot both satisfy one view-wide
  filter, so time moved down to the widget, and `Open Loop` stopped needing
  code of its own. Consequences ran outward: the six bespoke pages are
  components keyed to an Area's stable id and **are not rows**; `pinned` went
  on the **entity** row (and the Area row) rather than any view, so one toggle
  holds everywhere; the generic layout **self-configures from the query**, so
  `widgets:[]` is not a page you can build; one endpoint per widget type keeps
  the backend ignorant of layout and lets an Entry invalidate gauges alone.
  Navigation is a **fixed bottom bar plus a scrolling Areas hub** — the bar
  never grows — with 12 filling the slots. Triage is `/inbox`, deliberately
  **outside** the grammar, because giving `Unsorted` a scope value would hand
  it a route and a permanent identity, which is how Task_IQ's `Other` became a
  junk drawer. The **sweep** — the only operation that overwrites
  correctly-classified data — previews grouped by *source* Area and undoes as
  one batch. And empty stopped being one state: the server reports *why*,
  across four (**empty-and-complete is a win**, and unreachable must name
  **Tailscale**, since behind LVTM-0005 that is routine rather than a crash).

## Not yet specified

- Whether a **user-built generic view can ever be promoted to a bespoke
  one**. [02](./shipped/02-categorization-life-domain-taxonomy.md) D6 drew
  a hard line between the six hand-designed pages and everything you
  build. **Narrowed by [05](./shipped/05-view-grammar-and-widget-kit.md) D1**:
  the *mechanism* is no longer mysterious — a bespoke page is a component
  keyed to an Area's stable id, so "promoting" means writing one, and nothing
  in the data model stands in the way. What remains open is only whether it is
  ever *worth* it, which D5 made a genuinely live question by having the
  generic layout already render gauges, streaks, goals and lists unprompted.
  Graduates once [11 — The six Area views](./backlog/11-area-views-spec.md)
  answers what a hand-written Fitness page does that the generic layout
  pointed at Fitness does not.
- Whether **Areas ever need nesting**. The list is flat and deliberately
  so, but user-extensibility (02 D5) means it can grow — and a flat list
  of fifteen navigates badly. Not worth deciding on speculation; revisit
  only if the list actually gets long in use.
- **Whether falling behind Pace earns a nudge.**
  [10](./shipped/10-limits-and-allowances.md) D5 made Pace a derived display
  figure and explicitly not breachable. Whether "$30 left and it's only the
  8th" is *pushed* at you is a notification decision, not a modelling one —
  and it lands on the same nudge budget as the D9 breach alert, which is the
  first push here that fires at an unpredictable moment. Graduates once
  [07 — Notifications](./backlog/07-notifications-motivational-nudges.md)
  fixes the nudge surface.
- Whether/how the Task_IQ repo itself is archived or kept after full
  cutover — low priority, revisit once migration is underway.
- Whether the progression economy (XP, level, shields) is exposed on the
  Telegram bot as well as the web UI, and how loudly — graduates once
  [09 — Progression system](./backlog/09-progression-xp-levels.md) fixes the
  economy and [07 — Notifications](./backlog/07-notifications-motivational-nudges.md)
  fixes the nudge surface. Note 02 D10 widened this: per-**Area** XP
  breakdowns are now possible too, so the question is what gets exposed,
  not just where. [04](./shipped/04-telegram-bot-evolution.md) D7 set the
  standing default to argue against: streaks, Goals and XP are **web-only**
  in Telegram, because every text read duplicates a view 05/11/12 are
  designing and the two then drift.
- **Offline viewing.** The Google Sheets app cached offline; a web app
  behind Tailscale does not. With no signal or Tailscale off, nothing is
  viewable — Telegram *capture* still queues, so nothing is lost, but this
  is a real regression against TIQ-0001's phone-native property. A
  read-only service-worker cache is the obvious answer; deliberately not
  designed in [03](./shipped/03-backend-data-architecture.md).
  [04](./shipped/04-telegram-bot-evolution.md) D7 banked a partial floor
  against this — write receipts carry the resulting gauge and `/remaining`
  exists — on the grounds that Telegram is the only surface that survives
  Tailscale being off. [05](./shipped/05-view-grammar-and-widget-kit.md) D8
  banked a second, smaller one: unreachable is now a **designed state that
  names Tailscale** rather than a generic error, so the failure at least
  points at its own one-toggle fix. Neither makes anything *viewable*. How
  much more is worth reaching that way is still open; graduates once
  [06 — UI mockups](./backlog/06-ui-mockups.md) shows how much of a view is
  worth caching.

## Out of scope

- Multi-user / collaboration / sharing features — this stays single
  personal use only (confirmed by the user while charting this map).
