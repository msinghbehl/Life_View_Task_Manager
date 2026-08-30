# LVTM-0016 — The new system starts empty; Task_IQ history is never imported

Decided 2026-08-29 in
[08 — Migration & phased cutover plan](../../updates/shipped/08-migration-phased-cutover-plan.md)
(D1/D2). **Supersedes this repo's assumption that a migration exists at all**,
and voids [02](../../updates/shipped/02-categorization-life-domain-taxonomy.md)
D9's migration clause.

**Life View Task Manager's database begins with the six seeded Areas plus
`Unsorted`, and nothing else. No row of Task_IQ data is ever imported — not
history, not open commitments. There is no migration script in this repo, and
none should ever be written.**

```
Task_IQ Sheet  ──────╳──────▶  LVTM SQLite
                  no path

LVTM day zero:
  areas       6 + Unsorted   (seed data, LVTM-0003)
  items       0
  goals       0
  habits      0
  allowances  0
  entries     0
  readings    0
  ledger      0
```

## Why

The user's framing, which settled it before any trade-off had to be priced:

> *"when this tool is built and running, it will have its own history, we don't
> want to port the history the other task tool has, I want to start fresh with
> the life view tool."*

The Sheet was then read to check what that gave up. It gave up almost nothing.

**66 rows, of which 54 are dead** — 41 `Done`, 13 `Deleted`. Twelve are live:
5 Open Tasks, 5 Parked Ideas, 2 Notes. Two of the Notes are `test123` and a
landlord's phone number. **Two of the five Parked Ideas are this project**
(*"Build a system or task dashboard…"*, *"Add edit option to Tasky"*), and a
third is answered by [LVTM-0015](./0015-a-push-is-a-question.md)'s Reminder.

## The fact that made it unarguable

⚠️ **Task_IQ never recorded a completion date.** `store.py`'s `set_status`
writes the `Status` cell and nothing else; `Timestamp` is *capture* time,
written once in `add_items` and never updated. The Sheet has no column for
when anything finished.

So a `Done` row asserts only *"this happened sometime between capture and
now."* Which means, at **any** price and by **any** importer:

- no heatmap can be backfilled
- no streak history can be reconstructed
- no XP or period outcome can be derived for any past day

The 41 completed rows are titles with no *when*. Every argument for importing
history rests on history being there, and it is not — it was never written
down. This was not known to tickets 01–13; each of them reasoned about the
migration as though the Done rows carried dates.

## What this deletes

Not answers — **work**. Five hazards this repo had accumulated are void rather
than resolved:

| Struck | Why it is void |
|---|---|
| The `Category` → `Area` mapping table (02 D9) | Nothing is read, so nothing is mapped. `Learning` had **zero rows** anyway |
| `Other` re-classification, ⚠️ *one LLM call per row* | Four rows — two deleted, and the live two are `test123` and a phone number |
| ⚠️ The `sqlite_sequence` bump, called *"the single most likely way to silently corrupt the migration"* | It only fires when a script **inserts explicit ids**. Nothing does |
| `Calendar Event ID` maps to nothing (03 D9) | True but moot |
| Shadow-mode **parity** checking | Compares two copies of one dataset; there is now one copy |

The `sqlite_sequence` entry is the instructive one. It was a hazard
**manufactured by the solution**, not present in the problem: bypassing the
sequence was necessary only to preserve ids 1–66, and preserving ids was worth
doing only to keep references working — for rows nothing would ever reference
again. Removing the importer removed the danger it had introduced.

## Consequences

- **`AUTOINCREMENT` is never bypassed.** Ids start at 1 on a fresh sequence.
  03 D7's `INTEGER PRIMARY KEY AUTOINCREMENT` rule — adopted to avoid the exact
  Task_IQ id-reuse bug — now has no exception anywhere in the codebase.
- **The XP baseline is literally day one.**
  [LVTM-0012](./0012-xp-is-windowed-growth-from-a-baseline.md) measures growth
  *from a baseline*, and 09 had already ruled out backfilling the Ledger
  because versioned rate tables
  ([LVTM-0013](./0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md))
  exist precisely so history is priced at historical rates. That argument now
  covers the whole database, not just the economy.
- ⚠️ **Big-bang cutover became the safe option, not the reckless one.** A
  single switch is normally dangerous because rollback strands data across two
  systems. It cannot here: Sheet data is already written off, so falling back
  costs nothing not already discarded.
  [04 D13](../../updates/shipped/04-telegram-bot-evolution.md)'s *"rollback is
  a chat, not a deploy"* is **free** only because of this ADR. Had history been
  ported, the two decisions would have been in direct conflict.
- **The trust gate cannot be a parity check.** With one copy of the data there
  is nothing to compare, so 08 D4 gates on a fixed dogfood window of real usage
  instead — and because the new bot is texted for real throughout, that window
  is not a rehearsal: it *is* the beginning of the system's history.
- **Task_IQ's Sheet stays live and keeps growing**, since 08 D7 leaves the old
  bot capturing indefinitely as a hot standby. It is simply never read by this
  system.

## What this costs

- ⚠️ **Five real open Tasks are dropped**, two of them already overdue against
  cutover — a dentist appointment and an HDFC self-attestation. Accepted: if
  they still matter they resurface, and if they do not, they were not live.
- **Provenance is lost.** `Raw Message` recorded what you originally typed for
  all 66 rows. Nothing carries it forward.
- **The system has no history on day one**, so every windowed XP figure, every
  streak and the heatmap all start blank. This is the intended initial state
  rather than a gap — but it means the first month shows a system that looks
  emptier than the one it replaced.

## The trap this ADR exists to prevent

A future session — human or agent — will read tickets 02, 03, 04, 07 and 09,
find their careful "settled since" notes about column mappings, `Other`
re-classification and bumping `sqlite_sequence`, and reasonably conclude that
an importer is owed and was simply never finished.

**It is not owed. It was deliberately deleted.** Do not write one. If importing
Task_IQ data is ever genuinely wanted, that is a new decision that must first
answer the question this one turned on: *where would the completion dates come
from?*
