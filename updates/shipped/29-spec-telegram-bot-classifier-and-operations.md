# 29 — Spec: The Telegram bot — classifier, operations & receipts

Status: ready-for-agent
Type: spec
Phase: 8 of 10

Blocked by: [28 — The web UI](./28-spec-web-ui-shell-today-growth-areas.md)

Vocabulary: [CONTEXT.md](../../CONTEXT.md) → *Capture surface*.
Governing ADRs: [LVTM-0003](../../docs/adr/0003-areas-are-extensible-seed-data.md),
[LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md).

## Problem Statement

The predecessor's bot is the part of the old system that genuinely works, and
the temptation is to extend it verb by verb: add a command for habits, one for
goals, one for allowances. That path ends with a chat interface that is a worse
version of the web app.

The ticket asked *"what new verbs?"* and the answer turned out to be a
**boundary**, not a list. Underneath it sit three sharp problems:

- ⚠️ **An Entry with no Allowance is worse than no Entry.** `Remaining` is a
  fold, so an unplaced Entry does not queue harmlessly — it makes the gauge
  **silently wrong**.
- **A dropped message used to cost a retyped thought.** Now it costs a wrong
  gauge or a broken streak, so classification failure can no longer be handled
  by shrugging.
- **A real brain-dump is not one thing.** *"gym done, $12 on lunch, call the
  dentist friday"* is a Completion, an Entry and an Item in one message.

## Solution

⚠️ **The bot records what happened; the web UI defines what is tracked**
(LVTM-0009). That single line settles every verb question. Mechanically: one
LLM call per message returns a **mixed list of Operations**, new rows land
immediately with a **Receipt** stating the resulting figure, and anything
naming an existing id waits for a confirming tap.

## User Stories

1. As the single user, I want to text one message and have several things
   recorded, so that a brain-dump is not three separate messages.
2. As the single user, I want the bot to record events rather than configure
   things, so that chat stays fast and setup stays where forms belong.
3. As the single user, I want to check off a habit **by name**, so that I do
   not have to remember its id.
4. As the single user, I want new rows to land immediately, so that capture
   never waits on a confirmation.
5. As the single user, I want anything naming an existing id to need a tap, so
   that a misheard reference cannot silently mutate real data.
6. As the single user, I want every write to reply with the **resulting
   figure**, so that logging $12 answers "how much is left" in the same breath.
7. As the single user, I want to be **asked** which Allowance an ambiguous
   Entry belongs to, so that my gauge is never silently wrong.
8. As the single user, I want the bot never to write an Entry against nothing,
   so that a fold can never miss consumption.
9. As the single user, I want a failed classification held with a Retry, so
   that a bad model response never loses my thought.
10. As the single user, I want held rows called **Unclassified** rather than
    filed as Notes, so that the system does not assert something untrue about
    them.
11. As the single user, I want the classifier to **abstain** rather than guess
    an Area, so that a wrong guess does not bury an item.
12. As the single user, I want a newly added Area to start receiving items with
    no code change, so that extending my taxonomy actually works end to end.
13. As the single user, I want to correct a proposed Area right in the chat, so
    that I fix it where I noticed it.
14. As the single user, I want bulk curation to stay on the web, so that I scan
    a list before overwriting anything.
15. As the single user, I want a bare number to mean an Item, so that `done 4`
    is unambiguous.
16. As the single user, I want `G`, `H`, `A`, `E` prefixes for the rest, so
    that five id spaces do not collide.
17. As the single user, I want `promote 7 habit` to give me a **link** rather
    than create something, so that the schedule a Habit needs is collected on a
    real form.
18. As the single user, I want to log a **Reading** by texting "weighed 182", so
    that measured goals update from my phone.
19. As the single user, I want "$500 into savings" to produce both an Entry and
    a Reading, so that one event that is genuinely two things is recorded as
    two.
20. As the single user, I want to send a video to the bot to add it to my
    motivation library, so that curating happens on the web but adding is
    capture.
21. As the single user, I want `/remaining` to work when Tailscale is off, so
    that the one surface that survives still answers the live question.
22. As the single user, I want the running cost to stay in cents per month, so
    that classification is not a subscription.

## Implementation Decisions

### The boundary

