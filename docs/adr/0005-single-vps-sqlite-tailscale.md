# LVTM-0005 — One VPS, SQLite, Tailscale, zero public ports

Decided 2026-08-18 in
[03 — Backend & data architecture](../../updates/shipped/03-backend-data-architecture.md)
(D1, D2, D3, D6). **Supersedes TIQ-0001** (Google Sheet as datastore) and
**resolves TIQ-0002** (Google OAuth user credentials).

The whole system is one small always-on Linux VPS running two Python
processes over one SQLite file, reachable only across a private Tailscale
network. The box exposes **no public ports at all**.

```
iPhone / Mac ──[WireGuard]── VPS
                              ├── api.py   (FastAPI: JSON API + static frontend)
                              ├── bot.py   (Telegram long-poll + scheduler)
                              └── core/    (one implementation of every rule)
                                   └── lifeview.db  (SQLite, WAL)
```

## Why a VPS and not the Mac

Task_IQ runs on a Mac and tolerates sleep because **Telegram queues
messages** — capture is delayed, never lost. That tolerance does not
survive this project, for one reason: **the web UI is what replaces the
Sheet's phone-native visibility**, and a web app on a sleeping Mac is
strictly *less* available from a phone than the Google Sheet was. TIQ-0001's
closing warning was "don't upgrade to a database without replacing
phone-native visibility"; hosting on a machine that sleeps would violate it
directly.

Note what is **not** an argument here: period-close correctness.
[LVTM-0006](./0006-nothing-derived-is-stored.md) means a missed night costs
nothing but a late notification. The hosting case rests on availability
alone.

## Why SQLite

One human generates low tens of thousands of rows over years. Every fold
[LVTM-0001](./0001-derive-dont-store-counters.md) asks for runs over a few
thousand rows. Postgres's advantages — concurrent writers, pooling,
replication — answer problems this project will never have. WAL mode gives
one writer plus concurrent readers, which is exactly the two-process shape.

Its one real cost is **no native `DECIMAL`**, which
[LVTM-0007](./0007-amounts-are-scaled-integers.md) answers.

**All SQL stays behind the repository layer**, so SQLite → Postgres would
be a schema translation plus a data copy, never an application rewrite.

## Why zero public ports is available at all

The Telegram bot **long-polls outbound** and never accepts an inbound
connection. So the web UI is the only thing needing reachability — which
makes "how do I reach it" and "how much attack surface exists" one
question. Tailscale answers both at once.

The consequence is that **this repo contains no authentication code**: no
password hashing, no session table, no login rate limiting, no credential
rotation, no forgot-password path. The highest-risk items in the security
checklist are removed by construction rather than implemented carefully.

This is only available because the map ruled **multi-user and sharing out
of scope**. The decision is therefore *coupled to that scope*: if sharing
is ever wanted, this ADR must be reopened, not worked around.

## Two processes, one `core/`

The binding constraint is that **the rules have exactly one
implementation** — a Telegram write and a web write must produce identical
period folds, Area validation and XP awards, or the derived numbers stop
being explainable and LVTM-0001's basis collapses.

`bot.py` and `api.py` are separate entrypoints over the same `core/`
package. Rejected: a single process (every web redeploy drops the bot's
long-poll, and the bot is the live capture path during cutover); and the
bot as an HTTP client of the API (auth between your own two components,
plus a hop, for one user with no second consumer).

## For the next engineer

- **`store.py` does not survive.** Its interface is shaped around Sheet
  rows — `gspread` ranges, column order, `max(id)+1`. Porting it forward
  as an "adapter" carries that shape into a system that has no spreadsheet.
  It is replaced by repositories in `core/`.
- **Bind to the Tailscale interface, not `0.0.0.0`.** Defense in depth: if
  the firewall is ever misconfigured, nothing is listening anyway.
- **Serve via `tailscale serve`** for real HTTPS on the tailnet — required
  for "Add to Home Screen" to behave like an app on iOS.
- **Google is gone.** Calendar integration was dropped, taking three
  packages, the OAuth flow, and both `client_secret.json` and `token.json`
  off the server. Do not reintroduce a Google dependency without reopening
  TIQ-0002, which this decision closed.
- **Do not add a public port "just for convenience."** It is the one change
  that would silently reintroduce every auth requirement this decision
  removed.
