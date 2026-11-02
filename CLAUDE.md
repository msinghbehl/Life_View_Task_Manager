# Life View Task Manager — Project Instructions

## What this is
A personal, single-user hub for tasks, long-standing to-dos, goals, and
habits/streaks — daily to-dos, work tasks, and life goals (fitness, finance,
professional) all in one place, with per-domain views and a main dashboard.
Successor to **Task_IQ** (sibling repo, `../Task_IQ`), which is a working
Telegram capture bot storing everything in a Google Sheet. This project
replaces that backend and adds goals/streaks/dashboards/views on top, via a
**phased cutover** — Task_IQ keeps running until each phase is trusted.

The live decision map for this evolution is [updates/MAP.md](./updates/MAP.md)
(built with the `/wayfinder` skill). Read it before picking up any ticket.

## Status
**Built, dogfooding, and past its first stabilization pass.** All twenty-one
map tickets resolved first (below), then all ten build phases shipped
(`updates/shipped/22`–`31`), then a from-scratch audit against every shipped
phase found and closed real defects — see "Post-launch stabilization" below
for what that pass found and fixed. The wayfinder map itself:

All twenty-one map tickets have resolved — domain model (01),
categorization (02), limits & allowances (10), backend & data
architecture (03), Telegram bot evolution (04), view grammar (05),
measured Goals (13), progression (09), notifications (07), migration
(08), area views (11), dashboard & heatmap (12), Check-in stake
ranking (14), versioning the counterfactual (15), backdating
vs. XP (16), UI mockups (06), forms, sheets & the correction
affordance (17), curation surfaces (18), **Growth in full (19)** and now
**the two Telegram message shapes (20)** — producing twenty-eight ADRs, a
settled stack, a settled capture surface, a settled view grammar, a settled
measure model, a settled XP economy, a settled notification surface
**including how its questions rank**, a settled cutover plan, **one Area
layout instead of six**, **two cross-Area screens instead of a dashboard**,
a history that **no longer rewrites itself when you retune a commitment**,
**no Ledger at all** — the economy having become a fold like everything else
derived — a settled visual language, a **named-but-secondary shape for the
correction affordance** — clarifying rather than amending
[LVTM-0025](./docs/adr/0025-a-correction-differs-a-backfill-completes.md) —
**a sweep preview that shows its XP blast radius as a total plus a
per-group breakdown, and an un-previewable Telegram clip that bridges back
to Telegram instead of dead-ending** (18), **every surface of `Growth`
beyond the heatmap** — the merged panel drawn with a horizontal-scroll
window picker, Lost/Forgone differentiated by words rather than layout
alone, the Level as a milestone marker with no progress bar, a
version-stripped coaching archive, and one deliberate, scoped exception to
Sodium's restraint for the measured-Goal target-reached prompt (19), and now
**the Check-in and Last Call delivered as paired Telegram bubbles** — one
question per bubble with its own unambiguous keyboard, only the first
buzzing, facts and the quote riding a silent trailer that carries no
keyboard at all and so cannot look answerable (20), and finally **empty
states & the app shell (21)** — the cross-cutting pass drawn deliberately
last, once every other surface existed to check it against. It settled the
four empty/failure states as one small shared component (`--bad` widening
to cover a genuine technical failure, but never a routine one — unreachable
stays neutral and only names Tailscale), confirmed day one and a
two-of-seven-sections page both still read as designed rather than broken,
found there was nothing to design for the app shell's login screen because
[LVTM-0005](./docs/adr/0005-single-vps-sqlite-tailscale.md) means there
isn't one, and sized the offline cache at exactly `Today` plus the app
shell chrome — `Growth` and the six Area pages stay dark without
Tailscale, since 07's Check-in already carries the day's essentials into
chat. **Every known correctness bug in shipped work is closed, and the map
has no open tickets and no unresolved fog.**

**The destination is reached**: a complete, build-ready v1 spec, including
UI mockups for every view — that spec is what phases 1–10 built. See
`PLAN.md` for where things stand now and what's still open.

### Post-launch stabilization (2026-09-05)