⚠️ **The bot records what happened; the web UI defines what is tracked**
(LVTM-0009). Every verb question resolves against it:

| In chat (recording) | On the web (configuring) |
|---|---|
| Completions, Entries, Readings, Items | Creating a Habit, Goal or Allowance |
| Correcting **one** thing's Area | Bulk sweeps, Area merges, draining `Unsorted` |
| Answering a push the bot itself sent | Editing a bound, schedule or version |
| `/remaining` | The Motivation library's curation |

- **Curating means scanning first, and Telegram is a poor list surface.** That
  is the reason, not a preference.
- ⚠️ **Standing default: streaks, Goals and XP are web-only in Telegram**,
  because every text read duplicates a view the web already renders and the two
  then drift. XP rides **write receipts**; level-ups are announced.

### Operations

- **One LLM call per message returns a list of Operations**, freely mixed.
- **Five kinds:** `Item`, `Entry`, `Completion`, `Reading`, and an **action on
  an existing row**.
- ⚠️ **Operations creating new rows land immediately.** Operations naming an
  existing id **wait for a confirming tap**.
- **Habits are checked off by name**, from the **live list injected into the
  prompt at runtime** — the same trick that lets a new Area receive items.
- ⚠️ **`promote 7 habit` creates nothing.** It replies with a **link** to the
  deep-linked create form; the source Item flips to `Promoted` only when that
  form is submitted (phase 7 owns the form).
