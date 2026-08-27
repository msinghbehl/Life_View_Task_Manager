# 08 — Migration & phased cutover plan

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [03-backend-data-architecture](./03-backend-data-architecture.md)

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
