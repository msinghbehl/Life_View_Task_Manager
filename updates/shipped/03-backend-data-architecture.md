# 03 — Backend & data architecture

Status: shipped
Type: wayfinder:grilling
Assignee: msinghbehl

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅, [02-categorization-life-domain-taxonomy](../shipped/02-categorization-life-domain-taxonomy.md) ✅, [10-limits-and-allowances](../shipped/10-limits-and-allowances.md) ✅

## Question

What does the new backend look like?

Specifically:
- Database choice (e.g. SQLite vs. Postgres) and hosting (same Mac as
  Task_IQ, a small cloud VM, a managed service) — given this stays
  single personal use, don't over-provision.
- API shape that both the Telegram bot and the web frontend talk to.
- Auth model for the web app — even single-user apps typically want a
  login gate if reachable outside localhost.
- Whether/how it preserves Task_IQ's ADR-0004 guarantees (soft-delete
  only, stable non-reused IDs) in the new schema.

Depends on the Domain Model ticket resolving what entities actually need
to be stored. Telegram Bot Evolution and Migration & Phased Cutover Plan
are both blocked on this one.

### Schema requirements already fixed by [02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)

- An **`areas` table** — Areas are data, not a code enum
  (**LVTM-0003**). Record shape: stable never-reused id, editable label,
  description, `seeded` flag. Six seeded rows.
- A required **`area_id`** on Items, Goals, Habits *and* Limits (D7).
- An **`area_id` stamped on every Ledger entry** at award time (D10) —
  history, not a live foreign-key relationship in spirit, though it points
  at the same table. Must survive an Area being retired, which is why
  Area ids are never reused.
- Area **retire/merge reassigns rows before removal** — nothing is ever
  orphaned. Combines with soft-delete
  ([LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md)).
- Validation enforces membership against the **live** Area list, not a
  constant. The "never write an off-list value" guarantee is unchanged;
  only its enforcement point moved.

Also note TIQ-0001's warning, carried in
[docs/adr/README.md](../../docs/adr/README.md): this ticket supersedes the
Google Sheet, so it must consciously say how phone-native visibility and
the manual-edit fallback are replaced.

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

A whole entity and a join arrive with 10, and this ticket is now unblocked:

- **`Allowance`** — area, unit, direction (`Cap`/`Floor`), amount, period
  (`day`/`week`/`month`, calendar-aligned), active. A *fifth* entity;
  `Habit` is untouched ([LVTM-0004](../../docs/adr/0004-period-outcomes-not-a-merged-entity.md)).
- **`Entry`** — amount, `occurred_on`, optional note. Append-only. Never an
  `Item`, so it does not touch the capture-inbox tables.
- **An Entry↔Allowance join** — many-to-many (10 D8). One $12 lunch counts
  fully against both a `Frivolous` Cap and a `Takeaways` Cap.
- **Nothing is stored as a running total.** `Remaining`, `Pace`, period
  outcomes, streak and shield balance are all folds over Entries plus the
  bound, per [LVTM-0001](../../docs/adr/0001-derive-dont-store-counters.md).
  No rollover (10 D6) is what keeps each period's fold independent, so
  schema must not introduce a carried-balance column "for speed" without
  reopening that decision.
- **The shared period-outcome module** (`met | failed | shielded | paused`)
  is a real unit this ticket must place — it is consumed by both `Habit`
  and `Allowance` and owned by neither.
- **`Unit` is a genuine code enum** (`USD` 2dp, `KCAL`, `MINUTES`, `GRAMS`,
  `COUNT`), unlike `Area`. Amounts need a precision-safe type — `USD` in
  particular must not be a float.

## Blocks

- [04 — Telegram bot evolution](./04-telegram-bot-evolution.md) —
  needed the process topology and the verdict on `store.py`.
- [08 — Migration & phased cutover](../backlog/08-migration-phased-cutover-plan.md)
  — needed the target schema, the ID mechanism, and the backup story.

## Comments

### Resolution — 2026-08-18

