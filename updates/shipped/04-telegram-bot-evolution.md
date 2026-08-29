# 04 — Telegram bot evolution

Status: shipped
Assignee: msinghbehl (claude session)
Type: wayfinder:grilling

Blocked by: [01-domain-model-task-goal-habit](./01-domain-model-task-goal-habit.md) ✅, [03-backend-data-architecture](./03-backend-data-architecture.md) ✅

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

### Classifier changes already fixed by [02 — Categorization](./02-categorization-life-domain-taxonomy.md)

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

### Settled since this ticket was written — [10 — Limits & allowances](./10-limits-and-allowances.md)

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

### Settled since this ticket was written — [03 — Backend & data architecture](./03-backend-data-architecture.md)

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

## Comments

### Resolution — 2026-08-27

Grilled to a decision. The ticket's three headline bullets are answered,
the fog patch it owned (Entry target resolution) is closed, and one
already-shipped decision — 02 D8 — is **narrowed** rather than left in
contradiction.

The reframing that did most of the work: the ticket asked "what new capture
*verbs* are needed", which invites an ever-growing verb list. The better
question turned out to be **what class of thing does the bot write at
all** — and the answer is a boundary, not a list: *the bot records what
happened; the web UI defines what is tracked*. Every verb question below
falls out of that line, and the line itself is now
[LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md).

A second, smaller reframing: Task_IQ already solved harder versions of two
problems this ticket was about to re-solve. The ✅ Run / 🛠 Fix
confirm-and-correct loop (`capture.py`, `correct.py`) is exactly the
machinery an ambiguous Entry needs, and the runtime-built prompt of
**LVTM-0003** is exactly the machinery a Habit-by-name lookup needs. Most
of this ticket is generalising two proven mechanisms, not inventing.

---

#### D1 — One LLM call per message, returning a mixed operation list

`Classification(items, actions)` generalises to a **flat list of typed
operations**. One message can produce any mix of `Item`, `Entry`,
`Completion`, `Reading` and lifecycle/edit actions:

```
"gym done, $12 on lunch, call the dentist friday"
  → [ Completion(Gym, today),
      Entry(1200 USD, {Takeaways, Frivolous}),
      Item(Task, "call the dentist", due=friday) ]
```

Rejected a **deterministic pre-router** that decides the message *kind*
before calling the model. It puts classification rules in two places, and
it cannot split a mixed brain-dump at all — which is the exact thing
capture exists for. A real message is "gym done and I spent $12 on lunch",
not one clean intent.

Rejected **separate commands per target** (bare text is always an Item;
Entries need `spent …`). Predictable and free, but it makes you remember
which surface each thing lives on, at the moment you are least willing to
think.

The deterministic verb fast path **stays and grows**: a message matching a
verb regex never reaches the model. That is not a fallback, it is the
cheap path — instant, free, and exactly right when you type precisely.

#### D2 — Entry targets: propose a set, ask on abstention, never orphan

The model resolves a **set** of Allowances (10 D8) and the set appears on
the reply; 🛠 Fix corrects it in one message. When the model genuinely
cannot place the Entry, the bot **asks** with a multi-select of
unit-matching Allowances.

The constraint that ruled out the easy answer: **an Entry with zero
Allowances is meaningless.** An Item that cannot be placed goes to
`Unsorted` and drains later — but `Remaining` is a *fold over Entries*,
so an unplaced Entry does not sit in a queue, it makes the gauge silently
wrong. There is no `Unsorted` for Entries, and there should not be.
Abstention here cannot park; it has to block.

Rejected **hit every unit-matching Allowance**. Multi-target is the
sub-allowance mechanism — a $12 takeaway *should* hit `Takeaways` and
`Frivolous` both — but `Groceries` and `Frivolous` do not nest, and
counting $12 against both is a double-counting bug wearing the feature's
clothes.

Rejected **always ask**: it taxes routine logging, and routine logging is
the thing that has to stay frictionless or it stops happening. Rejected
**always guess silently**: a wrong target makes `Remaining` wrong until
you happen to notice, which defeats the entity's purpose.

This closes the map's *"How an Entry's target Allowances get resolved at
capture"* fog patch.

