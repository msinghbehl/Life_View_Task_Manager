# 19 — Growth in full

Status: shipped
Type: wayfinder:prototype
Assignee: msinghbehl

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
coordinate with [17](../shipped/17-forms-sheets-and-corrections.md).

### Also here

**Reaching a measured Goal's target is a prompt, not a state change** (13 D7).
*"You hit 180 — mark it Achieved?"* is the celebration moment in this product,
and it is the one screen where tone matters more than density.

## Resolution — 2026-08-30

Five surfaces built as one live, click-through prototype at
[`prototypes/19-growth-view-in-full.html`](../../prototypes/19-growth-view-in-full.html),
inheriting [LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)
unmodified. Three surfaces carrying a ticket-named tension — the merged
panel, Lost/Forgone, and the target-reached prompt — got a three-way variant
contest; the Level and the coaching archive had a shape already settled (09
D3, 16 D5), so each got one confident design, checked at two states instead.

### D1 — The merged growth panel: horizontal-scroll window chips + a compact hero, over two-line Area rows

Three layouts were built: a fixed 4-up segmented window picker with two-line
Area rows, the same segment with six single-line "gauge-row" rows (12 D8's
density), and horizontal-scroll window chips paired with a compact
single-line hero figure and two-line rows. **The scroll-chip layout won.**
It trades the segmented control's guarantee that all four windows are
visible at once for a shorter panel overall — the compact hero shares one
line with its `since` date rather than stacking, and it was chosen over the
single-line dense rows, which fit more tightly but cost each Area its own
breathing room. The `since` date stays mandatory on every window including
`All`, and — proven directly in the prototype's data — `All`'s `since` is a
real calendar date (launch day), never "the beginning of time," which is
what keeps it from reading as the lifetime total LVTM-0012 forbids.

### D2 — Lost/Forgone: stacked rows, each carrying its own definition

Three layouts were built: twin equal-weight cards side by side, full-width
stacked rows each with a distinct icon and a one-line definition, and a
single bordered block split by a rule with a definition above each figure.
**The stacked layout won.** 09 D4's warning — that the two figures must not
read as one number doubled — turns out to be a words problem, not a layout
problem: the winning design spends the extra vertical space on explicit,
differing definitions ("a streak or shield broke" vs. "a due commitment
went unanswered"), which is what actually separates the two events. The
side-by-side cards were rejected because equal size and colour reproduce
exactly the failure mode 09 D4 named — reading as one total cut in half.

### D3 — The Level: one design, checked at two states

09 D3's shape drawn directly — a large mono numeral, "Level" beneath it, no
filling bar, a row of discrete dots marking milestones already passed (never
a fractional distance to the next one), and a short history of recent
level-ups. Checked against a just-leveled-up state (one quiet flash line
above the block naming the event and its date) and an ordinary day with no
level-up in the window — the block itself is identical either way, which is
the point: 09 D3 wants the Level "rarely-changing," so the page should not
dramatize every visit.

### D4 — The coaching archive: one design, checked at two densities

Commentary rendered as its own small, italic card — deliberately
subordinate to any numeric figure on the page, per 09 D12 — checked against
a month with a single note and a month regenerated after a backdated repair
(16 D5). In the repaired case, the current note (latest by `created_at`)
is the visible card and a "Show 1 earlier version" toggle reveals the
superseded note beneath, kept readable rather than replaced — the same
version-strip shape [17](../shipped/17-forms-sheets-and-corrections.md)
used for a versioned bound, applied here to a generated document instead of
a configured number.

### D5 — The target-reached prompt: the celebratory takeover, chosen as a deliberate one-screen exception

Three tones were built: a minimal confirm sheet identical in weight to every
other confirm in the app, a restrained mark using only a `--good` accent
rule and a plain mono figure, and a celebratory takeover with large centred
type and an emoji headline. **The celebratory takeover won**, on an explicit
call: 13 D7 names this as the one screen where tone matters more than
density, and the minimal and restrained options both read as underselling
what the ticket calls the product's actual celebration moment. This is
recorded as a **deliberate, scoped exception** to
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)'s
otherwise near-black-plus-one-accent restraint — it applies to this one
prompt only, is not a precedent for other confirms, and does not touch the
type system (still Archivo + IBM Plex Mono; the emoji rides on top of text,
it does not introduce a third face).

⚠️ The prototype is throwaway and still holds every rejected variant, kept as
the evidence for D1, D2 and D5. It is not the component kit — do not extend
it.
