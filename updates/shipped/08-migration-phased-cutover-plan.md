# 08 — Migration & phased cutover plan

Status: shipped
Assignee: msinghbehl
Type: wayfinder:grilling

Blocked by: [03-backend-data-architecture](../shipped/03-backend-data-architecture.md) ✅

## Question

What are the concrete phases of the cutover from Task_IQ to Life View
Task Manager?

Specifically:
- Phase sequence (e.g. Phase 1: backend + bot ported, running in
  parallel/shadow mode; Phase 2: web UI live for read/management;
  Phase 3: Task_IQ's Sheet retired as source of truth).
- How existing Sheet rows migrate into the new database — one-time
  script, mapping the fixed columns (ID, Timestamp, Type, Title,
  Category, Priority, Due Date, Status, Raw Message, Calendar Event ID)
  to the new schema.
- What "trust threshold" has to be met at each phase before advancing
  (e.g. N days of shadow-mode parity) before Task_IQ is fully retired
  or archived.

### `Category` → `Area` mapping, fixed by [02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md) D9

Seven values map deterministically, at zero API cost:

| Task_IQ `Category` | → | `Area` |
|---|---|---|
| `Work` | → | `Work` |
| `Side Projects` | → | `Career` |
| `Learning` | → | `Career` |
| `Health` | → | `Fitness` |
| `Finance` | → | `Financial` |
| `Errands` | → | `Personal` |
| `Personal` | → | `Personal` |
| `Other` | → | **re-classified** — new prompt, falling back to `Unsorted` |

`Other` is the only pile re-classified, because it's the only one where
the information is genuinely absent — it's where the old classifier
already failed. ⚠️ **Ongoing cost:** one Claude API call per `Other` row.
This ticket owns finding that row count from the live Sheet; the mapping
itself is settled and shouldn't be reopened.

Nothing maps to `Leisure` — it's a new Area and fills by hand. Expected.

Note also that this ticket is the reason the field was renamed at all
(D11): the Sheet's `Category` column stays live throughout the cutover,
so `Category → Area` has to be an unambiguous line in this script.

### Settled since this ticket was written — [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)

**This ticket is now unblocked.** The target is a SQLite file on a single
VPS ([LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md)), and
three concrete instructions fall out:

- ⚠️ **Bump `sqlite_sequence` after the import.** Migrated Items keep their
  original Task_IQ ids, inserted explicitly — so the per-table
  `AUTOINCREMENT` counter must then be set past the highest migrated id, or
  the first new capture after cutover collides with a migrated row. This is
  the single most likely way to silently corrupt the migration.
- **The Sheet's `Calendar Event ID` column now maps to nothing** (03 D9).
  Google Calendar integration was dropped, so the column is simply not
  carried across. Existing calendar events stay where they are, orphaned
  and harmless.
- **Backups must run before the first write, not after** (03 D10).
  `VACUUM INTO` nightly, **pulled by the Mac** (never pushed — the Mac
  sleeps), retained daily 90 days / weekly 1 year / monthly forever. A
  cutover with no restore path is not a cutover.

Also relevant to phasing:

- **Nothing derived is stored**
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)), which
  makes shadow-mode parity checking much easier than expected: you can
  re-derive every streak and total from imported logs and compare, rather
  than trying to migrate counter state.
- **Amounts are scaled integers, and currency is `USD`**
  ([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)) — the
  Sheet has no money columns today, but any hand-entered figures picked up
  during cutover must be scaled on the way in.
- The **`Category` → `Area` mapping above is unchanged** by 03.

## Settled since this ticket was written — [04 — Telegram bot evolution](../shipped/04-telegram-bot-evolution.md)

**The bot topology is fixed; the phase gates are still this ticket's.**

- **Two bots, two tokens** (04 D13). Telegram allows only one process to
  long-poll a token — a second consumer gets `409 Conflict` — so a phased
  cutover *cannot* reuse Task_IQ's token. A second bot is forced, not
  chosen.
- **The new bot takes all capture from cutover day.** Splitting capture by
  concern (Goals/Habits/Allowances new, Items old) was rejected: it makes
  the user the router, and "which bot do I text for this?" is the one cost
  capture cannot absorb.