#### D3 — Habits are checked off by name, from the live list

Habit names and descriptions are injected into the classifier prompt **at
runtime**, exactly as Areas already are under
[LVTM-0003](../../docs/adr/0003-areas-are-extensible-seed-data.md). "did
the gym", "gym done" and "went running" all resolve. On no confident
match the bot **asks with buttons**.

The asking is not politeness, it is damage control. Under D1 a failed
Habit match does not do nothing — it falls through and creates a **Task
titled "did the gym"**. That is two failures at once: junk in the capture
inbox, and a streak that breaks at midnight for something you actually
did. The fall-through is strictly worse than the question.

Rejected **prefixed ids** (`done H3`) as the primary path: it requires
looking the id up, which means opening the web UI to log a habit you did
at the gym. The id form still works (D4) — it is just not how you would
speak. Rejected **buttons-only from the daily prompt**: nothing to do if
you miss the message or want to log at an odd hour.

#### D4 — Bare number = Item; `G` `H` `A` `E` prefix the rest

Five entities now have ids, and 03 D7 gives `void`, which must name a
specific **Entry**.

```
done 4,5,6        → Items 4, 5, 6
done H3           → Completion on Habit 3
void E19          → void Entry 19
pause A5          → pause Allowance 5
extend G2 friday  → move Goal 2's target date
```

Prefixes are a **reference convention over per-table ids** — storage does
not change, and `INTEGER PRIMARY KEY AUTOINCREMENT` per table stands
untouched. Items keep bare numbers because they are by far the
most-referenced, it preserves the muscle memory, and it keeps `done 4,5,6`
meaning the same thing in both bots during the D13 overlap.

Rejected a **global id space**: it needs a cross-table allocator, which is
real machinery to solve a *display* problem — and the project's storage
rule exists precisely because a clever id scheme caused the original bug.

#### D5 — The bot records events; the web UI defines what is tracked

The generative rule, promoted to
[LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md).

| In chat — happens away from a screen | Web only — set up once, deliberately |
|---|---|
| capture · log Entry · check off Habit · log Goal progress | create Goal / Habit / Allowance |
| `void` · `done` · `promote` · `delete` | bounds · units · periods · schedules |
| `area N` · `title N` · `due N` · `pause` / `resume` | adding, renaming, merging Areas |
| `achieved` / `extend` / `missed` on a nudged Goal | draining `Unsorted`, bulk re-tag sweeps |

The map's "bot captures, web views" was the right instinct but too vague
to settle cases — it does not tell you where `void E19` belongs. Events
versus configuration does. It also matches what 01 already decided
independently: *"Capture stays fast in Telegram; the web UI supplies the
schedule or target date."*

The **nudge-answer** clause is the non-obvious half. An Overdue Goal pins
to the dashboard with a daily nudge (01); a daily nudge you can only
answer by opening a laptop is a nudge you train yourself to ignore. The
bot may accept answers to questions it asked. *What* gets nudged remains
[07](../backlog/07-notifications-motivational-nudges.md)'s call.

Rejected **full parity**: it means building conversational flows for bound
and schedule editing — duplicating the forms rather than complementing
them. Rejected **pure capture**: it contradicts 03 D7, which requires a
mis-logged Entry to be voidable from the phone that logged it.

#### D6 — 02 D8 narrows to bulk curation

02 D8 says *"Re-tagging is web UI only. The bot captures; it does not
curate."* D1 and D5 both cut against it, and two facts made the collision
sharper than this ticket anticipated:

1. **D1 makes pre-write correction structurally unavoidable** — the reply
   shows the proposed Area and 🛠 Fix corrects it. There is no version of
   D1 where you cannot fix an Area before the write lands.
2. **`category N finance` already ships in Task_IQ.** Enforcing D8
   strictly is not declining to add a verb, it is *removing* one. That
   flips the burden of proof.

Resolved by separating what D8 was protecting from how it was written. It
protected capture speed and kept the classifier out of the curation
business. A typed, opt-in `area 4 fitness` costs capture nothing. Bulk
curation is genuinely different — re-tagging in bulk means **scanning**
first, and Telegram is a poor list surface.

