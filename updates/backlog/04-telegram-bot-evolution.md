# 04 — Telegram bot evolution

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅, [03-backend-data-architecture](./03-backend-data-architecture.md)

## Question

How does the Telegram bot change?

Specifically:
- New capture verbs needed for goals/habits (e.g. checking off a habit
  for today, logging progress toward a goal) beyond the existing
  lifecycle commands (`done`/`promote`/`delete`).
- Whether the classifier needs new logic to recognize goal/habit intents
  versus task/idea/note.
- Switching `store.py`'s writes from the Google Sheet to the new
  backend's API — is this a rewrite of `store.py`, or a new adapter
  behind the same interface Task_IQ already uses?

### Classifier changes already fixed by [02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)

- The **Area list is no longer hardcoded**. The prompt is built at
  runtime from the live `areas` table, injecting each Area's label and
  description — this is what lets an Area added yesterday receive items
  today (**LVTM-0003**). Task_IQ's `VALID_CATEGORIES` constant has no
  successor.
- The model **may abstain**: `Unsorted` is an explicit legal answer with
  an instruction not to guess, and off-list responses fall back to it
  (D8). No confidence scores, no threshold.
- **The bot does not re-tag.** Capture only; correcting an Area is a web
  UI action (D8). Worth confirming that holds — it's the one place this
  might chafe, since noticing a bad tag often happens right after capture.
- Tests can no longer assert against a fixed list; they must seed Areas
  and assert against what was seeded.

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

The classifier gains a branch that is not an `Item` at all:

- **Entry routing.** "spent $12 on lunch", "watched 40 min of reels" create
  an **Entry** on an Allowance, *not* an Item (10 D7). Entries never enter
  the capture inbox. The bot must extract an amount, resolve a unit against
  10 D4's fixed enum, and — per 10 D8 — resolve a **set** of target
  Allowances, since one Entry may count against several.
- **Abstention still applies** (02 D8). An Entry it cannot place is exactly
  the case for asking rather than guessing.
- **Open, and now specifiable** (on the map's *Not yet specified*): how
  ambiguity between two Allowances sharing a unit gets resolved — ask,
  guess-and-correct, or hit all matches. This ticket owns that call.
