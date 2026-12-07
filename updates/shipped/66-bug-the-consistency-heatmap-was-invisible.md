# 66 — Bug: the consistency heatmap had been invisible since it shipped

Status: shipped 2026-09-10
Reported by: the user — *"should it have shown the calendar and days marked with the legend? it feels missing"*

It should have, and it never had. Two bugs, stacked.

## ⚠️ I had already dismissed this once

Asked about the same panel two days earlier, I checked that
`mark_for_day` returned the right state, saw `partial`, and concluded:

> *"Heatmap is correct — it just looks sparse with one day of data."*

The fold **was** correct. I verified the data and never verified the
**pixels**, which is the exact mistake ticket 49 was supposed to have
taught — `innerText` had said the Inbox was fine while it was clipped to
zero width. A visual complaint needs a visual check.

## Bug 1 — two vocabularies, no translation

The server and the UI name the six states differently, on purpose:

```
server   nothing_due  none_met  partial  all_satisfied  shielded  paused
UI       none         miss      part     met            shield    pause
```

`StreakStrip` has had `OUTCOME_TO_MARK` translating period outcomes
since it shipped. **The heatmap had no equivalent.** It passed
`all_satisfied` straight into `Mark`, `data-s="all_satisfied"` matched no
rule in `mark.css`, and each cell rendered at a correct 29×29px with
`background: transparent; border: 0`. Present, sized, and invisible.

⚠️ **Why nothing caught it:** `HeatmapDay.state` was typed as the UI's
`MarkState`. That annotation was simply false about what the server
sends, so TypeScript had no objection. A wrong type is worse than no type
— it actively certifies the mistake.

## Bug 2 — the calendar did not align to its own axis

Fixed, the marks appeared under `S M T W` — but the series began on
**Monday 2026-09-07**. The grid filled from column 1 regardless of
weekday, so every column header was off by one. A calendar that disagrees
with its own axis is worse than one with no axis.

Leading blank cells now hold the columns open. `getDay()` is Sunday-first
already, matching the header, and the date is parsed as **local
midnight** — `new Date(iso)` is UTC and would shift the weekday for
anyone west of Greenwich, the same defect [56](56-fix-growth-400s-and-fabricated-xp.md)
fixed in `todayIso`.

## The guard

`tests/test_66_heatmap_vocabularies_agree.py` compares
`core.heatmap.MarkState` against `types.ts`'s union, its translation map,
and the shapes `mark.css` actually styles. It fails if either side gains,
loses or renames a state, or if a state is mapped to a shape with no CSS.

Mutation-proven on all three: dropping a mapping entry, targeting an
unstyled shape, and adding a server state the UI never hears about.

## Result

```
S   M   T   W   T   F   S
    ▮   ▮   ▮   ◪
```

Three solid (all satisfied), Thursday half-filled — today, still in
progress.
