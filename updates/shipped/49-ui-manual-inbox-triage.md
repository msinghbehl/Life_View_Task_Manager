# 49 — UI: the Inbox offered only Retry, and Retry does not work

Status: shipped 2026-09-07
Reported by: the user, first day of real use

> *"there is no option to clear them or edit them or update them and then
> classify manually, I only see Retry which I don't want to do"*

## Worse than reported

`POST /unclassified/{id}/retry` returns **501**. It is a documented gap
(`CLAUDE.md`: *"re-classification is an OpenRouter call, and only
`bot.py` makes those today"*). So the Inbox's only action was one that
could not succeed — a queue you could look at and not drain.

## D1 — the two actions that need no model

The reason retry cannot live on the API is that it must ask a model what
the message means. **Manual triage does not**: the person has already
decided. That is what makes these two routes possible where retry is
not, and it is squarely
[LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md) —
sorting your own inbox is configuring, which is the web UI's job.

- `POST /unclassified/{id}/keep` — file it as a Task/Idea/Note, with an
  editable body and an optional Area, then resolve the row.
- `POST /unclassified/{id}/dismiss` — resolve it, writing nothing.

`core.unclassified.mark_resolved(via='sorted_manually')` already existed
for exactly this and had simply never been exposed.

## D2 — the edit does not rewrite what was said

`keep` takes a `body` because the usual reason a message is held is that
the words as sent were not quite right. ⚠️ The held row's `raw_text` is
**left untouched** — the Item is created with the corrected wording while
the record keeps what was actually sent. Editing it would make the past
look like it parsed, and destroy the only evidence of what the classifier
saw.

Nothing is deleted either: a dismissed row keeps its text and gains
`resolved_via`, per [LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md).

## D3 — a blank Area means Unsorted, and is never chosen by hand

`create_item` refuses `area_id=None` outright — every Item needs exactly
one Area. The route resolves the fallback itself, exactly as
`bot_ops.execute_writes` does for an abstaining classifier, rather than
making the caller know Unsorted's id. Leaving the field blank is what
files there; `Unsorted` is deliberately absent from the picker
([LVTM-0003](../../docs/adr/0003-areas-are-data-unsorted-is-the-fallback.md)).

## D4 — Retry is removed from the row, not left as a trap

A button that 501s is worse than no button. Re-classification is still
available where it actually works: `/retry <id>` in Telegram.

## Tests — 7, all passing

Beyond the happy paths, the ones worth naming:

- **The original `raw_text` survives an edited keep** (D2).
- **A refused `keep`** — unknown kind, empty body — **leaves the row
  held and writes no Item.** A half-applied triage that resolved the row
  while failing to file it would lose the message silently.
- **Dismiss writes nothing**, asserted on the `item` row count, not just
  the response.
- **A missing id is a 404, not a crash.**
