# 12 — Dashboard, Daily view & calendar heatmap

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [05-view-grammar-and-widget-kit](./05-view-grammar-and-widget-kit.md), [10-limits-and-allowances](../shipped/10-limits-and-allowances.md) ✅

## Question

What do the **time views** show — the surfaces that draw from every Area
rather than one?

[02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)
established that these are a different kind of thing from the Area views:
nothing is tagged `Daily`, and the dashboard is where, in the user's
words, *"metrics from all of them converge."*

### The three surfaces

- **The Daily view** — today's due Tasks, today's Habits, live Limit
  gauges, plus **Open Loops** (dateless Open Tasks, oldest-first, per
  ticket 01). The one screen that has to work at 7am.
- **The main Dashboard** — the convergence surface. Which metrics, at
  what granularity, and what's the single thing you see first?
- **The calendar heatmap** — the "X marks on days I completed things"
  idea. Per-Area, per-Goal, or global? Or switchable, and if switchable,
  what's the default?

### What must be settled

- **What earns a mark on the heatmap.** Habit completions only, or Tasks
  too? Does a day under a Limit count? Does a **shielded** period get its
  own mark (ticket 01 says a shield shows as its own mark, never a
  completion — confirm how that reads visually)?
- **How Areas appear on the dashboard.** Six Areas plus user-added ones
  can't each get a tile forever. Does the dashboard show all Areas, the
  active ones, or a fixed set you choose?
- **Overdue Goals** pin to the top of the dashboard with a daily nudge
  (ticket 01). Confirm placement and what "pinned" costs the rest of the
  layout when three Goals are overdue at once.
- **Where XP and level live**, if anywhere — coordinate with
  [09 — Progression](./09-progression-xp-levels.md), which owns the
  economy and flags the risk that an invented score becomes noise. This
  ticket owns whether it's on the dashboard and how loudly.
- **Per-Area XP breakdown** — now possible, since every Ledger entry
  stamps its Area (02 D10). Is "78% of my XP this month was Work" a thing
  you want to see? It's the most direct answer to *am I actually living
  the way I think I am*, which is arguably the whole point of the
  dashboard.
- **The `Unsorted` count** (02 D7) — it surfaces here. How prominent, and
  at what count does it start nagging?
- **Daily vs Dashboard: are they two screens or one?** Worth asking
  directly rather than assuming. If the dashboard is what you open every
  morning, the Daily view may be its top half.

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

Unblocked. "How much is left today" is a primary daily surface, so this
ticket owns two calls 10 deliberately did not make:

- **How many gauges before the dashboard becomes wallpaper**, and which get
  promoted — a Cap at 90% consumed is more urgent than one at 10%, but a
  dashboard that reorders itself daily is hard to read.
- **How a breached Allowance ranks against an overdue Goal** for attention.
  Both claim the top of the page.
- **The heatmap gains a shielded mark for Allowances** as well as Habits
  (10 D10) — and a breached day should read differently from a missed one,
  since a breach records an **overshoot magnitude** and a miss does not.
