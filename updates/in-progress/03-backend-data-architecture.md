# 03 — Backend & data architecture

Status: ready-for-human
Type: wayfinder:grilling
Assignee: msinghbehl (agent-driven)

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅, [02-categorization-life-domain-taxonomy](../shipped/02-categorization-life-domain-taxonomy.md) ✅, [10-limits-and-allowances](../shipped/10-limits-and-allowances.md) ✅

## Question

What does the new backend look like?

Specifically:
- Database choice (e.g. SQLite vs. Postgres) and hosting (same Mac as
  Task_IQ, a small cloud VM, a managed service) — given this stays
  single personal use, don't over-provision.
- API shape that both the Telegram bot and the web frontend talk to.
- Auth model for the web app — even single-user apps typically want a
  login gate if reachable outside localhost.
- Whether/how it preserves Task_IQ's ADR-0004 guarantees (soft-delete
  only, stable non-reused IDs) in the new schema.

Depends on the Domain Model ticket resolving what entities actually need
to be stored. Telegram Bot Evolution and Migration & Phased Cutover Plan
are both blocked on this one.

### Schema requirements already fixed by [02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)

- An **`areas` table** — Areas are data, not a code enum
  (**LVTM-0003**). Record shape: stable never-reused id, editable label,
  description, `seeded` flag. Six seeded rows.
- A required **`area_id`** on Items, Goals, Habits *and* Limits (D7).
- An **`area_id` stamped on every Ledger entry** at award time (D10) —
  history, not a live foreign-key relationship in spirit, though it points
  at the same table. Must survive an Area being retired, which is why
  Area ids are never reused.
- Area **retire/merge reassigns rows before removal** — nothing is ever
  orphaned. Combines with soft-delete
  ([LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md)).
- Validation enforces membership against the **live** Area list, not a
  constant. The "never write an off-list value" guarantee is unchanged;
  only its enforcement point moved.

Also note TIQ-0001's warning, carried in
[docs/adr/README.md](../../docs/adr/README.md): this ticket supersedes the
Google Sheet, so it must consciously say how phone-native visibility and
the manual-edit fallback are replaced.

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

A whole entity and a join arrive with 10, and this ticket is now unblocked:

- **`Allowance`** — area, unit, direction (`Cap`/`Floor`), amount, period
  (`day`/`week`/`month`, calendar-aligned), active. A *fifth* entity;
  `Habit` is untouched ([LVTM-0004](../../docs/adr/0004-period-outcomes-not-a-merged-entity.md)).
- **`Entry`** — amount, `occurred_on`, optional note. Append-only. Never an
  `Item`, so it does not touch the capture-inbox tables.
- **An Entry↔Allowance join** — many-to-many (10 D8). One $12 lunch counts
  fully against both a `Frivolous` Cap and a `Takeaways` Cap.
- **Nothing is stored as a running total.** `Remaining`, `Pace`, period
  outcomes, streak and shield balance are all folds over Entries plus the
  bound, per [LVTM-0001](../../docs/adr/0001-derive-dont-store-counters.md).
  No rollover (10 D6) is what keeps each period's fold independent, so
  schema must not introduce a carried-balance column "for speed" without
  reopening that decision.
- **The shared period-outcome module** (`met | failed | shielded | paused`)
  is a real unit this ticket must place — it is consumed by both `Habit`
  and `Allowance` and owned by neither.
- **`Unit` is a genuine code enum** (`USD` 2dp, `KCAL`, `MINUTES`, `GRAMS`,
  `COUNT`), unlike `Area`. Amounts need a precision-safe type — `USD` in
  particular must not be a float.
