# 05 — View grammar & widget kit

Status: shipped
Type: wayfinder:grilling
Assignee: msinghbehl

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅, [02-categorization-life-domain-taxonomy](../shipped/02-categorization-life-domain-taxonomy.md) ✅, [10-limits-and-allowances](../shipped/10-limits-and-allowances.md) ✅

## Question

What *is* a view, mechanically — and what is the shared vocabulary every
view is built from?

This ticket owns the grammar, not any particular page. It was split out of
the original "Web UI & views spec" because
[02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)
D6 turned that into seven surfaces, which is more than one session can
specify without going shallow. It **blocks** both halves:
[11 — The six Area views](./11-area-views-spec.md) and
[12 — Dashboard & calendar heatmap](../shipped/12-dashboard-and-heatmap.md).

### What 02 already fixed, and is not up for renegotiation

- A **view is a saved question**, never a stored tag. Nothing is tagged
  with a view's name.
- Views split two ways: **area views** vs **time views** (Daily, the
  dashboard), and **bespoke** (the six seeded Areas) vs **generic**
  (anything the user builds).
- An **area view** resolves to: items tagged with that Area, *plus* items
  linked to a **Goal** tagged with that Area, the latter shown separately
  as a **contributing** group.
- Users can build their own views from v1; those get the generic layout.

### What this ticket must settle

- **The query shape.** What can a view actually ask for? Areas, date
  windows, entity types (Task/Goal/Habit/Limit), status, Goal linkage,
  priority? Is it a fixed set of filter dimensions or something more
  open — and what's the smallest grammar that covers the six bespoke
  views plus plausible user-built ones?
- **How a view is stored**, given users create them (02 D5). Same
  seeded-data treatment as Areas — stable id, editable label — or
  something lighter?
- **The generic layout.** What does a user-built view look like out of the
  box, before any customisation?
- **The widget kit.** The shared, Area-agnostic components every view can
  use: filtered list, streak panel, goal-progress, limit gauge, completion
  heatmap, XP/level display. What's the actual set, and what does each
  need from the backend?
- **Which widgets are configurable per view**, if any — 02 D6 chose
  bespoke-plus-generic over fully composable, so the answer may be "none
  for bespoke, a fixed menu for generic."
- **Navigation.** How do you move between six Area views, the Daily view,
  the dashboard, and N user-built views without a sidebar of twenty
  entries? This gets worse as users add views, so it can't be designed for
  six.
- **The `Unsorted` triage surface** (02 D7). It has a count on the
  dashboard; where does the actual triage happen, and does it deserve a
  view of its own?
- **Area management UI** — the add / rename / merge-retire operations from
  02 D5, including the optional bulk re-tag sweep on add. Where does that
  live, and how does the sweep present its proposed changes?
- **Empty and failure states**, once — every view inherits them. A newly
  added Area is empty *and correct*; a broken query is empty *and wrong*.
  They must not look the same.

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

This ticket is now unblocked, and gains a widget-kit primitive:

- **The Remaining gauge**, with four states: under bound, at bound,
  **breached** (negative and still counting — 10 D9 has no hard stop), and
  **shielded**. One component must render both a **Cap** and a **Floor**,
  whose motivations are opposite, and show the derived **Pace** line only
  on multi-day periods.
- **Overshoot is displayed even on a shielded period** (10 D10), so the
  shielded state is not simply "looks like it passed".
- **Entry logging** is a web surface too, not Telegram-only (10 D7),
  including backdating and correction — so the kit needs an entry affordance
  that is not the capture box.
- Lead with the **direction word**, not the type name: *Protein — Floor
  120 g*, never "Protein allowance" (10 D3).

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

---

## Resolution — 2026-08-29

**A view is a scope, not a layout.** The ticket asked "what *is* a view,
mechanically" and expected a filter grammar. The answer is narrower and
more useful: a view stores **one axis pinned and nothing else**, and every
widget on it resolves itself from that scope. No view anywhere stores a
widget list, a widget order, or the id of a thing to show — which is what
makes an Area added tomorrow get a working page for free, and what keeps
the six bespoke pages from being a different kind of object than the
generic one. Recorded as
[LVTM-0010](../../docs/adr/0010-views-are-scopes-not-stored-layouts.md).

The load-bearing reframing: **02's "area views vs time views" is not two
kinds of thing — it is one grammar with a different axis pinned.** An area
view fixes `areas` and lets each widget choose its time; a time view fixes
time per widget and lets `areas` be `*`. That collapse is what made the
rest fall out.

### D1 — Only user-built views are rows