Grilled to a decision. The headline: **one small always-on Linux VPS
running SQLite, reachable only over Tailscale, with zero public ports and
no authentication code anywhere in the repo.** Two Python processes share
one `core/` package; nothing derived is ever stored, so the nightly job is
a notifier rather than a state mutator.

Two decisions taken here **correct shipped work** rather than extend it —
D4 (currency was wrong) and D5 (a gap ticket 01 left open). Both are
recorded as amendments below.

---

#### D1 — An always-on host; the Mac becomes dev-only

Task_IQ tolerates a sleeping Mac because **Telegram queues messages** —
capture is delayed, never lost. Life View breaks that tolerance in the one
place that matters: **the web UI is what replaces the Sheet's phone-native
visibility** (TIQ-0001's explicit warning), and a web app on a sleeping Mac
is *strictly less available from a phone than the Google Sheet was*. That
would regress the exact property the original ADR told us to protect.

Period-close correctness turned out **not** to be an argument either way —
see D8, where nothing is stored and a missed night is a non-event. The
hosting case rests on availability alone.

**Host: a plain Linux VPS** (Hetzner's ~$4/mo tier is the cheapest honest
option), not a PaaS — D3 and D6 both need a real filesystem and a real
network interface. ⚠️ **Ongoing cost: ~$4–5/month.**

#### D2 — Two processes, one shared `core/`, one database

The binding constraint is that **the rules must have exactly one
implementation**: a Telegram write and a web write must produce identical
period folds, Area validation and XP awards, or the derived numbers stop
being explainable and LVTM-0001's whole basis collapses.

Rejected a single process (every web redeploy would drop the bot's
long-poll, and the bot is the live capture path during cutover). Rejected
the bot as an HTTP client of the API (writing auth between your own two
components, plus a network hop, for a single user with no second consumer).

**Chosen:** `bot.py` and `api.py` as separate entrypoints over the same
`core/` package, one SQLite file.

Two consequences settled here because 04 was blocked on them:

- **`store.py` is a rewrite, not an adapter.** Its interface is shaped
  around Sheet rows — `gspread` ranges, column order, `max(id)+1` — and
  LVTM-0002 explicitly warns against carrying that shape forward. It is
  deleted and replaced by repositories inside `core/`.
- **The scheduler lives in the bot process.** Period-close notices, the
  digest and every nudge deliver *via Telegram*, and Task_IQ already pulls
  `python-telegram-bot[job-queue]` for exactly this.

#### D3 — SQLite, WAL mode, one file

Single-human workload: low tens of thousands of rows after years. Every
fold LVTM-0001 asks for runs over a few thousand rows. Postgres's
advantages — concurrent writers, pooling, replication — all answer problems
this project will never have. WAL gives one writer plus concurrent readers,
which is exactly D2's shape. Backup is a file copy (see D10), and any
cheap box with a disk qualifies as a host.

The Sheet is **gone**. Nothing in Life View writes a spreadsheet. This is
what makes the settled domain model expressible at all: the Entry↔Allowance
many-to-many (10 D8) is a join a spreadsheet cannot do, the folds are
`GROUP BY` and window-function work, Area validation (LVTM-0003) is a
foreign key, and soft-delete-by-default (LVTM-0002) needs a query layer to
put the filter in.

**Stated cost:** SQLite has weak typing and no native `DECIMAL`. That is
D4's problem to solve, and the one place Postgres would have been easier.

**Escape hatch:** all SQL stays behind the repository layer, so
SQLite → Postgres is a schema translation plus a data copy, never an
application rewrite.

#### D4 — Amounts are scaled integers; `Unit` owns the scale — ⚠️ amends 10 D4

Every amount is stored as **an integer count of the unit's smallest
increment**. Floats never touch an amount — not in the DB, not in a fold,
not on the wire. Pence and tenths are a storage detail; the user types and
reads decimals.

This matters specifically because `Remaining` is a *fold* over Entries
rather than a stored total (LVTM-0001), so float drift would accumulate
across hundreds of additions and reach the screen.

**Two corrections to the shipped ticket 10 enum:**

1. **`GBP` → `USD`.** Ticket 10 was written with sterling throughout; the
   user is in the US. Swept across `CONTEXT.md`, `MAP.md`, and tickets 01,
   04 and 10 — all `£` examples are now `$`.
2. **`KCAL` → `CALORIES`.** A US nutrition label says "Calories". Same
   magnitude, wrong word.

**One addition:** **`POUNDS`** at 1 dp, for body weight. 10 D4 already
established that adding a unit is a code change; this is the first.

**`GRAMS` deliberately stays** — this is the one place US and metric agree.
A US nutrition label lists protein and fiber in grams; a protein target is
"150 g", never "5.3 oz". Converting would make it *less* like the user's
reality.

| Unit | Scale | Typed | Stored | Shown |
|---|---|---|---|---|
| `USD` | 100 | `12` | `1200` | $12.00 |
| `POUNDS` | 10 | `2.5` | `25` | 2.5 lbs |
| `CALORIES` / `MINUTES` / `GRAMS` / `COUNT` | 1 | `40` | `40` | 40 |

**The rule forbids floats, not fractions** — 2.5 lbs works exactly as
expected. An earlier claim that every non-currency unit is "naturally
whole" was wrong, and the weight example is what disproved it.

**Amount-plus-unit is one shared value type**, used by Allowance bounds,
Entry amounts *and* Goal target/current values — so a measured Goal is
precision-safe by the same rule.

⚠️ **Changing a scale later means multiplying every stored row.** These are
one-time choices.

**Left open:** `MILES` was raised as the obvious next unit for runs and
walks and was **not** decided — no answer was given, and the default is not
to add enum values speculatively. It remains a code change when wanted.

#### D5 — Period alignment is a property of what's tracked — ⚠️ fills a gap in 01 D5

Ticket 01 D5 says an N-per-week Habit *"streaks in consecutive weeks
hitting quota"* but never says **which** weeks, and `CONTEXT.md`'s
"calendar-aligned" parenthetical attaches only to the **Allowance** clause.
The Habit week's alignment was genuinely unspecified.

The test that resolves it: **does the period have to reconcile against
something outside the app?**

- **A gym week reconciles against nothing.** Anchoring it to the day you
  started is strictly better. With a fixed week, starting a 3×/week habit
  on a Wednesday gives a 4-day first period that still demands 3 sessions —
  so you are either punished for starting midweek or forced to wait for the
  week boundary. Anchoring kills both: every period is a full 7 days and
  counting starts immediately.
- **A dollar month reconciles against a great deal** — paycheck, rent,
  credit-card statement, "what did I spend in July". A `$200/month` cap
  running the 17th to the 16th cannot be checked against any of them, so it
  would be untrustworthy exactly when verified.

| | Period | Alignment |
|---|---|---|
| Habit, weekday-set | the scheduled **day** | n/a |
| Habit, **N-per-week** | 7 days | **anchored to the habit's start day** |
| Allowance `day` | calendar day | midnight Pacific |
| Allowance `week` | calendar week | **Sunday-start** |
| Allowance `month` | calendar month | resets on the 1st |

- **The anchor never drifts.** Set once at creation; a Pause marks periods
  `paused` but does not move it. Otherwise the period grid shifts under the
  streak and the fold stops being reproducible.
- **Timezone: `America/Los_Angeles`**, recorded explicitly per LVTM-0001.
  Read off the user's machine and confirmed. DST means Pacific shifts twice
  a year while UTC does not — hence "record it".
- **Sunday-start** applies only where a fixed week is needed: Allowance
  weeks and the heatmap grid. Both are the reconcile-against-an-external-
  calendar case, so matching the user's phone is the consistent choice.
- **10 D3 is untouched** — Allowances stay calendar-aligned, as it said.

#### D6 — Tailscale, zero public ports, no auth code

The Telegram bot **long-polls outbound** and never accepts an inbound
connection, so the web UI is the only thing needing reachability — which
makes "how do I reach it" and "how much attack surface exists" the same
question.

**Chosen:** the box exposes **no public ports at all**. Phone, Mac and VPS
join one private WireGuard network; the app binds to the Tailscale
interface only, as defense in depth.

The repo therefore contains **no password hashing, no session table, no
login rate limiting, no credential rotation** — the highest-risk items in
the workspace security rules are removed by construction rather than
implemented carefully. This is only available because the map already ruled
multi-user and sharing **out of scope**, so there is no future requirement
for public reachability.

Rejected public HTTPS + Google sign-in (a public front door and everything
guarding it, for one user) and public HTTPS + own password (most code, most
ways to get it wrong).

**Stated cost:** Tailscale must be running on the client, and the app is
unreachable from a locked-down machine where it cannot be installed.

**Confirmed reach:** Tailscale has first-class iOS and macOS apps. iPhone
and Mac both see the same URL.

#### D7 — The data layer

- **`INTEGER PRIMARY KEY AUTOINCREMENT` on every entity table.** This is
  the whole point: plain `INTEGER PRIMARY KEY` in SQLite is literally
  `max(rowid) + 1`, so deleting the highest-id row causes the next insert
  to **reuse** it — the exact Task_IQ bug, reimplemented by the database.
  `AUTOINCREMENT` keeps a persistent counter in `sqlite_sequence` and never
  reuses a value. This is the "real sequence per entity, not `max + 1`
  ported forward" that LVTM-0002 demands of this ticket.
- **IDs stay namespaced per entity** (Item #142, Habit #9) — separate
  tables, separate sequences, no global ID space.
- **Soft-delete via a nullable `deleted_at`, plus a `_live` SQL view per
  table.** Reads go through views, writes go to tables. LVTM-0002 says make
  the filter structural rather than per-call-site; a view makes forgetting
  it impossible.
- **No ORM.** Stdlib `sqlite3` and hand-written SQL. The folds are
  window-function work — what ORMs are worst at — and the standing rules
  prefer stdlib and readable code.
- **Migrations are numbered `.sql` files** applied in order against a
  `schema_version` table. ~30 lines of Python, no Alembic.
- **⚠️ New: Entries are voidable.** Ticket 10 made Entries append-only but
  never said how a typo gets fixed — `$12` logged as `$120` would leave
  `Remaining` permanently wrong with no correction path. Entries get the
  same `deleted_at`; the fold skips voided rows. History preserved, number
  correctable, nothing hard-deleted. **Ledger rows stay untouchable** —
  economy truth.

#### D8 — Nothing derived is stored; the nightly job is a notifier

A `period_outcomes` table with a `UNIQUE(entity, period_start)` guard was
drafted first, so the close job could be safely re-run per LVTM-0001's
*"running it twice must not spend two shields"*. **It was rejected as
storing derived state** — the exact thing LVTM-0001 forbids.

It is avoidable: `met`/`failed` fall out of the Completion and Entry logs,
`paused` out of the pause records, and `shielded` — though path-dependent —
is fully derivable by folding history against the 10/25/50/100 thresholds,
which is precisely what the ADR says shields are.

**So nothing about a period is stored.** Outcomes, streak, shields,
`Remaining`, `Pace` and XP total are folded from the beginning on every
read. `best_streak` remains the single stored value, exactly as LVTM-0001
carved out, because a schedule change makes it non-recomputable.

Consequences:

- **The nightly job mutates nothing.** It folds, compares against what it
  last told you, and sends. Idempotency stops being a data-integrity
  problem and becomes a don't-double-text-me problem, guarded by a
  `notifications_sent` table keyed `(kind, entity, period_start)`.
  Re-running cannot spend two shields because it cannot spend anything.
- **A missed night is a non-event.** Box rebooted at 11:58pm? The streak is
  still correct at 8am, because it was never stored. Only the nudge is
  late. This is why D1's hosting case rests on availability, not
  correctness.

**Split of labor:** **SQL produces the period-outcome sequence** (grouping
Completions and Entries into periods, comparing to quota or bound);
**Python folds that sequence** into streak/best/shields, because shield
spending is a stateful walk with earn thresholds and a hold-max-of-2 rule —
miserable as SQL, obvious as a loop.

**This is where LVTM-0004's shared module lands.** The ADR says the
period-outcome vocabulary is *"consumed by both `Habit` and `Allowance` and
owned by neither"*:

```
core/
  db.py           connection, WAL, migration runner
  units.py        Unit enum: scale, parse, format
  periods.py      period boundaries — anchored weeks, calendar week/month, Pacific
  outcomes.py     [met|failed|shielded|paused] -> streak, best, shields   <- shared
  areas.py  items.py  goals.py  habits.py  allowances.py  ledger.py       <- repositories
```

`outcomes.py` takes a list of outcomes and returns numbers. It imports no
entity and knows nothing about gyms or calories — the structural reason
Habit and Allowance need not merge.

**Performance, stated honestly:** three years of a daily habit is ~1,100
rows; folding that is microseconds, and twenty tracked things is still
nothing. **No cache.** If one is ever needed, LVTM-0001's rule applies — a
rebuild path plus a test asserting cache equals fold.

#### D9 — Google Calendar dropped; OpenRouter kept

**Calendar integration is removed.** This deletes three Google packages,
the entire OAuth flow, and both `client_secret.json` and `token.json` from
the server — along with the refresh-token expiry failure mode, which is
silent and painful to debug on a headless box. What Calendar provided
(dated things visible on the phone) is covered by TIQ-0003's existing
"one Reminder before a timed Task" over Telegram, plus the web UI. Existing
Task_IQ calendar events simply stay where they are.

➡️ **This resolves TIQ-0002** — it was recorded as "Open, and still live…
Decide in 03". It is now **no longer applicable**.

**OpenRouter is kept** for classification, against the workspace
`CLAUDE.md` default of the Claude API. The key is already provisioned with
credit, it works, and models can be swapped without code changes. This is a
deliberate project-level override and is recorded in this repo's
`CLAUDE.md` so it does not read as drift. The **model** choice stays with
04, which owns the prompt.

⚠️ **Ongoing cost:** pennies/month at this volume, plus one call per `Other`
row during migration (08 owns finding that count).

#### D10 — Paying off the rest of TIQ-0001

**The manual-edit fallback splits into two tools**, because the Sheet was
doing two jobs:

- **Normal correction is the web UI** — every field editable, as 02 D8
  already assumes for fixing an Area.
- **Broken-app correction is `sqlite3` over SSH.** This is the case the
  Sheet fallback actually existed for: when the app itself is what's wrong,
  a UI written by the same broken app is no help. SSH is already present
  for Tailscale. `deleted_at` means a fat-fingered hand-edit still cannot
  destroy history.

**Backups** — Google gave durability *and* version history for free, and
self-hosting silently drops both:

- **Nightly `VACUUM INTO` a dated file.** Explicitly *not* `cp`: with WAL
  enabled, copying the `.db` mid-write yields a torn backup.
- **The Mac pulls; the VPS never pushes.** The Mac sleeps and changes
  networks; the VPS is always on at a stable Tailscale address. A push
  would fail silently every time the lid shut — the worst kind of broken
  backup. A scheduled job on the Mac reaches out and pulls.
- **Retention is GFS: daily for 90 days, weekly for 1 year, monthly
  forever.** 30 days was the first proposal and was corrected — the
  realistic corruption is a subtle one (a fold miscomputing shields, a
  migration mangling a column) that goes unnoticed for months, so retention
  must exceed "how long until I notice", not "how long is a goal". At a few
  MB per snapshot this costs a few hundred MB per decade.
  ℹ️ **Retention never risks goal history** — the live DB keeps everything
  forever (LVTM-0002). Retention governs only how far back you can *rewind*.
- **Backblaze B2 is optional, not recommended.** VPS + Mac is already two
  independent copies on two devices in two locations.
- **A restore test that actually runs** — quarterly: restore to a temp
  file, open it, count rows. An untested backup is a guess.
- **Plus a CSV/JSON dump alongside the `.db`.** ~15 lines, and it is the
  closest thing to the Sheet's real superpower: readable by anything,
  forever, with no software. If this project is abandoned, that dump is
  what survives it.

#### D11 — Frontend: Vite + React + TS, static, served by FastAPI

Single user behind Tailscale, no SEO, no public traffic, no SSR
requirement. Built to static files and served by the **same FastAPI
process** as the API: one deployable, no Node runtime on the server, no
CORS, no separate frontend host. Next.js was rejected — SSR and routing
conventions with no use here, and a second runtime on the box.

- **URL as state** — filters, sort, active Area, date range. This matters
  more than usual because a view *is* a saved question (02 D6); a view that
  cannot be expressed as a URL is not really saved.
- **Server state via TanStack Query, not a client store.** Everything on
  screen is derived server-side, so mirroring it into Zustand would create
  a second source of truth for numbers LVTM-0001 insists have exactly one.
- **⚠️ Mobile-first is a hard constraint, not a nice-to-have.** The iPhone
  is a primary *viewing* surface, not just a capture surface. Views are
  designed for a phone screen first and expand to the Mac — not desktop
  dashboards that get squeezed. This binds 05, 06, 11 and 12.
- **Served via `tailscale serve`**, which gives real HTTPS on the tailnet —
  so "Add to Home Screen" on iOS launches it with an icon and no browser
  chrome, for a manifest plus icons. Worth it: the Sheet was previously an
  app icon on the home screen.

## Blocks — downstream effects

- **[04 — Telegram bot evolution](./04-telegram-bot-evolution.md)**
  — unblocked. Its deferred question is answered: **`store.py` is a
  rewrite**, replaced by `core/` repositories; the bot imports `core`
  directly rather than calling an HTTP API. It also inherits the scheduler
  (D2), **OpenRouter** (D9), **no Calendar offer** on dated Tasks (D9), and
  the Entry amount/unit parsing rules of D4 — including that it must parse
  `2.5` and store `25`.
- **[08 — Migration & phased cutover](../backlog/08-migration-phased-cutover-plan.md)**
  — unblocked. Three concrete instructions: migrated Items keep their
  original Task_IQ ids, inserted explicitly, then **`sqlite_sequence` must
  be bumped past the highest migrated id** or the first new capture
  collides. The Sheet's **`Calendar Event ID` column now maps to nothing**
  (D9). And the cutover needs the D10 backup running *before* the first
  write, not after.
- **[05](../shipped/05-view-grammar-and-widget-kit.md),
  [06](../backlog/06-ui-mockups.md),
  [11](../backlog/11-area-views-spec.md),
  [12](../backlog/12-dashboard-and-heatmap.md)** — all bound by D11's
  **mobile-first** constraint and by URL-as-state. 12's heatmap renders
  **Sunday-first** (D5).
- **[07 — Notifications](../backlog/07-notifications-motivational-nudges.md)**
  — inherits D8's `notifications_sent` table as the dedupe mechanism, and
  the fact that the nightly job is the only scheduled sender.
- **[09 — Progression](../backlog/09-progression-xp-levels.md)** — inherits
  that XP is folded from the Ledger on every read, with no stored total.

### Graduated fog

- **Whether a measured Goal gets an append-only reading log** — new ticket
  [13](./13-measured-goal-reading-log.md), since ✅ resolved: **yes**, and
  `current_value` was removed
  ([LVTM-0011](../../docs/adr/0011-measured-goals-fold-a-reading-log.md)),
  which closes the last hole in D8's *nothing derived is stored*. Surfaced by a weight
  tracker: ticket 10 built Entries to **add up** (`Remaining = bound −
  Σ Entries`), which is true of dollars, calories and minutes and **false
  of weight** — you weigh 200, then 197.5; each reading *replaces* the
  last, and summing weigh-ins is nonsense. Levels and sums were already two
  different mechanisms; no example had needed a level until now. This also
  absorbs the map's existing fog item about `current_value` being updated
  automatically.

### New fog

- **Offline viewing.** The Google Sheets app cached offline; a Tailscale
  web app does not. With Tailscale off or no signal, nothing is viewable.
  Telegram *capture* still queues, so nothing is lost — but the viewing gap
  is a real regression against TIQ-0001's phone-native property. A
  read-only service-worker cache is the obvious answer and was deliberately
  not designed here.
