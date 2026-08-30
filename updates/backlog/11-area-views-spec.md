# 11 — The six Area views

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [05-view-grammar-and-widget-kit](../shipped/05-view-grammar-and-widget-kit.md) ✅, [10-limits-and-allowances](../shipped/10-limits-and-allowances.md) ✅

## Question

For each of the six bespoke Area views, what does it show and what can you
do there?

[02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)
D6 made these **hand-designed pages, not generated ones** — each gets
Area-specific widgets beyond the shared kit. This is the ticket the user
explicitly asked for a proper session on: *"I want to ensure we do a
proper session for all the bespoke ones to understand how I want all the
defined views to be built."*

Ordered by how much of the daily loop they carry:

- **Fitness** — training, food, sleep, medical. Expect the calorie
  Limit gauge and workout streaks to dominate.
- **Financial** — bills, saving, investing, spend. Expect the
  discretionary-spend Limit gauge and money Goals.
- **Work** — current job. Obligation-heavy, deadline-driven.
- **Career** — learning, side projects, networking, applications. The
  Area that exists specifically because it loses to Work by default
  (02 D2) — so what does this view do to make that loss *visible*?
- **Personal** — chores, admin, errands, relationships.
- **Leisure** — entertainment, screen time, hobbies. The only Area whose
  primary widget is a *ceiling* rather than a floor.

### What each view's spec has to answer

- Which widgets from the kit, in what arrangement, and what's above the
  fold.
- What's **Area-specific** — the thing that makes this a bespoke page
  rather than the generic layout pointed at one Area. If an Area has no
  such thing, say so; it may not deserve a bespoke page.
- How the **contributing** group renders (02 D4) — items tagged elsewhere
  that serve a Goal in this Area. Visually subordinate to the main list,
  but present.
- What you can *do* from here, not just see: complete, log, re-tag, add.
- What it looks like when the Area is quiet.

### Notes

- `Leisure` will be near-empty at launch — nothing migrates into it
  (02 D9). Design for that.
- These are specs, not visuals. [06 — UI mockups](./06-ui-mockups.md)
  turns them into designs.

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

Unblocked. The **Remaining gauge** is the primary widget on **Fitness**
(calorie Cap, protein/sleep Floors), **Financial** (frivolous-spend Cap) and
**Leisure** (screen-time Cap) — the Area that exists because of this feature.

Two specifics fall out: an Allowance carries exactly one **Area** (02 D1),
but 10 D8's many-to-many Entries mean one Entry can feed gauges in two
different Areas, so an Area view must be clear it is showing *this Area's*
Allowance rather than the whole spend. And Allowances link to Goals but do
**not** move the progress percentage (10 D11) — they show as *what serves
it*, like Habits.

### Settled since this ticket was written — [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)

- ⚠️ **Mobile-first is a hard constraint, not a preference** (03 D11). The
  iPhone is a primary *viewing* surface, not just a capture surface —
  Telegram handles capture, but browsing goals, streaks and gauges happens
  on the phone. Design for a phone screen first and expand to the Mac;
  do **not** design a desktop dashboard and squeeze it.
- **Views are served as static Vite/React/TS from the same FastAPI
  process**, reachable only over Tailscale — no public URL, no login screen
  to design ([LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md)).
  It runs under real HTTPS via `tailscale serve`, so **Add to Home Screen**
  is available and the app can launch chrome-free with an icon; a manifest
  and icon set are in scope.
- **URL as state** — filters, sort, active Area, date range. This matters
  more than usual here: a view *is* a saved question (02 D6), so one that
  cannot be expressed as a URL is not really saved.
- **Every displayed number is folded server-side on read**, never cached
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)). Use
  TanStack Query for server state; do not mirror streaks, `Remaining` or XP
  into a client store, which would create a second source of truth.
- **Amounts arrive as scaled integers** and are formatted client-side —
  `1200` renders as `$12.00`, `25` as `2.5 lbs`
  ([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)).
  Currency is **`USD`**; `KCAL` is now **`CALORIES`**; **`POUNDS`** is new.
- **The heatmap grid renders Sunday-first**
  ([LVTM-0008](../../docs/adr/0008-period-alignment-follows-reconciliation.md)).
  Note that N-per-week Habits streak in *anchored* weeks that will not line
  up with those columns — the grid is a grid of **days**, which are
  unambiguous. Shading whole weeks by outcome would require deciding whose
  week you mean.
- **An offline gap exists and is unsolved.** Behind Tailscale with no
  signal, nothing is viewable. Recorded on the map's *Not yet specified*;
  a read-only service-worker cache is the obvious answer if these views
  turn out to be worth caching.