There is a `views` table, and the six Area views are **not in it**. An area
view is a route derived from the `areas` row: `/area/fitness` needs nothing
stored, because [02](./02-categorization-life-domain-taxonomy.md) D4 already
fixed its query completely — items tagged with that Area, plus items linked
to a Goal tagged with that Area, shown separately as *contributing*.

The six **bespoke layouts** are hand-written React components keyed by the
Area's stable id, with the generic layout as the fallback. Area #7 gets a
route and a working page the moment it is created.

Rejected: one View table with the six seeded as rows carrying a `layout`
pointer. It is more uniform, and it makes "promote a generic view to
bespoke" a one-field edit — but it puts an Area's identity in two tables.
Rename the Area and `views.label` goes stale, which is a drift bug that
buys nothing, since the query was never variable in the first place.

### D2 — `view = { areas, widgets }`; widgets own time and status

The **Daily view broke the obvious answer**, and finding that is what
produced the grammar. Daily wants *today's due Tasks* **and** *Open Loops
(dateless, oldest-first)* on one page. Under a single view-wide filter those
are contradictory — `window:today` and `due:none` cannot both hold — so
Open Loops would have needed its own screen or a hardcoded exception.

So the shared thing is the **Area scope**, and each widget carries its own
`{type, status, window, sort}`:

```
Fitness    areas:[1]  │ Gauges, Streaks, Goals, Tasks, Contributing
Daily      areas:*    │ DueToday, HabitsToday, Gauges, OpenLoops
Overdue $  areas:[2]  │ GoalProgress(status=overdue)
```

**`Open Loop` stops being a special case.** CONTEXT.md defines it as a
derived view over dateless Open Tasks sorted oldest-first; in this grammar
that is exactly `FilteredList(type=Task, status=open, due=none,
sort=age desc)`. Nothing about it needs code of its own.

### D3 — Widgets are scope-bound; `pinned` lives on the entity row

D1 leaves no view row to name *which* Allowance the Fitness gauge shows. So
a widget asks its scope — "every Allowance in this Area" — and renders all
of them, ordered by a **`pinned` flag on the entity row**, then by urgency
(breached first, then nearest to bound).

The flag is on the Allowance/Habit/Goal itself, **not on any view**. That is
what keeps it compatible with D1, and it has a better property anyway: one
toggle affects every view that shows that entity, instead of being
re-pinned per page.

Rejected: pure urgency ordering, with no pin.
[12](../shipped/12-dashboard-and-heatmap.md) had already flagged the
failure — a page that reorders itself daily is hard to read, and muscle
memory never forms. Also rejected: bespoke pages declaring order by unit or
direction in code, which makes reordering Fitness a deploy.

### D4 — Fixed bottom bar, scrolling Areas hub

A bar with a small fixed number of slots, one of which is **Areas** — a hub
screen listing every Area and every saved view. The bar never grows; the hub
is a list, so it absorbs Area #15 and saved view #9 without redesign. This
is the ticket's own constraint met directly: *it can't be designed for six.*

`pinned` recurs here, on the **Area row**, floating your daily Areas to the
top of the hub — the same mechanism as D3, one level up.

⚠️ **[12](../shipped/12-dashboard-and-heatmap.md) fills the slots.** 05 owns
the mechanism and the rule (a slot is for something opened daily; everything
else lives in the hub). 12 owns whether Daily and Dashboard are one screen
or two, which is the question that decides the actual list.

Rejected: a swipeable Area strip — fast at six, a horizontal hunt at
fifteen, and saved views have nowhere to live. Also rejected: no persistent
chrome, which makes Fitness→Work a back-scroll-tap.

### D5 — The query decides the layout

A user-built view row is `{label, areas, types, status, window, sort}` and
**stores no widget list**. The generic layout renders exactly the widgets
those types imply, in a fixed order, omitting empty sections.

D2 and D3 are what made the widget menu unnecessary: widgets already carry
their own filters and already populate from scope, so a generic view pointed
at Area 7 shows gauges, streaks, goal progress and a task list *without
being told to*. `types=*` gives the full stack; `types=[goal]` gives goal
progress alone.

This also closes a failure mode rather than just avoiding work. With a
stored widget list, `widgets:[]` is a page you can build by hand, and adding
an Allowance to Area 7 produces **no gauge** until you go and add its
widget. Neither is reachable here.

### D6 — `/inbox`, deliberately outside the grammar

Both queues on one screen — **Unclassified on top**
([04](./04-telegram-bot-evolution.md) D8 ranks it above Unsorted, because a
held row might be an Entry making a gauge under-count, or a Completion
making a streak break at midnight for something you actually did), Unsorted
below.