- **`Reading` carries `amount + unit + target Goal`.** ⚠️ **The bot never
  decides whether that log sums or levels** — that is a property of the Goal
  (phase 4's call). The extraction job is identical either way, since
  amount-plus-unit is one shared value type.
- ⚠️ **"$500 into savings" produces two operations**, an Entry and a Reading,
  never one derived from the other.

### Receipts

- ⚠️ **Every write receipt states the resulting figure.** Logging $12 answers
  *"how much is left"* in the same breath.
- **It is not a read command** — it is the moment the gauge is most worth
  showing, so it costs nothing to show it. **This is why the bot needs so few
  read commands.**
- ⚠️ **Every *win* rides the receipt of the write that caused it**, rather than
  earning a push of its own (phase 9 depends on this).

### The Entry rule

⚠️ **An Entry always names at least one Allowance, and the bot asks rather than
guessing.**

- One Entry may count **fully** against several Allowances, and several
  Allowances may share a unit — so *"spent $12 on lunch"* can be genuinely
  ambiguous between `Frivolous` and `Takeaways`.
- There is **no `Unsorted` fallback for an Entry**. Unlike an Item, an unplaced
  Entry does not queue — it makes `Remaining` silently wrong.
- **The bot asks.** It never guesses, and never writes an Entry against
  nothing.

### Classification failure

- ⚠️ **A failed classification is held as an `Unclassified` row with a Retry
  button** — never dropped, never filed as a Note.
- **`Unclassified` is its own state and deliberately not an Item**: it is not
  yet known *what* it is, so filing it as a Note would assert something untrue.
- Triggered when the model is unreachable or returns garbage **twice**.
- Surfaced on Today's inbox row and in `/inbox`, ⚠️ **above `Unsorted`** — a
  held row might be an Entry making a gauge under-count, or a Completion whose
  streak breaks at midnight.

### The classifier

- **The prompt is built at runtime** and injects the **live Area list with
  descriptions** (LVTM-0003) plus the live Habit names. This is what lets a
  newly added Area and a newly created Habit work with no code change.
- ⚠️ **It is told it may abstain** rather than guess. What it abstains on
  lands in `Unsorted`.
- ⚠️ **It puts the proposed Area on screen before the write**, which is what
  makes correcting it structurally unavailable to skip.
- **OpenRouter**, at a **mid-tier model default** — approximately **$0.25–1
  per month**. Frontier models were rejected on arithmetic, not capability: one
  would roughly **triple the project's running cost**.
- ⚠️ **Never call the real model in tests.**

### Id prefixes

**A bare number is an Item**; `G`, `H`, `A`, `E` prefix Goal, Habit, Allowance
and Entry — `done 4`, `done H3`, `void E19`, `pause A5`, `extend G2`. Purely a
reference convention over per-table ids; storage is unchanged. ⚠️ Items keep
the bare form partly so the same command means the same thing **in both bots
during cutover**.

### Cutover topology

⚠️ **Two bots on two tokens.** Telegram allows only **one long-poll consumer
per token**, so the old bot cannot keep running on the same one. This makes
rollback *a chat you resume texting* rather than a redeploy — see phase 10.

## Testing Decisions

**What makes a good test here:** it feeds a **fixed operation list** — as if
the classifier had returned it — and asserts what was written and what the
receipt said. The model itself is never called.

Tested at the **operation-list seam**, per the confirmed strategy, in two
halves:

1. **Message → operation list**, with the LLM mocked. Asserts prompt
   construction (live Areas, live Habit names, the abstain instruction), and
   that a garbage or unreachable response after two attempts yields
   `Unclassified`.
2. **Operation list → writes**, with no model involved at all. Asserts the
   domain effect and the receipt text.

- ⚠️ **The mixed-message test:** *"gym done, $12 on lunch, call the dentist
  friday"* yields exactly a Completion, an Entry and an Item — three writes
  from one message.
- ⚠️ **The Entry rule, asserted hardest:** an ambiguous Entry produces a
  **question**, not a write; assert that **no code path can write an Entry with
  zero Allowances**; assert a $12 lunch matching two Allowances hits **both
  fully**.
- **Receipts** — every write kind replies with the resulting figure; a level-up
  rides a receipt rather than a push.
- **Immediate vs confirmed** — a new-row operation lands with no tap; an
  id-naming operation writes **nothing** until confirmed, and a declined
  confirmation writes nothing at all.
- **Habit by name** — a habit created after the process started is checkable by
  name without a restart, proving runtime injection.
- **Promote** — ⚠️ `promote 7 habit` creates **nothing** and the source Item is
  still `Open`; it flips to `Promoted` only on form submit.
- **Reading vs Entry** — "$500 into savings" produces two operations; a
  `Reading` operation carries amount + unit + Goal and asserts nothing about
  sum-vs-level.
- **Unclassified** — held after two failures, retryable, never a Note, never
  dropped, and ordered above `Unsorted`.
- **Abstention** — an unplaceable Item lands in `Unsorted`; a hand-supplied
  `Unsorted` is still rejected.
- **Id prefixes** — each resolves to its own table; an unknown prefix is
  refused rather than guessed.
- ⚠️ **Cost guard** — assert exactly **one** model call per inbound message.

**Prior art:** phase 6's API tests for the write assertions; phases 3–5 domain
fixtures for the resulting figures.

## Validation gate

Phase 9 does not start until all hold:

- [ ] ⚠️ No code path writes an Entry against zero Allowances; ambiguity always
      asks.
- [ ] One message yields a correct mixed operation list.
- [ ] Two classification failures yield `Unclassified` with Retry; nothing is
      ever dropped.
- [ ] New rows land immediately; id-naming operations require a tap.
- [ ] Habits and Areas created at runtime work without a restart.
- [ ] `promote` creates nothing and returns a link.
- [ ] Exactly one model call per message; no test calls the real model.
- [ ] The bot exposes no streak, Goal or XP *view*.

## Out of Scope

- **All three pushes** — phase 9. This phase handles inbound messages and the
  receipts that answer them; nothing here initiates.
- **The create form itself** — phase 7. This phase produces the link.
- **The Motivation library's curation UI** — phase 7. ⚠️ Adding a clip *is*
  capture and belongs here: send it to the bot, and **video needs no id
  prefix** since nothing else here takes video.
- **Running the old bot** — phase 10.
- **Any Google dependency.** Calendar is gone; reintroducing one reopens
  TIQ-0002.

## Further Notes

⚠️ **Backdating needs no mechanism in this phase.** Because nothing derived is
stored, a late Completion or Entry simply changes what the next fold returns —
so *"went to the gym yesterday"* is an ordinary write. This was expected to be
hard and turned out to be free; do not build a catch-up path.

The boundary is the thing to defend under pressure. Every future request of the
form *"can the bot also show me…"* is answered by LVTM-0009 and by the
observation that a text read duplicates a view the web already renders — after
which the two drift, and the chat copy is the one that goes stale.
