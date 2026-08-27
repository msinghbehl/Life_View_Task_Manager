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

## Inherited from Task_IQ

| Task_IQ ADR | What it decided | Status here |
|-------------|-----------------|-------------|
| **TIQ-0001** — Google Sheet as datastore | All Items live in one Google Sheet rather than a database, because phone-native zero-friction visibility *is* the product. Accepted the costs: no query language, no transactions, column-order brittleness, API rate limits. | **Superseded.** This effort replaces the datastore. The replacement is [03 — Backend & data architecture](../../updates/backlog/03-backend-data-architecture.md), which must consciously replace what the Sheet provided — the original ADR's warning was "don't upgrade to a database without replacing phone-native visibility and manual-edit fallback." Here that's answered by the web UI, but 03 should say so explicitly. |
| **TIQ-0002** — OAuth user creds, not a service account | Authenticate to Google via a Desktop-app OAuth flow (cached `token.json`), *not* a service account, because a service account cannot see a personal Calendar without sharing or domain-wide delegation. | **Open, and still live.** Applies for as long as anything here touches Google Calendar. If Life View keeps Calendar integration, this constraint carries forward unchanged and the trap is the same one: "simplifying" to a service account silently breaks personal-Calendar access. Decide in [03](../../updates/backlog/03-backend-data-architecture.md). |
| **TIQ-0003** — No LLM-decided notifications | Pushes are strictly deterministic and enumerable (daily Digest + one Reminder before a timed Task). Explicitly rejected LLM-decided timing and staleness nudges, because notification fatigue is the failure mode that kills the product. | **Deliberately reopened, not dropped.** [07 — Notifications](../../updates/backlog/07-notifications-motivational-nudges.md) owns the call, since this effort adds motivational nudges, overdue-goal daily pokes, and limit-breach alerts — materially more push traffic than the original ADR contemplated. The original's advice stands as the default: prefer another *simple deterministic rule* over model-decided timing. |
| **TIQ-0004** — Soft-delete only, rows never removed | `delete` sets Status to `Deleted`; the row stays forever. Load-bearing because Sheet IDs are `max(existing) + 1`, so removing the max-ID row causes silent ID reuse. | **Carried forward — but on different grounds.** See [LVTM-0002](./0002-stable-ids-and-soft-delete.md). The original ID-reuse rationale does *not* survive migration (a real ID sequence solves it), so the guarantee is re-adopted for history, the append-only ledger, and `Promote` source-preservation instead. |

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
