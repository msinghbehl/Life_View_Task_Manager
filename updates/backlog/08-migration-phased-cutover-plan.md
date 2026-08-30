# 08 — Migration & phased cutover plan

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [03-backend-data-architecture](../shipped/03-backend-data-architecture.md) ✅

## Question

What are the concrete phases of the cutover from Task_IQ to Life View
Task Manager?

Specifically:
- Phase sequence (e.g. Phase 1: backend + bot ported, running in
  parallel/shadow mode; Phase 2: web UI live for read/management;
  Phase 3: Task_IQ's Sheet retired as source of truth).
- How existing Sheet rows migrate into the new database — one-time
  script, mapping the fixed columns (ID, Timestamp, Type, Title,
  Category, Priority, Due Date, Status, Raw Message, Calendar Event ID)
  to the new schema.
- What "trust threshold" has to be met at each phase before advancing
  (e.g. N days of shadow-mode parity) before Task_IQ is fully retired
  or archived.

### `Category` → `Area` mapping, fixed by [02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md) D9

Seven values map deterministically, at zero API cost:

| Task_IQ `Category` | → | `Area` |
|---|---|---|
| `Work` | → | `Work` |
| `Side Projects` | → | `Career` |
| `Learning` | → | `Career` |
| `Health` | → | `Fitness` |
| `Finance` | → | `Financial` |
| `Errands` | → | `Personal` |
| `Personal` | → | `Personal` |
| `Other` | → | **re-classified** — new prompt, falling back to `Unsorted` |

`Other` is the only pile re-classified, because it's the only one where
the information is genuinely absent — it's where the old classifier
already failed. ⚠️ **Ongoing cost:** one Claude API call per `Other` row.
This ticket owns finding that row count from the live Sheet; the mapping
itself is settled and shouldn't be reopened.

Nothing maps to `Leisure` — it's a new Area and fills by hand. Expected.

Note also that this ticket is the reason the field was renamed at all
(D11): the Sheet's `Category` column stays live throughout the cutover,
so `Category → Area` has to be an unambiguous line in this script.

### Settled since this ticket was written — [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)

**This ticket is now unblocked.** The target is a SQLite file on a single
VPS ([LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md)), and
three concrete instructions fall out:

- ⚠️ **Bump `sqlite_sequence` after the import.** Migrated Items keep their
  original Task_IQ ids, inserted explicitly — so the per-table
  `AUTOINCREMENT` counter must then be set past the highest migrated id, or
  the first new capture after cutover collides with a migrated row. This is
  the single most likely way to silently corrupt the migration.
- **The Sheet's `Calendar Event ID` column now maps to nothing** (03 D9).
  Google Calendar integration was dropped, so the column is simply not
  carried across. Existing calendar events stay where they are, orphaned
  and harmless.
- **Backups must run before the first write, not after** (03 D10).
  `VACUUM INTO` nightly, **pulled by the Mac** (never pushed — the Mac
  sleeps), retained daily 90 days / weekly 1 year / monthly forever. A
  cutover with no restore path is not a cutover.

Also relevant to phasing:

- **Nothing derived is stored**
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)), which
  makes shadow-mode parity checking much easier than expected: you can
  re-derive every streak and total from imported logs and compare, rather
  than trying to migrate counter state.
- **Amounts are scaled integers, and currency is `USD`**
  ([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)) — the
  Sheet has no money columns today, but any hand-entered figures picked up
  during cutover must be scaled on the way in.
- The **`Category` → `Area` mapping above is unchanged** by 03.

## Settled since this ticket was written — [04 — Telegram bot evolution](../shipped/04-telegram-bot-evolution.md)

**The bot topology is fixed; the phase gates are still this ticket's.**

- **Two bots, two tokens** (04 D13). Telegram allows only one process to
  long-poll a token — a second consumer gets `409 Conflict` — so a phased
  cutover *cannot* reuse Task_IQ's token. A second bot is forced, not
  chosen.
- **The new bot takes all capture from cutover day.** Splitting capture by
  concern (Goals/Habits/Allowances new, Items old) was rejected: it makes
  the user the router, and "which bot do I text for this?" is the one cost
  capture cannot absorb.
- **Rollback is a chat, not a deploy.** Task_IQ keeps running, untexted;
  reverting means resuming the old chat. This ticket should lean on that —
  it means a phase gate can fail without an incident.
- **The Sheet keeps filling during overlap**, so it stays a live
  reconciliation source rather than a frozen snapshot. Combined with
  [LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)'s
  re-derivable state, shadow-mode parity checking is cheap.
- **`store.py` is deleted, not adapted** (03 D2), and `VALID_CATEGORIES`
  has no successor — the classifier prompt is built at runtime from the
  live `areas` table (04 D3 extends this to Habits and Allowances too).
- **Gates this ticket now owns that 04 surfaced**: when Task_IQ's scheduler
  is silenced (else both bots nudge — see
  [07](../shipped/07-notifications-motivational-nudges.md)), and what "trusted"
  means per phase.

### Settled since this ticket was written — [09 — Progression system](../shipped/09-progression-xp-levels.md)

**The Ledger starts empty at cutover, and must not be backfilled.**

Task_IQ has no XP to migrate, so there is nothing to map — but the more
important point is that backfilling would be *wrong* even if the data
existed. Forgone XP is priced from a **versioned rate table** precisely so
history is valued at the rates in force at the time
([LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md));
synthesising pre-cutover rows would price them all at day-one rates and
manufacture a history that never happened.

This is also the one place the design and the migration agree by accident:
09's whole economy measures **growth from a baseline**, and the baseline is
literally the day the new system starts. An empty Ledger at cutover is the
intended initial state, not a gap to fill.

One consequence for the phasing: because `best_streak` is the only stored
derived value and everything else folds, the progression subsystem has **no
migration step of its own**. It becomes correct the moment the first
Completion, Entry or dated Task lands in the new store.

## Settled since this ticket was written — [07 — Notifications](../shipped/07-notifications-motivational-nudges.md)

07 hands this ticket **a concrete phase gate** it was owed but could not
name until the notification surface existed.

- ⚠️ **Silencing Task_IQ's old Digest is a gate, and it is not optional.**
  04 D13 leaves **two bots on two tokens** running concurrently, and the old
  bot's scheduler keeps texting its own chat throughout. Until it is
  silenced, every morning delivers two competing digests — so "did I get
  nudged twice?" is a daily lived experience, and worse, **the new Check-in
  cannot be evaluated at all** while a second digest competes for the same
  attention. Place this gate explicitly rather than letting it happen.
- **The old and new pushes are not equivalent, so the cutover is not a
  swap.** Task_IQ's Digest is informational; the **Check-in** is a form you
  answer, and its buttons write to the *new* database only
  ([LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md)). Answering the
  wrong bot's message during overlap is therefore a silent no-op against the
  system you are trying to trust. Worth an explicit "stop answering the old
  one" moment in the plan.
- **Rollback keeps its shape.** 04 D13's property holds — reverting is
  resuming the old chat, not a redeploy — and 07 adds nothing that breaks
  it, because the notifier stores no state
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)) beyond
  `notifications_sent`, which is a dedupe guard. Re-running it is harmless.
- **`notifications_sent` needs no migration.** It has no history worth
  carrying: an empty table means the first run may re-send things you were
  already told about by the old bot, which is a one-day annoyance, not a
  correctness problem. Do not build an importer for it.
- **Nothing in the Motivation library needs migrating either** (07 D4) —
  it starts empty and fills by you sending clips and quotes to the new bot.
  Worth seeding *before* cutover, though, so the first Check-in is not bare.
