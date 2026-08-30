# PLAN

The wayfinder map is **reached** — all twenty-one tickets in
[updates/MAP.md](./updates/MAP.md) are closed, the fog is clear, and the spec
is build-ready.

⚠️ What is still missing is **this file's actual job**: the phased
implementation plan — the order the thing gets built in, and the trust
threshold each phase must clear before the next begins. Until that is
written, the sections below are only the skeleton it hangs on. The
phase *content* is already decided and lives in
[08 — Migration & phased cutover plan](./updates/shipped/08-migration-phased-cutover-plan.md);
what it has never been is sequenced into a build order here.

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

- The **schema** comes first; `bot.py`, `api.py` and every `core/` module
  write against it.
- **The database starts truly empty** — six seeded Areas plus `Unsorted`,
  nothing else. ⚠️ **There is no migration script and no import**
  ([08](./updates/shipped/08-migration-phased-cutover-plan.md) D1/D2,
  [LVTM-0016](./docs/adr/0016-the-new-system-starts-empty.md)). This deletes
  a whole workstream that earlier drafts of this file assumed.
- ⚠️ **Backups run from dogfood day one**, not from the flip — 03 D10's rule
  is *before the first write*, and under 08 D4 the dogfood window's data is
  kept rather than rehearsed.
- ⚠️ **The old Digest is silenced at dogfood start, not at the flip** — the
  new Check-in cannot be evaluated while a competing digest fires, and that
  evaluation is the entire purpose of the window.
- **Two bots on two tokens** — Telegram allows one long-poll consumer per
  token, so the old bot needs its own to stay alive.
- Task_IQ is **supervised and kept indefinitely** as a hot standby (08 D6/D7)
  — permanent, not "until each phase is trusted".

## Ongoing costs

| Item | Cost |
|---|---|
| VPS | ~$4–5/month |
| OpenRouter (classification) | ~$0.25–1/month (04 D9's mid-tier default) |
| Backups | $0 — pulled to the Mac |
