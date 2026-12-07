# 14 — What "stake" means when ranking the Check-in's three questions

Status: shipped
Assignee: msinghbehl
Type: wayfinder:grilling

Blocked by: [07-notifications-motivational-nudges](./07-notifications-motivational-nudges.md) ✅

## Question

[07](./07-notifications-motivational-nudges.md) D9 caps the
**Check-in** at three answerable questions and ranks them by *"what stands
to lose the most today"* — but never defines the comparison. This ticket
owns that function.

It matters more than its size suggests: the Check-in is the most-read
surface in the product, and this ordering decides what you see every
morning. Everything below rank 3 is behind a `+N more →` link, which is to
say mostly unseen.

### The obvious answer is a trap

Reuse the economy. [LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)
already prices every pre-committed thing you could fail to do, so *forgone
XP* looks like a ready-made stake — same numbers, no new concept,
as-of-date correct.

⚠️ It does not work as stated.
[LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md)
deliberately gives **overdue Goals no XP cost at all**, because structure
already punishes them. Rank on forgone XP and an Overdue Goal scores
**zero** — it would never reach the top three, and would be silently
buried forever behind the `+N more` link. The one question 01 designed to
demand an answer becomes the one you are never asked.

So either stake is *not* forgone XP, or it is forgone XP plus something
that re-floats the structurally-punished cases — and that something needs
a principle, not a fudge factor.

### What has to be ranked against what

The Check-in's questions are not commensurable on their face:

- A **Habit** whose period closes tonight, carrying a 47-day streak and two
  shields.
- A **Habit** backfill from yesterday (already closed — the answer changes
  the record, not the outcome).
- A **Goal** 4 days overdue, 1 extension used. And one 40 days overdue with
  all 3 spent, where only Achieved or Missed remain.
- A **Review** due on an Open-ended Goal — the second missed one flags it
  **Stalled**.

### Open sub-questions

- Is stake a single scalar, or a **tiered** sort (can-still-act-today
  first, then magnitude within the tier)? Note 10 D9's principle argues for
  the tier: a nudge is worth most when it can still change the outcome, and
  a backfill question by definition cannot.
- Does an **aging** Overdue Goal rise or fall? 07 D9 assumed it *fades*, on
  LVTM-0014's logic. But a Goal on its last extension is arguably the
  highest-stake question in the system — the two readings point opposite
  ways and the ticket should pick one deliberately.
- Do **shields** lower a Habit's stake (the streak is protected, so less is
  at risk) or leave it unchanged?
- Is the ordering stable day to day, or may it churn? A list that reorders
  every morning is harder to learn than one that does not.
- Does the **Last Call** use the same function? It carries only the
  at-risk set, so it may need no ranking at all — or the same one.

### Constraints inherited

- **Nothing derived is stored** ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md))
  — the rank is computed at send time, every time, from folds.
- **As-of-the-date lookups** for any rate or weight consulted
  (LVTM-0013) — never as-of-now.
- The **cap is three** and is not up for renegotiation here
  ([LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md)); this ticket
  decides the order, not the size.

## Settled since this ticket was written — [12 — Dashboard, Daily view & heatmap](./12-dashboard-and-heatmap.md)

**Scope narrowed in your favour: 12 deliberately did *not* consume your
ranking, so this function has exactly one caller and can be tuned for it.**

12 faced the same-looking ordering problem — which Overdue Goals sit at the
top of `Today`'s alert zone — and declined to share, on a distinction worth
inheriting:

> **This ticket ranks to *exclude*.** Three slots, six candidates, someone
> loses and is effectively unseen. **12 ranks only to *order*** — 12 D5 made
> the alert zone uncapped, so everything renders regardless.

Ranking-to-exclude is load-bearing; ranking-to-order is a nicety. Paying a
spec-level dependency on an unresolved ticket to order a fully-rendered list
would have blocked 12 on 14 for no benefit. So 12 D6 defined its own —
`slips exhausted first, then days overdue` — using only data that exists.

