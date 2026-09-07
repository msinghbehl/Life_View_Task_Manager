# 50 — Bug: a Task could not be completed from the web UI at all

Status: shipped 2026-09-07
Severity: **high** — `Today` listed obligations it gave you no way to discharge
Reported by: the user, first day of real use

> *"I tried closing the bought walking pad task but it went to open loops
> rather than getting closed"*

## Two separate things, one of them a real bug

**The bug.** `DueTodayRow` rendered a body and an Area and *nothing else*
— no checkbox, no button, no handler. `Today` listed five Tasks due today
and offered no way to finish one. Tapping a row did nothing, silently.

Worse, the route did not exist either. `api_routes/edit.py` has always
refused `PATCH item.status`, correctly, and pointed at the alternative:

> *"status is special — complete a task with `core.items.complete_task`
> or delete it with `core.items.delete_item`. This is an event record,
> not a setting."*

That refusal named a route nobody had built. `core.items.complete_task`
existed and was reachable only from the Telegram confirm path.

**Not the bug.** The Note *"Bought a walking pad."* appearing under Open
loops is correct — it is a dateless Item, and that section is dateless
open Items. It came from retrying the held message, not from the Task.
Two different rows with nearly the same words:

```
1  Task  Buy a walking pad      due 2026-09-07
6  Note  Bought a walking pad.  dateless
```

The section is now called **Anytime**, because "Open loops" invited
exactly this reading — that something had been *left* open by an action
that failed.

## D1 — a completion is an event, so it gets its own POST

`POST /items/{id}/complete`, not a status field. `completed_on` is
stamped, and the heatmap Mark and the XP fold both read it — a dateless
Task earns neither ([LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md),
[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)).
None of that is expressible as "set a column", which is why `edit.py`
refuses it and why that refusal stands.

## D2 — only a Task gets the control

Ideas and Notes never reach `Done`; they are promoted or deleted.
`core.items.complete_task` enforces that, and the route lets the refusal
through as a 400 rather than softening it — a Note carrying a status
nothing reads would be a lie in the data. The UI gives them no checkbox
rather than one that always fails.

## Tests — 5

- A due Task closes and is stamped with the right date.
- **Completing twice is a 400, not a second `{"ok": true}`** — CLAUDE.md's
  own rule that a false success is worse than a refusal.
- A Note cannot be completed, and stays `Open`.
- A missing id is a 404.
- **A dateless Task still completes.** It earns no XP and marks no
  heatmap day, but it is still a Task you finished and must be closable.

Verified in the browser that the checkbox issues `POST /items/1/complete`
— with the request intercepted, so the user's real Task was left `Open`
rather than being completed on their behalf.
