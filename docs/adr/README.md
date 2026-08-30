# Architecture Decision Records

Two kinds of decision are indexed here:

1. **This project's own ADRs** — numbered `LVTM-0001` upward, one file each in
   this directory.
2. **Inherited decisions from Task_IQ** — the predecessor's ADRs, each with an
   explicit status *for this project*. Summarised below so you never need to
   open `../Task_IQ` to know where an inherited decision stands.

> **Numbering is namespaced.** `LVTM-0001` is this repo's; `TIQ-0001` is
> Task_IQ's. Older tickets written before this index may cite a bare
> "ADR-0001" — those always mean the **Task_IQ** one, since this repo had no
> ADRs until 2026-08-16.

## This project's ADRs

| ID | Decision | Source |
|----|----------|--------|
| [LVTM-0001](./0001-derive-dont-store-counters.md) | Streaks, shields and XP are derived from append-only logs, never stored as mutable counters | [01 — Domain model](../../updates/shipped/01-domain-model-task-goal-habit.md) D1/D6/D13 |
| [LVTM-0002](./0002-stable-ids-and-soft-delete.md) | Stable never-reused IDs and soft-delete only — re-adopted, but on new grounds | [01 — Domain model](../../updates/shipped/01-domain-model-task-goal-habit.md) D1/D14 |
| [LVTM-0003](./0003-areas-are-extensible-seed-data.md) | Areas are user-extensible seed data, not a code enum — the fixed-enum rule is kept but validates against the live list | [02 — Categorization](../../updates/shipped/02-categorization-life-domain-taxonomy.md) D5 |
| [LVTM-0004](./0004-period-outcomes-not-a-merged-entity.md) | Habit and Allowance stay separate entities; streaks and shields are shared one level down, over a `met / failed / shielded / paused` period-outcome sequence | [10 — Limits & allowances](../../updates/shipped/10-limits-and-allowances.md) D2 |
| [LVTM-0005](./0005-single-vps-sqlite-tailscale.md) | One small always-on VPS running SQLite over Tailscale, with zero public ports and no authentication code | [03 — Backend & data architecture](../../updates/shipped/03-backend-data-architecture.md) D1/D2/D3/D6 |
| [LVTM-0006](./0006-nothing-derived-is-stored.md) | No period state is stored at all, so the nightly job is a notifier rather than a state mutator | [03 — Backend & data architecture](../../updates/shipped/03-backend-data-architecture.md) D8 |
| [LVTM-0007](./0007-amounts-are-scaled-integers.md) | Amounts are integer counts of the unit's smallest increment; currency is `USD`, and `POUNDS` joins the enum | [03 — Backend & data architecture](../../updates/shipped/03-backend-data-architecture.md) D4 |
| [LVTM-0008](./0008-period-alignment-follows-reconciliation.md) | Period alignment follows whether the period must reconcile with the outside world — anchored Habit weeks, calendar-aligned Allowances | [03 — Backend & data architecture](../../updates/shipped/03-backend-data-architecture.md) D5 |
| [LVTM-0009](./0009-bot-records-events-web-configures.md) | The Telegram bot records what happened; the web UI defines what is tracked — which narrows 02 D8's blanket "no re-tagging in chat" to bulk curation only | [04 — Telegram bot evolution](../../updates/shipped/04-telegram-bot-evolution.md) D5/D6/D10 |
| [LVTM-0010](./0010-views-are-scopes-not-stored-layouts.md) | A view stores one axis pinned and nothing else — no widget list, no widget order, no ids; every widget resolves itself from that scope, so a newly added Area gets a working page for free | [05 — View grammar & widget kit](../../updates/shipped/05-view-grammar-and-widget-kit.md) D1/D2/D3/D5 |
| [LVTM-0011](./0011-measured-goals-fold-a-reading-log.md) | A measured Goal folds an append-only `Reading` log instead of storing `current_value`; `sum` and `level` are two folds onto one number, and one formula `(current − start)/(target − start)` replaces 01 D3's, which was wrong for a level | [13 — Measured Goals](../../updates/shipped/13-measured-goal-reading-log.md) D1/D2/D3 |
| [LVTM-0012](./0012-xp-is-windowed-growth-from-a-baseline.md) | XP is windowed growth from a chosen baseline — there is no lifetime total anywhere in the UI; the Level is the sole unwindowed figure, folds positive deltas only, and can never fall | [09 — Progression system](../../updates/shipped/09-progression-xp-levels.md) D1/D2/D3/D4/D11 |
| [LVTM-0013](./0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md) | XP is earned only where a standard was declared in advance, so every earn has a forgone twin; pricing is per required completion, and the rate and weight tables are versioned rather than overwritten | [09 — Progression system](../../updates/shipped/09-progression-xp-levels.md) D5/D6/D7/D10/D14 |
| [LVTM-0014](./0014-structure-punishes-the-economy-rewards.md) | A realized XP loss prices only the destruction of accumulated state, so overdue Goals and extensions cost no XP and overshoot is never priced — amends 01 D13's prose | [09 — Progression system](../../updates/shipped/09-progression-xp-levels.md) D8/D9 |
| [LVTM-0015](./0015-a-push-is-a-question.md) | A push is a question; every fact rides a write receipt, a Check-in line or the dashboard — three push kinds total (`Check-in`, `Last Call`, `Reminder`), bounded permanently | [07 — Notifications](../../updates/shipped/07-notifications-motivational-nudges.md) D1/D2/D3/D9/D10 |

