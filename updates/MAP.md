# Wayfinder Map: Life View Task Manager

**Status: reached.** All twenty-one tickets are closed and the fog is
clear — no open tickets, nothing left in "Not yet specified." The spec
below is build-ready; `PLAN.md` is the next artifact, not another ticket.

⚠️ **This map covers v1 and is closed. Work designed after it is not here.**
The largest such body of work is the **strength-training coach**, designed
2026-09-27 from backlog tickets 70 and 71 — four ADRs
([LVTM-0032](../docs/adr/0032-a-session-freezes-the-next-card-in-the-rotation.md)
… [LVTM-0035](../docs/adr/0035-the-volume-band-audits-the-program-it-never-generates-it.md))
and seven tickets (107–113), none of them built yet. It introduces one genuinely
new kind of entity — a **Session** holding a frozen prescription — and the only
economy change since the v1 spec closed. **Read `PLAN.md`'s "RESUME HERE" for
it, not this map.**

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

⚠️ **Where the answer diverged from this framing.** Two items named above
resolved into something other than what they call themselves; the spec uses
the new names throughout:

- *"the six Area views"* — there are **no six bespoke pages**. Every Area
  renders one generic layout ([11 — The six Area views](./shipped/11-area-views-spec.md),
  [LVTM-0017](../docs/adr/0017-every-area-page-is-the-generic-layout.md),
  ⚠️ superseding 02 D6), which is what lets it reach Area #7 too.
- *"the Daily time view and a main dashboard"* — these are **`Today` and
  `Growth`**, split on **act vs review** rather than time horizon
  ([12 — Dashboard, Daily view & calendar heatmap](./shipped/12-dashboard-and-heatmap.md),
  [LVTM-0020](../docs/adr/0020-today-acts-growth-reviews.md)). There is no
  third screen.

## Notes

- **Single personal use only.** No multi-user, collaboration, or sharing
  features — confirmed out of scope for this effort (see below).
- **This repo is self-contained.** Everything a session needs lives here:
  [CONTEXT.md](../CONTEXT.md) for the vocabulary and
  [docs/adr/README.md](../docs/adr/README.md) for every inherited Task_IQ
  decision with its status (carried forward / superseded / reopened). Read
  those, not `../Task_IQ`. The exception that used to exist —
  [08 — Migration](./shipped/08-migration-phased-cutover-plan.md) needing the
  live Sheet — is **discharged**: the Sheet was read once on 2026-08-29, and
  what it showed (⚠️ no completion date on any row) produced
  [LVTM-0016](../docs/adr/0016-the-new-system-starts-empty.md), which imports
  nothing. **No session needs to read the Sheet again.**
