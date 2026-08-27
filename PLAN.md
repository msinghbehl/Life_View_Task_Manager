# PLAN

This project is still being charted with the `/wayfinder` skill, so the
living plan remains [updates/MAP.md](./updates/MAP.md). A full phased
implementation plan waits on the UI tickets (05, 06, 11, 12) and the
migration ticket (08).

What **is** settled — as of [03 — Backend & data
architecture](./updates/shipped/03-backend-data-architecture.md), 2026-08-18
— is the shape of the thing to be built. Recording it here so the plan has a
skeleton to hang phases on.

## Target architecture

```
iPhone / Mac ──[Tailscale / WireGuard]── VPS (~$4-5/mo, always on)
                                          │
                                          ├── api.py    FastAPI: JSON API
                                          │              + static React build
                                          ├── bot.py    Telegram long-poll
                                          │              + scheduler/notifier
                                          └── core/     one implementation
                                               │         of every rule
                                               └── lifeview.db   SQLite (WAL)

zero public ports · no auth code · no Google dependency
```

`core/` layout:

```
core/
  db.py           connection, WAL, migration runner
  units.py        Unit enum: scale, parse, format
  periods.py      period boundaries — anchored weeks, calendar week/month, Pacific
  outcomes.py     [met|failed|shielded|paused] -> streak, best, shields
  areas.py  items.py  goals.py  habits.py  allowances.py  ledger.py
```

## The five rules everything else follows from

1. **Nothing derived is stored.** Streaks, shields, `Remaining`, `Pace`, XP
   totals and even period outcomes are folded from append-only logs on every
   read. `best_streak` is the sole exception.
   → [LVTM-0006](./docs/adr/0006-nothing-derived-is-stored.md)
2. **No floats in amounts.** Integer counts of the unit's smallest
   increment; the `Unit` enum owns the scale.
   → [LVTM-0007](./docs/adr/0007-amounts-are-scaled-integers.md)
3. **Nothing is hard-deleted**, and ids never repeat
   (`INTEGER PRIMARY KEY AUTOINCREMENT`).
   → [LVTM-0002](./docs/adr/0002-stable-ids-and-soft-delete.md)
4. **Period alignment follows reconciliation** — anchored weeks for
   N-per-week Habits, calendar alignment for Allowances.
   → [LVTM-0008](./docs/adr/0008-period-alignment-follows-reconciliation.md)
5. **Zero public ports**, so there is no auth code to write — coupled to
   sharing being out of scope.
   → [LVTM-0005](./docs/adr/0005-single-vps-sqlite-tailscale.md)

## Known build order constraints

- The **schema** comes first; 04 (bot) and 08 (migration) both write against
  it.
- **Backups must run before the first real write** (03 D10), not after
  cutover.
- **`sqlite_sequence` must be bumped past the highest migrated Task_IQ id**
  or the first post-cutover capture collides.
- Task_IQ **keeps running** until each phase is trusted; 08 owns the trust
  thresholds.

## Ongoing costs

| Item | Cost |
|---|---|
| VPS | ~$4–5/month |
| OpenRouter (classification) | pennies/month, plus one call per `Other` row at migration |
| Backups | $0 — pulled to the Mac |
