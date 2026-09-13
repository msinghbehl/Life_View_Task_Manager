# 75 — Gap: a Note was a dead end on every web surface

Status: **shipped**
Raised by: the user, 2026-09-12, from real use

> *"okay, then is there an option to interact with a note then, how can I
> remove it or edit it?"*

Asked after learning that *"Bought a walking pad."* (item #6, a **Note**)
correctly has no checkbox — Ideas and Notes never reach `Done`.

## The gap was exactly the one ticket 50 half-closed

`api_routes/edit.py` refuses `PATCH item.status` and says why:

> *"status is special — complete a task with `core.items.complete_task` or
> delete it with `core.items.delete_item`. This is an event record, not a
> setting."*

That refusal names **two** functions. [50](./50-complete-a-task-from-today.md)
built a route for the first. Nothing ever built one for the second, so
`DELETE` did not exist anywhere in the API — the refusal pointed at a
function the web UI had no way to reach.

The result, on the user's phone:

- `OpenLoopsSection` renders a dateless Note in `Anytime` **by design** —
  its own comment says so: *"an Idea or a Note lives here too and never
  reaches Done (it is promoted or deleted), so only a Task gets the
  control."*
- It correctly gets no completion control.
- And then it had **neither of the two actions it is supposed to have
  instead**.

⚠️ So the row was not a dead end *by design* — it was a dead end **by
omission**, which is the same shape as ticket 50's finding. The design had
an answer; the build had no route and no button.

What did exist, and is why this was survivable: `delete 6` in Telegram,
and `scripts/tasks.py edit/rm` in the terminal. Both verified working on a
copy of the live DB. ⚠️ Note `scripts/tasks.py list` hard-filters
`WHERE kind = 'Task'`, so it will not *show* a Note even though `edit` and
`rm` accept one — the id has to come from elsewhere.

## `DELETE /items/{id}` → 204

Follows `DELETE /views/{id}`, the one existing precedent for a soft-delete
in this API, rather than inventing a `POST .../delete`. The soft-ness is
invisible at the HTTP layer on purpose: LVTM-0002 means the row survives
with `deleted_at` set, which is a storage fact, not a different verb.

**Accepts every kind, deliberately.** `complete_task` refuses an Idea or a
Note because they have no `Done` to reach; delete is the action that
*replaces* completion for them, so refusing a kind here would re-create
the dead end the route exists to close. A Task is deletable too —
"captured by mistake" is not "finished", and completing a junk Task to
clear it would book a heatmap Mark and XP for work never done
([LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)).

⚠️ **404 and 400 stay distinguished.** `core.items.delete_item` raises for
a missing row *and* for an already-deleted one, and collapsing both to 404
would report "never existed" for a row that plainly does. The
already-deleted case is reachable in normal use — two taps on a slow
Tailscale link, or a row the bot deleted while the page held a stale
list — and `delete_item` refuses it rather than no-op'ing, so a
double-delete cannot hide a bug.

## The control: two taps, and only where nothing competes

A subdued `×` that arms an inline `Delete` / `Cancel`.

**Two steps, not one.** A soft-delete is recoverable in the database but
**not from any screen the user has**, so from where they sit it is
one-way — and it sits in a scrolling list on a phone, which is exactly
where a stray tap happens. Inline rather than a `Sheet`: a modal "are you
sure" over a two-word Note is heavier than the act itself.

**Only on rows with no competing control.** A Task already has its
checkbox, and a destructive control beside it invites the mis-tap the
two-step is there to prevent. An Idea or a Note has an empty action slot,
so the `×` is unambiguous. Widening it to Tasks is a one-line change; the
route already allows it.

⚠️ **The `×` is not in the checkbox column.** A cross where a `✓` goes
reads as a *failed* state, and this project encodes met/missed by **shape**
(LVTM-0022) — a cross there would be actively misleading. The column stays
blank, which also preserves the row alignment the visual language depends
on (LVTM-0028). ⚠️ `--bad` is reserved for breaches and the alert zone, so
the resting control is neutral `--ink3` and only the armed `Delete`
borrows it: offering an option is not a bad state.

The 28px touch target around a 15px glyph is deliberate — "subdued" is a
visual property, never a smaller thing to hit.

⚠️ **Both mutations now share one `invalidateItemViews`.** Writing that key
list twice is the obvious way to reintroduce
[73](./73-bug-completing-a-task-never-refreshed-the-page.md), where a
mistyped invalidation key matched no query and the write looked lost.

## Verified — every assertion mutation-proven

| Mutation | Caught by |
|---|---|
| One-tap delete (drop the confirm) | `expected false, received true` — the "one tap must NOT delete" probe |
| Offer delete on Tasks (drop the scoping) | Task row finds a `.row-del` |
| Delete without invalidating | row stays in the list |
| Collapse 400 into 404 | `assert 404 == 400` |
| Hard `DELETE FROM item` instead of soft | 6 failures, incl. FK violations |

- 2937 Python tests pass (9 new), ruff clean, `tsc --noEmit` clean.
- 32/32 e2e across `today`/`forms`/`accessibility`.
- Route confirmed live on the running API: `DELETE /items/999999` → 404,
  not 405.

## Still open

- **Editing a Note has no web UI.** `PATCH /entities/item/{id} {"body":
  …}` already works (Bucket 4, a plain field) — there is simply no form
  calling it. That is ticket 32 Phase B, unchanged.
- **Promote is unreachable from the web UI.** `CreateEntityForm` accepts
  `?from=<item id>&kind=…` and works, but ⚠️ **nothing in the app links to
  it** — so the *other* half of "promoted or deleted" is still
  bot-and-URL-only. Cheap to add (a link to an existing route); not done
  here because it was not in scope.
