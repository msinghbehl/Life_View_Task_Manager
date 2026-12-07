# 17 — Forms, sheets & the correction affordance

Status: shipped
Type: wayfinder:prototype
Assignee: msinghbehl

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

## Resolution — 2026-08-30

Three variants built for Surface 1 and Surface 3 — Surface 2 drawn once, its
shape already pinned by 10 D7/D8 — as live, click-through prototypes at
[`prototypes/17-forms-sheets-corrections.html`](../../prototypes/17-forms-sheets-corrections.html),
inheriting [LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)
unmodified.

### D1 — Surface 1: the segregated card wins

Chosen as built. The irreversible fields — direction, schedule, period — live
inside one bordered, accent-edged "Set once" card, cut out from the
everyday-editable fields (name, Area, notes) around it. Friction is
concentrated in one visually distinct zone rather than distributed
field-by-field (the rejected inline-tag variant) or gated behind an extra step
(the rejected staged-reveal variant). Stays on one screen, arriving cold from
`promote 7 habit` with no surrounding navigation.

### D2 — Surface 2: one sheet, two entry points

No contest — 10 D7/D8 already pinned the shape. The same `LogEntry` sheet
raises from a Today gauge's `+` and from an Area streak's dashed today cell
(11 D8), with `Remaining` shown inside the sheet in the latter case since the
page itself carries no gauge. Allowance selection is toggle chips, not
checkboxes, to keep the M2M relationship thumb-reachable inside a sheet's
fixed height. One build defect caught in review: the first draft only wired
the `+` on the first gauge row to open the sheet — every gauge row's `+` opens
it now.

### D3 — Surface 3: two named actions, but the correction button is visually secondary

The two-named-buttons shape — "Change (from tomorrow)" and "Fix a past
entry," both always visible and explicitly labeled — won over a whisper-quiet
text link and a history-only reveal, but only after de-weighting: "Fix a past
entry" is outlined and smaller, stacked below the full-weight primary Change
button, never equal to it. The first draft gave both buttons equal
prominence deliberately, to test whether the discoverability was worth the
risk [LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md)
warns about — it wasn't: equal weight reads as "these are two normal ways to
edit," which is exactly the inference that ADR forbids the app from inviting.
The winning shape keeps the label, so a user doesn't have to think to check
history, without inviting a casual tap into rewriting the past.

⚠️ This **clarifies** LVTM-0025 rather than amending it: "quieter" means
*differentiated visual weight*, not necessarily *hidden* behind a link or
buried inside the version-history strip. Recorded as an addendum on that ADR
rather than a new one.
