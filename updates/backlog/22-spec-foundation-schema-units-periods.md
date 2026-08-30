# 22 — Spec: Foundation — schema, units, periods & Areas

Status: ready-for-agent
Type: spec
Phase: 1 of 10 — nothing precedes this

Blocked by: *(nothing — this is the first buildable phase)*

Vocabulary: [CONTEXT.md](../../CONTEXT.md). Architecture: [PLAN.md](../../PLAN.md).
Governing ADRs: [LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md),
[LVTM-0003](../../docs/adr/0003-areas-are-extensible-seed-data.md),
[LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md),
[LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md),
[LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md),
[LVTM-0008](../../docs/adr/0008-period-alignment-follows-reconciliation.md),
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md).

## Problem Statement

Every figure this product exists to show — **Remaining**, a **Streak**, a
**Mark**, a **Growth** number — is a fold over append-only logs rather than a
stored value. That makes three primitives load-bearing before any feature can
be built on them:

- **What an amount is.** `Remaining` is recomputed from every **Entry** on
  every read, so a float would let rounding drift accumulate directly onto the
  number the product exists to show.
- **What a period is.** A **Streak** counts consecutive `met` **Periods**. If
  a period boundary is ambiguous — which week, whose midnight, what happens on
  a DST change — the streak is not merely wrong, it is *unreproducible*, and a
  fold that returns different answers on different days cannot be trusted or
  tested.
- **Where a thing belongs.** Every **Item**, **Goal**, **Habit** and
  **Allowance** carries exactly one **Area**, always. Areas are extensible seed
  data rather than a code enum, so "validate against the fixed list" has to
  become "validate against the live list" without weakening into "accept
  anything".

Get any of these wrong and every later phase inherits the error silently,
because nothing stores a second copy to disagree with.

## Solution

Build the foundation the other nine phases stand on: a SQLite store with a
migration runner, a **Unit** enum that owns arithmetic and display, a period
module that answers boundary questions deterministically, the **Area** table
seeded with six real Areas plus **Unsorted**, the general **Version**
side-table pattern, and a backup that runs before the first real write.

No feature ships in this phase. Its whole output is primitives plus the tests
that pin them down.

## User Stories

1. As the single user, I want my data to live in one file on a machine I
   control, so that no service can deprecate my task history.
2. As the single user, I want the app reachable only over Tailscale, so that
   there is no login screen and no public attack surface.
3. As the single user, I want `$12.00` to be exactly `$12.00` after a thousand
   folds, so that my remaining budget is never off by a cent that compounds.
4. As the single user, I want to type and read ordinary decimals, so that
   scaled-integer storage never leaks into what I see.
5. As the single user, I want protein tracked in grams and money in dollars,
   so that units match the labels and statements I actually read.
6. As the single user, I want a gym week that starts the day I started, so
   that beginning on a Wednesday does not hand me a squeezed 4-day first week
   still owing a full quota.
7. As the single user, I want my spending month to follow the calendar, so
   that it reconciles against rent and my paycheck.
8. As the single user, I want midnight to mean the same thing all year, so
   that a DST change cannot silently break or extend a streak.
9. As the single user, I want six Areas ready on day one, so that I can start
   using the system without configuring taxonomy first.
10. As the single user, I want to add an Area later, so that a new part of my
    life does not require a code change.
11. As the single user, I want to rename an Area without losing its history,
    so that "Fitness" becoming "Health" is a label change and nothing more.
12. As the single user, I want retiring an Area to move its rows somewhere
    real first, so that nothing is ever orphaned.
13. As the single user, I want **Unsorted** to exist for things the classifier
    genuinely cannot place, so that it abstains rather than guessing wrong.
14. As the single user, I want **Unsorted** unreachable from any hand-edit
    path, so that it stays a queue that drains rather than the junk drawer
    `Other` became.
15. As the single user, I want nothing ever hard-deleted, so that a correction
    is visible in history rather than replacing it.
16. As the single user, I want ids that are never reused, so that a reference
    written in a note last year still points at the same thing.
17. As the single user, I want a nightly snapshot pulled to my Mac, so that
    losing the VPS costs me a day at most.
18. As the single user, I want backups running before my first real write, so
    that there is never a window where my data exists in exactly one place.
19. As the single user, I want to open the database with `sqlite3` over SSH,
    so that a broken app is not a lost dataset.
