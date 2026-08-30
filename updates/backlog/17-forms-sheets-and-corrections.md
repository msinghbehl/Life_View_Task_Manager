# 17 — Forms, sheets & the correction affordance

Status: ready-for-agent
Type: wayfinder:prototype

Blocked by: [06-ui-mockups](../shipped/06-ui-mockups.md) ✅

## Question

Mock the three surfaces where the user *writes configuration* rather than
reads a fold. All three inherit
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md);
none of them was drawn by 06.

### 1. The deep-linked create-Habit / create-Goal form — the hardest constraint in the set

04 D12: `promote 7 habit` in Telegram creates **nothing**. It replies with a
link, and the source Item flips to `Promoted` only when the form is submitted.

So the form must accept a `?from=<item id>` prefill and be usable **on a
phone, arriving cold from a chat** — no surrounding navigation, thumb-reachable,
one screen if at all possible. It is the only surface in the product with no
context around it.

⚠️ Note what it has to collect: 15 established that `direction`, `period` and
`schedule_kind` are **not editable after creation** — archive and create anew.
So this form is the *only* place those are ever set, and getting them wrong
costs the user an entity. That argues for more friction here than anywhere
else in the app, which fights the one-screen constraint. That tension is the
ticket.

### 2. The `LogEntry` sheet

05's kit: a sheet raised from a gauge, supporting **backdating** (10 D7). It is
a form, not a tile. Must be raisable from a gauge row on `Today` and from the
today cell on an Area page (11 D8 — the only live element on a review page).

### 3. ⚠️ Supersede vs. correct — and the version-history strip

[LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md)
puts the **entire weight** of the correction/supersede distinction on the UI,
and 16 confirmed the strip *"is not optional."*

- **Superseding is the default** ordinary edit — *"takes effect tomorrow, 31
  Aug"* — because a change lands at the next boundary (LVTM-0024).
- **Correcting is a separate, quieter action**, reachable from the
  version-history strip.
- ⚠️ **The app must never infer which was meant** from the size of the change.

Draw the strip, both actions, and the confirmation each needs. A backfill must
never be presented as costing anything.