**You may still diverge, and should say so explicitly if you do.** A push
ranks by *answerability*; a page ranks by *rot*. If your stake function ends
up agreeing with 12 D6, say that too — it is a useful signal that the
comparison is natural rather than invented.

Two smaller consequences:

- ⚠️ **An Overdue Goal losing a Check-in slot is now less costly than 07 D9
  assumed.** 07 stripped the push protection on the assumption that the
  dashboard pin was strong; 12 D5 made it **uncapped**, so a Goal that has
  fallen off the Check-in entirely still occupies the home screen until it is
  resolved, extended or abandoned. That frees you to rank Overdue Goals
  *lower* than 07's prose implies, if the analysis takes you there.
- **A breach is not a Check-in candidate at all.** 12 D4 ran LVTM-0015
  backwards and found that a breach is caused by *your own write*, so 04 D7's
  receipt already announced it in the same second — it is not news, and it
  does not decay. If a breach appears in your candidate set, it arrived from
  somewhere that has not absorbed that.

Finally, one thing 12 found that touches your inputs: ⚠️ **the counterfactual
is only half-versioned** ([15](../shipped/15-versioning-the-counterfactual.md)). Any
stake function reading *what was due* or *what a bound was* is reading a
mutable column today, so an as-of-the-date lookup is not currently possible
for schedules or Allowance amounts. That does not block this ticket — the
Check-in ranks **today**, where current configuration is correct — but do not
build a stake function that reaches backwards until 15 lands.

---

## Resolution — 2026-08-29

**Stake is not a magnitude. It is a tier, ordered by what the answer *does*,
with magnitude breaking ties only inside a tier.**

```
tier 1  REPAIR   the answer fixes a record that is wrong right now
tier 2  PREVENT  the answer stops a state change at a known boundary
tier 3  EXIT     the answer leaves a state that is not getting worse
```

Recorded as [LVTM-0023](../../docs/adr/0023-stake-is-a-tier-not-a-magnitude.md).

### D1 — The candidate set is three question types, and an unlogged Cap is a backfill

Ranking needs contestants. Shipped work had already narrowed the field
without anyone collecting the result:

- [07 D2](./07-notifications-motivational-nudges.md) splits by
  tense — a question about the **present** ("will you go tonight?") is noise
  at 08:00 and belongs to the **Last Call**.
- [CONTEXT.md](../../CONTEXT.md) routes spent Shields, broken streaks, Pace
  and the two queue counts to **fact lines**, not questions.
- [12 D4](./12-dashboard-and-heatmap.md) removed breaches — a breach
  is caused by your own Entry, so 04 D7's receipt announced it.

That leaves **backfill**, **Overdue Goal** and **Review due**.

⚠️ **A fourth was found and folded into the first.** An **unlogged Cap
period closes `met`** — zero consumed is trivially under bound. So a day you
simply forgot to log settles `met`, advances the streak, and **earns XP**
under [LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md).
Nothing asked about it.

It is the same shape as an unlogged Habit period — a closed period whose
record is probably wrong, repairable by a backdated write — so it is a
**backfill**, not a fourth type. The set stays at three and a hole closes.

Note the inverted sign, because it changes the message wording but not the
rank: a Habit backfill **rescues a real loss**, a Cap backfill **revokes a
fake win**. Both are the record being wrong.

---

### D2 — ⚠️ The ticket's own proposed tier was backwards

This ticket proposed `can-still-act-today` first, on the reasoning that a
backfill "changes the record, not the outcome" and so by definition cannot
change anything.

**That is not true in this system.**
[04](./04-telegram-bot-evolution.md) settled that *backdating needs
no mechanism*: because [LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)
stores nothing derived, a late Completion "simply changes what the next fold
returns. No streak repair, no recalculation job, no reopening a closed
period."

So answering *"did you go to the gym yesterday?"* on Tuesday morning
**retroactively makes Monday's period `met`** and a 47-day streak survives.
A backfill is not bookkeeping — it is the only question in the Check-in that
can **undo a loss that has already happened**.