Once all ten phases had shipped and the app was actually running (host: a
Mac standing in for the VPS, per
[docs/provisioning-guide-mac.md](./docs/provisioning-guide-mac.md)), a
from-scratch audit re-checked every phase against its own spec rather than
trusting prior "done" reports, followed by an adversarial review of every
fix the audit produced. Two real, user-reproduced bugs were the trigger:
a fully-created Habit/Allowance/Goal silently failing to persist, and a
voice note answered "✨ Saved to the Motivation library" instead of being
captured. Both are fixed; the pass also found and closed several bugs
nothing had yet reported:

- **A Task's `due_date` was a plain mutable column read by closed-period
  folds** — re-dating an overdue Task silently erased its Forgone XP and
  flipped its past heatmap Mark. Fixed with a version side-table
  (`core/task_due_dates.py`, migration `0017`), mirroring
  `habit_schedule_version`/`allowance_bound_version`.
- **`core.versions.resolve_as_of` broke ties toward the OLDER version** —
  two edits landing on the same boundary (routine: two Supersedes in one
  afternoon) kept the superseded value forever. This was shared code
  behind every version table (`xp_rate`, `entity_weight` included), so
  the blast radius was wider than the ticket that surfaced it.
- **A negative Entry amount could inflate `Remaining` past its own
  bound** — a $50 Cap with $20 spent, plus a `-$30` Entry, read as $60
  remaining. Guarded in `core/entries.py`, not the HTTP layer, since the
  bot's classifier writes Entries through the same function.
- **`POST /entities` could leak an orphaned entity** on a rejected
  Promote — each `core` create commits before the link is attempted, so
  a failing promote (already-Promoted source, wrong kind, ...) left a
  fully-created row behind. Fixed by validating the source before
  creating anything (`core.promote.validate_promotable_source`).
- **A hand-rolled Sheet focus trap could freeze Tab entirely** —
  disabled controls were included in the focusable list; `preventDefault`
  then blocked the browser's own recovery. Fixed in `web/src/components/ui/Sheet.tsx`.
