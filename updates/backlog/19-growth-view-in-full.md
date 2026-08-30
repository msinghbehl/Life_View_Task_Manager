# 19 — Growth in full

Status: ready-for-agent
Type: wayfinder:prototype

Blocked by: [06-ui-mockups](../shipped/06-ui-mockups.md) ✅

## Question

06 drew the heatmap. It did **not** draw the rest of `Growth`, which 12 D12
fixes in this order: merged growth panel → Lost/Forgone → heatmap → Level →
coaching archive. Inherits
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md).

### The merged growth panel

The windowed XP figure **is** the Area breakdown's header (12 D12), not a
separate widget — the breakdown needs it as a denominator.

⚠️ 09's two phone hazards sit together here and neither was drawn: the **window
picker** (30d / 6mo / 1yr / all) and a **six-row Area breakdown**.

⚠️ **The `since` date is mandatory on every window, all-time included** (09 D2)
— it is the thing that stops this reading as the lifetime total
[LVTM-0012](../../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)
forbids. No lifetime total is ever rendered.

### Lost / Forgone

Two related negative figures, side by side, that must not read as one number
doubled (09 D4).

### The Level

Unwindowed, rarely-changing, never falling — ⚠️ except on a Correction
([LVTM-0027](../../docs/adr/0027-high-water-marks-are-stored-folds-are-not.md)).
A **milestone marker, not a progress bar** (09 D3); a filling bar
misrepresents what it does, and an unwindowed number above a windowed one
invites reading it as a total.

### The coaching archive

⚠️ **Commentary beside the folded numbers, never as the number** (09 D12) — its
figures are *generated*, not folded, and can disagree with them. Visually
subordinate is a design problem, not a copy one.

⚠️ **More than one note per month is possible.** 16: a repair regenerates and
**appends**; latest by `created_at` is current and the superseded note stays
readable. That is a version strip of the same shape as a versioned bound's —
coordinate with [17](./17-forms-sheets-and-corrections.md).

### Also here

**Reaching a measured Goal's target is a prompt, not a state change** (13 D7).
*"You hit 180 — mark it Achieved?"* is the celebration moment in this product,
and it is the one screen where tone matters more than density.
