# 05 — View grammar & widget kit

Status: ready-for-human
Type: wayfinder:grilling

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
[12 — Dashboard & calendar heatmap](./12-dashboard-and-heatmap.md).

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
