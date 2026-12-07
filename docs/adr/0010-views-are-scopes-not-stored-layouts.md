# LVTM-0010 — Views are scopes, not stored layouts

Decided 2026-08-29 in
[05 — View grammar & widget kit](../../updates/shipped/05-view-grammar-and-widget-kit.md)
(D1/D2/D3/D5). **Implements
[02 D6](../../updates/shipped/02-categorization-life-domain-taxonomy.md)'s
"a view is a saved question" and fixes what it left mechanically undefined.**

**A view stores one axis pinned and nothing else. Every widget on it
resolves itself from that scope.**

No view anywhere stores a widget list, a widget order, or the id of a thing
to display.

```
view = { areas: [...] | *,  widgets: [...] }

Fitness    areas:[1]  │ Gauges, Streaks, Goals, Tasks, Contributing
Daily      areas:*    │ DueToday, HabitsToday, Gauges, OpenLoops
Overdue $  areas:[2]  │ GoalProgress(status=overdue)

each widget carries its own { type, status, window, sort }
```

## The reframing that produced it

[02](../../updates/shipped/02-categorization-life-domain-taxonomy.md) split
views two ways — **area views vs time views**, and **bespoke vs generic** —
and both splits read as two kinds of object.

The first is not. **It is one grammar with a different axis pinned.** An area
view fixes `areas` and lets each widget choose its time; a time view lets
`areas` be `*` and each widget fixes its own time. Once that collapses,
everything else follows: there is one grammar to implement, one URL shape,
and one set of widgets.

The **Daily view is what forced it.** Daily wants today's due Tasks *and*
Open Loops — dateless Tasks, oldest-first — on one screen. Under a single
view-wide filter those are contradictory: `window:today` and `due:none`
cannot both hold. A view-wide filter would have made Open Loops a separate
screen or a hardcoded exception. Pushing time down to the widget dissolves
it, and as a bonus **`Open Loop` stops being a special case** — it is
`FilteredList(type=Task, status=open, due=none, sort=age desc)`, with no code
of its own.

## What follows from storing nothing

**The six Area views are not rows.** An area view is a route derived from the
`areas` row, because 02 D4 already fixed its query completely — items tagged
with that Area, plus items linked to a Goal tagged with that Area, shown
separately as *contributing*. There is nothing left to store. The bespoke
layouts are React components keyed by the Area's **stable id**, with the
generic layout as fallback.

**Area #7 gets a working page for free.** Not an empty shell — gauges,
streaks, goal progress and lists, populated, the moment the Area exists. This
is the property that made the decision. 02 D5 made Areas user-extensible and
06 warns against "a visual language that hand-tunes six Area identities and
breaks on the seventh"; storing nothing per view is what structurally
prevents that.

**Widgets are scope-bound, and `pinned` lives on the entity row** —
`allowances`, `habits`, `goals` and `areas` — never on a view. A widget asks
"every Allowance in this Area" and orders by pin, then urgency. Putting the
flag on the entity is forced by having no view row, but it is the better
design regardless: one toggle affects every view showing that entity.

**The generic layout self-configures.** A user-built view is
`{label, areas, types, status, window, sort}` with **no widget column**; the
layout renders what those types imply and omits empty sections. Building a
view means writing a question, which is what a view was defined to be.

## Why not a stored widget list

It is the obvious design and it fails in two specific ways, both of which
are states you can reach by hand:

- **`widgets:[]` is a page you can build** — a view configured into
  emptiness, indistinguishable from a broken one.
- **Adding an Allowance to Area 7 produces no gauge** until you go and add
  its widget. The data changed and the view didn't, which is the bug this
  whole product is supposed to not have.

A stored list is also a second thing that can disagree with the query. With
only the query, there is nothing to drift.

## Consequences for the API

**The backend must stay ignorant of layout.** Since the query determines the
layout, a `/api/view` endpoint would need to know what sections a view
contains — a second copy of this rule, living in Python. So there is one
endpoint per widget type, fetched in parallel:
`/api/allowances?area=1`, `/api/habits?area=1`, `/api/goals?area=1`.

This also matches the cache model 03 D11 already chose. Logging an Entry
invalidates `['allowances', 1]`; gauges refetch while streaks and goals stay
on screen. A fat view endpoint would flicker the whole page on every write.

## Consequences for the URL

02 D6's test — *a view that cannot be expressed as a URL is not really
saved* — is met literally. The query string carries the full question;
`/view/3` expands to its stored query rather than replacing it. An ad-hoc
question is therefore first-class and bookmarkable without saving a row, and
**saving is naming the URL you are already looking at**.

## For the next engineer

- **If you are about to add a column to `views`, stop.** Almost everything
  proposed for one — widget order, a pinned metric, a per-view sort — belongs
  on the entity row instead, where it serves every view at once. That is
  where `pinned` went, and it is the pattern.
- **"Which Allowance does this gauge show?" is not a question this system
  can answer**, and that is deliberate. Widgets show *all of them in scope*,
  ordered. If you need one specific thing foregrounded, pin it.
- **Do not give `Unsorted` a scope value** to make triage a view. It would
  hand it a route, a hub row and a permanent identity — the exact drift 02
  D7's *machine-reachable only* rule exists to prevent, and how Task_IQ's
  `Other` became a junk drawer. Triage lives at `/inbox`, outside this
  grammar, and `Unclassified` could never have been a view anyway: it is not
  an `Item`, so it belongs to no Area.
- **This ADR rhymes with
  [LVTM-0006](./0006-nothing-derived-is-stored.md) but is not the same rule.**
  0006 says nothing *derived* is stored, so reads fold from logs. This says
  nothing about a view's *composition* is stored, so layout folds from the
  query. Both replace stored state with a computation over the real data, and
  both make an entire class of stale-state bug unreachable.
