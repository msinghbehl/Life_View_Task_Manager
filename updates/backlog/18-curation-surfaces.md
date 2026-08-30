# 18 — Curation surfaces: the queues, the sweep, the library

Status: ready-for-agent
Type: wayfinder:prototype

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
