# LVTM-0031 — A fact about your own effort may justify a push; a quote still may not

Decided 2026-09-27 in
[105 — effort, reflected back](../../updates/shipped/105-effort-reflected-back.md).
**Amends [LVTM-0015](./0015-a-push-is-a-question.md)'s content test. The
number three is untouched.**

**A push is still a question, and the push kinds are still exactly three.
What changes is what counts as "content" for the two scheduled ones: a
true, specific, computed fact about your own effort may justify sending
them, where a generic quote still may not.**

## The defect this answers

LVTM-0015's content test was applied as "send only when something needs
saying", and everything that needed saying was a problem:

```
build_checkin   -> None on a quiet day ("zero questions, zero fact lines")
build_last_call -> None unless something is genuinely at risk
```

So, every day:

```
silence  =  you did well
a message =  you have problems
```

The system only ever spoke to you about failure, and trained that
association twice a day. The quote — 81 of them, already rotating,
already wired into the morning bubble — was gated behind having something
wrong, so on your best mornings you got no quote either.

That is not a missing feature. It is an inverted one, and no amount of
new content fixes it while the firing condition is "something is wrong".

## Why a quote still cannot justify a push

LVTM-0015 refused this and the refusal stands. A quote is **the same for
everyone**: it carries no information about you, so an interrupt
delivering one spends the scarcest resource in the system on something
you could have got from a poster.

## Why a fact about your own effort can

It fails none of the tests a quote fails:

| | a quote | your effort |
|---|---|---|
| specific to you | no | yes — folded from your own logs |
| available elsewhere | anywhere | only by going and looking |
| true today only | no | yes — it moved because you moved it |

LVTM-0015 already routed facts to "a Check-in line". This amendment says
only that such a line may be the **reason** the line is sent, not merely
a passenger on it.

⚠️ **The push budget does not move.** Three kinds, same two schedules.
The marginal cost is the mornings and evenings that were previously
silent — which are exactly the days the user most wanted to hear
something, and the reason the amendment exists.

## Constraints on what may be said

⚠️ **Counts, never rates.** `satisfied ÷ required` is an outcome and
falls on a hard day. A count of acts cannot. Compliance percentages are
real and useful and belong on `Growth`, where you go to review
(LVTM-0020) — never in a push at 8am.

⚠️ **No denominators.** "Shown up 21 days", never "21 of 22". One `/`
turns a record into an accusation the first morning after a miss.

⚠️ **Never paired with the miss.** The reflection carries no failure at
all. Questions ride their own bubbles below (LVTM-0020's paired shape).
One bubble that both praises and accuses teaches you to brace for the
praise.

⚠️ **No overclaiming.** A daily message that inflates becomes wallpaper
in a fortnight. An early draft read *"Level 12 — your highest yet"*,
which is trivially true of a figure that can never fall (LVTM-0012): it
sounds like news every morning while never once being any.

⚠️ **A lens with no material is skipped, not rendered empty.** The
comeback lens has nothing to say to someone who has never missed a day.

## The consistency multiplier is a measure, not a price

[LVTM-0030](./0030-consistency-re-prices-the-unit.md)'s curve
`min(1.01^s, 2)` is used here for **display only**, and that ADR remains
**unimplemented** — no XP anywhere is scaled by it.

⚠️ So the line must say "consistency", never "your effort is worth". The
second is a claim about XP and would be false. If LVTM-0030 is ever
implemented, `core.economy_price` becomes the one owner of the curve and
`core.effort._CONSISTENCY_STEP` must be deleted rather than left to
drift beside it.

The alternative — implementing it so the compounding is real — was
considered and declined for now, on the ground that LVTM-0030 keeps
LVTM-0013's earn/forgone mirror *by construction*: making consistency pay
more necessarily makes breaking a long streak forgo more, and raising the
stakes was not what was being asked for.
