# LVTM-0018 — The window is the mode switch, never a new widget

Decided 2026-08-29 in
[11 — The six Area views](../../updates/shipped/11-area-views-spec.md)
(D2, with D9 as its control surface).

**A different time horizon is a different `window`, never a different
widget.** The same scope rendered at `window=today` is a live gauge; rendered
at `window=30d` it is a streak over period outcomes. One entity, one kit
entry, two readings.

```
Dashboard    RemainingGauge(allowance, window=today)   "620 calories left"
Area page    StreakPanel(allowance,  window=30d)       "27 of 30 under cap, 2 shielded"
```

## Why this is a rule and not just a choice

Nothing had to be built for the Area-page rendering, and that is the point —
every piece already existed for other reasons:

- [LVTM-0004](./0004-period-outcomes-not-a-merged-entity.md) gave Allowances a
  `met / failed / shielded / paused` outcome sequence.
- [05 D2](../../updates/shipped/05-view-grammar-and-widget-kit.md) gave every
  widget its own `{type, status, window, sort}`.
- 05's `StreakPanel` is already **one component for Habits and Allowances**.
- 05 D10 already put `range=90d` in an `/area/fitness` URL.

So the obvious-looking request — *"Fitness needs a history view of my calorie
cap"* — is answered by a parameter, and answering it with a component would
have grown a kit that has now reached nine entries. The kit is the thing this
rule protects: it is the inventory
[06](../../updates/shipped/06-ui-mockups.md) must draw and every future
surface must choose from, and it grows quietly if each new time horizon is
allowed to bring a widget with it.

## A range is not a filter

05 D2 was emphatic that there is **no page-wide filter**, because the Daily
view needs *today's due Tasks* and *dateless Open Loops* on one screen and no
single `due` value satisfies both. That argument does not extend to a range,
and the distinction is worth stating precisely:

| | decides | may be page-wide |
|---|---|---|
| `type`, `status`, `due` | **which entities appear** | no — 05 D2 |
| `window` / `range` | **how far back a widget looks** | yes |

So an Area page carries one range control in the URL, defaulting to **30
days** to match [09 D2](../../updates/shipped/09-progression-xp-levels.md)'s
XP default, and any one widget may be expanded past it in place. Overrides
encode per widget **type**, not per instance — `?range=30d&chart=all` —
because LVTM-0010 binds a widget to a scope rather than to an id, so a
section renders all its entities and there is no instance to address.

Unwindowed widgets are simply unaffected: an open Task is open regardless of
range.

## The consequence to watch

Removing the live gauge from a surface removes whatever hangs off it. 05
makes logging an `Entry` *a sheet raised from a gauge*, so the Area page lost
Entry logging as a side effect of this rule and had to get it back another
way — the streak's **rightmost cell is today**, and tapping it raises the same
sheet with `Remaining` shown inside it (11 D8).

That repair generalises with the rule: today is the one cell whose outcome is
still undecided, so it is the legitimately live thing on any historical
rendering. Anywhere this rule takes a gauge away, that cell is where the
write affordance goes.
