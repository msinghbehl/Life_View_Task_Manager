# 21 — Empty states & the app shell

Status: needs-triage
Type: wayfinder:prototype

Blocked by: [17-forms-sheets-and-corrections](./17-forms-sheets-and-corrections.md), [18-curation-surfaces](./18-curation-surfaces.md), [19-growth-view-in-full](./19-growth-view-in-full.md)

## Question

The cross-cutting pass, deliberately last: it needs every other surface to
exist before its states can be drawn. Inherits
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md).

### The four empty/failure states (05 D8)

They must be **visibly different from each other**, everywhere they appear:

- **empty-and-correct** — nothing here, and that is fine
- **empty-and-complete** — ⚠️ **a win**, not an absence
- **empty-and-broken** — with a **Fix** action
- **unreachable** — ⚠️ must **name Tailscale**, with Retry. Behind
  [LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md) this is
  routine rather than a crash, and it is the failure that points at its own
  one-toggle fix.

06 drew two of these in passing (the drained inbox, day-one Leisure). The
broken and unreachable pair were not drawn at all.

### ⚠️ Day one is the first thing anyone sees

[LVTM-0016](../../docs/adr/0016-the-new-system-starts-empty.md) imports
nothing, so **every Area is empty on day one** — 11 D10's empty page (05 D8's
`empty` reason plus one create affordance, and **no** `0%` share) is not an
edge case. Check it against 05 D5's *populated but mostly omitted* page too:
does a page rendering two of seven sections still look designed?

### The app shell

It runs under real HTTPS via `tailscale serve`, so **Add to Home Screen** is
available and the app can launch chrome-free. A **manifest and icon set are in
scope** (03). There is no login screen to design — zero public ports means no
authentication anywhere in this repo.

### Then size the offline cache

This is the ticket that discharges the map's long-standing *offline viewing*
fog. With every surface drawn, the question becomes answerable: **how much of
a view is worth a read-only service-worker cache?**

Size it against **browsing** only — 07 already pushes the day ahead, at-risk
streaks, Pace warnings and the coaching note into a chat that survives
Tailscale being off, and 04 D7 keeps `/remaining` alive. What stays dark is
`Growth` plus the Area pages: history, charts, the heatmap.
