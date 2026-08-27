# LVTM-0007 — Amounts are scaled integers; the Unit owns the scale

Decided 2026-08-18 in
[03 — Backend & data architecture](../../updates/shipped/03-backend-data-architecture.md)
(D4). **Amends the Unit enum fixed in
[10 — Limits & allowances](../../updates/shipped/10-limits-and-allowances.md)
D4.**

Every amount is stored as an **integer count of its unit's smallest
increment**. A float never touches an amount — not in the database, not in
a fold, not on the wire.

| Unit | Scale | Typed | Stored | Shown |
|---|---|---|---|---|
| `USD` | 100 | `12` | `1200` | $12.00 |
| `POUNDS` | 10 | `2.5` | `25` | 2.5 lbs |
| `CALORIES` | 1 | `2200` | `2200` | 2200 |
| `MINUTES` | 1 | `40` | `40` | 40 |
| `GRAMS` | 1 | `150` | `150` | 150 g |
| `COUNT` | 1 | `3` | `3` | 3 |

**The rule forbids floats, not fractions.** You type `2.5`, the unit's
scale stores `25`, display renders `2.5`. Cents and tenths are a storage
detail the user never sees.

## Why

SQLite has no native `DECIMAL` — the accepted cost of
[LVTM-0005](./0005-single-vps-sqlite-tailscale.md). And this system is
unusually exposed to float drift, because
[LVTM-0006](./0006-nothing-derived-is-stored.md) means `Remaining` is a
**fold over every Entry**, not a stored total. `0.1` has no exact binary
representation, so hundreds of accumulated additions drift visibly — and
they drift on the number the product exists to show you.

Integer arithmetic cannot drift. That is the whole argument.

## Corrections to the shipped enum

Ticket 10 fixed the enum as `GBP / KCAL / MINUTES / GRAMS / COUNT`. Two
values were wrong for the user's actual reality, and one is missing:

- **`GBP` → `USD`.** Ticket 10 was written in sterling throughout; the user
  is in the United States. Swept across `CONTEXT.md`, `MAP.md` and tickets
  01, 04 and 10 — every `£` example is now `$`.
- **`KCAL` → `CALORIES`.** A US nutrition label says "Calories".
- **`POUNDS` added**, at 1 dp, for body weight.

**`GRAMS` deliberately stays.** This is the one place US and metric agree:
a US nutrition label lists protein, fat and fiber in grams. A protein
target is "150 g", never "5.3 oz" — converting would make the system *less*
like the user's reality, not more.

## For the next engineer

- **Amount-plus-unit is one shared value type.** It is used by Allowance
  bounds, Entry amounts **and** Goal target/current values, so a measured
  Goal (see [13](../../updates/backlog/13-measured-goal-reading-log.md)) is
  precision-safe by the same rule. Do not invent a second amount
  representation for Goals.
- **Changing a unit's scale later means multiplying every stored row.**
  These are one-time choices; `POUNDS` at 1 dp matches what a bathroom
  scale reads.
- **Send minor units over JSON as integers** and format in the frontend.
  JavaScript numbers are float64, and integers stay exact far past any
  plausible total — but a *formatted* float on the wire would reintroduce
  exactly the drift this ADR removes.
- **`MILES` was raised and deliberately not added.** It is the obvious next
  unit for runs and walks; no answer was given, and enum values are not
  added speculatively. Adding one is a code change, as 10 D4 established.
- The enum carries **arithmetic and display semantics**, which is why it is
  a code enum rather than seed data like **Area**
  ([LVTM-0003](./0003-areas-are-extensible-seed-data.md)). That asymmetry
  is deliberate; do not "improve" it by moving units into a table.