**The Inbox is not a view.** It has no `areas` scope, and that is the whole
point: expressing triage as a view would require `Unsorted` to be a legal
scope value, which hands it a route, a hub row and a permanent identity —
the exact drift 02 D7's *machine-reachable only* rule exists to prevent.
Give `Unsorted` a page in the Areas hub and it becomes Task_IQ's `Other`
again. And `Unclassified` could not have been a view regardless: it is not
an Item, so it belongs to no Area and appears in no list.

CONTEXT.md already calls the two siblings and says both must drain; one
screen keeps draining a single habit. **Empty is the win state**, not an
error — see D8, where it gets its own reason code.

### D7 — The sweep previews grouped by source Area, applied as one batch

02 D5's optional bulk re-tag on adding an Area is **the only operation in
this spec that overwrites correctly-classified data on a machine's
suggestion**, so it earns real ceremony.

Grouped by where things move **from**, not listed flat:

```
Sweep into "Reading" — review 15 proposed

☑ Personal → Reading      12 ▸
☑ Leisure  → Reading       2 ▸
☑ Unsorted → Reading       1 ▸
        [ Skip ]  [ Apply 15 ]
```

Grouping is the mobile-first call: "12 from Personal, 3 from Leisure" is
judgeable at a glance on a phone; fifteen individual rows is not. Uncheck a
group, or expand and uncheck rows.

**Applied under one batch id, so the sweep undoes as a unit** — not row by
row. This is a small addition to 03's data model, not just UI (see *Schema
additions* below).

It may touch decided items, which is the only reason it is worth building:
restricting it to `Unsorted` would find nearly nothing, because `Unsorted`
is designed to drain. One safety already holds without new work — Ledger
entries stamp their Area at award time and are immutable (02 D10), so a
sweep rewrites present tagging and can never rewrite history.

### D8 — The server says *why* a list is empty

`[]` is ambiguous. It could mean the Area is genuinely empty or that a saved
view points at an Area retired last month, and the client cannot tell those
apart from the response. So the reason is **reported, not inferred**:

| reason | reads as |
|---|---|
| `empty` | "Nothing in Reading yet" — empty *and correct* |
| `drained` | "✓ Inbox clear" — empty *and complete*, a **win** |
| `dead_area` | "This view asks about a retired Area" **[Fix]** |
| *(fetch throws)* | "You're off Tailscale" **[Retry]** |

The ticket demanded that empty-and-correct not look like empty-and-wrong.
Four states, not two: **empty-and-complete is a distinct thing from
empty-and-correct**, and it is the one the Inbox and a finished Daily view
land on. A drained Inbox reading "Nothing here" is telling you you failed at
nothing.

⚠️ The unreachable state is **routine here, not exceptional**.
[LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md) puts
everything behind Tailscale, so "can't reach the server" is a normal daily
condition with a one-toggle fix. It must name Tailscale. A generic "Something
went wrong" would send you debugging a server that is fine.

Paired with prevention: **merge-retire re-points any saved view referencing
that Area in the same transaction** it re-tags the items. `dead_area` becomes
rare rather than routine — but it is still reported, because "assumed
impossible" plus a silent blank page is how this fails in practice.

Rejected: client-side inference. It is a second implementation of a server
rule in TypeScript, which is precisely the drift the one-`core`-package rule
([03](./03-backend-data-architecture.md) D2) exists to forbid.

### D9 — One endpoint per widget type, fetched in parallel

`/api/allowances?area=1`, `/api/habits?area=1`, `/api/goals?area=1`,
`/api/items?area=1&…` — each widget owns its request, matching D2 and D3
exactly.

Two reasons, and the second is the stronger:

1. **TanStack Query was already chosen** (03 D11) and its whole value is
   per-resource cache keys. Logging an Entry invalidates
   `['allowances', 1]`; gauges refetch and streaks and goals stay on screen
   untouched. A fat view endpoint makes every write flicker the whole page.
2. **The backend must stay ignorant of layout**, because D5 puts layout in
   the query. A `/api/view` endpoint would have to know what sections a view
   contains — a second copy of D5's rule, living in Python.

Requests go out in parallel over HTTP/2 to a single-user SQLite box on a
Tailscale link; the cost is one RTT, not N.

Rejected: the hybrid (fat first paint, per-widget refresh). It means two
implementations of "fold an Allowance" that must never drift — the same
objection as D8, and the same rule it violates.

### D10 — The URL carries the question; saving names it

02 D6 set the test: *a view that cannot be expressed as a URL is not really
saved.* So the full state lives in the query string, and `/view/3` expands
to its stored query rather than replacing it.

```
/view?areas=2&types=goal&status=overdue
        ↓ [Save as…] "Overdue money"
/view/3   → expands to the same query

/area/fitness?sort=age&range=90d      ← adjust in place, bookmark it
```