- **Rollback is a chat, not a deploy.** Task_IQ keeps running, untexted;
  reverting means resuming the old chat. This ticket should lean on that —
  it means a phase gate can fail without an incident.
- **The Sheet keeps filling during overlap**, so it stays a live
  reconciliation source rather than a frozen snapshot. Combined with
  [LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)'s
  re-derivable state, shadow-mode parity checking is cheap.
- **`store.py` is deleted, not adapted** (03 D2), and `VALID_CATEGORIES`
  has no successor — the classifier prompt is built at runtime from the
  live `areas` table (04 D3 extends this to Habits and Allowances too).
- **Gates this ticket now owns that 04 surfaced**: when Task_IQ's scheduler
  is silenced (else both bots nudge — see
  [07](../shipped/07-notifications-motivational-nudges.md)), and what "trusted"
  means per phase.

### Settled since this ticket was written — [09 — Progression system](../shipped/09-progression-xp-levels.md)

**The Ledger starts empty at cutover, and must not be backfilled.**

Task_IQ has no XP to migrate, so there is nothing to map — but the more
important point is that backfilling would be *wrong* even if the data
existed. Forgone XP is priced from a **versioned rate table** precisely so
history is valued at the rates in force at the time
([LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md));
synthesising pre-cutover rows would price them all at day-one rates and
manufacture a history that never happened.

This is also the one place the design and the migration agree by accident:
09's whole economy measures **growth from a baseline**, and the baseline is
literally the day the new system starts. An empty Ledger at cutover is the
intended initial state, not a gap to fill.

One consequence for the phasing: because `best_streak` is the only stored
derived value and everything else folds, the progression subsystem has **no
migration step of its own**. It becomes correct the moment the first
Completion, Entry or dated Task lands in the new store.

## Settled since this ticket was written — [07 — Notifications](../shipped/07-notifications-motivational-nudges.md)

07 hands this ticket **a concrete phase gate** it was owed but could not
name until the notification surface existed.

- ⚠️ **Silencing Task_IQ's old Digest is a gate, and it is not optional.**
  04 D13 leaves **two bots on two tokens** running concurrently, and the old
  bot's scheduler keeps texting its own chat throughout. Until it is
  silenced, every morning delivers two competing digests — so "did I get
  nudged twice?" is a daily lived experience, and worse, **the new Check-in
  cannot be evaluated at all** while a second digest competes for the same
  attention. Place this gate explicitly rather than letting it happen.
- **The old and new pushes are not equivalent, so the cutover is not a
  swap.** Task_IQ's Digest is informational; the **Check-in** is a form you
  answer, and its buttons write to the *new* database only
  ([LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md)). Answering the
  wrong bot's message during overlap is therefore a silent no-op against the
  system you are trying to trust. Worth an explicit "stop answering the old
  one" moment in the plan.
- **Rollback keeps its shape.** 04 D13's property holds — reverting is
  resuming the old chat, not a redeploy — and 07 adds nothing that breaks
  it, because the notifier stores no state
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)) beyond
  `notifications_sent`, which is a dedupe guard. Re-running it is harmless.
- **`notifications_sent` needs no migration.** It has no history worth
  carrying: an empty table means the first run may re-send things you were
  already told about by the old bot, which is a one-day annoyance, not a
  correctness problem. Do not build an importer for it.
- **Nothing in the Motivation library needs migrating either** (07 D4) —
  it starts empty and fills by you sending clips and quotes to the new bot.
  Worth seeding *before* cutover, though, so the first Check-in is not bare.

## Resolution — 2026-08-29

**The ticket asked how to migrate. The answer is that there is nothing to
migrate.**

This ticket was written as a data-engineering problem — a column mapping, an
importer, an `AUTOINCREMENT` hazard, a per-row API cost — and every "settled
since" section added another warning to it. Reading the live Sheet before
grilling dissolved most of them, and the user's first answer dissolved the
rest.

### What the live Sheet actually contains

Probed read-only on 2026-08-29 via Task_IQ's own credentials.

| | |
|---|---|
| Total data rows | **66** |
| Done | 41 |
| Deleted | 13 |
| Open Tasks | **5** |
| Parked Ideas | **5** |
| Notes (blank status) | 2 |
| Malformed / duplicate / gap ids | **0** |
| Max id | 66 |
| Capture range | 2026-07-05 → **2026-08-18** |

