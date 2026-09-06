# 39 — Gap: a dollar amount has nowhere to land when the Allowance counts occurrences

Status: needs-info — this is a modelling decision, not a code defect
Severity: medium, but **worth settling before daily use begins**
Found by: three-week synthetic user simulation

## What happened

```
"$40 on dinner out"
→ ⚠️ Entry unit USD does not match allowance 5's unit COUNT
```

The classifier resolved the message to the right Allowance. That
Allowance is a **weekly cap on the number of times**, not on the amount
spent — so a dollar figure cannot be written against it, and the Entry
is refused.

Nothing is broken. The refusal is correct, and thanks to ticket 34's
per-operation `ValueError` catch it reaches the user as words rather than
silence. But the user has said something completely ordinary and the
system has no way to record it.

## The actual question

Dining out has **two** quantities worth capping and they are not
substitutable: *how often* (a habit-formation limit) and *how much*
(a budget limit). One Allowance can express one of them.

Three options:

1. **Add a second Allowance** — `Dining out $` (cap, week, USD)
   alongside the existing occurrence cap. Both then resolve from one
   message: *"$40 on dinner out"* writes an occurrence **and** an amount.
   ⚠️ Check whether the classifier will target both from one message, or
   whether this produces two Questions instead of two Entries — worth a
   test before committing to it.
2. **Change the existing Allowance's unit to USD.** ⚠️ Not possible as an
   edit — `direction`, `period` and `unit` are permanent; this is
   archive-and-recreate, and the occurrence history does not carry over.
3. **Accept the current model** and phrase spending as an occurrence
   (*"dinner out"*), keeping money out of it entirely.

## Recommendation

Option 1. It costs one new Allowance, changes nothing existing, and the
two caps genuinely measure different things — five $8 lunches and one
$200 dinner should not be the same reading.

The refusal message itself is covered separately by
[38](38-ux-refusals-leak-row-ids-and-name-no-candidates.md); whichever
option is chosen here, that message should say what to do next rather
than only what it would not do.