Under the proposed tier it would have sorted to the **bottom** while being
the most valuable question on the page. The tier inverts.

---

### D3 — Repair › Prevent › Exit, each derived rather than asserted

The three candidates are not commensurable on magnitude, which is what makes
a single scalar fail. They differ in **kind**:

| | The answer… | Cost of one more day of silence |
|---|---|---|
| **Backfill** | **repairs** a record that is wrong right now | Every fold reading it stays wrong — streak, Best, heatmap, Level, coaching note |
| **Review** | **prevents** a state change (2nd miss → `Stalled`) | A cliff arrives |
| **Overdue Goal** | **exits** a state | Nothing. `slip_count` does not tick; day 40 ≡ day 4 |

Each rank comes from a decision already shipped:

- **Repair first** because LVTM-0006 stores nothing, so a wrong log is a
  wrong *everything*. This is [12 D4](./12-dashboard-and-heatmap.md)'s
  argument for admitting Unclassified — *"a held Entry means every gauge on
  this very page is under-counting"* — reused unchanged one surface over.
- **Prevent second** is [10 D9](./10-limits-and-allowances.md)'s
  principle verbatim: *the only moment a nudge can still change the outcome.*
- **Exit last** because nothing decays and [12 D5](./12-dashboard-and-heatmap.md)'s
  uncapped alert zone already holds it, permanently, until it is resolved.

Rejected: **forgone XP as a scalar**, for the two reasons this ticket named
plus a third it could not have known — see the ⚠️ finding below. Also
rejected: **a re-float term** to lift structurally-punished cases back into
contention, which is the fudge factor this ticket warned against; tiering
gets the same outcome from a principle.

---

### D4 — Magnitude inside a tier is LVTM-0014's loss, so a Shield zeroes it

The **repair** tier holds the most contestants — every Habit and Cap that
closed last night — so its internal order is the one that actually excludes.

```
magnitude = SHARE × Σ xp_delta  WHERE source_id = <entity>
                                  AND ts BETWEEN streak_start AND now
```

That is [LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md)'s
loss formula unchanged. It introduces **no new number**, is weight-aware, and
has a property nothing else in the economy has: it **sums booked Ledger rows
rather than reading `xp_rates`**, so it is entirely immune to
[15](../shipped/15-versioning-the-counterfactual.md)'s versioning bug.

**This answers the Shield sub-question mechanically.** Shields are
`auto-spent` at close and, like streaks, **folded not stored** — so by the
time the Check-in asks, a shielded miss is already absorbed and the streak
already reads held. LVTM-0014: *"Shield spent → streak held → nothing
destroyed → loss 0."*

So **shields lower stake, all the way to zero.** A 47-day streak with two
shields sorts **below** a four-day streak with none.

That reads wrong for one second and is right on inspection: the shield's
entire purpose is to make the miss not matter, and a Habit with **no shields
left and a long streak** is genuinely the most exposed thing in the system.
The formula says so without being told.

Rejected: pricing the spent shield so it does not zero out. It would need a
shield price no ADR has, invented inside a ticket whose job is to rank rather
than to price.

The other two tiers order themselves:

- **Prevent** — missed-reviews DESC (proximity to `Stalled`), then due date.
- **Exit** — see D5.

---

### D5 — The exit tier reuses 12 D6 verbatim, and the aging question dissolves

`ORDER BY (slip_count >= 3) DESC, days_overdue DESC` — identical to
[12 D6](./12-dashboard-and-heatmap.md).

12 D6 declined to defer to this ticket and defined its own, correctly:
**this ticket ranks to exclude, 12 ranks only to order.** But asked whether
the two functions *agree*, they do — and 12 D6's stated reason is already an
answerability argument, not a rot one: *"out of road before old, which
matches what you can still do about each."* That is the signal this ticket
asked for. The comparison is natural, not invented.

Reusing it buys a property worth more than the novelty: the push and the page
it deep-links to **name the same worst Goal**, so the two can never disagree
in front of you.