`Category`: Work 16, Errands 15, Personal 12, Health 8, Side Projects 6,
Finance 5, **Other 4**. `Learning` — **zero rows**.

Three facts here overturned the ticket's premises:

1. **The `Other` pile is four rows**, two of them *deleted*, and the live two
   are `test123` and a landlord's phone number. The other two deleted rows are
   the classifier misreading **bot commands** as captures — `"Delete 2,3,4,5,7"`
   became a Task titled *"Delete files 2, 3, 4, 5, and 7"*. The ⚠️ "one Claude
   API call per `Other` row" was four calls against garbage.
2. **`Learning` never fired once.** Two of the mapping table's eight rows were
   mapping nothing.
3. ⚠️ **Task_IQ never recorded a completion date.** `store.py`'s `set_status`
   writes `Status` and nothing else; `Timestamp` is *capture* time, written
   once at `add_items`. A `Done` row therefore says only *"this happened
   sometime."*

Fact 3 is load-bearing and was not known to any earlier ticket. **No heatmap
backfill, no streak history and no completion history is derivable from the
Sheet at any price.** The 41 Done rows are titles with no when. Every argument
for importing history died on it.

---

### D1 — There is no migration script

**Decision: nothing is ported. No importer is written, now or later.**

The user's framing settled it before the trade-off could be priced: *"when
this tool is built and running, it will have its own history, we don't want to
port the history the other task tool has, I want to start fresh with the life
view tool."*

This is not a shortcut around the work — it deletes the work. Five of this
ticket's own warnings become void rather than answered:

| Struck | Why it is void |
|---|---|
| The `Category` → `Area` mapping table | Nothing is read from the Sheet, so nothing is mapped |
| `Other` re-classification + its ⚠️ ongoing API cost | No rows are re-classified |
| ⚠️ The `sqlite_sequence` bump — *"the single most likely way to silently corrupt the migration"* | Only fires when a script **inserts explicit ids**. Nothing does. Ids start at 1 and `AUTOINCREMENT` is never bypassed |
| `Calendar Event ID` maps to nothing (03 D9) | True but moot — no column is read |
| **02 D9**'s migration clause (*"maps seven old values by table, re-classifies only `Other`"*) | ⚠️ **Void.** Recorded as an amendment below |

Note what the `sqlite_sequence` line reveals in hindsight: it was a hazard
*manufactured by the solution*, not present in the problem. Preserving ids
1–66 was the only reason to bypass the sequence, and preserving ids was only
ever worth doing to keep references working — for rows nothing would reference
again.

### D2 — The new database starts truly empty

**Decision: zero rows of any kind. Not even the 10 live rows.**

Offered the choice between carrying the 5 Open Tasks (2 already overdue), the
Ideas as well, or nothing, the user chose nothing. Day zero is the six seeded
Areas plus `Unsorted` ([LVTM-0003](../../docs/adr/0003-areas-are-extensible-seed-data.md))
and an empty everything else.