- **Capture, allowed**: correcting the Area in the confirm loop;
  single-item `area N <area>`.
- **Curation, web only**: bulk re-tag sweeps (02 D5's "add" flow), Area
  merge/retire reassignment, draining `Unsorted`.

`Unsorted` remains machine-reachable only (02 D7) on both surfaces — the
bot never offers it as a choice, it only ever falls back to it.

#### D7 — Receipts carry the gauge; one new read, `/remaining`

Every write reply states the resulting figure. Logging $12 answers
"how much is left" for free, at the moment the question is live:

```
✅ logged
  Entry E19  $12.00 → Takeaways, Frivolous
  Frivolous  $38 left · $5/day
  Takeaways  $8 left
```

`/remaining` lists every Allowance's live figure. `/list` and `/today`
carry forward.

The receipt is not a read command, it is a **write receipt** — which is
why it escapes the objection that sank the richer options. Every read
command is a rendering surface duplicating a view that
[05](../shipped/05-view-grammar-and-widget-kit.md),
[11](../backlog/11-area-views-spec.md) and [12](../backlog/12-dashboard-and-heatmap.md) are
actively designing; build it here and the spec lives in two places and
drifts. `/remaining` survives that objection because it is a **number,
not a layout** — nothing in 05/11/12 can render it better in text, it is
the product's core question, and Telegram is the only surface that still
works with Tailscale off.

Streaks, Goals, XP and heatmaps stay web-only. `/today` is the digest's
on-demand cousin; what the *scheduled* version says is 07's.

#### D8 — Classify failure stores a raw row and offers 🔁 Retry

On total classification failure the raw text is written immediately in a
**needs-classification** state, and the reply carries a 🔁 Retry button.
Unretried rows surface as a dashboard count beside `Unsorted`.

Today ([`capture.py:67-73`](../../../Task_IQ/capture.py#L67-L73)) the bot
replies "I couldn't make sense of that" and **drops the message**. In
Task_IQ that is survivable — you retype the thought. After 01 and 10 the
blast radius is bigger: the same failure silently drops an **Entry** (so
`Remaining` is quietly wrong) or a **Completion** (so a streak breaks at
midnight for a habit you actually did). Same code path, much worse
consequence.

The button carries most of the value — these failures are overwhelmingly
transient. The holding row is the floor beneath it, and it is the option
consistent with everything else here: nothing is hard-deleted, every log
is append-only, and queues drain rather than disappear.

The fallback **cannot be an Entry**, per D2 — an unplaced Entry is worse
than none. Whatever is held is raw text awaiting another pass.

Rejected **falling back to an Unsorted Note**: it reuses machinery that
already drains, but files a would-be Entry in the capture inbox, where it
reads as a thought you had rather than money you spent.

#### D9 — Mid-tier model default, with an OpenRouter fallback list

03 D9 kept OpenRouter so models swap by env var and handed the model
choice here. The default moves up a tier from Task_IQ's
`deepseek/deepseek-chat`, to the **Flash/Haiku class** — the tier
`VOICE_MODEL` already uses successfully, so it is a provider this project
is proven against.

The task is materially harder than the one deepseek was picked for. The
prompt now carries the live Areas **and** Habits **and** Allowances, and
returns five operation types — including an amount that is scaled to an
integer and written straight into a gauge whose entire value is being
trustworthy. Misreading `$120` for `$12` is not a typo, it is a wrong
number in the thing you check at the till.

⚠️ **Ongoing cost.** At ~30 messages/day with a ~2.5k-token prompt —
roughly **2.3M input tokens/month**:

| Tier | Est. monthly | Against a $4–5/mo VPS |
|---|---|---|
| Budget (deepseek) | ~$0.10 | invisible |
| **Mid (Flash/Haiku)** | **~$0.25–1** | **invisible — chosen** |
| Frontier | ~$7 | roughly triples the project's running cost |

Frontier was rejected on that arithmetic, not on capability. Escalate-on-
retry (mid-tier first, frontier on bad JSON) was rejected as two model
configs and a failure path that is harder to reason about than it is
worth.

**Tiers, not model ids.** OpenRouter ids move, and 03 D9's whole point is
that this is configuration verified at provisioning, not a code decision.
An **`OPENROUTER_FALLBACKS`** list is added so a provider outage reroutes
before it ever reaches D8's retry button.

#### D10 — New rows land immediately; id-ops wait for ✅ Run

| Lands immediately, with a receipt | Waits for ✅ Run |
|---|---|
| `Item` · `Entry` · `Completion` · `Reading` | `done` · `delete` · `void` · `promote` · `extend` · edit verbs |

This generalises Task_IQ's existing split rather than replacing it.
[`capture.py:75`](../../../Task_IQ/capture.py#L75) already stores new
Items immediately and hangs fix buttons off them, while *actions on
existing rows* wait — and that turns out to encode a real principle: an id
mix-up in `done 4,5,6` feels unrecoverable in a way a wrongly-filed Task
does not.

The live question was whether Entries and Completions inherit "new row" or
get promoted to "needs confirmation", since they are new rows that **move
a number**. They inherit, for three reasons that only hold together:

- **D2 already intercepts the uncertain cases**, so what lands is only
  what the model was confident about.
- **D7's receipt shows the resulting gauge**, so a wrong Entry is visible
  *in the reply itself*, not discovered days later.
- **`void` exists for exactly this** (03 D7).

Requiring a tap on every gym check-off taxes the most frequent daily
action hardest, which is backwards.

#### D11 — A Goal-progress op ships, deliberately fold-agnostic

> **Renamed by [13](./13-measured-goal-reading-log.md) D8: this operation is
> `Reading`, not `GoalProgress`.** The mechanism below is confirmed unchanged
> — 13 verified it against the fold it landed on — but the name collided with
> the `GoalProgress` *widget* in 05's kit, and 13 added a second chart
> component beside it. `Reading` is now the entity name too, which restores
> the pattern in the operation list above.

The bot records `amount + unit + target Goal`. Whether that log **sums**
(pages read) or **replaces** (weigh-ins) is a property of the Goal and
remains [13](./13-measured-goal-reading-log.md)'s call — the bot never
needs to know.

The seam is free because `CONTEXT.md` already establishes that
*amount-plus-unit is one shared value type, carried by Allowance bounds,
Entry amounts and Goal target/start values alike*. The bot's extraction
job is **identical** whether the target is an Allowance or a Goal: parse a
decimal, resolve a unit, scale to an integer per
[LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md).

**This ticket owns the capture shape; 13 owns the fold.** Deferring
entirely was rejected because the most likely first measured Goal is a
reading log, and you finish a chapter in bed, not at a laptop. Feeding
Goals through linked Allowance Entries was rejected as contradicting 01
and `CONTEXT.md`: Habit and Allowance adherence do not feed a Goal's
percentage.

#### D12 — `promote N` unchanged; Goal/Habit promotion returns a form link

```
promote 7          → #7 becomes a Task, instantly (unchanged)
promote 7 habit    → 🔗 prefilled web form link; creates nothing.
                     #7 stays Open until the form is submitted.
```

01 generalised Promote to four destinations, so the bare verb no longer
says where. But 01 is equally explicit that *the web UI supplies the
schedule or target date* — so the chat side should express **intent**, not
a half-built entity.

Rejected **draft entities**. A Habit with no schedule cannot be due,
cannot streak and cannot be rendered; it would need a new lifecycle state
hidden from every view — this ticket imposing schema surface on a design
03 already settled, for a verb used occasionally. The link creates no row
and needs no state, and Tailscale means it opens on the phone already in
your hand.

Rejected **Idea→Task only**: the moment you realise an Idea is really a
Habit is worth capturing even when finishing it is not.

#### D13 — Second bot, second token; the new bot takes all capture

**Telegram allows only one process to long-poll a bot token** — a second
consumer gets `409 Conflict`. So the map's commitment to a *phased
cutover, not a big-bang* forces a **second token and a second bot**; there
is no way to run both on one.

From cutover day, everything is typed into the new bot. Task_IQ keeps
running, untexted:

- **Rollback is free** — resume texting the old chat. Not a redeploy,
  which is a bad thing to be doing when something is already wrong.
- **The Sheet keeps filling** as a live reconciliation source while
  [08](../backlog/08-migration-phased-cutover-plan.md)'s gates are verified.

Rejected **splitting capture by concern** (Goals/Habits/Allowances to the
new bot, Items to the old). Truly incremental, and it makes *you* the
router — capture has to be thoughtless or it stops happening, and "which
bot do I text for this?" is the one cost this product cannot absorb.

Rejected **same token, hard switch**: one chat and full history in place,
but it turns rollback into a deploy operation.

08 owns the phase gates and what "trusted" means; this owns the topology.

---

### What falls out for free

**Backdating needs no mechanism.** "Went to the gym yesterday", "spent $12
on Tuesday" — because
[LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) stores
nothing derived, a late Completion or Entry simply changes what the next
fold returns. No streak repair, no recalculation job, no reopening a
closed period. The bot only has to parse the date, which
`resolve_due_phrase` already does. This is the ADR paying for itself in a
place it was not written for.

**Voice needs no new design.** `transcribe.py` feeds the same capture
path, so spoken amounts ("spent twelve dollars on lunch") reach the same
extractor as typed ones. The single flow of `capture.py` was built so the
two input adapters could never drift, and that property survives all of
the above intact.

---

### Ported code — what survives, what changes

Per the map's *port, don't import*:

| Task_IQ | Fate |
|---|---|
| `capture.py` — single flow, stash/confirm/correct | **Port and generalise.** The proven core of D1/D10. |
| `correct.py` — re-run proposal from free text | **Port nearly as-is.** Already the right shape for D2. |
| `command.py` — verb regexes | **Port and extend** for D4 prefixes and D5's new verbs. |
| `classifier.py` — enum enforcement, reflexive retry | **Port the discipline**, rewrite the shapes for D1's op list. |
| `transcribe.py` — voice | **Port as-is.** |
| `store.py` | **Deleted.** Rewrite, not adapter (03 D2). |
| `google_auth.py`, `calendar_client.py` | **Deleted.** (03 D9.) |
| `config.VALID_CATEGORIES` | **No successor.** Runtime-built from `areas` (LVTM-0003). |

**Tests can no longer assert against a fixed list.** They must seed Areas,
Habits and Allowances and assert against what was seeded — the direct
consequence of a runtime-built prompt.

---

### Downstream effects on other tickets

- **[07 — Notifications](../backlog/07-notifications-motivational-nudges.md)** —
  D5's nudge-answer clause is an input: whatever 07 decides to push, the
  push must be **answerable in place** where an answer exists (Goal
  Achieved/Extend/Missed, Habit check-off). 07 still owns *what* and
  *when*. D13 also means notifications must be addressed to the new bot's
  chat, not Task_IQ's.
- **[08 — Migration](../backlog/08-migration-phased-cutover-plan.md)** — D13 fixes
  the topology (second token, new bot takes all capture, old bot left
  running as rollback). 08 owns the phase gates, the trust criteria and
  the reconciliation method against the Sheet.
- **[06 — UI mockups](../backlog/06-ui-mockups.md)** — needs a **prefilled
  create-Habit / create-Goal form reachable by deep link** (D12), and a
  place for D8's unclassified count beside the `Unsorted` count.
- **[12 — Dashboard & heatmap](../backlog/12-dashboard-and-heatmap.md)** — gains a
  second drainable queue to surface: **unclassified** rows (D8) alongside
  `Unsorted` (02 D7).
- **[13 — Measured Goals](./13-measured-goal-reading-log.md)** — ✅ resolved.
  D11's bet paid: 13 landed on an append-only **Reading** log with a
  `sum | level` fold, and **the bot's operation did not change** — same
  `amount + unit + target Goal`, one target, fold still on the Goal. The
  only edit is D8's rename of the op to `Reading`.
- **[05 — View grammar](../shipped/05-view-grammar-and-widget-kit.md)** — D7 keeps
  streaks/goals/XP rendering out of Telegram, so 05 stays the single place
  those are designed. The one exception is the `Remaining` figure, which
  the bot renders as plain text.
- **[09 — Progression](../backlog/09-progression-xp-levels.md)** — unaffected by
  D7; whether XP is *exposed* in Telegram remains open on the map.
