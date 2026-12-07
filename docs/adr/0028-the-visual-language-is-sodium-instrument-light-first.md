# LVTM-0028 — The visual language is Sodium instrument, light-first

> ⚠️ **Amended by [LVTM-0036](./0036-the-visual-language-is-dusk-glass.md) (2026-11-03).**
> The palette, faces and surface treatment below are replaced by Dusk glass.
> Every rule about *meaning* (one signal, mono figures, shape-encoded heatmap,
> no tiles, each theme solved against its own ground) still holds.

Decided 2026-08-30 in
[06 — UI mockups](../../updates/shipped/06-ui-mockups.md) (D1–D4), by building
all four candidate directions as live prototypes and reading them on the
phone. The prototype that produced the decision is kept at
[`prototypes/06-ui-directions.html`](../../prototypes/06-ui-directions.html).

**One visual language for every surface: a near-neutral ground with a single
sodium-amber signal, Archivo for text and IBM Plex Mono for every figure.
⚠️ Light is the primary theme and dark is derived from it — not the reverse.**

```
ground   #F7F7F8   surface #FFFFFF     ink   #15171A
ink2     #5A616A   ink3    #666D76     rule  #D2D7DD   track #DCE0E5
accent   #A85F00   good    #12805A     bad   #C41F2C
```

## What was actually chosen, and what was never in play

Four directions were drawn — Editorial ledger, Swiss instrument, Ruled
notebook, Sodium instrument — each rendering **the same markup** across Today
(clean and bad), the heatmap and the Area page. That was the point of the
build: [LVTM-0017](./0017-every-area-page-is-the-generic-layout.md) and
[LVTM-0020](./0020-today-acts-growth-reviews.md) already fixed the section
*order*, and 12 D8/D16 already fixed the *form* of a gauge and the absence of
truncation. So the choice was never about layout, and a direction that wanted
to move a section was not a candidate.

**What varied was voice, marks, type and encoding. Nothing else.** Anyone
adding a surface later inherits the order from the map and only the language
from here.

## ⚠️ The heatmap's hardest constraint does not exist

12 D15 worried that the heatmap *"spends six states on a ~10px square that
must stay legible to a colour-blind reader in both themes"*, and treated a
seventh state as unaffordable on that basis.

Drawing it dissolved the premise. 12 D10 fixes the grid at **7 columns with
weeks running downward** — the mobile-native form. On a 390px phone that is
not a 10px cell; the first build rendered it full-bleed at **50px** and it ate
the entire screen. The grid therefore has to be **width-capped** (~236px,
giving a ~30px cell), which is a real constraint 12 never stated, and which
leaves a third of the width free for the legend and the day detail.

At 30px all six states are comfortable. **12 D15's refusal of a breach mark
still stands** — but on its own first reason (a permanent darker square
functions as a punishment, and would teach you to log a smaller number), not
on the pixel-budget reason, which is void.

## The six states are encoded by shape in every direction, so the language cannot break them

All four candidates converged on the same encoding, and the convergence was
forced rather than stylistic: *colour-blind-legible in both themes* removes
hue as a carrier, leaving

```
·  nothing due     a bare centred dot, no enclosure
□  required, none met   an outline, empty
◐  partial         half-filled
■  all satisfied   solid
◉  shielded        enclosed with a core (or a 45° hatch)
▒  paused          flat neutral, no accent
```

Colour rides on top as decoration. The consequence worth keeping: **picking a
visual direction never put the heatmap at risk, and re-skinning later cannot
either.** Cell fill is never the sole carrier of a state.

⚠️ In dark, *nothing-due* and *paused* both risk reading as "off". Sodium's
dark theme therefore gives nothing-due a **baseline tick** rather than an
absence — the one state that had to be drawn differently between themes.

## Why light is primary, and why the inversion was not cosmetic

Sodium was built dark-first — a night panel readout — and chosen in its
**light** theme. Re-anchoring exposed two failures that a derived secondary
palette had been hiding:

| token | as derived | contrast on `#F7F7F8` | now |
|---|---|---|---|
| `--ink3` muted ink | `#8B929B` | **2.94** — fails | `#666D76` (4.89) |
| `--accent` sodium | `#B96E00` | **3.71** — large text only | `#A85F00` (4.56) |

`--ink3` carries period labels, ages, counts and every `since` date at
11–12.5px; `--accent` carries the Goal percentage and the current tab. Both
were failing as body text on the theme that is now primary.

**The rule this leaves behind: the primary theme's palette is solved against
its own ground, and the second theme is solved again — never inverted.** That
is [LVTM-0022](./0022-the-heatmap-is-the-economy-drawn.md)'s *both themes*
clause given a procedure.

## For the next engineer

- **Type is two faces and no more.** Archivo for everything textual, IBM Plex
  Mono for **every figure** — amounts, ages, streak counts, percentages,
  `since` dates — with `font-variant-numeric: tabular-nums` wherever digits
  sit in a column. A number in the text face is a bug: gauges are rows
  (12 D8), and rows only stay scannable if the digits align.
- **The accent is a signal, not a brand colour.** Sodium marks *your own
  activity* — gauge fill, satisfied days, the current tab, a Goal's progress.
  It is never decoration. `--bad` is reserved for a breach and the alert zone;
  `--good` for the drained-inbox and empty-and-complete wins (05 D8).
  ⚠️ **Addendum from
  [21 — Empty states & the app shell](../../updates/shipped/21-empty-states-and-app-shell.md):**
  `--bad` also covers **empty-and-broken** — a genuine fetch/technical
  failure, not a domain breach, but real enough to earn the same alarm
  treatment. **Unreachable** does *not* get it: LVTM-0005 makes an
  off-Tailscale state routine rather than a crash, so it stays in a neutral
  zone, told apart from empty-and-broken by glyph and copy rather than
  colour. The reservation widens from *"a breach"* to *"a breach or a real
  failure,"* and still excludes anything routine.
- **Never introduce a card grid.** 12 D16 makes `Today` unbounded, so a
  bounded tile composition is unbuildable — the direction is carried by type,
  hairline rules and row rhythm, and every surface added later inherits that.
- **A gauge name column must fit the name.** Drawing this caught
  `Discretionary` truncating to `Discretion…` at 80px, which hides *which*
  Allowance you are reading — strictly worse than a shorter bar. 104px, and
  the bar takes the remainder.
- ⚠️ **This is the closest of the four candidates to the category default**, and
  that was named as its cost when it was chosen. Near-black-plus-one-accent is
  what every streak tracker looks like. The specificity has to come from the
  parts that are *not* generic — the shape-encoded heatmap, the dense gauge
  row, the Goal block's nesting, the unbounded page — so a later surface that
  reaches for a stock card or a stock chart is giving away the only thing
  holding this apart.
