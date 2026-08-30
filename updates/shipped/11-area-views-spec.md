# 11 — The six Area views

Status: ready-for-human
Type: wayfinder:grilling
Assignee: msinghbehl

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

---

## Resolution — 2026-08-29

The ticket asked what each of six bespoke pages shows. **The answer is that
none of them is bespoke.** 05 D5 had already licensed that outcome as "cheap
rather than embarrassing"; what this session found is that it is not merely
acceptable but correct, and that the three things which looked like they
needed hand-writing are all improvements to the *generic* layout, which means
Area #7 gets every one of them for free.

The ticket also carried a premise that was already dead. It says *"Leisure
will be near-empty at launch — nothing migrates into it. Design for that."*
[LVTM-0016](../../docs/adr/0016-the-new-system-starts-empty.md) imports
nothing at all, so on day one **all six Areas are empty** and Leisure is not
a special case. See D10.

### D1 — An Area page is a review surface, not part of the daily loop

The question that decided the whole ticket was not "which widgets" but *when
do you open this page and what are you there to find out*. The answer is
**"am I trending right"** — the chart, the streak, the goal, the last 30
days — and explicitly **not** "how much am I still allowed today."

That live question already has two faster answers, both of which beat a web
page:

- the dashboard and Daily view, which [12](../shipped/12-dashboard-and-heatmap.md)
  owns, and
- the bot, where [04](./04-telegram-bot-evolution.md) D7 puts the resulting
  gauge in **every write receipt** and `/remaining` works with Tailscale off.

An Area page that competes with those loses, and loses to itself: it would
be a slower copy of a surface you already have. So the six Areas become a
**review layer** sitting behind the daily loop rather than inside it.

⚠️ **This reverses the emphasis [10](./10-limits-and-allowances.md) set
down.** 10 called the Remaining gauge *the primary widget* on Fitness,
Financial and Leisure. That claim is correct about the **product** and wrong
about the **surface** — the gauge is primary, it just is not primary *here*.
D2 says what stands in its place.