**The aging sub-question dissolves rather than being answered.** An Overdue
Goal is pinned to tier 3 whatever its age, so it neither rises nor falls — it
is simply outranked whenever a repair or a prevent exists. 07 D9's *"fades on
its own, with no decay rule written for it"* becomes **structurally true**
instead of a hope.

And the counter-reading — *a Goal on its last extension is the highest-stake
question in the system* — is honoured without breaking the tier: it is the
**top of exit**, which is also exactly where 12 D6 puts it, and 12 D5 holds
it uncapped on `Today` regardless. It is never lost, only never urgent.

---

### D6 — ⚠️ 07 D9's tail link was broken; `/inbox` widens to "awaiting your answer"

07 D9 sends the `+N more →` tail to **`/inbox`**. But
[05 D6](./05-view-grammar-and-widget-kit.md) built `/inbox` to hold
the two **capture** queues — Unclassified and Unsorted. It holds no Overdue
Goals, no un-repaired periods, no due Reviews. **The link lands on a screen
that cannot show any of the three things it links to.**

`Today` is not a substitute. Its alert zone holds Overdue Goals uncapped, but
[LVTM-0018](../../docs/adr/0018-the-window-is-the-mode-switch.md) fixes it at
`window=today` with no range control — so **yesterday's un-repaired period
has no home there**, and that is the candidate type most likely to be
excluded, since four Habits can close in one night.

So `/inbox` widens: **capture queues *and* un-answered Check-in questions.**
This is a generalisation, not a new screen — 05 D6 put `/inbox` outside the
view grammar precisely as *queues that must drain*, and an un-repaired period
is exactly that. It keeps 07 D9's link as written, gives the orphaned backfill
the only home available to it, and amends no shipped prose.

⚠️ It does **not** give `Unsorted` a route, and the standing rule is
untouched: triage still lives at `/inbox` outside the grammar, `/inbox` still
gets no bottom-bar slot (12), and no scope value for `Unsorted` is created.

Note that a backfill needs no screen to be **answered** — *"went to the gym
yesterday"* is a chat message the bot already parses (04). What it needs is
somewhere to be **seen**.

---

### D7 — Dedupe bounds the repair tier; a Goal keys on its target date

Repair-first has a starvation failure: ignore the Check-in for a week and
seven un-repaired periods fill tier 1, so the Overdue Goal and the due Review
are **never asked again** — worse than the burial this ticket set out to
prevent.

**The bound already exists and needs no new mechanism.** LVTM-0015 rate-limits
with `notifications_sent`, keyed `(kind, entity, period_start)`, and says of
it: *"point a repeating fact at it and the fact structurally cannot repeat
within its period — no threshold to tune, no new mechanism."*

| Question | `entity` | `period_start` | Effect |
|---|---|---|---|
| **Backfill** | Habit / Allowance | the closed period | Asked **once, ever**. Unanswered, it stops competing and the tier drains itself |
| **Review** | Goal | the review period | Asked once per review cycle |
| **Overdue Goal** | Goal | its **`target_date`** | Asked **once** on going overdue — and only reappears if **Extended**, because a new target date is a new key |

The Goal row is the interesting one: **an extension is what re-earns the
question.** That is 07 D9's fade made literal, and it is
[LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md)
consistent — structure punishes (permanent `slip_count`, the 3-extension cap,
the uncapped `Today` pin); the notifier does not nag.

**Exclusion is deferral, not deletion.** Only *sent* questions are logged, so
a question that lost the rank-3 cut is fully eligible tomorrow.

Rejected: a **hard backfill window** (stop asking about periods older than N
days). It would bound the burst as well as the repeat, but N is a tuned
threshold, which both LVTM-0015 and 12 D4 refuse on principle. Backdating
itself stays **unbounded** either way — the dedupe governs *asking*, never
*capability*.

---

### D8 — The Last Call needs no second function, and carries up to three

