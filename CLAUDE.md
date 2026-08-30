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
Pre-implementation. Nine map tickets have resolved — domain model (01),
categorization (02), limits & allowances (10), backend & data
architecture (03), Telegram bot evolution (04), view grammar (05),
measured Goals (13), progression (09) and notifications (07) — producing
fifteen ADRs, a settled stack, a settled capture surface, a settled view
grammar, a settled measure model, a settled XP economy and a settled
notification surface. Still open: UI mockups (06), migration (08), area
views (11), dashboard & heatmap (12). `CONTEXT.md` and `docs/adr/` fill
in as those resolve; `PLAN.md` gets written once the UI and migration
tickets land.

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
  `best_streak` is the only stored exception.
- **Never put a float in an amount.** Amounts are integer counts of the
  unit's smallest increment — $12.00 is `1200`, 2.5 lbs is `25`
  ([LVTM-0007](./docs/adr/0007-amounts-are-scaled-integers.md)).
- **Never hard-delete.** Soft-delete via `deleted_at`; read through the
  `_live` views. The Ledger is immutable even to voids
  ([LVTM-0002](./docs/adr/0002-stable-ids-and-soft-delete.md)).
- **`INTEGER PRIMARY KEY AUTOINCREMENT`, always.** Plain
  `INTEGER PRIMARY KEY` is `max(rowid)+1` and silently reuses ids — the
  exact Task_IQ bug.
- Period boundaries use `America/Los_Angeles`, fixed and recorded
  ([LVTM-0008](./docs/adr/0008-period-alignment-follows-reconciliation.md)).
- **Never write an Entry against zero Allowances.** An unplaced Item falls
  back to `Unsorted`; an unplaced Entry has no such fallback, because
  `Remaining` is a fold over Entries — it would not queue, it would make
  the gauge silently wrong. Ask instead of guessing (04 D2).
- **The bot records events; the web UI configures**
  ([LVTM-0009](./docs/adr/0009-bot-records-events-web-configures.md)). If
  you are designing a multi-turn chat flow to set a value, it belongs in a
  form instead.
- **A view stores a scope and nothing else**
  ([LVTM-0010](./docs/adr/0010-views-are-scopes-not-stored-layouts.md)) — no
  widget list, no widget order, no ids. Widgets resolve themselves from the
  scope. If something wants a column on `views`, it almost certainly belongs
  on the entity row instead; that is where `pinned` went.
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
  misses is wrong in a way that looks entirely plausible.
- **Structure punishes, the economy rewards.** A realized XP loss prices only
  the **destruction of accumulated state**, so overdue Goals, extensions and
  lapsed Tasks cost **no XP** — `slip_count` and the 3-extension cap already
  punish them. Never scale a penalty by a self-reported magnitude: overshoot
  is recorded and displayed but never priced, because that would pay you to
  log it smaller
  ([LVTM-0014](./docs/adr/0014-structure-punishes-the-economy-rewards.md)).
- **A push is a question; a fact is never pushed.** There are exactly three
  push kinds — `Check-in`, `Last Call`, `Reminder` — and adding a fourth
  needs an argument against a stated number, not a vibe
  ([LVTM-0015](./docs/adr/0015-a-push-is-a-question.md)). Before proposing
  one, check whether the event is *caused by a write*: if it is, it rides
  that write's **receipt** for free and lands in the same second. Every win
  in this system already does. Facts otherwise go to a Check-in line or the
  dashboard, and the test is answerability, **never importance**.
- **Never store `seen`, `sent`, or any other consumed-flag.** Rotation and
  dedupe are folds over append-only logs — `motivation_shown` for content,
  `notifications_sent` keyed `(kind, entity, period_start)` for pushes. That
  key is also the rate-limiter: point a repeating fact at it and the fact
  *structurally cannot* repeat within its period, which is how Pace stays a
  once-per-period line without a threshold to tune.
- No `print()`/`console.log()` in production runtime code.
- Enforce fixed enums at classification/validation boundaries — never write
  an off-list value to storage (this held in Task_IQ and should hold here).
- Files < 300 lines; split when larger.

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
