# 58 — Gap: the logs record *what* happened, never *how* it was said or where it came from

Status: needs-triage — documented, not implemented
Raised by: the user asking to confirm everything is being logged

## The short answer: yes, nothing is lost

Every write lands in an append-only table with a `created_at`, and
nothing is ever hard-deleted
([LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md)):

```
habit_completion   id, habit_id, completed_on, created_at, voided_at
entry              id, amount, unit, occurred_on, note, created_at, voided_at
goal_reading       id, goal_id, amount, occurred_on, note, created_at, voided_at
item               id, kind, body, area_id, status, due_date, created_at, deleted_at, …
unclassified       id, raw_text, failure_reason, created_at, resolved_at, resolved_via, …
```

33 tables, all of it in one SQLite file, all of it backed up nightly at
03:00. Every figure the app shows is folded from these on read, so the
logs *are* the system — there is no separate cache that could drift.

## Gap 1 — no row knows which surface wrote it

There is **no `source` column anywhere**. A `habit_completion` written by
the Telegram bot, by the web UI, and by `scripts/habits.py` are
byte-identical. So today's ten completions cannot be attributed, and
questions like *"am I actually capturing by voice, or always typing?"* or
*"did that come from the phone or the laptop?"* have no answer in the
data.

⚠️ Note this is not merely cosmetic. If a surface ever writes something
wrong — the way the classifier did with the Goal Reading in
[36](../shipped/36-bug-a-reading-overwrites-a-goal-unchecked.md) — there
is no way to find *the other rows that surface wrote* in order to check
them.

Shape of the fix: one nullable `source` column on each event table
(`bot` / `web` / `script` / `notifier`), set at the write path. It is
additive and never read by a fold, so it does not touch
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)'s
versioning test.

## Gap 2 — only *failed* messages keep their words

`core.unclassified.hold_unclassified` is the **only** insert of raw text
in the codebase. So:

- *"went to the gym"* → a `habit_completion` row. The sentence is gone.
- *"Toca a bola."* → an `unclassified` row, kept verbatim forever.

The system keeps a perfect record of every message it could **not**
understand and no record of the ones it could. That is exactly backwards
for the two things a verbatim log is useful for: reviewing how you
actually phrase things, and auditing a classification you later suspect
was wrong.

⚠️ It is also what made [36](../shipped/36-bug-a-reading-overwrites-a-goal-unchecked.md)
hard to reason about after the fact — the Reading that rewrote a Goal
left a row saying *what* was written and nothing saying *what was typed*.

Shape of the fix: an append-only `capture` table — raw text, timestamp,
source, and the ids of the rows it produced. ⚠️ It must be a **record**,
not an input: nothing may fold over it, or it becomes a second source of
truth for figures that
[LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) requires be
derived from the event logs.

## Why neither is urgent

No data is being lost today; both gaps are about *metadata* on data that
is already durable. Adding them later is a migration plus a write-path
change, and the rows written before it simply carry `NULL` — which is
honest, and no worse than the nothing recorded now.

⚠️ Privacy note: a verbatim capture log makes the database considerably
more personal than it already is. It must never reach the GitHub repo.
`*.db` is gitignored and must stay so.
