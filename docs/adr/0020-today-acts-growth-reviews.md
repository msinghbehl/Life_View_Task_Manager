# LVTM-0020 — Today acts, Growth reviews

Decided 2026-08-29 in
[12 — Dashboard, Daily view & calendar heatmap](../../updates/shipped/12-dashboard-and-heatmap.md)
(D1, with D2). **Fills the bottom-bar slots
[05 D4](../../updates/shipped/05-view-grammar-and-widget-kit.md) left open.**

**There are two cross-Area screens, and they are split by *purpose*, not by
time horizon. `Today` is where you act; `Growth` is where you review. There
is no third thing called a Dashboard.**

| | **Today** (`/`) | **Growth** (`/growth`) |
|---|---|---|
| Question | *what do I do, and how much is left* | *how far have I come* |
| Horizon | `window=today`, no range control | `window=30d` by default, picker |
| Opened | several times a day, before deciding something | deliberately, weekly-ish |
| Holds | gauges, habits, due Tasks, open loops, the inbox row | XP + Area share, Lost/Forgone, heatmap, Level, coaching archive |

The fixed bottom bar is **three slots — `Today · Growth · Areas`**. `/inbox`
gets none: 04 D8 requires both queues to read as *things that drain*, and a
permanent slot with a permanent count is the most fixture-like object the app
could own — which is how Task_IQ's `Other` became a junk drawer.

## What went wrong without it

"Dashboard" was one word doing two jobs, and the ticket inherited the
question as a **time** split: a `Daily` view for today, a `Dashboard` where
*"metrics from all of them converge."* That split fails on its own terms —
**both are opened at the same moment**, 7am, so one is redundant on the very
trip that justifies it and neither has a claim to being home.

Collapsing them into one screen fails differently. That page must hold live
gauges, today's habits, what's due, the backlog, the growth panel, the Area
breakdown, the heatmap, the Level and the coaching archive — roughly ten
sections competing for one fold on a phone, which
[03 D11](../../updates/shipped/03-backend-data-architecture.md) makes a hard
constraint. That is wallpaper by construction, the exact failure the ticket
was written to avoid.

## Where the seam actually is

[LVTM-0015](./0015-a-push-is-a-question.md) had already cut the system once:
chat gets *what needs an answer and what just happened*; this surface gets
*everything you might go looking for*. That second half is plainly two
different errands. Deciding whether to order lunch and asking whether you are
living the way you think you are do not belong on one screen at one moment.

Two consequences make the split earn its keep rather than merely tidy things:

- **The morning is chat's job.** 07's Check-in pushes the day ahead at 08:00
  and works with Tailscale off. What chat structurally cannot hold is a
  **live gauge** — 04 D7's `/remaining` must be asked for, one message at a
  time. So Today's unique job is not the 7am glance; it is the screen you open
  before deciding something, which is why gauges take its fold.
- **`Growth` is [LVTM-0017](./0017-every-area-page-is-the-generic-layout.md)'s
  partner.** 11 D1 made an Area page a *review* surface. `Growth` is the
  cross-Area review surface, so the two sit at the same altitude instead of
  one being a special case of the other.

## What follows from it

- The bottom-bar slots, which 05 D4 explicitly deferred to this question.
- Every other placement decision in 12: a live figure goes to Today, a
  windowed one to Growth. Both `Pace` figures resolve as *live*, so neither
  appears on Growth.
- **No Area tiles exist anywhere.** Today organises by entity kind and Growth
  by share, so the inherited worry that six-plus Areas cannot each hold a
  dashboard tile forever never arises.

## The edge

`Growth` is the surface most damaged by Tailscale being off, and it is
entirely browsing — the class of thing the map's *offline viewing* fog patch
names. That is not a new gap; it is the existing one becoming a named route
rather than a diffuse worry.