## Inherited from Task_IQ

| Task_IQ ADR | What it decided | Status here |
|-------------|-----------------|-------------|
| **TIQ-0001** — Google Sheet as datastore | All Items live in one Google Sheet rather than a database, because phone-native zero-friction visibility *is* the product. Accepted the costs: no query language, no transactions, column-order brittleness, API rate limits. | **Superseded by [LVTM-0005](./0005-single-vps-sqlite-tailscale.md).** Its warning was paid off explicitly, not ignored: phone-native visibility is the web UI over Tailscale on iPhone and Mac; the manual-edit fallback splits into the web UI (normal correction) and `sqlite3` over SSH (when the app itself is broken); and the Sheet's free durability and version history are replaced by nightly `VACUUM INTO` snapshots that the Mac **pulls**, kept daily/weekly/monthly. One regression is recorded rather than solved: the Sheets app cached offline and this does not. |
| **TIQ-0002** — OAuth user creds, not a service account | Authenticate to Google via a Desktop-app OAuth flow (cached `token.json`), *not* a service account, because a service account cannot see a personal Calendar without sharing or domain-wide delegation. | **Resolved — no longer applicable.** [03](../../updates/shipped/03-backend-data-architecture.md) D9 **dropped Google Calendar integration entirely**, removing three Google packages, the OAuth flow, and both `client_secret.json` and `token.json` from the server — along with the silent refresh-token expiry that is painful to debug on a headless box. Dated-Task visibility is covered by TIQ-0003's existing Telegram reminder plus the web UI. ⚠️ Reintroducing any Google dependency reopens this ADR; its trap is unchanged. |
| **TIQ-0003** — No LLM-decided notifications | Pushes are strictly deterministic and enumerable (daily Digest + one Reminder before a timed Task). Explicitly rejected LLM-decided timing and staleness nudges, because notification fatigue is the failure mode that kills the product. | **Resolved — and its prohibition survives intact.** [07](../../updates/shipped/07-notifications-motivational-nudges.md) expected to reopen this and did not. It arrived with **eighteen** candidate pushes and closed with **three**, because it replaced the ADR's *enumeration* with a test that generates the list — [LVTM-0015](./0015-a-push-is-a-question.md), *a push is a question*. Every win rides the write receipt that caused it, so nothing lost immediacy. The ADR gains **one** kind (`Last Call`), not sixteen. Its actual rule — no model-decided **timing** — is untouched: 09 D12's coaching note is model-written *prose* on a deterministic monthly schedule, which is beside the prohibition rather than against it. ⚠️ Its Reminder clause is now **load-bearing**: 03 D9 dropped Calendar, so the Reminder no longer *shares* the job of surfacing a dated Task — it is the only thing doing it. |
| **TIQ-0004** — Soft-delete only, rows never removed | `delete` sets Status to `Deleted`; the row stays forever. Load-bearing because Sheet IDs are `max(existing) + 1`, so removing the max-ID row causes silent ID reuse. | **Carried forward — but on different grounds.** See [LVTM-0002](./0002-stable-ids-and-soft-delete.md). The original ID-reuse rationale does *not* survive migration (a real ID sequence solves it), so the guarantee is re-adopted for history, the append-only ledger, and `Promote` source-preservation instead. The sequence is now supplied: **`INTEGER PRIMARY KEY AUTOINCREMENT`** per table ([03](../../updates/shipped/03-backend-data-architecture.md) D7). |

## Remaining dependencies on `../Task_IQ`

Deliberate and irreducible, listed so they're a known set rather than a
surprise:

- **[08 — Migration & phased cutover](../../updates/backlog/08-migration-phased-cutover-plan.md)**
  needs the live Sheet's actual column shape and row counts, and the bot's
  current code, to plan the cutover. You cannot migrate off a system without
  reading it.
- **Task_IQ keeps running** until each phase is trusted. That's a *runtime*
  dependency between two systems, not a repo dependency — copying files here
  does not remove it, and it ends at full cutover.

Everything else about Task_IQ in this repo is **provenance**, not a live
dependency: prose explaining where a decision came from. The vocabulary it
contributed is already inlined in [CONTEXT.md](../../CONTEXT.md).