Rejected: a page tuned for the 7am moment. That page exists, it is the Daily
view, and 05 D2 already showed it needs a grammar the Area pages do not
(today's due Tasks *and* dateless Open Loops on one screen).

### D2 — The window is the mode switch; the kit does not grow for a time horizon

An Allowance renders on an Area page as a **streak over its period
outcomes** — *"27 of the last 30 days under cap, 2 shielded"* — not as a
live `Remaining` gauge. Same entity, same scope, same kit, **different
window**.

Nothing had to be invented for this:

- [LVTM-0004](../../docs/adr/0004-period-outcomes-not-a-merged-entity.md)
  already gave Allowances a `met / failed / shielded / paused` outcome
  sequence, for exactly the reason that made them shareable with Habits.
- 05's `StreakPanel` is already **one component for Habits and
  Allowances**.
- 05 D2 already lets every widget carry its own `{type, status, window,
  sort}`.
- 05 D10 already put `range=90d` in an `/area/fitness` URL.

So the entire move is a parameter, and it generalises into a standing rule
that protects a kit which has now reached nine:

> **A different time horizon is a different window, never a different
> widget.** If a surface wants the same scope over a different span, change
> the window. Adding a component is the wrong answer by construction.

Recorded as
[LVTM-0018](../../docs/adr/0018-the-window-is-the-mode-switch.md).

Rejected: gauge on top with history below, which re-opens the competition
D1 just settled and leads the page with a number that is stale the moment
you look away. Also rejected: dropping Allowances from the Area page
entirely — the Fitness page would then be unable to say anything about
calories, which is most of what Fitness tracks.

### D3 — A Goal absorbs what serves it

Body weight was producing **three widgets from three entities** — a Goal
("reach 180 lbs"), a `MeasureChart` (the reading series with its Pace line),
and a Habit streak ("weigh in daily", which
[13](./13-measured-goal-reading-log.md) D5 made a *linked Habit* rather than
a property of the Goal). One subject, three places, no statement anywhere
that they are the same subject.

So a **Goal is the composition unit**. It renders as one block:

```
┌─ Reach 180 lbs ──────────────── 62% ─┐
│  [chart with Pace line]              │   ← if measured (13 D6)
│  ─────────────────────────────────── │
│  serving it                          │
│    Weigh in daily      ▪▪▪▪▪□▪  14d  │   ← linked Habit
│    Calories ≤ 2100     ▪▪▪□▪▪▪  27/30│   ← linked Allowance
│    Negotiate a raise         [Work]  │   ← contributing item (D7)
└──────────────────────────────────────┘
```

Anything linked to the Goal appears **there and nowhere else**; the
standalone Streaks section holds only Habits and Allowances that serve no
Goal. This is
[10](./10-limits-and-allowances.md) D11 taken literally rather than invented
— *"Allowances link to Goals but do not move the progress percentage; they
show as what serves it, like Habits"* — and it needs no schema, because
every link table it reads already exists (01 for Habits and Tasks, 10 D11
for Allowances).

Two consequences worth naming:

- **13 D6's open question dissolves.** `MeasureChart`'s position in the
  fixed order was never specified, because it does not have one — it is
  *inside* the Goal block, and a measured Goal without a Goal is not a
  thing that can be rendered.
- A Habit serving two Goals appears under **both**. That is correct rather
  than duplicated: it is making two claims, and 02 D4's whole argument is
  that the link is what carries meaning.

Recorded as
[LVTM-0019](../../docs/adr/0019-a-goal-absorbs-what-serves-it.md).

Rejected: three sections, which is 05 D2's sketch and shows body weight
three times without saying so. Also rejected: composing the weight story
only inside a hand-written Fitness component — the same three-way split
then reappears unfixed on Financial, Career and every user-added Area.

### D4 — `AreaShare` is the kit's ninth widget, and its rival is computed

[02](./02-categorization-life-domain-taxonomy.md) D2 created `Career`
*because it loses to `Work` by default*, and the ticket asked what its view
does to make that loss visible.
[09](./09-progression-xp-levels.md) D1 supplies the number — *"Career earned
8% of your growth since Jul 30"* — but a share is a self-report. It says you
are losing without naming what beat you.

So the widget carries **both sides**: this Area's share, and the share of
the **top-earning other Area** in the same window.

```
Career · 8% of your growth since Jul 30 — Work leads at 47%
```

The rival is **computed, never named**. A component that hardcoded `Work`
would break the day Work is renamed or merged, which 02 D5 makes an ordinary
user action rather than a migration. Computing it also handles the good case
for free: when this Area *is* the top earner the line says so, which is a win
in the same sense 05 D8 made a drained inbox one rather than an emptiness.

Rejected: a `rival_area_id` column — configuration, a form to design under
[LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md), for
something you would set once and never revisit.

### D5 — No Area gets a bespoke page

D4 looked, for about a minute, like it had produced the ticket's missing
test: *a bespoke page earns itself when it needs data from outside its own
scope*, since 05 D3 binds every widget to the view's scope and a rival
comparison needs two Areas.

**The test does not survive contact with 09 D1.** That figure is *"4% of
your growth"* — a percentage whose denominator is the **whole economy**. The
XP widget was already reading every Area's Ledger rows to compute its own
share. Naming the rival is one more row out of a `GROUP BY` it was running
anyway, so it is a kit widget, and the generic layout renders it everywhere,
unprompted, including on Area #7.

With the test gone, all six were checked and none survived:

| Area | Its candidate | Why it isn't bespoke |
|---|---|---|
| **Fitness** | the weight story; calorie Cap | D3 composes it generically; D2 renders the Cap |
| **Financial** | money Goals + frivolous-spend Cap | structurally identical to Fitness |
| **Work** | obligation-heavy, deadline-driven | a `FilteredList` sorted by urgency — 05 D2 already |
| **Career** | making the loss visible | D4, now a kit widget |
| **Personal** | chores, admin, errands | a task list |
| **Leisure** | a ceiling, not a floor | `Cap` vs `Floor` is a rendering detail inside `StreakPanel` |

⚠️ **This supersedes [02](./02-categorization-life-domain-taxonomy.md) D6**,
which made these *hand-designed pages, not generated ones*. It is recorded
loudly rather than left implied:
[LVTM-0017](../../docs/adr/0017-every-area-page-is-the-generic-layout.md).

What it buys is not saved effort but **reach**. Every decision in this
ticket — the review default, the Goal composition, the rival — becomes a
property of the one layout, so a user-added Area arrives holding all of
them. And it kills the failure mode 05 flagged for
[06](./06-ui-mockups.md) outright — *"a visual language that hand-tunes six
Area identities and breaks on the seventh"* — by removing the six
identities. There is nothing left to break on the seventh.

Rejected: keeping Fitness alone bespoke. Fitness carries the most entities,
which is a reason to test the generic layout against it, not a reason to
exempt it — and D3 was found *by* taking Fitness seriously, so exempting it
would have hidden the improvement inside a component nothing else could
reach.

### D6 — The fixed order

05 D5 called the generic order "fixed" without enumerating it, and D2's
sketch — `Gauges, Streaks, Goals, Tasks, Contributing` — predates every
decision above. It is replaced:

```
Fitness · 12% of your growth since Jul 30 — Work leads at 47%   ← D4, header
─────────────────────────────────────────────────────────────
Goals          each absorbing its chart, Habits, Allowances,
               and contributing items                            ← D3, D7
Streaks        only Habits and Allowances serving no Goal        ← D2, D3
Tasks          FilteredList
Heatmap        this Area's record, satisfied ÷ required          ← 12 D11
```

⚠️ **Amended 2026-08-29 by
[12](./12-dashboard-and-heatmap.md) D11**: the order gains a per-Area
**Heatmap** at the **foot**, below Tasks. This ticket enumerated the order
without one because the heatmap was 12's to place, not because it was
rejected — and an addition at the foot leaves D6's actual decision, *Goals
get the fold*, untouched. It is the same kit widget rendered global on
`Growth view`, at this Area's scope
([LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)).
It earns the place because *"have I been consistent in Fitness"* is a review
question — D1's own framing — and the per-entity streak strips answer it for
each Habit alone, never for the Area as a whole.

**`AreaShare` is a header, not a section.** Two lines under the Area name,
costing almost no vertical space on a phone — which matters, because 03 D11
makes mobile-first a hard constraint and the fold is the scarcest thing on
the page. **Goals get the fold**, because D1 made the page's job *am I
trending right* and a Goal block is now the densest available answer to it.

The header form also settles a case a section could not. On a user-built
view spanning three Areas a "share" has no referent, so **`AreaShare`
renders only where the scope is exactly one Area** and is otherwise omitted
— which is not a special case but 05 D5's existing omit-empty rule doing the
work.

Rejected: a full share section at the top, which spends the phone fold on a
percentage and pushes the goal you are tracking below it. Also rejected:
share as an ordinary mid-page section — a number you scroll to find is a
number you stop looking at.

### D7 — Contributing renders inside the Goal block

02 D4 put cross-area items — a `Work`-tagged *"negotiate a raise"* serving a
`Financial` Goal — in a separate subordinate group at the bottom. D3 makes
that group unnecessary: **a contributing item's only reason to be on this
page is its Goal link**, so anywhere other than under that Goal is somewhere
it has no reason to be.

It renders inside the Goal block, **badged with its home Area**. The badge is
what keeps it truthful — you can see at a glance that a Financial Goal is
being moved by Work-shaped effort, which was 02 D4's actual point, and
"subordinate to the Goal it serves" is a more meaningful subordination than
02 D4's "subordinate to the main list."

⚠️ **This amends 02 D4's rendering clause.** Its *model* — one Area per item,
cross-area reach through the Goal link, never a second tag — is untouched and
remains the reason any of this works.

One consequence accepted rather than hidden: an item whose Goal is filtered
out — `Achieved`, or excluded by the widget's `status` — **has no host and
does not render**. That is defensible, since work serving a finished Goal is
finished, and 05 D8 already requires the server to say *why* a list is empty
if it comes to it.

### D8 — Full inline actions, and the today cell raises the Entry sheet

Everything on the page acts in place: complete a Task or an unlinked Habit,
pause, edit, re-tag, and create via one **+ New in `<Area>`** affordance.

Re-tagging inline conflicts with nothing. 02 D8 reads *"re-tagging is web UI
only"*, so a single re-tag on a web page is squarely permitted; LVTM-0009
only widened it to **also** allow correction in chat. Only **bulk sweeps**
are reserved, and 05 D6/D7 already give those a home at `/inbox` with a
grouped preview.

D2 had removed Entry logging as a side effect — 05 makes the Entry sheet
something you raise *from a gauge*, and D2 took the gauge away. It comes
back on the **streak's rightmost cell, which is today**: tapping it raises
the same sheet the dashboard gauge raises, with `Remaining` shown *inside*
the sheet rather than on the page. D1 and D8 both hold, no new component
exists, and it reads correctly — today is the one cell whose outcome is
still undecided, so it is the only legitimately live thing on a review page.

**A single inline re-tag gets a toast-undo.** 05 D7 gave the sweep a batch
undo on the grounds that it is *"the only operation that overwrites
correctly-classified data"*; a one-tap re-tag does exactly that with **no
preview at all**, and makes the row vanish from the page under your finger.

### D9 — One page range, per-widget overridable

The page carries a single range control, in the URL per 05 D10, defaulting
to **30 days** to match 09 D2's XP default. Any one widget can be expanded
past it in place — the weight chart to all-time without dragging the streak
grids with it.

**This does not reopen 05 D2.** D2's problem was `type`, `status` and `due`
— fields deciding *which entities appear*, which is why Daily could not have
a page-wide one. A range decides only *how far back a widget looks*, never
what is on the page. Tasks are unwindowed (open is open) and are simply
unaffected by it.

Overrides encode **per widget type, not per instance**:

```
/area/fitness?range=30d              ← the ordinary case, readable
/area/fitness?range=30d&chart=all    ← charts opened, streaks left at 30d
```

Per-instance overrides are not offered, because 05 D3 binds a widget to a
scope rather than to an id — a section renders *all* its entities, so there
is no instance to address.

### D10 — Empty is a reason and one affordance; a zero-denominator share is omitted

A wholly-empty Area page shows 05 D8's **`empty`** reason — *"Nothing in
Fitness yet"* — and the single **+ New in Fitness** affordance. Nothing
else. 05 D5 omits empty sections rather than stubbing them, and that rule is
load-bearing here rather than incidental, because
[LVTM-0016](../../docs/adr/0016-the-new-system-starts-empty.md) means **all
six Areas look like this on day one**, not just Leisure.

**A share with a zero denominator is omitted, not rendered as `0%`.** With an
empty Ledger every Area's share is undefined, not zero, and six pages each
claiming `0% of your growth` would be six false statements. This is 05 D5's
omit rule again, so it needs no new state.

The pay-off is that day one is honest: the first fortnight of
[08](./08-migration-phased-cutover-plan.md)'s dogfood is **visibly the act
of filling these pages**, which is what that window is actually for — 08
established it is not a rehearsal but the start of the real history.

Rejected: labelled stubs, which contradict 05 D5 and make every Area look
identical and inert for a week. Also rejected: a fifth empty reason
distinguishing "never had anything" from "has gone quiet" — 05 D8 fixed the
list at four deliberately.

---

### Schema additions

**None.** This is the first ticket on the map to add no table and no column.

`AreaShare` is a fold over the Ledger rows 02 D10 already stamps with an Area
and 09 D1 already specifies grouping. D3's absorption reads link tables 01
and 10 D11 already created. D9's range lives in the URL, which 05 D10 already
established as the place a view's question lives. The kit grows from eight
widgets to **nine**; the schema does not move.

---

### Downstream effects on other tickets

- **[06 — UI mockups](./06-ui-mockups.md)** — the brief shrinks and sharpens.
  There is **one Area layout to mock, not six plus a generic fallback**, and
  05's warning about "a visual language that hand-tunes six Area identities"
  is now unreachable rather than merely discouraged. The inventory is **nine**
  widgets, and the hardest thing to draw is D3's Goal block, which nests up to
  four kinds of child (chart, Habit, Allowance, badged contributing item)
  inside one card on a phone. D6's header, D10's empty page and D8's
  today-cell sheet are also its to draw.
- **[12 — Dashboard, Daily view & heatmap](../shipped/12-dashboard-and-heatmap.md)** —
  **gains the live surface this ticket gave up.** D1 hands it the whole
  "how much am I still allowed today" question and every `RemainingGauge`
  with it, which makes its own open question — *how many gauges before the
  dashboard becomes wallpaper* — both harder and more clearly its own. D2
  gives it the other half of the mode switch: it renders `window=today` where
  the Area page renders `window=30d`, from the same widget. Its "how does a
  breached Allowance rank against an overdue Goal" question is untouched.
- **[14 — Check-in stake ranking](./14-checkin-stake-ranking.md)** —
  untouched. It ranks questions for a push; nothing here changes what is
  answerable.
- **[02 — Categorization](./02-categorization-life-domain-taxonomy.md)** —
  ⚠️ **D6 superseded** (D5 above), and **D4's rendering clause amended**
  (D7 above). D4's model is intact; only "shown separately as a contributing
  group" is replaced.
- **[10 — Limits & allowances](./10-limits-and-allowances.md)** — ⚠️ its
  "the Remaining gauge is the primary widget on Fitness, Financial and
  Leisure" claim is **re-scoped, not withdrawn** (D1). The gauge is primary
  on the dashboard; the Area page shows the same Allowance as a streak.
- **[13 — Measured Goals](./13-measured-goal-reading-log.md)** — its open
  question about where `MeasureChart` sits in the fixed order is **resolved
  by dissolution** (D3): it is inside the Goal block, not in the order at
  all.
- **[05 — View grammar & widget kit](./05-view-grammar-and-widget-kit.md)** —
  the kit is **nine**. D5's "fixed order" is now enumerated (D6), and D2's
  illustrative `Gauges, Streaks, Goals, Tasks, Contributing` is superseded
  by it. Every one of 05's rules survives unchanged.