Every Last Call candidate is **prevent** by construction — present-tense,
closing tonight. The tier term is therefore constant and the function
collapses to **pure magnitude**. One function serves both pushes.

**The cap is three, not one.** LVTM-0015 and CONTEXT.md both say the Last
Call carries *"the at-risk question"*, singular, but nothing ever decided
that — and three Habits plus an unreached protein Floor can close un-met on
the same night. 07 D9's reason for the cap — *nine questions is a message
nobody answers* — holds identically at 21:00.

⚠️ **This amends CONTEXT.md** from *"the at-risk question"* to *"at most
three at-risk questions."* The bound does not move; it is stated where it was
previously assumed.

---

## What falls out without being decided

- **The ordering is stable by construction.** The *rule* never moves; the
  list changes only when your situation does, and D7's dedupe stops anything
  re-competing. The ticket's churn worry needs no mechanism.
- **The function is immune to [15](../shipped/15-versioning-the-counterfactual.md)**,
  alone among economy reads — D4 sums Ledger rows rather than looking up
  rates, so the *"do not build a stake function that reaches backwards"*
  warning is satisfied without constraint.
- **No new stored column anywhere.** Tier is derived from type, magnitude
  from the Ledger, dedupe from an existing append-only log
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) holds).

## ⚠️ Found and deliberately not fixed — backdating cannot restore XP

Graduated as [16 — Backdating restores the streak but not the XP](./16-backdating-cannot-restore-xp.md).

Establishing D2 turned up an asymmetry nothing has written down:

- **XP is awarded at period close** into the Ledger (01 D13, 09 — *"award at
  close, or the ledger can record a loss for a period that a shield then
  absorbs"*).
- **Ledger rows are never voidable** (03 D7). *"A correction is a new
  compensating row, **if this ticket decides corrections exist at all**."*
  **09 never decided they do.**
- **Streaks are folded, so backdating re-folds them freely** (04).

So a late Completion **restores the streak but not the XP**: the break loss
stays booked and the day's earn was never written. The streak fold and the
Ledger permanently disagree about the same night.

This is a sibling of [15](../shipped/15-versioning-the-counterfactual.md) — a
correctness gap in shipped 09, not a design question — and it is why forgone
XP fails as a stake metric for a **third** reason beyond the two this ticket
named: by the time the Check-in asks, the backfill candidate's XP is already
spent.

It does **not** block this ticket. D4 ranks by what the *streak* stands to
lose, which is exactly the quantity backdating can still recover.


---

## ⚠️ Settled since — [16 — Backdating restores the streak but not the XP](./16-backdating-cannot-restore-xp.md)

**The ranking is untouched. One stated *reason* for it is not.**

[LVTM-0023](../../docs/adr/0023-stake-is-a-tier-not-a-magnitude.md) noted that
the magnitude is *"alone among economy reads — sums booked **Ledger** rows rather
than `xp_rates`, so it is **immune to 15**."*
[LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md) deleted
the Ledger, so **there are no booked rows** and the formula reads versioned rates
like every other economy figure.

⚠️ **The answer is unchanged** — as-of-the-date lookup returns exactly what the
row held — but the immunity is no longer a reason to prefer this formula and must
not be cited as one.

Two things this ticket found are **repaired rather than merely inherited**:

- D1's **unlogged Cap period that closes `met` and silently pays XP** had a
  deeper defect than the missing question: under 03 D8's non-mutating nightly
  job, **nothing was permitted to write that earn at all**. Folding the economy
  removes both halves.
- D2's insight — that a backfill *"is the only question in the Check-in that can
  undo a loss that has already happened"* — is now true of the **XP** as well as
  the streak, which is what this ticket had to assume was false. Its own closing
  note said stake ranks on the streak *"precisely because the XP quantity cannot
  be trusted here."* It can now.

⚠️ Note the reverse case D1 identified: a **Cap** backfill revokes a fake win
*and* books the break loss. 16 D4 accepted that deliberately — it costs exactly
what logging on the day would have cost, so it prices the breach and not the
lateness.
