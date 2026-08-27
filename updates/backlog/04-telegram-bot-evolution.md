# 04 — Telegram bot evolution

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅, [03-backend-data-architecture](../shipped/03-backend-data-architecture.md) ✅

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

### Settled since this ticket was written — [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)

**This ticket is now unblocked**, and its third bullet is answered outright:

- **`store.py` is a rewrite, not an adapter** (03 D2). Its interface is
  shaped around Sheet rows — `gspread` ranges, column order, `max(id)+1` —
  and [LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md) warns
  against carrying that forward. It is deleted; the bot uses repositories
  in `core/`.
- **The bot does not call an HTTP API.** `bot.py` and `api.py` are two
  entrypoints over the same `core/` package
  ([LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md)), so
  there is no inter-service auth and no network hop to design. The reason
  is that every rule must have exactly one implementation, and a shared
  package gives that as surely as an API boundary would.
- **The bot owns the scheduler** (03 D2). Period-close notices, the digest
  and every nudge deliver via Telegram, and `python-telegram-bot[job-queue]`
  is already a dependency. Note that the nightly job **writes nothing**
  except a `notifications_sent` row
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)).
- **OpenRouter is kept** (03 D9), against the workspace `CLAUDE.md` default
  of the Claude API — the key is provisioned and models can be swapped
  without code changes. **The model choice is this ticket's**, since it owns
  the prompt.
- **No Calendar offer on dated Tasks** (03 D9). Google Calendar integration
  is gone entirely, along with `google_auth.py` and `calendar_client.py`.
  Whatever replaces "want this on your calendar?" is a reminder, not an
  event.
- **Amount parsing rules** ([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)):
  the bot parses decimals and stores scaled integers — `2.5` lbs becomes
  `25`, `$12` becomes `1200`. Currency is **`USD`**, `KCAL` is now
  **`CALORIES`**, and **`POUNDS`** is a new unit. Never hand a float to
  `core/`.
- **A mis-logged Entry is voidable** (03 D7), which gives the bot a
  correction verb to expose — `$12` fat-fingered as `$120` must be fixable
  from the phone, since that is where it was logged.