The property this buys: **an ad-hoc question is first-class**. You can ask
"overdue Work goals, just once", bookmark it or Add to Home Screen, and
never create a saved row — so casual exploration leaves no clutter behind.
Saving stops being a separate form and becomes *naming the URL you are
already looking at*.

Editing a saved view's filters without saving is a normal unsaved-changes
state: **the URL wins, and the row is what Revert restores.**

Rejected: opaque `/view/3` as the only address. It forces you to save before
you can ask, and it puts sort and date range outside the URL, contradicting
03 D11.

---

### Schema additions beyond what 03 settled

Both are consequences of decisions above, and neither exists in 03's data
model:

| Addition | From | Why |
|---|---|---|
| `pinned` on `allowances`, `habits`, `goals`, **and** `areas` | D3, D4 | Widget order and hub order. On the entity, never on a view. |
| `views` table — `{id, label, areas, types, status, window, sort}` | D1, D5 | User-built views only. **No widget column** — that is D5's whole point. |
| A batch id on bulk re-tags | D7 | So a sweep undoes as a unit rather than row by row. |

`views` follows the repo's standing rules like every other table:
`INTEGER PRIMARY KEY AUTOINCREMENT`, soft-delete via `deleted_at`, read
through a `_live` view ([LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md)).

---

### Downstream effects on other tickets

- **[11 — The six Area views](./11-area-views-spec.md)** — unblocked,
  and its central question is sharpened rather than answered. D1 makes a
  bespoke page a **component keyed by Area id**, and D3/D5 mean the generic
  layout already renders gauges, streaks, goals, tasks and contributing for
  any Area. So 11's real question becomes: *what does a hand-written Fitness
  page do that the generic layout pointed at Fitness does not?* If an Area
  has no answer, 11 should say so — the ticket already allows that it "may
  not deserve a bespoke page", and D5 makes that outcome cheap rather than
  embarrassing.
- **[12 — Dashboard, Daily view & heatmap](../shipped/12-dashboard-and-heatmap.md)** —
  unblocked, and inherits two things it must finish. It **fills D4's bottom-bar
  slots**, which is where "are Daily and Dashboard one screen or two"
  actually gets decided. And its "how many gauges before the dashboard is
  wallpaper" question now has a mechanism to spend: D3's `pinned` plus
  urgency ordering. Its `Unsorted`/`Unclassified` counts link to D6's
  `/inbox` — 12 owns their prominence, 05 owns where the tap lands.
- **[06 — UI mockups](./06-ui-mockups.md)** — gains the component
  inventory it needs to mock: seven widgets (**eight** since
  [13](./13-measured-goal-reading-log.md) D6 added `MeasureChart`), four
  empty/failure states, the bottom bar + hub, the Inbox, and the grouped
  sweep preview. D5 sharpens its
  own warning about a visual language that "hand-tunes six Area identities
  and breaks on the seventh" — the generic layout is now the *default* path
  rather than a fallback, so it must be designed first, with the bespoke six
  as departures from it.
- **[13 — Measured Goals](./13-measured-goal-reading-log.md)** — ✅ resolved,
  and **the kit is now eight**. 13 D1 landed on the reading log, so D6 added
  **`MeasureChart`** under all three of this ticket's rules unchanged:
  scope-bound (D3), its own endpoint (D9), its own `reason` for empty (D8).
  The empty case turned out smaller than feared — a measured Goal's series
  begins at `(start_date, start_value)`, so the *first* reading is already a
  two-point line.
- **[07 — Notifications](./07-notifications-motivational-nudges.md)** —
  D10 means every nudge can deep-link to the exact question it is about,
  since any state is a URL. A breach alert links to that gauge's Area view
  with the relevant range already applied.


---

## ⚠️ Settled since — [16 — Backdating restores the streak but not the XP](./16-backdating-cannot-restore-xp.md)

**D7's inherited safety is void.** It read:

> *"One safety already holds without new work — Ledger entries stamp their Area
> at award time and are immutable (02 D10), so a sweep rewrites present tagging
> and can never rewrite history."*

[LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md) deleted
the Ledger and made Area inherited live, so **a sweep now re-attributes the
historical XP of everything it moves** — `AreaShare` on six pages and `Growth`'s
breakdown all shift at once.

That is *correct* (a re-filing is a Correction, and Corrections re-fold), and
the real safety turns out to be the one **this ticket built** rather than the
one it inherited: the batch id that **undoes as a unit**, which is strictly
better because it covers the present tagging too.

**The preview absorbs the growth.** D7 built it grouped by *source* Area
specifically to make the blast radius visible before committing, so it now shows
**the historical XP moving with each group** alongside the item counts — the same
fold `AreaShare` already runs, no new state.

Everything else in this ticket is untouched: no widget was added, and D8's
empty-state reasons are unchanged.
