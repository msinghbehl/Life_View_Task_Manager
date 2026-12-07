# LVTM-0036 — The visual language is Dusk glass

Decided 2026-11-03 by reading three live directions on the phone and the Mac
([`prototypes/22-ui-refresh-directions.html`](../../prototypes/22-ui-refresh-directions.html),
direction C). **Amends [LVTM-0028](./0028-the-visual-language-is-sodium-instrument-light-first.md)**:
it replaces 0028's palette, faces and surface treatment. Every rule 0028 drew
about *meaning* stands.

**A warm ambient ground behind translucent grouped panels. Manrope for text,
JetBrains Mono for every figure. Motion is part of the language. The Mac gets
its own layout. Light stays primary, and each theme is solved against its own
ground.**

## Why 0028 needed amending

0028 named its own cost: Sodium was *"the closest of the four candidates to
the category default."* After two months of daily use the user called it
*"clunky and mechanical… good for functionality and usability but not fun."*
The baseline screenshots (verify-lifeview, three weeks of seeded data) backed
that up in five specific ways:

- On the Mac the phone column floated in a grey void. There was no desktop
  layout.
- Every block stacked tiny all-caps mono eyebrows (`TODAY`, `HABITS 1/2 DONE`,
  `ALLOWANCES 1/1 OK`), so the page read like a spec sheet.
- The theme pill and `Freeze today` floated unanchored and clipped the right
  edge.
- **The phone gauge bar rendered at 0px.** `.gauge-row__bar` is
  `flex: 1; min-width: 0` beside six fixed-width siblings. LVTM-0028 drew
  that bar as a dense single row. At 390px the bar loses, so the screen's
  most important glyph disappeared.
- A tick changed a box's colour and nothing else happened.

## What changes

| | Sodium (0028) | Dusk glass (0036) |
|---|---|---|
| Ground | flat `#F7F7F8` | three soft radial glows (peach, lilac, haze) on `#F7F1EA`; dark: amber/violet/blue glows on `#0D0B12` |
| Surface | hairline rules and row rhythm | translucent **grouped panels** (`--surface`, 26px radius, soft lift) |
| Faces | Archivo + IBM Plex Mono | **Manrope** + **JetBrains Mono** |
| Section labels | all-caps mono eyebrows | sentence-case panel titles |
| Gauge | one dense row | **two lines**: name and figure, then a full-width bar. A bar that can be squeezed to zero is not a gauge |
| Feedback | colour flip | spring tick, a check that draws itself, a small fill burst, a progress ring for the day |
| Phone nav | flat text tab bar | floating glass pill with icons and a sliding active thumb, still exactly three slots |
| Mac | the phone column, framed | sidebar (the same three slots) and two unbounded columns |

## What does not change

- **One signal.** Amber marks *your own activity*. `--bad` is a breach or a
  real failure, and `--good` is the empty-and-complete win. The ground's
  glows are atmosphere, never a signal: no glow colour may encode state.
- **Every figure is mono with tabular numerals.** A number in the text face
  is still a bug.
- **The heatmap's six states are encoded by shape.** They are drawn as
  circles now (dot / ring / half / solid / ring-with-core / flat). Colour is
  still decoration, so the re-skin left the encoding untouched. That was
  0028's prediction, and it held.
- **No bounded tiles, and `Today` truncates nothing** (LVTM-0021). A panel is
  an unbounded group of rows. It grows with its content and is never a
  fixed-size cell in a grid. The Mac's two columns are two unbounded stacks,
  not a dashboard grid.
- **`/inbox` gets no nav slot** (LVTM-0020). The Mac sidebar holds Today,
  Growth and Areas only. The prototype's sidebar had an Inbox link. That was
  wrong, and it was dropped.
- **Light is primary.** Dark is solved again against its own ground, never
  inverted.

## ⚠️ Glass without blur

The panels are translucent but **not** blurred. The ground is smooth
gradients, so `backdrop-filter` on every panel would buy no visible
difference and cost scroll frames on an older iPhone. Blur is reserved for
chrome that real content scrolls under: the tab bar and sheets. The ground is
painted once on a `position: fixed` layer (`body::before`), because iOS
Safari ignores `background-attachment: fixed`.

## ⚠️ Contrast is measured against the worst composite

A translucent panel has no single background colour. Every text token is
therefore solved against the **worst** composite it can sit on: each glow at
full strength, bare and under a panel. By flat colour math every pair clears
**5:1**, not 4.5. The headroom is deliberate: 0028 recorded a token at 4.89:1
on paper that axe-core measured at 3.97:1 once it was anti-aliased.
`--accent` is the text-safe amber. `--fill` is the brighter decorative amber
for bars, rings and heatmap cells, where no text sits on top. **If you change
a glow or the panel alpha, re-measure every text token.**

## For the next engineer

- A new surface is a panel of rows, not a card. If it wants a fixed height,
  it is the wrong shape for this app.
- Motion clarifies a write: a tick, a fill, a thumb moving to the active tab.
  It is never ambient decoration, and `prefers-reduced-motion` turns all of
  it off (global.css).
- The specificity 0028 worried about now comes from the ground and the
  motion as well as from the shape-encoded heatmap and the Goal block. The
  same warning applies: a stock card or a stock chart gives that away.