## Settled since this ticket was written — [05 — View grammar & widget kit](../shipped/05-view-grammar-and-widget-kit.md)

**Unblocked — and this ticket's central question has changed shape.**

[LVTM-0010](../../docs/adr/0010-views-are-scopes-not-stored-layouts.md) makes
a bespoke page a **hand-written component keyed to an Area's stable id** —
not a row, not a stored layout. And 05 D5's generic layout already renders
gauges, streaks, goal progress, task lists and the contributing group for
**any** Area, unprompted, ordered by `pinned` then urgency.

So the question is no longer "which widgets does Fitness get" — it gets them
all already. It is:

> **What does a hand-written Fitness page do that the generic layout pointed
> at Fitness does not?**

If an Area has no answer, say so. The ticket already allowed that an Area
"may not deserve a bespoke page", and 05 D5 makes that outcome **cheap
rather than embarrassing** — the Area still gets a good page, it just isn't a
bespoke one. A finding of "two of the six deserve bespoke treatment" is a
legitimate result here.

### What the kit gives you, so you spec against it rather than inventing

`FilteredList` · `RemainingGauge` · `StreakPanel` (one component for Habits
*and* Allowances, over period outcomes) · `GoalProgress` · `Heatmap` ·
`ProgressionBadge` · `QueueCount`. Logging an **Entry** is a sheet raised
from a gauge, not a widget.

### Constraints this ticket now inherits

- **Widgets are scope-bound.** You cannot spec "the Fitness page shows the
  calorie Cap first" by naming it — that ordering is expressed by `pinned`
  on the Allowance row (05 D3). Spec the *ordering rule*, not the ids.
- **Each widget carries its own `{type, status, window, sort}`** (05 D2), so
  "recent Goals plus all-time streaks on one page" is expressible. There is
  no page-wide filter to fight.
- **Empty sections are omitted, not stubbed** (05 D5). `Leisure` being
  near-empty at launch (02 D9) therefore renders as a short honest page, not
  a wall of placeholders — but check that a page which omits five of seven
  sections still reads as designed.
- **Four empty states exist** (05 D8) and are shared. Do not invent per-Area
  empty copy beyond the `empty` reason's message.

## Settled since this ticket was written — [13 — Measured Goals](../shipped/13-measured-goal-reading-log.md)

**Fitness now has a candidate answer to 05's sharpened question** — *what does
a hand-written page do that the generic layout pointed at Fitness does not?*

13 D6 added an eighth widget, **`MeasureChart`**, and a weight chart with a
Pace line is the most obviously Fitness-shaped thing in the kit. But it is
scope-bound like everything else (05 D3), so the generic layout renders it
too, for any Area holding a measured Goal. That is precisely the test this
ticket exists to apply: if "Fitness gets a weight chart" is the whole
argument for a bespoke page, there is no argument — the generic layout
already does it. A bespoke page has to earn itself on *arrangement and
emphasis*, not on inventory.

Two smaller inheritances:

- The **Remaining gauge** is no longer the only quantitative widget competing
  for the top of Fitness. Calories (a Cap) and body weight (a measured Goal)
  are different mechanisms — 13 D3 kept **Entry** and **Reading** as separate
  entities — but they will sit next to each other and must not read as the
  same kind of number.
- A weigh-in **cadence** is a Habit linked to the Goal (13 D5), not a
  property of the Goal. So Fitness may show one Goal, one chart *and* a
  streak panel that all concern body weight, from three different entities.
  Worth checking that reads as one story rather than three widgets.

### Settled since this ticket was written — [09 — Progression system](../shipped/09-progression-xp-levels.md)

**Per-Area XP is now a real, populated figure** — 02 D10 stamped an Area on
every Ledger row, and 09 D1 makes the per-Area breakdown the load-bearing
read of the whole economy rather than a curiosity. So each Area view has a
genuine progression figure available: *"this Area earned 480 XP in the last
30 days, 38% of your growth."*

It sharpens this ticket's central question in the same direction 13 D6 did,
rather than answering it. Per-Area XP is **scope-bound like every other
widget** (05's rules), so the generic layout renders it unprompted the moment
you point a view at an Area — including Area #7. A bespoke Fitness page still
has to earn itself on *arrangement*, not on inventory.

Two constraints worth carrying in:

- **There are no per-Area levels** (09 D1). The breakdown partitions one
  economy's output; it does not create six economies. An Area view shows an
  Area's *share*, never its own Level.
- Every per-Area figure is **windowed** and must carry its `since` date, like
  every other XP figure
  ([LVTM-0012](../../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)).