- **Port, don't import.** Where Task_IQ code is worth reusing (classifier
  prompts, Telegram plumbing, Google auth), copy it into this repo and own it
  here — never import across the repo boundary. Task_IQ keeps *running*
  during the phased cutover, so a code dependency would couple two live
  systems and make either one unsafe to change. ⚠️ 08 D6/D7 makes that
  runtime overlap **permanent** rather than temporary — the old bot is
  supervised and kept indefinitely as a hot standby — so the rule holds
  forever rather than expiring at cutover.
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
  the grilling tickets; `/prototype` for the mockup tickets (06, 17–21) (and the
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
  progression open for 09. ⚠️ Its migration clause — *maps seven old values by table,
  re-classifies only `Other`* — is **void**, struck by
  [08](./shipped/08-migration-phased-cutover-plan.md) D1: nothing is
  imported, so nothing is mapped. The `Category` → `Area` table survives
  only as the reason `Area` was renamed (D11), which is unaffected.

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

- [13 — Measured Goals: levels vs. sums, and the reading log](./shipped/13-measured-goal-reading-log.md)
  — The ticket priced an append-only reading log against the chart widget it
  drags in. The answer came from a cheaper direction: **`current_value` was
  the one column in this schema where writing a new fact destroyed the old
  one** — a hard delete wearing an `UPDATE`, in a repo whose rule is that
  nothing is hard-deleted. So the log is justified whether or not a chart
  ever ships, which is what let the chart become a separable call
  ([LVTM-0011](../docs/adr/0011-measured-goals-fold-a-reading-log.md)). The
  reframing that did the rest: **`sum` and `level` are two folds onto one
  number, not two kinds of Goal** — both produce a `current`, and adding a
  **`start_value`** makes one formula,
  `(current − start)/(target − start)`, cover ascending and descending
  alike with no direction field, unlike **Allowance**, where a *compared*
  bound made `Cap`/`Floor` real data. That repair mattered beyond this
  ticket: **01 D3's formula was a live bug**, reporting a 197.5 lb weigh-in
  against a 180 lb target as 110% complete. A **Reading** stays its own
  entity beside **Entry** on LVTM-0004's test — an Entry is *period-scoped*,
  a Reading *goal-lifetime-scoped* — and names **exactly one** Goal, since
  the Entry M2M exists for containment and Goals have none. "$500 into
  savings" is genuinely both, and is captured as two operations from one
  message rather than derived either way. Two things were refused for the
  same reason: **the required rate is a derived Pace** (per week, Dated
  Goals only), not a Floor Allowance that would double-log or store derived
  state; and **measured Goals never streak**, because a Shield would forgive
  physiology and a ±2 lb water swing would decide a streak — wanting one
  means a **Habit** linked to the Goal, which was already free. The kit
  grows to **eight** with `MeasureChart`, under all three of 05's rules
  unchanged. Hitting the target **prompts, never auto-closes** — the prompt
  is the celebration, and status is the one thing here that mutates rather
  than appends. Finally, 04 D11's mechanism was checked and **holds
  unchanged**; only its *name* moved, since `GoalProgress` was also a
  widget.

- [09 — Progression system: XP, levels & penalties](./shipped/09-progression-xp-levels.md)
  — The ticket asked how to tune an economy and named the risk that would
  sink it: *"an invented score can become noise you learn to ignore."* The
  answer was to stop it being a score. **XP is growth measured from a
  baseline**, so every figure is windowed — `Σ Δ WHERE ts > baseline`, the
  same fold with different bounds — and **no lifetime total exists anywhere
  in the UI**, because a counter that only ever climbs carries no information
  after month one
  ([LVTM-0012](../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)).
  That reframing came from the user (*"how far have I come from that time"*
  is a comparison, not a counter) and is
  [LVTM-0011](../docs/adr/0011-measured-goals-fold-a-reading-log.md)'s
  `start_value` applied to the whole profile. It paid immediately by
  **dissolving decay** — a lazy month is a *smaller window*, not a
  confiscation, so `Paused`'s holiday principle never has to be traded off.
  The **Level** survives as `Best` for XP: monotonic, never lost, the only
  unwindowed figure, and deliberately coarse so each move is an event — on a
  quadratic 100-level curve expressing **progressive overload**, which gives
  it a job nothing else has, *detecting a plateau* by visibly slowing when
  output stops growing. The second reframing did the rest: forgone XP is only
  definable where a schedule said something was **due**, so run backwards,
  **you can only earn what you could have forgone** — the earn and forgone
  views are mirror images, and the hole in the mirror was exactly the
  trivial-Task farm the ticket feared
  ([LVTM-0013](../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)).
  Anti-gaming is therefore structural, with **no daily cap**, which would have
  punished your best day. Pricing is **per required completion, never per
  period** — a flat per-period rate paid the *same* gym commitment 3:1
  differently depending on which of 01 D5's two schedule kinds you picked,
  a live bug. Rates and weights are **versioned, never overwritten**, which is
  what lets forgone be derived on read without the nightly job mutating
  anything (LVTM-0006 intact) while still pricing history at historical rates
  (01 D13 intact). Losses exist but were narrowed hard: a loss prices **only
  the destruction of accumulated state**, so a spent Shield or a `Paused`
  period costs nothing automatically, **overshoot is never priced** (10 D9's
  handoff — it would tax accurate logging, 13 D5's argument on a different
  gauge), and **you can only lose what you had**, so overdue Goals and
  extensions cost **no XP at all** — ⚠️ amending 01 D13's prose, since
  structure already punishes them permanently
  ([LVTM-0014](../docs/adr/0014-structure-punishes-the-economy-rewards.md)).
  13's two deferred questions fell out of the same test: a **Reading never
  earns** and a measured Goal pays on `Achieved`, so measured Goals need no
  special economy rules whatsoever. Finally the user asked for something the
  ticket never contemplated — *"tell me how to get back on track"* — answered
  as a monthly **LLM coaching note**, ⚠️ the first push in the system whose
  *body* is model-written, and **stored**, because LVTM-0006's converse is
  that anything not re-derivable must be. Three new tables, no new columns,
  nothing derived stored.

- [07 — Notifications & motivational-nudge evolution](./shipped/07-notifications-motivational-nudges.md)
  — The ticket arrived holding **eighteen** candidate pushes against
  TIQ-0003's **two**, and every "settled since" section had added another.
  It closed with **three**. The move was to stop pricing candidates and
  replace the ADR's *enumeration* with a test that generates the list:
  **a push is a question; a fact is never pushed**
  ([LVTM-0015](../docs/adr/0015-a-push-is-a-question.md)) — because a list
  must be defended item by item forever, while a rule defends itself, and at
  eighteen the enumeration had already stopped protecting anything. The test
  was not invented: 04 D7 (the breach rides a receipt), LVTM-0009 (a nudge
  you cannot answer in place is one you learn to ignore) and 13 D7 (the
  prompt *is* the celebration) were the same distinction in three
  vocabularies. It resolves into **four surfaces at four prices** — receipt
  (free, you sent the message), push (**scarce**), Check-in line (cheap),
  dashboard (free) — and the test for the scarce tier is deliberately *not*
  importance: a level-up is important and needs nothing back. The apparent
  cost, that **no win is ever its own push**, dissolves structurally rather
  than luckily: **every win is caused by a write you performed**, so
  level-up, milestone, target-reached, breach and Unclassified all ride the
  receipt of their own cause and land in the same second, at zero cost —
  09 D13's call, generalised, dissolving four candidates without pricing
  them. Questions batch into **two** slots, not one, because 10 D9's logic
  splits them: a question about the *past* keeps, one about the *present*
  has exactly one useful hour — hence a morning **Check-in** and an evening
  **Last Call**, both conditional, so **a good day is one push**. The only
  schedule-breaker is the **Reminder**, ⚠️ now load-bearing since 03 D9
  dropped Calendar and it no longer *shares* the job of surfacing a timed
  Task. Two bounds stop it rotting, both reusing machinery that existed: the
  Check-in **caps at three questions** ranked by stake (nine at 08:00 is a
  message nobody answers) — which ⚠️ **amends CONTEXT.md's Overdue "daily
  nudge"**, since an aging Overdue Goal now fades on its own, LVTM-0014
  applied consistently (structure already punishes it; the notifier need not
  too) — and **Pace** is rate-limited to **once per period** by 03's
  existing `(kind, entity, period_start)` dedupe, so it *structurally cannot
  repeat*, leaving 10 D5 and 13 D4's non-breachable Pace untouched. Slots
  are **windows**, which doubles as quiet hours, so no do-not-disturb
  setting exists. The original ask — quotes and clips — was the one thing
  D1 made awkward (a quote is the purest *fact* here), and it ships riding
  the two slots: **derived history first** (a fold, free, inexhaustible),
  then curated quotes and clips, where clips store a Telegram **`file_id`**
  rather than a video, so the library costs no disk, no API and no new
  dependency, and **`seen` is an append-only log, never a column**. ⚠️ And
  the headline expectation was wrong in the good direction: 07 asked whether
  it reopened TIQ-0003 and the answer is **no** — the ADR gains one kind,
  keeps its prohibition on model-decided *timing*, and is **resolved**.

- [08 — Migration & phased cutover plan](./shipped/08-migration-phased-cutover-plan.md)
  — The ticket was written as a data-engineering problem: a column mapping, an
  importer, an `AUTOINCREMENT` hazard, a per-row API cost, and every "settled
  since" section had added another warning to it. **Reading the live Sheet
  dissolved most of them before the grilling started.** 66 rows, **54 of them
  dead**; the `Other` pile that owed ⚠️ *one LLM call per row* is **four** rows,
  two deleted, and the live two are `test123` and a landlord's phone number;
  `Learning` had **zero** rows, so two of the mapping table's eight lines mapped
  nothing. Then the fact none of tickets 01–13 knew: ⚠️ **Task_IQ never recorded
  a completion date** — `set_status` writes `Status` alone and `Timestamp` is
  *capture* time — so a `Done` row says only *"this happened sometime."* **No
  heatmap, no streak, no XP is backfillable at any price**, and every argument
  for importing history died on it. The user's answer went further than the
  evidence had to: *start fresh*, so the store begins **truly empty** — not even
  the 5 live Open Tasks, which is easier to accept once you notice **two of the
  5 Parked Ideas are this project**
  ([LVTM-0016](../docs/adr/0016-the-new-system-starts-empty.md)). That deletes
  work rather than answering it: the mapping table, the re-classification cost
  and ⚠️ the `sqlite_sequence` bump — *"the single most likely way to silently
  corrupt the migration"* — are **void**, the last of them a hazard
  *manufactured by the solution*, since only an explicit-id insert could trip it.
  The reframing that carried the rest: **an empty start makes big-bang cutover
  the safe option**, because rollback is normally dangerous only when it strands
  data in two systems, and Sheet data is already written off — so 04 D13's
  *"rollback is a chat, not a deploy"* is **free**, and would have conflicted
  outright had history been ported. The user chose the full v1 behind one switch,
  ⚠️ which makes **06, 11, 12 and 14 blockers of the cutover date itself**, and
  accepts that every ADR here reaches production unvalidated. Parity checking
  died with the second copy of the data, so the gate is a **two-week dogfood**
  instead — and because the new bot is texted for real throughout, ⚠️ **the
  window is not a rehearsal but the start of the real history**, making the flip
  no data event at all, merely the moment double-texting stops. Two honest gaps
  are recorded rather than smoothed: the monthly Allowance close and the coaching
  note **never occur inside fourteen days**, and the comparison arm **exists for
  Items only**, since the old bot cannot represent a Goal, Habit, Allowance,
  Entry or Reading. Two gate orderings this ticket owed were corrected — the old
  Digest is silenced at dogfood **start** (07 says the Check-in cannot be
  evaluated against a competing digest, and evaluation is the window's whole
  purpose) and backups run from **day one**, since 03 D10's "before the first
  write" now binds a fortnight earlier. Finally the map's own fog cleared:
  Task_IQ is **kept, supervised, indefinitely** — it turned out to be running
  unsupervised in a foreground shell, and ⚠️ silencing its Digest removes the
  only heartbeat that would reveal its death, which would have left the dogfood
  believing in a comparison arm and a fallback it did not have.

- [11 — The six Area views](./shipped/11-area-views-spec.md)
  — The ticket asked what each of six bespoke pages shows. **None of them is
  bespoke.** 05 D5 had licensed that outcome as "cheap rather than
  embarrassing"; what this session found is that it is *correct*, because
  every candidate for hand-writing turned out to be an improvement the
  **generic** layout should have had — so it reaches Area #7 too
  ([LVTM-0017](../docs/adr/0017-every-area-page-is-the-generic-layout.md),
  ⚠️ **superseding 02 D6**). The move that made it decidable came first and
  from the user: an Area page is a **review surface**, not part of the daily
  loop, because *"how much am I still allowed today"* already has two faster
  answers — the dashboard, and the bot, where 04 D7 puts the gauge in every
  receipt and `/remaining` survives Tailscale being off. ⚠️ That **re-scopes
  10's "primary widget"** claim rather than withdrawing it: the gauge is
  primary on the dashboard, and the same Allowance renders here as a
  **streak**, which needed no new component because the window *is* the mode
  switch — one entity, one kit entry, two readings, and a standing rule that
  a time horizon never buys a widget
  ([LVTM-0018](../docs/adr/0018-the-window-is-the-mode-switch.md)). The
  second reframing did the rest: **a Goal absorbs what serves it**, so body
  weight stops being three widgets from three entities and becomes one block
  holding its chart, its weigh-in Habit and its calorie Cap
  ([LVTM-0019](../docs/adr/0019-a-goal-absorbs-what-serves-it.md)) — which is
  10 D11's *"they show as what serves it"* finally carried out, dissolves
  13 D6's unplaced `MeasureChart` (it is inside the Goal, not in the order),
  and ⚠️ **amends 02 D4** by deleting the separate contributing group, whose
  members now nest under the Goal they serve wearing their home Area as a
  badge. The one apparent exception argued hardest and lost: `Career` exists
  *because it loses to Work*, and naming the thief looked like the missing
  test — *a bespoke page earns itself when it needs data outside its own
  scope* — until 09 D1 was checked and its share turned out to be a
  percentage **of the whole economy**, so the widget was already reading
  every Area and the rival is one more row from the same `GROUP BY`. It
  became the kit's **ninth** widget, `AreaShare`, with the rival **computed**
  rather than named so it survives 02 D5's renames and merges. The order is
  enumerated at last — share as a two-line **header**, then Goals, Streaks,
  Tasks — with the header form settling the multi-Area case for free (a share
  of three Areas has no referent, so it omits under 05 D5). Actions are
  **fully inline**, which conflicts with nothing once you notice 02 D8 said
  re-tagging is *web only* and LVTM-0009 only widened it; Entry logging,
  removed as a side effect of losing the gauge, returns on the streak's
  **today cell** — the one square whose outcome is still undecided. And the
  ticket's own premise was dead on arrival: it said design for Leisure being
  near-empty, but ⚠️ **LVTM-0016 makes all six Areas empty on day one**, so
  empty is 05 D8's reason plus one create affordance, and a share with a zero
  denominator is **omitted, not rendered as 0%**. First ticket on this map to
  add **no table and no column** — and this map's oldest fog patch, *whether a
  user-built view can ever be promoted to a bespoke one*, is **dissolved**
  rather than answered: with no bespoke pages, promotion is a non-question.

- [12 — Dashboard, Daily view & calendar heatmap](./shipped/12-dashboard-and-heatmap.md)
  — The ticket's own framing was the obstacle. It asked *"Daily vs Dashboard:
  two screens or one?"* as a question about **time horizon**, and every other
  open question hung off the answer. The seam runs the other way: **act vs
  review**, and *"Dashboard"* was one word doing two jobs — so there are two
  screens, `Today` and `Growth`, and no third thing
  ([LVTM-0020](../docs/adr/0020-today-acts-growth-reviews.md)). That fills
  05 D4's deferred slots at last — **three**, `Today · Growth · Areas`, with
  ⚠️ **no `/inbox` slot**, since a permanent badge in the chrome is how
  Task_IQ's `Other` became a junk drawer. The split came from 07 rather than
  invention: chat already owns *what needs an answer*, and its Check-in
  **pushes the morning** at 08:00 through Tailscale-proof chat, so Today's
  unique job is not the 7am glance but **the screen you open before deciding
  something** — which is why the live gauges take its fold and `Growth` sits
  at the same altitude as 11's Area pages rather than above them. Both
  headline questions were then answered by changing the *form* instead of
  adjudicating the *contest*. **"How many gauges before it is wallpaper" is a
  question about the size of a gauge, not the number** — as a card it is
  wallpaper at four, as a dense row it is legible at eight — so `pinned` +
  urgency (05 D3) goes back to **ordering rather than excluding**, uncapped.
  And *"how does a breached Allowance rank against an overdue Goal"* is a
  contest neither should enter: run LVTM-0015 backwards and **a breach is
  caused by your own write**, so 04 D7 already told you in the same second and
  it does not decay, while an overdue Goal is caused by **time passing**, the
  one event class producing no write at all. That generated a rule where the
  ticket expected a ranking — **the alert zone holds a persistent, decaying
  condition that nothing will re-announce**
  ([LVTM-0021](../docs/adr/0021-the-alert-zone-admits-what-nothing-re-announces.md))
  — which admits exactly two things, excludes at-risk streaks and near-bound
  Caps without argument (Last Call re-announces both), and needs **no tuned
  threshold** for `Unsorted`, whose row therefore never nags. The user
  overrode the recommended cap and took the zone **uncapped**, which turned
  out to be the more consistent call: LVTM-0014's *structure punishes* is the
  layout delivering the punishment, and 07 D9 stripped the Overdue Goal's push
  **on the assumption this pin was strong**. It generalised into **`Today`
  truncates nothing** — ⚠️ a page with no fixed height, which makes a card
  grid unbuildable for [06](./shipped/06-ui-mockups.md). The heatmap got the
  same treatment: the ticket asked "Habits only, or Tasks too?", presuming a
  **count**, which is the trivial-Task farm LVTM-0013 killed, rebuilt in
  pixels where the economy cannot reach it. **`satisfied ÷ required` makes it
  the XP economy drawn** — one fold, two renderings, unable to disagree
  ([LVTM-0022](../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)) — with
  its load-bearing state being that ⚠️ **a day with nothing due must never
  look like a day you failed everything**. Three inherited questions
  **dissolved**: there are **no Area tiles anywhere**, so six-plus Areas never
  compete for a dashboard; a scope switcher is a second navigation system
  under 05 D3/D10; and shield pools, best streaks and slip counts are facts
  about **one entity**, so they belong on its row, not in a section here. A
  fourth was refused with a reason — 10 D10's breached-vs-missed cell, since
  LVTM-0014 forbids *pricing* overshoot and a darker permanent square is a
  display that punishes accurate logging. ⚠️ Reading LVTM-0019 strictly turned
  out to **empty this screen** (linked Habits and Caps would vanish, making
  linking a punishment), so it is **amended to a per-surface composition
  rule**. **No schema additions — the third ticket running.** But specifying
  `required(day)` forced *what was required in the past*, and the answer is
  ⚠️ *whatever the row says today* — 09 D7 versioned the **multiplier**
  (`weight`, `xp_rates`) and left the **quantity** mutable, so tightening a
  Cap silently re-judges every past period, with LVTM-0006 making it worse
  because no stored verdict shields history. Filed as
  [15 — Versioning the counterfactual](./shipped/15-versioning-the-counterfactual.md):
  **a correctness bug in shipped 09 and 10**, found because the heatmap would
  let you watch your record redraw.

- [14 — What "stake" means when ranking the Check-in's three questions](./shipped/14-checkin-stake-ranking.md)
  — **Stake is a tier, not a magnitude**
  ([LVTM-0023](../docs/adr/0023-stake-is-a-tier-not-a-magnitude.md)): rank by
  what the answer *does* — **repair › prevent › exit** — with magnitude
  breaking ties only *inside* a tier. Forgone XP was the trap the ticket
  predicted and then some: it misprices **all three** candidates, each for a
  different reason. ⚠️ The ticket's *own* proposed tier
  (`can-still-act-today` first) turned out **backwards** — 04 made backdating
  free and unbounded, so a Habit backfill *retroactively re-folds the streak*
  and is the one question that can undo a loss already taken. In a system that
  stores nothing derived, "can still act" is a **constant, not a tier**.
  Magnitude is **LVTM-0014's loss formula unchanged**, which is
  weight-aware, adds no new number, and — alone among economy reads — sums
  booked **Ledger** rows rather than `xp_rates`, so it is **immune to
  [15](./shipped/15-versioning-the-counterfactual.md)**. ⚠️ It also means a
  **Shield zeroes stake**: a 47-day streak with two shields ranks below a
  four-day streak with none, which is the shield doing its job. Starvation is
  bounded by the **dedupe key that already existed** —
  `(kind, entity, period_start)` — so a backfill is asked once per period and
  an Overdue Goal keys on its **`target_date`**, making an **extension the
  thing that re-earns the question**; 07 D9's "fades on its own" stops being a
  hope. The exit tier **reuses 12 D6 verbatim**, so the push and `Today` can
  never name a different worst Goal, and the **Last Call needs no second
  function** — its candidates are all tier 2, so only magnitude bites. Three
  defects in shipped work fixed on the way: 07 D9's `+N more →` pointed at
  **`/inbox`, which held only capture queues** (it widens to *"awaiting your
  answer"*, the only home an un-repaired period has); an **unlogged Cap
  closed `met` and silently paid XP** (now a backfill); and the Last Call's
  singular "the at-risk question" becomes **≤ 3**. ⚠️ One defect found and
  deliberately *not* fixed —
  [16](./shipped/16-backdating-cannot-restore-xp.md), **since closed**, which
  found that this ticket's magnitude had a second problem it could not have
  seen: nothing was permitted to *write* the unlogged Cap's earn either.

- [15 — Versioning the counterfactual](./shipped/15-versioning-the-counterfactual.md)
  — A correctness ticket that expected to be mechanical and was not. The field
  list was **wrong in both directions**, and the part the ticket called *"the
  genuinely undecided part"* — what a mid-period change does — **dissolved**:
  you split the **bound**, not the period, so a month edited on the 14th is
  judged at `2400×(14/30) + 2100×(16/30)` and still yields **one verdict, one
  streak outcome, one heatmap mark**. Splitting the period would have put two
  verdicts in a cell [LVTM-0022](../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)
  defines as one mark per day, and pro-rated a daily Cap by the hour. The edit
  day itself always falls on the **old** value, or tightening a Cap at 3pm
  fires a Breach receipt for calories that were compliant when you ate them —
  this ticket's own wrongness, one day wide. Following 07's lesson, the output
  is a **test, not a column list**: a field is versioned **iff
  `mark(day) = satisfied ÷ required` reads it**
  ([LVTM-0024](../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)),
  which widens 09 D7's *prices the counterfactual* to *is read by the fold* and
  so catches three fields the ticket never listed — ⚠️ and they are the severe
  ones, because they do not re-price history, they **erase** it: `Habit.state`
  (pause today and every past period becomes not-due, greying the heatmap
  backwards), `Allowance.active`, and `Task.due_date` (move Monday's missed
  Task to Friday and the miss heals — LVTM-0013's trivial-Task farm in
  reverse). ⚠️ **So the bug reaches 01, not just 09 and 10.** The test also
  *excludes* cleanly, with no judgement call: `area` stays mutable, so
  re-filing re-files history, which is what filing means. D1's blend rule then
  does a second job as the sorting criterion — **blendable → versioned,
  non-blendable → refused** — so `direction`, `period` and `schedule_kind` are
  archive-and-recreate, since a streak spanning Cap-then-Floor is not a number;
  ⚠️ which incidentally *saves* the **Anchor**, because a Habit can now never
  change schedule kind and CONTEXT's *"set once and never moved"* survives
  untouched. `Pause` and `active` were never configuration at all and become a
  dated **interval log** and an `archived_from` **date** — the column form
  (`paused_from`/`paused_until`) would let a second holiday erase the first,
  *the bug inside its own fix*. Versioning then created a mirror-image failure
  nobody had predicted — a **typo becomes permanent** — so a version is
  **edited in place**, which puts the whole weight on the UI: superseding is
  the default and correcting is a separate, quieter action, and the app must
  **never infer** which was meant. Finally the map's fog resolves as **two
  decisions, not one**
  ([LVTM-0025](../docs/adr/0025-a-correction-differs-a-backfill-completes.md)):
  exactly **two acts** can move a closed verdict — a **correction** (*it was
  different*) and a **backfill** (*it was incomplete*) — so ⚠️ `best_streak`
  re-folds and may **fall** on the first but is **never** lowered by the
  second, since 14 D1's Cap backfill would otherwise make *logging yesterday's
  forgotten dinner* cost a 200-day record, which is 09 D8's refused
  overshoot-pricing argument on a third gauge. That closed set is exactly what
  [16](./shipped/16-backdating-cannot-restore-xp.md) said it lacked — a named
  author for the repair write — so 16 narrows from open-ended to two priced
  cases. ⚠️ **16 then found it needed neither**: the repair write does not
  exist, because the Ledger does not. Four new tables, and ⚠️ **two columns deleted** from shipped
  entities. LVTM-0022's caveat that its fold *"is not stable over
  configuration changes"* is **discharged**.

- [16 — Backdating restores the streak but not the XP](./shipped/16-backdating-cannot-restore-xp.md)
  — The last correctness bug in shipped work, and it **dissolved rather than
  resolved**. The ticket asked what a compensating Ledger row should cost, and
  listed four options; the one it **struck** turned out to be the answer.
  *"Fold XP instead of banking it"* was ruled out as reversing 01 D13 — but
  01 D13's fear (*"you never wake up three levels lower because a rule
  changed"*) had already been answered by different machinery: 09 D6 built
  `xp_rates` and `entity_weights` as **as-of-the-date** lookups and
  [LVTM-0024](../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)
  widened that to every field the fold reads. **Retuning already could not
  re-price last March**, so the baked delta had stopped protecting anything
  and kept only its cost: a frozen number about a fact that can still move.
  That is the whole bug, and 09 D6 had written the sentence that dissolves it
  — ⚠️ *"the table exists solely to price the counterfactual"* is now wrong in
  the useful direction. So **there is no Ledger**; the table is **deleted** and
  XP folds from the domain logs like the streak, the heatmap and `Remaining`
  ([LVTM-0026](../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md)) — which
  makes [LVTM-0022](../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)'s
  *"one fold, two renderings, unable to disagree"* true **literally** rather
  than by discipline. Three of the four open sub-questions then dissolved
  unanswered (the repair rate is as-of-the-date by construction; milestones and
  shields re-fold themselves; Best is `max(stored, fold)`), and the fourth — a
  **staleness bound** — died on LVTM-0025's own test, since no argument against
  a stated number exists. Two bugs it was not looking for fell out of the same
  move: ⚠️ **the earn at period close had no author** (09 says *award at close*,
  03 D8 says *the nightly job mutates nothing*, and 14 D1's unlogged Cap day
  earns XP with **no user write anywhere**) — which stops existing rather than
  being adjudicated — and ⚠️ **a stamped `area_id` cannot survive an Area
  merge**, pointing at a deleted Area and leaving `Growth`'s breakdown unable
  to sum to 100%, which **supersedes 02 D10** and takes 05 D7's sweep safety
  with it (the batch-undo was always the real one; the preview now shows the XP
  that moves). The hard call was the honest logger: a Cap backfill revokes a
  fake win **and** books the break loss, ~−510 against a ~1,100 window. That
  looks like 09 D8's refused honest-logging tax and is not — **09 D8 refused a
  penalty scaled by a number you report**, and this one is scaled by nothing you
  report, so a backfill costs *exactly what logging on the day would have cost*.
  The soft option (revoke the gain, suppress the loss) was rejected because
  suppressing requires knowing *how* a break was discovered — per-period
  provenance, the very stored state being deleted. What protects the logger is
  instead LVTM-0006's carve-out, restated as a class: **high-water marks are
  stored, folds are not**
  ([LVTM-0027](../docs/adr/0027-high-water-marks-are-stored-folds-are-not.md)),
  covering `best_streak` twice and a new global `xp_high_water`, all three moved
  by LVTM-0025's three branches verbatim — ⚠️ so **LVTM-0012's Level can now
  fall, on a Correction only**. One divergence survives by design, in the one
  place a fold cannot reach: the **coaching note**, stored because it is not
  re-derivable. ⚠️ The session recommended leaving it (a dated document, not a
  rendering of a number); the user **overrode** that and it **regenerates** —
  async after the repair so 04 D7's receipt still lands instantly, and
  **appended**, never replacing, so advice you read and acted on stays readable.
  **Net schema: −1 table, +2 date columns, +1 scalar** — the first ticket on
  this map to delete one.

- [06 — UI mockups](./shipped/06-ui-mockups.md)
  — The last blocker of the cutover date, resolved by **building all four
  candidate directions as live prototypes** rather than describing them, each
  rendering the *same markup* across Today (clean and bad), the heatmap and the
  Area page — because 12 D9 and 11 D6 had already fixed the section order, so
  only voice, marks, type and encoding were ever on the table. The winner is
  **Sodium instrument in its light theme**: a near-neutral ground, a single
  sodium-amber signal, Archivo with IBM Plex Mono for every figure
  ([LVTM-0028](../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)).
  Two of the ticket's own fears turned out to be already-answered, and finding
  that out was most of the value. ⚠️ **The heatmap's "six states in ~10px"
  constraint does not exist** — 12 D10 fixes the grid at 7 columns with weeks
  running downward, which on a 390px phone is a ~30px cell, not 10px; the first
  build rendered it full-bleed at **50px** and it ate the whole screen, so the
  real constraint is the opposite one, that the grid must be **width-capped**.
  12 D15's refusal of a breach mark survives on its first reason (a permanent
  darker square functions as a punishment) but its pixel-budget reason is void.
  And ⚠️ **all four directions encoded the six states by shape, not hue** —
  forced, not stylistic, since colour-blind-legible-in-both-themes removes hue
  as a carrier — so choosing a direction never put the heatmap at risk and a
  later re-skin cannot either. The choice of *light* was not cosmetic either:
  Sodium was built dark-first, and re-anchoring caught two tokens failing AA as
  a derived secondary, leaving the rule that **each theme is solved against its
  own ground, never inverted**. Drawing it also caught `Discretionary`
  truncating to `Discretion…` in a gauge row, and confirmed the bad March reads
  as a page you scroll rather than one that broke. ⚠️ The ticket settled the
  **language** and proved it on four surfaces; the remaining twelve graduated
  into 17–21, which all inherit it.

- [17 — Forms, sheets & the correction affordance](./shipped/17-forms-sheets-and-corrections.md)
  — The first of the five surfaces graduated from 06, drawn as three
  click-through variants for the two surfaces carrying a real tension —
  Surface 1 (the deep-linked create form) and Surface 3 (supersede vs.
  correct) — plus one confident design for Surface 2 (the `LogEntry` sheet,
  whose shape 10 D7/D8 had already pinned). The winning create-form shape
  concentrates friction in one bordered "Set once" card holding `direction`,
  `schedule` and `period` — the only fields this form ever sets, per 15's
  archive-and-recreate rule — cut out from the everyday-editable fields
  around it, rather than distributing a lock tag per field or gating them
  behind an extra step. The `LogEntry` sheet needed no contest, only a build
  fix: both entry points (a Today gauge's `+`, an Area streak's dashed today
  cell per 11 D8) now raise it, not just the first gauge row. ⚠️ **The real
  find was Surface 3**: naming both "Change (from tomorrow)" and "Fix a past
  entry" as always-visible, explicitly-labeled buttons beat hiding correction
  behind a text link or burying it in the version-history strip — but only
  once "Fix a past entry" was **visually de-weighted**, smaller and outlined
  beneath the full-weight primary button. A first draft gave both equal
  prominence on purpose, to test the risk
  [LVTM-0025](../docs/adr/0025-a-correction-differs-a-backfill-completes.md)
  warns about, and confirmed it: equal weight reads as "two normal ways to
  edit," exactly the inference that ADR forbids. Filed as a **clarification**
  of LVTM-0025 rather than a new ADR — "quieter" means differentiated visual
  weight, not necessarily hidden.

- [18 — Curation surfaces: the queues, the sweep, the library](./shipped/18-curation-surfaces.md)
  — The second of the five surfaces graduated from 06, drawn as one live
  prototype covering all four: `/inbox`, the grouped sweep preview, the
  Areas hub, and the Motivation library. Two of the four had a shape 05
  already settled (`/inbox`'s two-queue ordering, the hub's pinned-then-list
  layout), so each got one confident design checked at two data densities
  instead of a contest. The other two carried a real, ticket-named tension
  and got three variants apiece. ⚠️ **The sweep's new XP line** — needed
  because 16 D5 made a sweep re-attribute historical XP with no Ledger left
  to shield it — resolved to **neither** of the two single-number answers: a
  header aggregate ("moves 400 XP into Reading") *and* a muted per-group
  secondary line, together, because a lone inline number on the collapsed
  row competed with the item count and read like a reward rather than the
  neutral re-attribution it actually is. ⚠️ **The un-previewable Telegram
  clip** — a `file_id`, never a file, so no thumbnail can exist — resolved to
  a **Telegram bridge**: a metadata-only row plus an explicit "Open in
  Telegram" hand-off, turning what could only ever be a limitation into a
  routed capability instead of a dead end. That costs one small addition
  beyond 07 D4's spec: the clip's message link has to be stored alongside
  its `file_id`, not just the id alone, so the bridge has somewhere to
  point. Everything else — the batch-undo round trip (05 D7/16 D5), the
  drained-Inbox win state (05 D8), the fold behind "shown recently"
  (`motivation_shown`, never a stored `seen` flag) — carried through
  unchanged from the ticket's own brief.

- [19 — Growth in full](./shipped/19-growth-view-in-full.md)
  — The last surface graduated from 06, drawn as one live prototype covering
  the five things 12 D12 left undrawn: the merged growth panel, Lost/Forgone,
  the Level, the coaching archive, and the measured-Goal target-reached
  prompt. Three carried a ticket-named tension and got a three-way variant
  contest; the Level and the archive had a shape already settled (09 D3,
  16 D5) and got one confident design each, checked at two states. ⚠️ **The
  merged panel resolved to horizontal-scroll window chips over a compact
  hero**, trading the guarantee that all four windows show at once for a
  shorter panel — chosen over both a fixed 4-up segment with roomier
  two-line Area rows and the same segment with 12 D8's single-line dense
  rows. Proven directly in the build: `All`'s `since` date is a real
  calendar date (launch day), never "the beginning of time," which is what
  keeps it from reading as the lifetime total LVTM-0012 forbids. **Lost/Forgone
  resolved to stacked rows, each carrying its own definition** — 09 D4's
  "must not read as one number doubled" turned out to be a words problem,
  not a layout one: explicit differing definitions are what separates the
  two events, and the side-by-side twin-card variant was rejected for
  reproducing the exact doubled-number failure 09 D4 named. The Level drew
  a milestone marker with **no filling bar at any state** — discrete dots
  for milestones passed, never a fractional distance to the next one — and
  the coaching archive reused 17's version-strip shape for a **generated**
  document instead of a configured number, keeping a superseded note
  readable beneath the current one after a 16 D5 repair. ⚠️ **The
  target-reached prompt broke from LVTM-0028 on purpose**: of three tones
  built, the **celebratory takeover** won over both a minimal confirm and a
  restrained `--good`-accented mark, on the explicit argument that 13 D7
  names this as the one screen where tone matters more than density. It is
  recorded as a scoped, one-screen exception to Sodium's near-black-
  plus-one-accent restraint — not a precedent, and it adds no third
  typeface. [21](./shipped/21-empty-states-and-app-shell.md) is now fully
  unblocked.

- [20 — The two Telegram message shapes](./shipped/20-telegram-message-shapes.md)
  — Not a web screen, so the ticket asked for something 06 never had to
  answer: how do three stake-ranked questions, a quote and four fact lines
  read as one Telegram message without becoming a wall? The ticket didn't
  name the real obstacle; the build found it — **a Telegram inline keyboard
  attaches below an entire bubble**, so any two questions sharing a bubble
  are forced to share one keyboard, disambiguated by label, and every fact
  line and the quote get pushed above the buttons whether they're read or
  not. Three variants were screen-tested against a live iPhone-SE fold: a
  single-bubble "one card" **failed outright**, its keyboard landing ~140px
  past the fold; a tier-weighted hybrid gave the top question its own bubble
  but reintroduced the same label-matching cost one tier down. ⚠️ **Paired
  bubbles won**: a silent context bubble, then each question in its own
  bubble with its own unambiguous keyboard, then one silent trailer holding
  every fact line and the quote — six bubbles sent as one burst, only the
  first buzzing, which keeps 07 D2's "one interruption" true literally
  rather than by bubble count. It also solved the ticket's fact-vs-question
  requirement for free: a fact line carries no keyboard at all, so it cannot
  *look* answerable in a client whose styling this project doesn't own — a
  stronger guarantee than any font-weight trick. The Last Call and the
  1st-of-month Check-in both inherit the shape unchanged; the 1st only swaps
  what rides the silent trailer, the coaching note in place of the quote. No
  new ADR — CONTEXT.md's `Check-in` and `Last Call` entries gained one line
  each naming the delivery shape. **21 is now the map's only open ticket.**

- [21 — Empty states & the app shell](./shipped/21-empty-states-and-app-shell.md)
  — The cross-cutting pass, deliberately last, and the map's final ticket.
  Four sub-questions, each its own surface, but only one carried a real
  tension: two of the four empty/failure states — **empty-and-broken** and
  **unreachable** — were never drawn at all, and had to share a palette
  [LVTM-0028](../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)
  had deliberately kept thin. ⚠️ **`--bad` widens from "a breach" to "a
  breach or a real failure," never to "routine"** — empty-and-broken borrows
  the alert treatment because a genuine fetch failure earns it, while
  unreachable stays in a neutral zone, since LVTM-0005 makes it routine
  rather than a crash and naming Tailscale plus Retry is the point, not an
  apology. Filed as an addendum on LVTM-0028, not a new ADR. The other three
  sub-questions each had a shape already mostly settled and needed one
  confident design apiece: day one draws
  [11](./shipped/11-area-views-spec.md) D10 directly, and a page with two of
  seven sections populated stays legible because the five empty ones reuse
  the *same quiet, undecorated* empty-and-correct treatment — nothing on the
  page competes with empty-and-broken's alarm colour, so real gaps never
  read as a bug. The app shell needed no contest at all:
  [LVTM-0005](../docs/adr/0005-single-vps-sqlite-tailscale.md) already means
  there is no login screen to design, so the only real work was an icon and
  confirming a chrome-free standalone launch. And the offline cache — the
  map's oldest open fog patch — sized exactly where the ticket's own
  reasoning pointed: **`Today` and the app shell chrome are cached
  read-only; `Growth` and all six Area pages stay dark without Tailscale**,
  since [07](./shipped/07-notifications-motivational-nudges.md)'s Check-in
  already carries the day ahead, at-risk streaks and the coaching note into
  chat, and [04](./shipped/04-telegram-bot-evolution.md) D7 keeps
  `/remaining` alive there too — `Today`'s live gauges were the one real
  browsing gap left to close, and closing it uses D1's own unreachable
  treatment rather than a second failure design. **The map has no open
  tickets after this one — the destination is reached.**


## Not yet specified

- Whether **Areas ever need nesting**. The list is flat and deliberately
  so, but user-extensibility (02 D5) means it can grow — and a flat list
  of fifteen navigates badly. Not worth deciding on speculation; revisit
  only if the list actually gets long in use.

## Out of scope

- Multi-user / collaboration / sharing features — this stays single
  personal use only (confirmed by the user while charting this map).
