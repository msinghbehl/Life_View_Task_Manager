# Editing things by hand

Three surfaces can change your data, and they are not interchangeable:

| Surface | What it is for |
|---|---|
| **The Telegram bot** | Recording events as they happen — a completion, an Entry, a food. It may also *create* a commitment, but only behind a ✅ ([LVTM-0029](../adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)). |
| **The web UI** | Reviewing, and configuring what exists. |
| **`scripts/*.py`** | Everything neither of the above covers — retiring a commitment, undoing a mis-logged Entry, bulk-editing a table. |

The scripts exist because a large part of `core` has **no HTTP route**:
`delete_habit`, `delete_allowance`, `delete_goal`, `delete_item`,
`archive_allowance`, `void_entry`, `void_completion`, `mark_achieved`,
`extend_goal` and `add_quote` are reachable only from Python. That is not
an oversight to route around; it is why these tools call the same `core`
primitives the bot does, and never write SQL of their own.

## The guides

| Guide | Covers |
|---|---|
| [foods.md](foods.md) | The food table behind calorie/protein logging |
| [habits.md](habits.md) | Habits, schedules, completions |
| [allowances.md](allowances.md) | Caps and Floors, bounds, archiving |
| [goals.md](goals.md) | Goals, readings, extensions |
| [tasks.md](tasks.md) | Tasks and loops, due dates |
| [quotes.md](quotes.md) | The Motivation library |
| [entries.md](entries.md) | Logging and undoing Entries |

---

## Five rules that explain most of what these tools refuse

Read these once and the individual guides will make sense.

### 1. Nothing is ever hard-deleted

`rm` sets `deleted_at`; `archive` sets a date
([LVTM-0002](../adr/0002-stable-ids-and-soft-delete.md)). The row stays,
which is why a raw `SELECT` still shows something you "deleted" — that is
the design, not a failed delete. It also means every removal here is
recoverable.

### 2. Some fields are permanent, and that is deliberate

An Allowance's **direction** (Cap ↔ Floor) and **period** (day ↔ week ↔
month), and a Habit's **schedule kind** (fixed weekdays ↔ N-per-week),
cannot be changed. They define what a *period is*, so a streak spanning a
change would not be a number at all
([LVTM-0024](../adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)).

Archive the old one and create a new one. There is deliberately no flag
for it — **a refused edit is a decision, not a missing feature.**

### 3. Changing a bound or a schedule appends a version; it does not overwrite

`bound` and `schedule` are *versioned*. Two different acts can move them,
and the tools keep them separate on purpose
([LVTM-0025](../adr/0025-a-correction-differs-a-backfill-completes.md)):

- **Supersede** (the default) — *"this is my new limit."* Lands at the
  next boundary, so tightening a Cap at 3pm cannot retroactively breach
  the day you already half-spent.
- **Correct** (`--correct`) — *"the old number was wrong."* Edits the
  version in place and re-folds history.

⚠️ Never inferred from the size of the change. Only you know which you
meant, so you have to say.

### 4. Editing a food never rewrites what you already ate

An Entry stores the **amount resolved at the time you logged it**, never
a pointer to the food table. Correcting a food changes future captures
and leaves every past Entry exactly as it was. The same is true of
renaming or re-filing anything.

The one deliberate exception: **re-filing an Area moves that entity's
historical XP with it**, because its history genuinely belongs to the new
Area.

### 5. An Allowance that has not started yet cannot be written to

A commitment set up on Saturday to begin Monday has no bound in force on
Sunday. It is not broken and not breached — it is simply **not due yet**,
and writing against it produces a phantom row counting toward a limit
that does not exist. The tools filter these out.

---

## Before you change anything real

Every script takes `--db`, so you can rehearse against a copy:

```bash
sqlite3 lifeview.db "VACUUM INTO '/tmp/rehearse.db'"
python scripts/habits.py --db /tmp/rehearse.db rm 4
```

⚠️ Use `VACUUM INTO`, **not `cp`**. The database runs in WAL mode, so
`cp` copies the main file without the write-ahead log and gives you a
stale rehearsal that can succeed where the real one fails.

To take a real backup before a real change:

```bash
sqlite3 lifeview.db "VACUUM INTO ~/LifeView-backups/before-$(date +%Y%m%d-%H%M).db"
```

`~/LifeView-backups/` is also where the nightly job writes.

## Two things worth knowing about dates

Every script accepts `--date YYYY-MM-DD`, which sets what the tool treats
as *today*. Almost nothing in `core` reads the wall clock — "today" is
passed in explicitly everywhere, so history stays reproducible. That is
what lets you backfill a completion for last Tuesday from the terminal.

Period boundaries use `America/Los_Angeles`, fixed
([LVTM-0008](../adr/0008-period-alignment-follows-reconciliation.md)).

## If a command refuses

The refusal is the feature. `core` raises a message written to be read,
and the tools print it as-is instead of a traceback:

```
  refused: Allowance period cannot be changed (day <-> week <-> month) --
  archive this Allowance and create a new one instead
```

That is the system telling you the edit would have destroyed something —
usually history. It names what to do instead.
