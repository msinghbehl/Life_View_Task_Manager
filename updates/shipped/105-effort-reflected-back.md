# 105 — Effort, reflected back

Status: **shipped**
Asked for by: the user, 2026-09-27

> *"Turn them into a positive signal ... reinforce to my mind that I am
> rewarding my effort not the final result, so that I find joy in doing
> these hard things ... a positive note on how far I have come ... a
> great quote every morning ... end my day with a good reminder that I
> showed up."*

## This was an inverted feature, not a missing one

```
build_checkin   -> None on a quiet day ("zero questions, zero fact lines")
build_last_call -> None unless something is genuinely at risk
```

So every day: **silence meant you did well, a message meant you had
problems.** The system only ever spoke to you about failure, and trained
that association twice a day — exactly the thing the request is trying to
undo.

And the quote was already there: 81 of them, already rotating, already
wired into the morning bubble. It was gated behind having something
wrong, so a perfect morning got no quote.

## LVTM-0031

Both scheduled pushes now send daily.
[LVTM-0031](../../docs/adr/0031-effort-may-justify-the-morning-push.md)
amends LVTM-0015's **content test** while leaving the number three
untouched:

> A generic quote may not justify a push — it is the same for everyone. A
> true, specific, computed fact about your own effort may.

## The rules the lines obey

⚠️ **Counts, never rates.** `satisfied ÷ required` is an outcome and
falls on a hard day. The user also asked for "% completed / stayed on
track" — that figure is real and useful and was deliberately routed to
`Growth`, where you go to review (LVTM-0020), rather than into an 8am
push. A number that drops when life gets hard is the punishment the
whole feature exists to remove.

⚠️ **No denominators.** "Shown up 21 days", never "21 of 22" — one `/`
turns a record into an accusation the first morning after a miss.
Mutation-tested.

⚠️ **Never paired with the miss.** The reflection carries no failure at
all; questions ride their own bubbles below.

⚠️ **No overclaiming.** An early draft read *"Level 12 — your highest
yet"*, which is trivially true of a figure that can never fall
(LVTM-0012): it sounds like news every morning while never once being
any. Now `Level 12 · day 21.`

⚠️ **A lens with no material is skipped.** The comeback lens has nothing
to say to someone who has never missed a day — and this user has missed
none in 21, so it is silent today and activates the first time they slip,
which is the morning it is worth most.

## ⚠️ Consistency is a measure, never a price

LVTM-0030's curve `min(1.01^s, 2)` is used for **display only**; that ADR
stays unimplemented and no XP is scaled by it. So the line says
"Consistency 1.14×", never "your effort is worth" — the second is a claim
about XP and would be false. `test_no_xp_is_actually_scaled_by_it` pins
that the price really is still flat, and says in its own body that it
must be **deleted and the wording revisited** if LVTM-0030 ever ships,
rather than quietly left passing.

Implementing it for real was offered and declined: LVTM-0030 keeps
LVTM-0013's earn/forgone mirror *by construction*, so making consistency
pay more necessarily makes breaking a long streak forgo more — raising
the stakes was not what was asked for.

## What it actually sends

```
=== MORNING ===
  ☀️ Good morning.
  Level 12 · day 21.
  16 things on Sep 22 — your biggest day yet.
  Consistency 1.14× across 17 habits — 23% compounded on
    Weigh in, Boots.dev coding session, Bath.

=== EVENING ===
  🌙 Last call.
  ? "Cook dinner" closes un-met tonight unless you log it now.
  You showed up. 12 things today: Weigh in, Morning brush,
    AI PM learning, Call Mom, Cook dinner, and 7 more.
  That is 273 since Sep 7.
```

On a day with nothing logged the evening still sends and points at the
window rather than the day — *"Quiet one today. You have still shown up
21 days since Sep 7. That does not un-happen."* Going silent would make
silence carry meaning again, which is the defect being fixed.

## Two existing tests changed, deliberately

`test_nothing_at_risk_produces_no_last_call` and
`test_a_level_up_causing_completion_produces_no_push` both asserted
`is None`. The rule the second protects — **a fact never becomes a
question** — is unchanged and is now asserted directly
(`question_bubbles == ()`) rather than via a silence that no longer
holds. The first was renamed to assert the half that survives.

## Proof

```
MUTANT the morning goes silent again    2 failed
MUTANT shown-up gains a denominator     1 failed
full suite                           3307 passed
```
