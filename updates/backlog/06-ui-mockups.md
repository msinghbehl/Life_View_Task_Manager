# 06 — UI mockups

Status: ready-for-human
Type: wayfinder:prototype

Blocked by: [05-view-grammar-and-widget-kit](./05-view-grammar-and-widget-kit.md), [11-area-views-spec](./11-area-views-spec.md), [12-dashboard-and-heatmap](./12-dashboard-and-heatmap.md)

## Question

Produce mockups (via `/prototype`) for each view specified in the three
view-spec tickets, in a specific, intentional visual design direction — per
the anti-template design-quality standard, avoid a generic
dashboard-by-numbers look (sidebar + cards + charts with no point of
view).

What style direction fits this product (e.g. editorial/motivational,
dark-luxury discipline-tracker feel, bento-style dashboard)? A style
direction needs to be picked before/during the prototyping session, not
left to default.

Note from [02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md):
the design has to survive **user-added Areas and user-built views**
(D5/D6). A visual language that hand-tunes six Area identities and breaks
on the seventh is the wrong answer — the six bespoke pages can be
distinctive, but the generic layout needs to look deliberate too, not like
a fallback.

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
