# 58 — Gap: no event row knows which surface wrote it

Status: **ready-for-agent** — triaged 2026-09-19, scope narrowed to Gap 1
Raised by: the user asking to confirm everything is being logged
Split: the verbatim-capture half moved to
[93](./93-design-a-verbatim-capture-log.md), which is **not** agent-ready

## Triage summary

The original ticket bundled two gaps. They are not the same size:

| | shape | verdict |
|---|---|---|
| **Gap 1** — no `source` column | additive migration + 5 signatures + 16 call sites | **ready-for-agent**, below |
| **Gap 2** — no verbatim record | new table, unresolved link shape, privacy scope | **needs-decision** → [93](./93-design-a-verbatim-capture-log.md) |

The premise re-checked and **holds**: there is still no `source` column on
any event table. The "yes, nothing is lost" answer also holds — every write
is append-only with a `created_at`, soft-deleted only.

## Corrections to the original text

- **"33 tables"** is stale — there are now **37**. `0021_food` and
  `0022_day_freeze` shipped after this ticket was filed.
- **`day_freeze` has the same gap and is the sharpest case of it.** It is
  written from the web ("Freeze Today") *and* from Telegram
  ([85](../shipped/85-freeze-a-day-from-telegram.md)), so two surfaces
  produce byte-identical rows. It was not in the original table list
  because it did not exist yet. Include it.
- **Drop `notifier` from the proposed enum.** `notifier_ops/` writes no
  event rows at all (verified: no call to `log_completion`, `create_entry`,
  `add_reading` or `create_item`). A fourth enum value with zero call sites
  is an off-list value waiting to happen — CONTEXT.md's rule is to enforce
  fixed enums at the boundary, and an unreachable member weakens that.
  The enum is **`bot` / `web` / `script`**.
- **Partial precedent already exists.** `0020_unclassified_voice_origin`
  added `from_voice` to `unclassified` for
  [33](../shipped/33-confirm-every-voice-write.md). That is provenance on
  exactly one table, for exactly one surface distinction. This ticket
  generalizes it; the two should not end up as rival mechanisms.

## Why this is genuinely small

Every surface funnels through **four** `core` functions — the bot does not
call the API over HTTP
([LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md), 03), so
there is no second write path to miss:

```
core/habit_log.py:80      log_completion            → habit_completion
core/entries.py:142       create_entry              → entry
core/goal_readings.py:54  add_reading               → goal_reading
core/items.py:161/167/173 create_item               → item
core/day_freeze.py        freeze_day                → day_freeze
```

Non-test call sites, verified, and they group cleanly by surface:

- **`web`** (5) — `api_routes/backfill.py:77`, `entities.py:106`,
  `entries.py:89`, `inbox.py:136`, `days.py:66`
- **`bot`** (7) — `bot_ops/execute_actions.py:124`,
  `execute_food_writes.py:60`, `execute_writes.py:107/162/211/262`,
  `execute_freeze.py:83`
- **`script`** (4) — `scripts/entries.py:97`, `goals.py:215`,
  `habits.py:218`, `tasks.py:111`

Plus `core/items.py:204`, which is `create_item_from_classifier`
delegating internally — it must pass `source='bot'`, since that is the
only thing that calls it.

## ADR clearance

`source` is **not** read by `mark(day) = satisfied ÷ required`, so
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)'s
test puts it on the entity row, not a version side-table. It is not a
derived number, so
[LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) is untouched.
Nullable, so every row written before the migration carries `NULL`, which
is honest and no worse than today's nothing.

## Acceptance

- [ ] Migration `0023` adds nullable `source TEXT CHECK (source IN
      ('bot','web','script'))` to `habit_completion`, `entry`,
      `goal_reading`, `item`, `day_freeze`.
- [ ] The five `core` writers take a required `source` argument — required,
      not defaulted, so a new call site cannot silently write `NULL`.
      Pre-migration rows keep `NULL`; new ones never do.
- [ ] All 16 call sites pass their surface.
- [ ] A test proves the value actually reaches the row **through the
      wiring**, not by being handed in. CONTEXT.md names this exact trap:
      [33](../shipped/33-confirm-every-voice-write.md)'s `from_voice` tests
      all passed while the wiring was mutated, because every test supplied
      the flag by hand. Exercise `bot_ops`/`api_routes`/`scripts` entry
      points, not the `core` function directly.
- [ ] Nothing folds over `source`. It is queryable metadata only.

## What it buys

The stated motive is not cosmetic. When a surface writes something wrong —
as the classifier did in
[36](../shipped/36-bug-a-reading-overwrites-a-goal-unchecked.md) — there
is currently no way to select *the other rows that surface wrote* and check
them. This makes that a `WHERE source = 'bot'`.
