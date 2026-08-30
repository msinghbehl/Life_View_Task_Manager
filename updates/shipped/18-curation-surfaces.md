# 18 — Curation surfaces: the queues, the sweep, the library

Status: shipped
Type: wayfinder:prototype
Assignee: msinghbehl

Blocked by: [06-ui-mockups](../shipped/06-ui-mockups.md) ✅

## Question

Mock the surfaces that exist because
[LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md) keeps
**curation** on the web. All inherit
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md).

### `/inbox` — two queues, deliberately outside the view grammar

05 D6: **Unclassified above Unsorted**. 04 D8 makes Unclassified the more
urgent — a held row might be an Entry (a gauge is under-counting) or a
Completion (a streak breaks at midnight). Unsorted is cosmetic.

- Both must read as **queues that drain**, never as badges that live there.
- ⚠️ **The drained Inbox is the state you should see most often, and it is a
  win** (05 D8's `drained`). It must not look like a page that failed to load.
- 07: `+N more →` from a Check-in lands here several times a week, so this is a
  destination reached from a push, not just a place you visit.
- ⚠️ **Never give `Unsorted` a route.** Triage lives here precisely so it gets
  no scope value and no hub row.

### The grouped sweep preview — the one operation that overwrites correct data

05 D7: collapsed groups by **source** Area with counts, expandable, one Apply,
undo as one batch.

⚠️ **It now needs an XP line.** 16 D5 made a sweep able to redraw a year of
`AreaShare`, and since [LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md)
there is no Ledger to hold the old attribution — the fold simply re-reads. The
preview is the **only** thing that shows the blast radius before you commit.

### The Areas hub

05 D4: a scrolling hub behind the third bar slot, with `pinned` Areas floated.
It absorbs Area #15 and saved view #9. The bar never grows.

### The Motivation library (07 D4)

Curation only — adding is capture, you send it to the bot. Retire, edit, re-tag,
and see what has been shown recently (folded from `motivation_shown`, never a
stored `seen` flag).

⚠️ **Clips are stored as Telegram `file_id`s**, so this screen must render a
library of things it **cannot preview locally**. Solve that deliberately rather
than discovering it late.

## Resolution — 2026-08-30

Four surfaces built as one live, click-through prototype at
[`prototypes/18-curation-surfaces.html`](../../prototypes/18-curation-surfaces.html),
inheriting [LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)
unmodified. Only the two surfaces carrying a ticket-named tension — the
sweep's new XP line and the un-previewable clip — got a variant contest;
`/inbox` and the Areas hub had a shape 05 already settled, so each got one
design instead, checked at both a light and a heavy density.

### D1 — `/inbox`: one design, checked at three states

Unclassified listed above Unsorted per 04 D8, each row carrying its own
action (`Retry` / `Sort manually` for Unclassified, a tap-to-file Area chip
row for Unsorted — no modal, matching 04 D6's single-item correction already
being web-native). Checked at a clean morning, a bad-March density (60
Unsorted, rendered as a normal scroll rather than a truncated list — this
page is reached specifically to browse it, unlike the alert zone LVTM-0021
forbids truncating on `Today`), and the drained win state, which gets its
own centred `--good` treatment rather than reusing empty-and-correct copy.

### D2 — the sweep preview: the header total and the per-group line, together

Three shapes were built — header-total-only, XP inline on the collapsed row,
and a muted secondary line per row — and the winner is **the first and third
combined**: one aggregate line under the title ("moves 400 XP of history into
Reading — mostly from Personal") plus each group's own muted secondary line
("carries 340 XP of history to Reading") beneath its item count. The inline
variant was rejected on its own merits: putting the XP figure on the same
line as the item count made it compete for the row's one line of attention,
and read closer to a reward than the neutral re-attribution 16 D5 actually
describes. Splitting the two numbers across the header and the row keeps the
at-a-glance total *and* the per-group breakdown without either competing
with the item count for primacy. Expanding a group still lists the
underlying items with their own XP, unchanged across all three shapes; so
does the banner naming the batch-undo and the `Apply → Undo` round trip,
which is 16 D5's real safety regardless of how the preview labels the number.

### D3 — the Areas hub: one design, checked at two densities

05 D4's shape drawn directly — a scrolling list, `pinned` Areas floated to
their own section at the top (same flag, one level up from the gauge-row
ordering in 05 D3), then every other Area, then saved views with their query
gisted inline (02 D6 / 05 D10 — a view is a saved question, so showing the
question is what keeps ten saved views legible without opening each one).
Checked against day one (six bare Areas, nothing pinned, no saved views —
the actual first screen every install shows per LVTM-0016) and against
fifteen Areas plus three saved views, which is 05 D4's own test ("it can't
be designed for six") met directly: no redesign at density, just more rows.

### D4 — the Motivation library: the Telegram bridge wins

Three answers to "the row cannot show what the clip actually is" were built.
**Unavailable placeholder tile** borrowed the visual grammar of a broken
image — a fixed box occupying real space to announce that nothing loaded.
**Metadata-first, no thumbnail slot** leaned fully into "this is a catalog,
not a gallery," but cost some at-a-glance distinction between a clip and a
quote. The winner, **the Telegram bridge**, keeps the metadata-first row but
makes the missing preview an explicit, one-tap hand-off — "Open in
Telegram" — back to the one surface that can actually render the clip,
rather than a dead end the library silently accepts. This resolves the
ticket's own instruction to solve the `file_id` problem deliberately: the
limitation stops being something the row apologizes for and becomes a
routed capability. It costs one small addition beyond 07 D4's spec — the
message's chat/link must be stored alongside the `file_id`, not just the id
alone, so the bridge has somewhere to point. "Shown recently" stays a fold
over `motivation_shown` in every variant, never a stored `seen` flag.

⚠️ The prototype is throwaway and still holds every rejected variant, kept as
the evidence for D2 and D4. It is not the component kit — do not extend it.
