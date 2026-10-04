# 113 — The block review

Status: ✅ **SHIPPED 2026-10-03** — `8d31840` `a7907b3`

> The block review: gate, cadence, prose, and the ✅-gated Program diff. ⚠️ The gate ships LIVE and refuses until roughly November — today it reads `not enough data yet: 22 of 28 days of weigh-ins, 0 of 8 sessions`. ⚠️ Exposed a real pre-existing bug in the Growth coaching archive, which picked one globally-newest note across every `period_key`.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **needs-data** — designed 2026-09-27, gated
Resolves the workout half of [70](./70-design-a-fitness-coach-over-food-weight-and-workouts.md)
Depends on: **107, 108, 109, 110, 112** — and on a Set log with real history

The LLM's entire role in this feature: prose at a Block boundary, and a Program
diff behind a ✅ gate. It sets **no numbers**
([LVTM-0033](../../docs/adr/0033-progression-is-a-fold-not-a-coach.md)).

## Cadence

The user asked for *"end of 3 weeks"*. Fire it **at the end of a Block**
instead, which lands at roughly that interval but always at a meaningful
boundary: a block runs conventionally 4–6 weeks, and surveyed lifters
[deload every 5.6 ± 2.3 weeks](https://pubmed.ncbi.nlm.nih.gov/38499934/). A
fixed 3-week timer drifts out of phase with the thing it reviews.

A Block ends when **either**: 6 weeks have elapsed, or 108 reports
`deload_candidate` (more than one Slot stalled). ⚠️ Whichever comes first, and
neither is a tuned threshold dressed as one — both are published practice, cited
above.

## Storage

`coaching_note`, under a **new `period_key` namespace**: `fitness-<block_id>`,
alongside the existing monthly key. No parallel store — that table's
append-on-repair discipline is exactly right here, and its docstring already
states why it is the one stored-because-it-cannot-be-re-derived artifact.

Archived in **`Growth`'s coaching archive**, per the user's choice, which also
settles ticket 70's open question 4: the prose does not split across two
surfaces.

## It is a fact, so it is never pushed

[LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md): a push is a question.
*"Your back volume is 12 sets against chest's 4"* is a fact and cannot be a
fourth push kind, nor a Check-in line's job.

⚠️ The **one** thing that could legitimately be pushed is a *question* the
review wants answered — and it must be ranked by
[LVTM-0023](../../docs/adr/0023-stake-is-a-tier-not-a-magnitude.md)'s tier
(**repair › prevent › exit**), never by forgone XP. Deliberately out of scope
here; design it separately rather than letting an insight drift into a push.

## The Program diff

Rendered in the Program **form**, whole-Program, on one screen, applied only on
an explicit ✅ — [LVTM-0029](../../docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)'s
shape but **not** its exemption. A Program fails 0029's *"can the whole config
be stated in one sentence?"* test outright, so
[LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md) applies in
full: configuration lands in a form, never in a chat turn.

⚠️ **No prompt box, no mid-block model edits, no Telegram conversation.** The
user chose the tightest option. Manual slot swaps and `⊘ not available here`
remain available every day — those are editing, not the LLM.

## What it is told, and the tone boundary

Ticket 70's question 2, answered: **observation, with one mechanical
recommendation it does not author.** The prose may say *"protein averaged 118 g
against a 150 floor while your weight trend flattened"*. It may not say *"eat
200 more calories"* — that is a recommendation about the user's body from a model
that knows nothing about their health. The only number the user acts on comes
from 108's fold, and the prose may explain it but never contradict it.

⚠️ **Feed it [69](./69-design-a-daily-calorie-buffer-for-what-never-gets-logged.md)'s
bias explicitly.** Logged calories are systematically *under* actual intake, so
a coach reasoning *"you ate 1900 and did not lose weight, therefore maintenance
is low"* will recommend cutting food that is already under-eaten — an actively
harmful recommendation, from good data, for a structural reason. Either the
prompt states the figure is a lower bound, or 69 lands first.

## The data gate, which is not yet met

70's gate: **≥ 21 weight readings spanning ≥ 28 days, and ≥ 21 days with
calories logged.** As of 2026-09-27 the live database holds **16 readings over
17 days** (2026-09-11 → 2026-09-27). The Set log holds **nothing**, because 107
has not shipped.

So the gate is now **three** series, and the training one has its own threshold:
**≥ 8 finished Sessions across ≥ 3 weeks**, or double progression has not had
enough data to hold or advance anything and the review has nothing to observe.

⚠️ **Refuse to generate when the gate is unmet, and say which series is short**
— *"not enough data yet: 16 of 21 weigh-ins, 0 of 8 sessions."* 70's own
argument: a coach that says that is trustworthy; one that guesses is not.

## Cost

One OpenRouter call per Block — roughly one a month, against the stated
~$0.25–1/month budget. Negligible, and this is a place a stronger model earns
its cost, the same argument that justified `OPENROUTER_FOOD_MODEL`.

## Tests

1. **The gate refuses, and names every short series with its counts.** Three
   separate shortfalls, three separate messages.
2. **One call per Block, not per read.** Re-reading the archive calls nothing.
3. **The note is append-only per `period_key`, latest wins** — the existing
   `coaching_note` discipline, asserted for the new namespace.
4. **The monthly note and the fitness note coexist** without either key
   shadowing the other.
5. **The diff writes nothing until ✅**, and applies every change on ✅.
6. **The review never writes a Slot directly.** Assert no code path from the
   coach module to `slot` that is not gated.
7. **A Block ends on 6 weeks or on `deload_candidate`**, whichever first, both
   asserted.
8. **The prompt states the calorie figure is a lower bound.** Assert the string
   is present — the cheapest possible guard on the one failure mode that could
   produce harmful advice.