- **Nine web-UI surfaces called routes that were never implemented**
  (`web/src/lib/gapApi.ts`'s own `NOT_YET_ON_SERVER` list) — Entries,
  Supersede/Correct/history, Habit backfill, Motivation curation, Inbox
  retry, the coaching archive, `lost`/`forgone`, overdue Goals, and Sweep
  (which had no backend at all). All now exist; see `api_routes/`.
- **`xp_high_water` correction routing and coaching-note regeneration**
  were each wired at only a few of their real call sites — a Correction
  that should lower the Level mostly didn't, and repairing a closed
  month never re-generated its coaching note. Both now route through
  shared hooks (`core/repair_hooks.py`) at every write path that can
  move history.
- **Sweep's own design was tightened against its stated risk.** Its
  candidate matching (a plain label substring — deliberately not a third
  LLM call site) is genuinely noisy, so selection is opt-**in** per item,
  never per group. Its `xp` figures are windowed (`SWEEP_WINDOW_DAYS =
  30`, carrying a `since` date), never a lifetime total — an earlier
  draft argued a one-shot preview was outside
  [LVTM-0012](./docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)'s
  reach; that ADR pre-emptively refuses exactly that argument.
- **Voice capture was ported, as ticket 04 always specified but no phase
  actually did.** `bot_ops/transcribe.py` feeds a voice note into the
  identical capture path typed text uses; `bot.py` no longer routes it
  into the Motivation-clip branch.

**Known gaps this pass deliberately left open** (not oversights — each
needs a decision or its own scope):
- `GET/PATCH /motivation`'s `tags` field has no backing column at all;
  the route returns `tags: []` honestly and 501s a tags write rather
  than faking one.
- `POST /unclassified/{id}/retry` 501s by design — re-classification is
  an OpenRouter call, and only `bot.py` makes those today
  ([LVTM-0009](./docs/adr/0009-bot-records-events-web-configures.md)).
  The Inbox's Retry button needs to bridge to Telegram instead, the way
  18 already does for an un-previewable clip.
- The notifier's Check-in dedupe records a candidate as sent *before*
  its Telegram bubble confirms — a partial send can lose a question
  forever rather than risk sending it twice. Documented, not fixed;
  which failure mode is worse is a product call.
- `bot.py` (402 lines), `core/items.py` (372), `core/allowance_log.py`
  (333), `core/habit_log.py` (325) and `core/sweep.py` (301) are over the
  300-line convention. Flagged, not split — the correctness-critical
  code in them is not obviously improved by a forced split right now.

## Stack — settled by [03 — Backend & data architecture](./updates/shipped/03-backend-data-architecture.md)
- **Host**: one small always-on Linux VPS (~$4–5/mo). The Mac is dev-only.
- **Backend**: Python. One `core/` package, two entrypoints — `bot.py`
  (Telegram long-poll + scheduler) and `api.py` (FastAPI). Every rule has
  exactly one implementation; the bot does *not* call the API over HTTP.
- **Database**: SQLite in WAL mode, one file. **No ORM** — stdlib `sqlite3`
  and hand-written SQL. Migrations are numbered `.sql` files against a
  `schema_version` table.
- **Frontend**: Vite + React + TypeScript, built to static files and served
  by the same FastAPI process. **Mobile-first** — the iPhone is a primary
  viewing surface.
- **Network**: reachable **only over Tailscale**, zero public ports. There
  is therefore **no authentication code in this repo** — no passwords, no
  sessions, no login rate limiting. Do not add a public port; it would
  reintroduce all of it. See
  [LVTM-0005](./docs/adr/0005-single-vps-sqlite-tailscale.md).
- **LLM**: ⚠️ **OpenRouter**, deliberately overriding the workspace
  `CLAUDE.md` default of the Claude API — the key is already provisioned
  and models swap without code changes (03 D9). Default is the
  **mid-tier Flash/Haiku class** with an `OPENROUTER_FALLBACKS` list
  (04 D9) — ⚠️ ~$0.25–1/month on top of the VPS. Classification is the
  only per-message use; 09 D12 adds **one call per month** for the
  coaching note, which is negligible against that budget and reuses the
  same model default and fallback list.
- **Telegram**: **two bots on two tokens** through cutover — Telegram
  allows only one long-poll consumer per token, so the new bot cannot
  share Task_IQ's. The new bot takes all capture; the old one is left
  running as free rollback (04 D13).
- **No Google dependency.** Calendar integration was dropped; there is no
  OAuth flow, no `client_secret.json`, no `token.json`.
- Keep dependencies minimal — no over-engineering

## Conventions
- Secrets only in `.env` (gitignored); never hardcode. Validate at startup.
- **Never store a derived number.** Streaks, shields, `Remaining`, `Pace`,
  XP **and a measured Goal's current value** are folded from
  append-only logs on every read
  ([LVTM-0006](./docs/adr/0006-nothing-derived-is-stored.md),
  [LVTM-0011](./docs/adr/0011-measured-goals-fold-a-reading-log.md)).
  ⚠️ **The economy is a fold too** — there is **no `ledger` table**, so a
  backdated Completion moves the streak, the heatmap *and* the XP together
  ([LVTM-0026](./docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md)).
  The only stored exceptions are **high-water marks** — `best_streak` per
  Habit, `best_streak` per Allowance, and the global `xp_high_water` behind
  the Level — and they are **not** `max(fold)`: a **Correction** may lower
  one, a **Backfill** never does
  ([LVTM-0027](./docs/adr/0027-high-water-marks-are-stored-folds-are-not.md),
  [LVTM-0025](./docs/adr/0025-a-correction-differs-a-backfill-completes.md)).
  Before storing any number, ask whether it is a **peak**; if not, it is a
  fold.
- **Never put a float in an amount.** Amounts are integer counts of the
  unit's smallest increment — $12.00 is `1200`, 2.5 lbs is `25`
  ([LVTM-0007](./docs/adr/0007-amounts-are-scaled-integers.md)).
- **Never hard-delete.** Soft-delete via `deleted_at`; read through the
  `_live` views ([LVTM-0002](./docs/adr/0002-stable-ids-and-soft-delete.md)).
  ⚠️ There is no longer a Ledger to exempt: voiding an Entry re-folds the XP
  it earned, exactly as it re-folds `Remaining`.
- **`INTEGER PRIMARY KEY AUTOINCREMENT`, always.** Plain
  `INTEGER PRIMARY KEY` is `max(rowid)+1` and silently reuses ids — the
  exact Task_IQ bug. ⚠️ **Exception: singleton config tables.** `economy_state`
  (0007) and `bot_offset` (0013) use `INTEGER PRIMARY KEY CHECK (id = 1)` because
  they hold exactly one row with id pinned by the CHECK constraint, so the reuse
  hazard structurally cannot occur; this exception covers only singleton config
  tables and is not a general loophole.
- Period boundaries use `America/Los_Angeles`, fixed and recorded
  ([LVTM-0008](./docs/adr/0008-period-alignment-follows-reconciliation.md)).
- **Never write an Entry against zero Allowances.** An unplaced Item falls
  back to `Unsorted`; an unplaced Entry has no such fallback, because
  `Remaining` is a fold over Entries — it would not queue, it would make
  the gauge silently wrong. Ask instead of guessing (04 D2).
- **An Entry amount is never negative.** `Remaining`/Breach/streaks/XP are
  all folds over the Entry log, so one stray minus sign manufactures
  budget out of nothing — a $50 Cap with $20 spent read `$60 remaining`
  after a single `-$30` Entry, above the bound it was capping. To undo an
  Entry, void it; to say it was always wrong, correct it — a negative
  Entry is neither of LVTM-0025's two acts, it's "log the opposite."
  Guarded in `core.entries.create_entry` itself, not the HTTP layer,
  since the bot's classifier writes Entries through the same function.
- **The bot records events; the web UI configures**
  ([LVTM-0009](./docs/adr/0009-bot-records-events-web-configures.md)). If
  you are designing a multi-turn chat flow to set a value, it belongs in a
  form instead. ⚠️ **Amended by
  [LVTM-0029](./docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)**:
  the bot MAY create a Habit/Allowance/Goal, but never on the model's
  say-so — it is always proposed and only written on a ✅ tap, on a prompt
  that names every permanent field in full. The ✅ *is*
  `CreateEntityForm`'s "I understand these are permanent" checkbox; a
  prompt reading "Create Habit 'Gym'?" would be a rubber stamp and lands
  0009's objection correctly. Editing anything, and Areas/sweeps/draining
  `Unsorted`, all stay web-only. The test that admitted creation: *can
  the whole config be stated in one sentence, and its irreversible parts
  read back in one screen?* A field-by-field chat interrogation fails it.
- **A view stores a scope and nothing else**
  ([LVTM-0010](./docs/adr/0010-views-are-scopes-not-stored-layouts.md)) — no
  widget list, no widget order, no ids. Widgets resolve themselves from the
  scope. If something wants a column on `views`, it almost certainly belongs
  on the entity row instead; that is where `pinned` went.
- **There are no bespoke Area pages.** `Fitness` and Area #7 render through
  the same component
  ([LVTM-0017](./docs/adr/0017-every-area-page-is-the-generic-layout.md),
  ⚠️ superseding 02 D6). Improve the generic layout; never hand-write a
  sixth one-off. An Area page is a **review surface** — the live "how much
  am I still allowed" gauge belongs to the dashboard and the bot.
- **There are two cross-Area screens, split by purpose, and no "dashboard"**
  ([LVTM-0020](./docs/adr/0020-today-acts-growth-reviews.md)). **`Today`**
  acts — gauges, habits, due, loops, inbox row, fixed at `window=today` with
  no range control. **`Growth view`** reviews — XP + Area share, Lost/Forgone,
  heatmap, Level, coaching archive. The bottom bar is **three** slots,
  `Today · Growth · Areas`; `/inbox` deliberately has none. If you are placing
  a number, ask whether it is *live* or *windowed* — that decides the screen.
- **One visual language, and it is light-first**
  ([LVTM-0028](./docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)).
  Sodium instrument: a near-neutral ground, a **single** sodium-amber signal
  marking *your own activity*, Archivo for text and **IBM Plex Mono for every
  figure** with tabular numerals — a number in the text face is a bug, because
  gauges are rows and rows only scan if the digits align. `--bad` is reserved
  for breaches and the alert zone, `--good` for the empty-and-complete wins.
  ⚠️ **Solve each theme against its own ground; never invert one to get the
  other** — that is what caught two tokens failing AA when light became
  primary. ⚠️ **The six heatmap states are encoded by *shape*, never by hue
  alone** (dot / outline / half / solid / enclosed-core / flat), which is
  forced by colour-blind-legible-in-both-themes and is what makes the heatmap
  survive a re-skin. Note 12 D15's *"six states in a ~10px square"* is **void**
  — 7 columns on a 390px phone is a ~30px cell; the real constraint is that the
  grid must be **width-capped**, not that the cell is tiny.
- **`Today` truncates nothing, and its alert zone admits by rule**
  ([LVTM-0021](./docs/adr/0021-the-alert-zone-admits-what-nothing-re-announces.md)).
  No `+N more` on anything representing an outstanding obligation — so the
  page has **no fixed height** and a card grid is unbuildable. Before adding
  anything to the alert zone, test it: *a persistent, decaying condition that
  nothing will re-announce.* A **Breach** fails it (its own receipt announced
  it, and it does not decay); `Unsorted` fails it; at-risk streaks and
  near-bound Caps fail it (Last Call re-announces both). Never add a tuned
  count threshold — urgency is expressed by **escalation**, never by volume.
- **A heatmap day is `satisfied ÷ required`, never a count of things done**
  ([LVTM-0022](./docs/adr/0022-the-heatmap-is-the-economy-drawn.md)) — the XP
  economy rendered a second way, so the two can never disagree. A dateless
  Task completion earns **no mark**, exactly as it earns no XP. ⚠️ *Nothing
  due* and *required-but-none-met* are **different marks**; conflating them
  makes a rest day read as a failure.
- **A different time horizon is a different `window`, never a different
  widget** ([LVTM-0018](./docs/adr/0018-the-window-is-the-mode-switch.md)).
  The same Allowance is a gauge at `window=today` and a streak at
  `window=30d`. A **range** may be page-wide because it decides how far back
  a widget looks; `type`/`status`/`due` may not, because they decide which
  entities appear (05 D2).
- **A Goal absorbs what serves it**
  ([LVTM-0019](./docs/adr/0019-a-goal-absorbs-what-serves-it.md)) — its
  chart, its linked Habits and Allowances, and contributing items from other
  Areas all render inside its block and **nowhere else**. If you are adding a
  section for something that is linked to a Goal, it belongs in the Goal.
  ⚠️ *"Nowhere else"* is **per-surface**, not global (12 D7): a screen that
  renders no Goal block has nothing to absorb into, so `Today` shows the gym
  Habit and the calorie Cap normally. Read globally it empties that screen and
  turns linking into a punishment.
- **A measured Goal folds a `Reading` log; `sum` and `level` are folds, not
  kinds** ([LVTM-0011](./docs/adr/0011-measured-goals-fold-a-reading-log.md)).
  Progress is `(current − start_value) / (target_value − start_value)` for
  both, so descending Goals need no direction field. A **Reading** is not an
  **Entry** — an Entry is period-scoped and may name several Allowances, a
  Reading is goal-lifetime-scoped and names exactly one Goal, carrying no
  unit of its own. Never derive one from the other; the bot emits both from
  one message instead. Measured Goals never streak — that is a linked
  **Habit** — and never auto-close on reaching target.
- **Never give `Unsorted` a route.** Triage lives at `/inbox`, outside the
  view grammar. A scope value for `Unsorted` would hand it a hub row and a
  permanent identity — how Task_IQ's `Other` became a junk drawer.
- **XP is growth from a baseline, never a score.** Every XP figure is
  windowed and carries its `since` date; **no lifetime total is ever
  rendered**. The **Level** is the sole exception — it folds *positive*
  deltas only, all time, so it can never fall, and there are **no per-Area
  levels** ([LVTM-0012](./docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)).
- **Only pre-commitment earns, and every earn has a forgone twin.** Before
  adding any earn source, name what it would be like to *forgo* it; if you
  cannot, it must not earn. Dateless Tasks, captures and Readings earn
  nothing. Pricing is **per required completion, never per period** —
  per-period pays the same gym commitment 3:1 differently depending on its
  schedule kind
  ([LVTM-0013](./docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)).
- **Never overwrite a row in `xp_rates` or `entity_weights`.** Append with a
  new `effective_from`, and always look up **as-of-the-date**, never
  as-of-now. A forgone figure computed at today's rates against last March's
  misses is wrong in a way that looks entirely plausible — and ⚠️ since
  LVTM-0026 these tables price **realized** XP too, so overwriting one no
  longer mis-prices a counterfactual, it rewrites what you actually earned.
  ⚠️ Note also that LVTM-0024's test governs the **denominator**: `required`
  is configuration and gets versioned, `satisfied` is the log, so
  `Goal.achieved_on` and `Item.completed_on` are event records and are *not*
  versioned.
  ⚠️ **`core.versions.resolve_as_of` breaks a same-`effective_from` tie
  toward the row supplied LAST**, not the first. Two edits landing on one
  boundary (two Supersedes in an afternoon, a Task re-dated twice the day
  it's captured) are not a hypothetical — every version table shares this
  one helper, `xp_rate`/`entity_weight` included, so a wrong tiebreak
  there silently keeps a superseded price forever. Every caller's own
  `ORDER BY effective_from, id` is what makes "last supplied" mean
  "most recently written."
- **A field is versioned iff `mark(day) = satisfied ÷ required` reads it**
  ([LVTM-0024](./docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)).
  That widens 09 D7's *prices the counterfactual*, and the widening is the
  point: `Habit.state`, `Allowance.active` and `Task.due_date` don't price
  anything, they decide whether a period was **due at all** — so a mutable
  one *erases* history rather than re-pricing it. Adding a column to `habit`
  or `allowance`? Apply the test; if the fold reads it, it belongs on a
  version side-table. ⚠️ **If the fold reads it, it is not a column on the
  entity.** The test excludes `area`, `name` and a Goal's `target_value`,
  deliberately — re-filing an Area *should* re-file its history.
- **A change lands at the next boundary, and a period never holds two
  verdicts.** `effective_from` is the next boundary of the smallest unit the
  field divides into — the next *day* for a quantity, the next *period* for a
  count — never today, or tightening a Cap at 3pm fires a Breach for what you
  consumed under the old bound. A multi-day period is judged against the
  **day-weighted blend**. Never split the period: 10 made it the unit of
  verdict, and splitting puts two marks in a cell LVTM-0022 defines as one.
- **Blendable is versioned; non-blendable is refused.** `direction`,
  `period` and a Habit's `schedule_kind` are **not editable** — archive and
  create anew, because they change what a period *is* and a streak spanning
  both is not a number. A refused edit is not a missing feature.
- **Exactly two acts move a closed verdict** — a **Correction** (*the past
  was different*) and a **Backfill** (*the past was incomplete*)
  ([LVTM-0025](./docs/adr/0025-a-correction-differs-a-backfill-completes.md)).
  ⚠️ **Never let a backfill lower anything.** 14 D1's Cap backfill can turn a
  `met` period into a breach, so a penalty there means honest late logging
  costs you — 09 D8's refused overshoot argument on a third gauge, and every
  fold in the system runs on honest logs. Correcting is an in-place edit, so
  the UI must keep the two acts visibly separate and **never infer** which was
  meant from the size of the change.
- **Structure punishes, the economy rewards.** A realized XP loss prices only
  the **destruction of accumulated state**, so overdue Goals, extensions and
  lapsed Tasks cost **no XP** — `slip_count` and the 3-extension cap already
  punish them. Never scale a penalty by a self-reported magnitude: overshoot
  is recorded and displayed but never priced, because that would pay you to
  log it smaller
  ([LVTM-0014](./docs/adr/0014-structure-punishes-the-economy-rewards.md)).
- **The new system starts empty, and there is no migration script.** No
  Task_IQ row is ever imported — not history, not open commitments
  ([LVTM-0016](./docs/adr/0016-the-new-system-starts-empty.md)). The Sheet
  never recorded a completion date (`set_status` writes `Status` alone;
  `Timestamp` is *capture* time), so no streak, heatmap or XP was
  derivable from it at any price. ⚠️ Tickets 02, 03, 04, 07 and 09 all
  carry prose about column mappings, `Other` re-classification and bumping
  `sqlite_sequence`; that work was **deleted, not left unfinished**. Do
  not write an importer. Ids start at 1 and `AUTOINCREMENT` is never
  bypassed. Task_IQ stays running indefinitely as a hot standby (08
  D6/D7) — ⚠️ so a misdirected text still lands in the old Sheet and is
  answered with a receipt that looks like success.
- **A push is a question; a fact is never pushed.** There are exactly three
  push kinds — `Check-in`, `Last Call`, `Reminder` — and adding a fourth
  needs an argument against a stated number, not a vibe
  ([LVTM-0015](./docs/adr/0015-a-push-is-a-question.md)). Before proposing
  one, check whether the event is *caused by a write*: if it is, it rides
  that write's **receipt** for free and lands in the same second. Every win
  in this system already does. Facts otherwise go to a Check-in line or the
  dashboard, and the test is answerability, **never importance**.
- **Rank a push's questions by what the answer *does*, never by how bad the
  thing is** ([LVTM-0023](./docs/adr/0023-stake-is-a-tier-not-a-magnitude.md)).
  **Stake** is a tier — **repair › prevent › exit** — and a magnitude
  (LVTM-0014's loss) breaks ties only *inside* a tier. ⚠️ **Never rank on
  forgone XP**: it misprices all three candidates — an Overdue Goal scores
  zero, a Review has no economic event at all, and a Backfill's XP is already
  spent. ⚠️ LVTM-0023's claim that the magnitude is *immune to versioning
  because it sums booked Ledger rows* is **void** — there are no booked rows;
  the answer is unchanged, the reason is gone.
  If a candidate scores zero on your magnitude, it is in the wrong tier or
  the magnitude is the wrong axis; **never add a re-float term**. A **Shield**
  dropping stake to zero is LVTM-0014 read correctly, not a bug. And note
  "can still act" is a **constant, not a tier** — a **Backfill** re-folds a
  closed period, so the past is always still editable here.
- **Never store `seen`, `sent`, or any other consumed-flag.** Rotation and
  dedupe are folds over append-only logs — `motivation_shown` for content,
  `notifications_sent` keyed `(kind, entity, period_start)` for pushes. That
  key is also the rate-limiter: point a repeating fact at it and the fact
  *structurally cannot* repeat within its period, which is how Pace stays a
  once-per-period line without a threshold to tune.
- No `print()`/`console.log()` in production runtime code (ruff `T20` enforces the Python half).
- Enforce fixed enums at classification/validation boundaries — never write
  an off-list value to storage (this held in Task_IQ and should hold here).
- **A write that changes nothing must never answer `{"ok": true}`.**
  Validate edits against a **whitelist** of what this entity kind may
  plainly write, never a blacklist of what it may not — a blacklist keyed
  by kind lets a field belonging to a *different* kind fall through every
  check and reach a helper that silently drops unknown keys.
  `PATCH /entities/habit/{id} {"target_date": ...}` returned
  `200 {"ok": true}` having written nothing for exactly that reason.
  ⚠️ **A false success is worse than a refusal or a missing field**: a
  refusal teaches and a gap reads as an oversight, but `{"ok": true}`
  asserts a write that never happened. Relatedly, type a *refused* field
  as `Any`: a narrow annotation makes the framework reject a wrong-typed
  value before your refusal can speak, and the refusal is the only reason
  the field is declared ([32](./updates/shipped/32-edit-any-field.md)).
- **A comment that reasons from another function's behaviour is a
  tripwire, not documentation.** `goal_readings.progress` explained that
  its denominator could never be zero *because `create_goal` refuses
  it* — true until `edit_goal` became a second write path to the same two
  columns and never asked. One PATCH then made every later read raise
  `ZeroDivisionError`, 500ing the Growth view, the Area page and the Goal
  block permanently. Before adding a second writer to any column, find
  what the *readers* assume about it; if a guard is stated in prose, the
  new path owes the same guard, and the prose owes an update naming every
  path ([LVTM-0011](./docs/adr/0011-measured-goals-fold-a-reading-log.md)).
- **A test that cannot fail is not coverage.** Prove a regression test by
  reintroducing the bug and watching it fail — every fix in
  [32](./updates/shipped/32-edit-any-field.md)/[33](./updates/shipped/33-confirm-every-voice-write.md)
  was accepted only on that evidence. ⚠️ Two specific traps seen here: a
  test that passes the flag it claims to verify (mutating `bot.py`'s
  voice branch left all 2713 tests green, because every test handed
  `from_voice=True` in by hand rather than exercising the wiring), and a
  test asserting an identity it supplied itself (`area_share(conn, X).area_id
  == X`, on a fixture with no XP, so nothing could move). A fixture with
  nothing at stake cannot prove a thing moved — and after moving code,
  re-check that every `monkeypatch` still targets the module the function
  is actually *called* from; a spy on the wrong module proves nothing.
- Files < 300 lines; split when larger.

## Rules and what enforces them

Run everything with **`scripts/check.sh`** (CI runs the same script,
`.github/workflows/check.yml`). A rule with no enforcer is a wish: when an
agent is corrected for something listed here as *docs only*, move it up
this table in the same change (pstack `/correct`).

| Rule | Enforced by |
|---|---|
| A write refreshes every screen; never hand-list query keys | `web/src/lib/queryClient.ts` invalidates everything after any mutation; `tests/test_web_query_invalidation.py` fails on a second `QueryClient` or a per-site `invalidateQueries` |
| The UI only calls routes that exist | `tests/test_web_api_contract.py` matches every `api.*()` call in `web/src` against FastAPI's OpenAPI paths |
| `core` imports no outer package; `api_routes`/`bot_ops`/`notifier_ops` never import each other | `tests/test_package_layering.py` (AST, every import at any depth; one named breach allowlisted: `bot_ops/execute_food_lookup.py` builds a real client) |
| Today is read in Pacific, never the host's zone | `core.periods.today_pacific()`; ruff `DTZ` (selected in `pyproject.toml`); `tests/test_clock_reads.py` bans inline `# noqa: DTZ` in runtime code — exceptions live in `per-file-ignores` |
| No `print()` in runtime code | ruff `T20` (`scripts/` exempt — it is CLI output) |
| A Backfill never lowers a shown peak | `tests/formal/` (Hypothesis, skill `formal-verify-backfill-peaks`) — currently a strict xfail: open finding |
| A change works in the real app, not just in mocks | skill `verify-lifeview` journeys (isolated instance; never `web/dist` or `lifeview.db`) |
| e2e never builds into `web/dist` | `web/playwright.config.ts` previews from `dist-e2e/` |
| No private names in tracked files | `scripts/privacy_scan.py` (local only — needs `lifeview.db`), plus the untracked `.git/hooks/pre-commit` for data files |
| Never store a derived number; whitelist PATCH fields; files < 300 lines; ADR-level domain rules above | docs only — review |

## Issue board
Same folder-kanban convention as Task_IQ, overriding the workspace default
`.scratch/` convention — see [docs/agents/issue-tracker.md](./docs/agents/issue-tracker.md):
- `updates/backlog/` — not started.
- `updates/in-progress/` — being worked on.
- `updates/shipped/` — merged and verified.
- `updates/MAP.md` — the wayfinder map (canonical, load first).
- `updates/PRD.md` — the parent PRD, once one exists.

## Agent skills

### Issue tracker
Local markdown folder kanban under `updates/`. See
[docs/agents/issue-tracker.md](./docs/agents/issue-tracker.md).

### Triage labels
The five canonical default labels (needs-triage, needs-info,
ready-for-agent, ready-for-human, wontfix). See
[docs/agents/triage-labels.md](./docs/agents/triage-labels.md).

### Domain docs
Single-context — one `CONTEXT.md` + `docs/adr/` at the repo root, once they
exist. Predecessor domain language lives in Task_IQ's own `CONTEXT.md` +
`docs/adr/`. See [docs/agents/domain.md](./docs/agents/domain.md).
