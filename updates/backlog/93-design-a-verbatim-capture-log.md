# 93 — Design: only *failed* messages keep their words

Status: needs-decision — **documented only, deliberately not implemented**
Split from: [58](../shipped/58-event-rows-record-their-surface.md),
triaged 2026-09-19 — **58 has since shipped**
Raised by: the user asking to confirm everything is being logged

## The gap, re-verified

`core.unclassified.hold_unclassified` is still the **only** insert of raw
text in the codebase. So:

- *"went to the gym"* → a `habit_completion` row. The sentence is gone.
- *"Toca a bola."* → an `unclassified` row, kept verbatim forever.

The system keeps a perfect record of every message it could **not**
understand and no record of the ones it could. That is exactly backwards
for the two things a verbatim log is useful for: reviewing how you actually
phrase things, and auditing a classification you later suspect was wrong.

It is also what made
[36](../shipped/36-bug-a-reading-overwrites-a-goal-unchecked.md) hard to
reason about after the fact — the Reading that rewrote a Goal left a row
saying *what* was written and nothing saying *what was typed*.

## Why this is not agent-ready

Its sibling ([58](../shipped/58-event-rows-record-their-surface.md))
is one nullable column with an obvious value at every call site. This is
not. Four things are undecided, and each changes the schema:

### D1 — the link is one-to-many, and the ticket's shape doesn't say how

58's original text proposed "raw text, timestamp, source, and **the ids of
the rows it produced**". One message routinely produces several rows
(`"eggs and toast, went to the gym"` → two Entries and a Completion), so
"the ids" is a list. Three candidate shapes:

- a `capture_row` link table — normalized, survives a void, costs a join
- a nullable `capture_id` FK on each event table — cheapest to read, but it
  is a *second* new column on the same five tables 58 is already touching,
  so the two tickets must not be built independently
- ids serialized on the `capture` row — rejected on sight; nothing else in
  this schema stores a list in a column

### D2 — typed text does not currently reach the write layer

The verbatim string is **one parameter** from where it is needed, but only
for voice. `bot_ops/dispatch.py:45` has `text` in scope and calls
`execute_operations(conn, classification.operations, today, from_voice=…,
transcript=…)` — it passes the *transcript* (voice only, `None` when
typed) and drops `text`. So voice already has its words threaded to the
write layer by [33](../shipped/33-confirm-every-voice-write.md); typed
capture does not. Decide whether `transcript` generalizes into one
"verbatim" parameter or whether a second one rides alongside it.

### D3 — what about the web and the scripts?

A `capture` row makes sense for a Telegram message. A web form submission
has no "words" — its verbatim record *is* the row. If `capture` only ever
has bot rows, say so in the schema rather than leaving a `source` column
that is always `'bot'`. (Note this is a different question from 58's
`source`, which genuinely spans three surfaces.)

### D4 — retention

⚠️ A verbatim capture log makes the database considerably more personal
than it already is, and unlike every other table here it holds unstructured
free text about whatever the user happened to say. Decide whether it is
kept forever or pruned, and decide it *before* building — pruning a log
that folds nothing is trivial; deciding to prune after two years of
accumulation is a data-loss conversation.

The repo hygiene the original note asked for is **already satisfied and
needs no work**: `.gitignore` covers `*.db`, `*.db-shm`, `*.db-wal`,
`*.sqlite`, `*.sqlite3`, and `core/backup.py` writes its `VACUUM INTO`
copies as `lifeview-<tier>-<stamp>.db`, which that first pattern catches.
Keep it that way.

## The one constraint that is already settled

⚠️ `capture` must be a **record**, not an input. Nothing may fold over it,
or it becomes a second source of truth for figures that
[LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) requires be
derived from the event logs. A `capture` row is evidence about a write, never
the write itself — if voiding a capture row could move a number, the design
is wrong.

## Sequencing

⚠️ **58 shipped on 2026-09-19**, so the "one migration, not two" option
is gone: `source` is already on all five tables via `0023`. If D1 lands
on the `capture_id` FK, it is now a second `ALTER` pass over the same
tables. That is a cost, not a blocker — but it is the reason to settle D1
before writing any of this, rather than discovering it mid-build.

`core/sources.py` is the precedent to follow for D3's enum question: the
`Source` enum deliberately has no member without a call site.