20. As the person building this, I want a migration runner from commit one, so
    that schema changes in later phases are ordinary rather than exceptional.
21. As the person building this, I want a general Version side-table pattern,
    so that phases 3 through 5 do not each invent their own.
22. As the person building this, I want period arithmetic in one module, so
    that the streak fold, the heatmap and the notifier cannot disagree about
    which day a period closed.

## Implementation Decisions

### Store

- **SQLite in WAL mode, no ORM, hand-written SQL.** One file on one
  always-on VPS, reachable only over Tailscale — zero public ports, and
  therefore **no authentication code anywhere in this repo**
  (LVTM-0005). Do not add an auth layer "for later"; it is coupled to
  sharing being out of scope.
- **A migration runner ships in this phase**, before any table that a later
  phase will alter.
- **`INTEGER PRIMARY KEY AUTOINCREMENT` on every table.** Ids are per-table,
  stable and never reused (LVTM-0002).
- **Nothing is hard-deleted.** Soft-delete for Items, Goals, Habits and
  Allowances; **Void** for Entries and Readings. Every fold skips voided rows;
  the row keeps its id and stays readable.
- ⚠️ **No derived value is stored** (LVTM-0006). If a later phase proposes a
  cached total, a running balance or a `state` column that the period fold
  reads, it is reopening this ADR. The sole exceptions are **high-water
  marks**, introduced in phase 5.

### Units

- **`Unit` is a genuine code enum**, unlike **Area** — a unit carries
  arithmetic and display semantics, so adding one is necessarily a code change.
  Members: `USD` (2 dp), `POUNDS` (1 dp), `CALORIES`, `MINUTES`, `GRAMS`,
  `COUNT`.
- **Every amount is an integer count of the unit's smallest increment.**
  `$12.00` is `1200`; `2.5 lbs` is `25` (LVTM-0007). The rule forbids
  *floats*, not *fractions* — decimals are parsed on the way in and formatted
  on the way out.
- **Amount-plus-unit is one shared value type**, carried by Allowance bounds,
  Entry amounts, and Goal `start_value`/`target_value` alike. Build it once
  here; phases 3 and 4 consume it unchanged.
- `GRAMS` sits deliberately alongside US units — a US nutrition label lists
  protein in grams, so it *is* the native unit.

### Periods

The module answers one question — *which period does this date fall in, and
when does that period close?* — for four cases:

| Case | Alignment | Rationale |
|---|---|---|
| Weekday-set **Habit** | The scheduled *day* | A non-scheduled day is not a period, so a weekday habit can never be broken by a weekend |
| N-per-week **Habit** | **Anchored** 7-day week, fixed at creation | Reconciles against nothing, so it starts the day you started — never a squeezed first period |
| **Allowance** | Calendar `day` / `week` / `month` | Reconciles against paychecks, rent and statements |
| Fixed weeks (Allowance weeks, the **Heatmap**) | Start **Sunday** | — |

- **Alignment follows reconciliation** (LVTM-0008) — it is not one global
  setting.
- **The `Anchor` is set once and never moves.** A **Pause** marks periods
  `paused` but does not shift it; if the anchor moved, the period grid would
  slide underneath a live streak and the fold would stop being reproducible.
- **Period boundaries use `America/Los_Angeles`, fixed and recorded**, so
  "midnight" cannot drift across DST.

### Areas

- **A record, never a bare string**: stable id, editable label, description,
  `seeded` flag (LVTM-0003).
- **Six seeded rows** — `Fitness`, `Financial`, `Work`, `Career`, `Personal`,
  `Leisure` — plus **`Unsorted`**.
- **Work and Career are deliberately separate.** Work is externally-set
  obligation and always loud; Career is self-directed trajectory. Merged,
  career work loses *invisibly*.
- **`Unsorted` is not an Area but a state of not having decided.**
  Machine-reachable only: the write path must reject `Unsorted` from any
  hand-edited or API-supplied value, and offer it in no picker.
- **The `description` is injected into the classifier prompt at runtime**
  (phase 8 consumes this), which is what lets a newly-added Area receive items
  with no code change.
- **Validation enforces membership against the live Area list**, not a
  constant. The "never write an off-list value to storage" guarantee is
  unchanged; only its enforcement point moved.