The 5 Parked Ideas support this more than the Tasks argue against it — **two
of them are this project**: *"Build a system or task dashboard to showcase
both work and personal"* (#28) and *"Add edit option to Tasky"* (#64). A third,
*"Add 30-minute notification to task board"* (#49), is answered by
[LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md)'s Reminder. Re-capturing
them would import a backlog already consumed by the map itself.

Anything genuinely still live resurfaces on its own. Anything that does not
was not live.

This is also the point where 09's design and the migration stop merely
agreeing by accident: **the XP baseline is literally day one**, and an empty
Ledger is now the intended initial state for the whole database, not just for
the economy.

### D3 — One switch, on a fully built v1 — and D2 is what makes that safe

**Decision: build the complete v1, then cut over once. No partial phases.**

Offered Items-only parity (switch in days), bot + web read, or everything
first, the user chose everything.

⚠️ **This has a real cost, recorded rather than argued away**: every decision
in this map — fifteen ADRs, five entities, the XP economy, the view grammar,
three push kinds — reaches production unvalidated.
[LVTM-0012](../../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)'s
central risk (*"an invented score can become noise you learn to ignore"*) is
specifically the kind you can only judge by living with it.

**But D2 and D3 reinforce each other rather than conflict**, and this was not
obvious going in. Big-bang cutover is normally dangerous because rollback
strands data across two systems — the split-brain that then needs its own
migration. Here it cannot: Sheet data is *already* written off, so falling
back costs nothing that was not already discarded.
[04 D13](../shipped/04-telegram-bot-evolution.md)'s *"rollback is a chat, not
a deploy"* becomes **genuinely free**. Had history been ported, big-bang would
have been the reckless option. Because it was not, it is not.

⚠️ **Sequencing consequence: no cutover date can exist until
[06](./06-ui-mockups.md), [11](./11-area-views-spec.md),
[12](../shipped/12-dashboard-and-heatmap.md) and
[14](./14-checkin-stake-ranking.md) resolve.** D3 makes those four
tickets blockers of the switch itself.

### D4 — The gate is a fixed dogfood period, not a parity check

**Decision: run both bots in parallel for a fixed window, then flip.**

The ticket proposed *"N days of shadow-mode parity."* ⚠️ **Shadow-mode parity
is dead** — it compares two copies of the same data, and D2 leaves only one
copy. What survives is *usage evidence*, which is a different thing and has to
be gated differently.

The period's most important property is that **it is not a rehearsal**.
Because the new bot is texted for real throughout, the new system accumulates
genuine data from day one of the window — streaks and XP begin folding
immediately. So the flip is **not a data event at all**; it is simply the
moment double-texting stops.

⚠️ **The comparison arm exists for Items only.** The old bot has no concept of
a Goal, Habit, Allowance, Entry or Reading — text it *"logged 2,100 calories"*
and it files an Item titled that. So four of the five operation kinds run
new-bot-only from day one, with **no comparison and no rollback behind them**.
The dogfood is genuinely asymmetric; leaning on it as if it were symmetric
would be a mistake.

### D5 — Two weeks

**Decision: the window is two weeks.**

Offered one month (the shortest window in which *every* period kind closes at
least once), two weeks, or one-month-plus-coverage-conditions, the user chose
two weeks.

⚠️ **Accepted gap, recorded as a decision rather than an oversight: the
monthly Allowance close and the monthly LLM coaching note ship unvalidated.**
Neither occurs inside a fourteen-day window.

| Closes within 2 weeks | Does not |
|---|---|
| daily outcome ×14 | **monthly Allowance period ×0** |
| weekly Habit period ×2 | **monthly coaching note ×0** |
| weekly Allowance period ×2 | |
| first Shield earn (10 days) ×1 | |

This is defensible on the same ground as D3: the gate's job is catching
**frequent** failures — classification, receipt wording, daily streak
behaviour — which surface within days. A monthly-close bug found in week six
costs a bug fix, not a migration, because D2 left nothing at stake in the data.

### D6 — Task_IQ is supervised and kept indefinitely

**Decision: put Task_IQ under launchd and keep it running. No retirement date.**

This resolves the map's open *"whether/how the Task_IQ repo itself is archived
or kept after full cutover"* — **it stays**, because the bot runs from it.

Two facts made supervision the live question rather than an afterthought:

- ⚠️ **Task_IQ is currently unsupervised.** `ps` shows it in a foreground
  shell (`s007 S+`); there is no launchd plist, no service, no `Procfile`.
  It dies on reboot or when that terminal closes, and nothing restarts it.
- ⚠️ **Silencing the old Digest removes its only heartbeat.** Today a morning
  digest is how you would notice it had died. Silence it — which D-gate
  ordering below *requires* — and a dead rollback bot becomes completely
  invisible. Without supervision you would believe you had a comparison arm
  and a fallback for two weeks while having neither.

`PLAN.md:13` confirms it runs on the Mac. Telegram queues server-side, so
rollback never *loses* a capture; the reply is merely delayed until the Mac
wakes. 04 D13's property holds, degraded on feedback rather than broken.

### D7 — Post-flip, the old bot stays hot

**Decision: it keeps capturing into the Sheet, forever, unchanged.**

Offered a deflecting standby (*"Task_IQ is retired — text Life View instead"*),
hot standby, or a forwarding bridge, the user chose hot standby: rollback with
**zero code change**, just resume texting.

⚠️ **Accepted risk, permanent rather than temporary.**
[07](../shipped/07-notifications-motivational-nudges.md) warns that answering
the old bot *"is a silent no-op against the system you are trying to trust."*
Across a two-week overlap that is an annoyance. Kept alive indefinitely it is
a trap with no expiry — a year from now a misdirected text lands in an
abandoned Sheet and is never seen, and the old bot will reply with a cheerful
receipt that looks exactly like success.

**Mitigation adopted, which changes no behaviour and no code path: give the
two bots visibly different display names and avatars**, so the chat you are
looking at is itself the tell. The forwarding option was rejected for a
stronger reason than convenience — it would require the old bot to hold the
new bot's token or chat id, a live coupling between two systems the map
explicitly keeps independent (*"port, don't import"*).

---

## The cutover plan

```
T−    BUILD FULL v1
      ⚠️ blocked on tickets 06, 11, 12, 14 (D3)

T−1   PRE-DOGFOOD SETUP
      · Task_IQ under launchd — survives reboot            (D6)
      · Task_IQ scheduler deleted, bot.py:288-291          (07)
          app.job_queue.run_daily(send_digest, ...)
          reminders.rebuild(app.job_queue)
        → 3 lines. Every handler stays intact.
      · New bot on its own token, on the VPS, Tailscale-only
      · Backups running BEFORE the first write             (03 D10)
      · Motivation library seeded                          (07 D4)
      · Two bots given distinct names + avatars            (D7)
      · DB: 6 seeded Areas + Unsorted. Nothing else.       (D2)

T+0 ─────────── DOGFOOD, 14 DAYS ─────────── T+14   (D4, D5)
      Items                    → BOTH bots
      Goal/Habit/Allowance/
        Entry/Reading          → new bot only ⚠️ no rollback
      Check-in / Last Call / Reminder evaluated
        against a silenced old bot

T+14  FLIP — stop double-texting.
      New bot is the sole capture surface.
      Old bot: hot standby, capturing if texted, forever.  (D6, D7)

post  Monthly Allowance close + coaching note validated
      in the wild rather than at the gate.                 (D5)
```

**Two gate-ordering corrections this ticket owed and can now make:**

- ⚠️ **The old Digest is silenced at dogfood *start*, not at the flip.** This
  ticket and 07 both placed silencing as a late phase gate. That is wrong
  under D4: 07 states the new Check-in *cannot be evaluated* while a competing
  digest fires, and evaluation is the entire purpose of the window. Silencing
  late would blind the gate to the one thing it exists to judge.
- ⚠️ **Backups run from dogfood day one, not from the flip.** 03 D10's rule is
  *"before the first write."* Under D4 the first **real** write is dogfood day
  one, because the window is not a rehearsal — its data is kept.

## Amendments to shipped decisions

- ⚠️ **02 D9 is void.** *"Migration maps seven old values by table and
  re-classifies only `Other`"* — no mapping occurs. The `Category` → `Area`
  table survives only as the reason `Area` was renamed (02 D11), which is
  unaffected.
- ⚠️ **This ticket's own `sqlite_sequence` warning is void** — see D1.
- **09's "the Ledger starts empty and must not be backfilled" is
  generalised**: the *whole database* starts empty. Its argument (backfilling
  would price history at day-one rates and manufacture a history that never
  happened) now covers everything, not just XP.
- **The map's fog item "whether/how the Task_IQ repo is archived or kept" is
  resolved** by D6 — kept, supervised, indefinitely.

## What this ticket did not decide

- **Whether the dogfood clock resets on a failed window.** Left to judgment:
  reset it for anything that invalidates the evidence gathered, continue
  otherwise. Not worth locking in advance.
- **Anything about the build itself.** D3 defers the cutover date to tickets
  06, 11, 12 and 14; this ticket owns only what happens once they land.

### New ADR

- **[LVTM-0016](../../docs/adr/0016-the-new-system-starts-empty.md)** — The new
  system starts empty; Task_IQ history is never imported. Durable rather than
  procedural: it is the standing answer to why this repo contains no importer,
  why the XP baseline is day one, and why a future session must not helpfully
  "finish" the migration script.