- **Retire and merge re-point rows before removal** — nothing is ever
  orphaned — and, per phase 6, re-point every saved view in the *same
  transaction*.

### Versions

Establish the pattern the later phases populate:

- A **Version** is one dated row of a commitment's configuration carrying an
  `effective_from`, **read as-of-the-date, never as-of-now**.
- **It lives on a typed side-table, never on the entity row.** The invariant,
  stated as a test rather than a taste: *if the fold reads it, it is not a
  column on the entity* (LVTM-0024). The entity keeps identity and cosmetics.
- The test that decides membership is `mark(day) = satisfied ÷ required` —
  does the closed-period fold read this field? That formula ships in phase 5;
  the *pattern* ships here.

### Backups

- **Nightly `VACUUM INTO` snapshot. The Mac pulls** — the VPS never pushes.
- Kept **daily / weekly / monthly, forever**.
- ⚠️ **Backups run from dogfood day one, not from the flip.** LVTM-0006's rule
  is *before the first write*, and under phase 10's gate the dogfood window's
  data is kept rather than rehearsed.
- This replaces the Google Sheet's free durability and version history, which
  is the cost TIQ-0001's supersession explicitly owed.

## Testing Decisions

**What makes a good test here:** it asserts an externally observable answer —
*what period does 2026-03-08 fall in, what integer does `$12.00` store as* —
never how the module computed it. Period and unit arithmetic are pure
functions of their inputs, so these are the cheapest and highest-value tests
in the whole project.

Per the confirmed seam strategy, this phase is tested at the **`core/` fold
seam** (pure functions) plus a thin store-level check. There is no HTTP
surface yet.

- **Units** — property tests: parse→store→format round-trips for every enum
  member at its own precision; ⚠️ an assertion that **no float type appears in
  any amount path**, which is the one bug that would silently survive every
  other test.
- **Periods** — table-driven tests across all four cases, and specifically:
  an anchored week started on each of the seven weekdays; a DST spring-forward
  and fall-back date in `America/Los_Angeles`; a monthly Allowance across
  a 28-, 30- and 31-day month; the Sunday-start rule for fixed weeks.
- **Areas** — the seed produces exactly six plus `Unsorted`; a write
  attempting `Unsorted` from a hand-edit path is rejected; retire and merge
  leave zero orphaned rows; a rename preserves every row's association.
- **Store** — ids are never reused after a soft-delete; a voided row stays
  readable and is skipped by a fold; the migration runner is idempotent.
- **Backups** — a snapshot restores to a byte-identical logical dataset.

**Prior art:** none — this is the first code in the repo. This phase
*establishes* the prior art the other nine cite, so its test layout is a
deliverable in its own right.

## Validation gate

Phase 2 does not start until all hold:

- [ ] Migration runner applies and re-applies cleanly.
- [ ] Every enum member round-trips at its own precision; no float in any
      amount path.
- [ ] Anchored weeks correct for all seven start weekdays.
- [ ] Period boundaries correct across both DST transitions.
- [ ] Exactly six seeded Areas plus `Unsorted`; `Unsorted` unreachable by hand.
- [ ] Retire and merge orphan nothing.
- [ ] A backup snapshot restores.

## Out of Scope

- **Any entity.** Items, Habits, Allowances and Goals are phases 2–4.
- **Any HTTP endpoint** — phase 6.
- **Any authentication.** There is none, permanently (LVTM-0005). Do not
  build a stub.
- **Any Google dependency.** Calendar was dropped and TIQ-0002 resolved with
  it; reintroducing one reopens that ADR.
- **Any importer.** ⚠️ The database starts empty and **no Task_IQ row is ever
  imported** (LVTM-0016). No migration script exists or should be written.
- **The `ledger` table.** It was deleted by LVTM-0026 before it was ever
  built. XP is a fold; see phase 5.

## Further Notes

The single most valuable thing this phase produces is the **period module's
test suite**. Every streak, every heatmap **Mark** and every **Forgone**
figure in phases 3–5 resolves through it, and a period bug there is
indistinguishable from a domain bug at every layer above.

⚠️ Note also what is *absent* by design: no `state` column on **Habit**, no
`active` flag on **Allowance**, no `current_value` on **Goal**, and no
`ledger` table. Each was proposed and each was removed by a named ADR. A
builder who adds one back "for speed" reopens a decision rather than making an
optimisation.
