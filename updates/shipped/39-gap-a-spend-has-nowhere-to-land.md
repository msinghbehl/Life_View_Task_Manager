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

Eating out has **two** quantities worth capping and they are not
substitutable: *how often* (a habit-formation limit) and *how much*
(a budget limit). One Allowance can express one of them.

Three options:

1. **Add a second Allowance** — `Eating out spend` (cap, week, USD)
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

---

# Resolved — 2026-09-06

**Decision: option 1.** The user chose to keep the occurrence cap and add
a separate weekly dollar cap. No code changed; this was a modelling gap,
not a defect.

Applied to the live database via `scripts/allowances.py`:

```
added #14  Eating out spend (Financial, cap per week) 100.00 USD from 2026-09-07
```

Rehearsed on a `VACUUM INTO` copy first, then applied, with a backup at
`~/LifeView-backups/lifeview-20260906-195351-pre-ticket39.db`.

## Verified end-to-end, not assumed

The open question in the original ticket was whether the classifier would
actually reach **both** Allowances from one message, or merely relocate
the ambiguity. It reaches both:

```
"$40 on dinner out"   -> ✅ 40.00 USD → Eating out spend   (60.00 left)
                         ✅ 1 COUNT   → Eating out     (1 left)
"dinner out tonight"  -> ✅ 1 COUNT   → Eating out     (0 left)
```

A message carrying an amount records the money and the occurrence; one
without records only the occurrence. No question, no refusal.

⚠️ **The $100/week bound is a placeholder**, chosen because two dinners
out is what the occurrence cap allows. Change it with:

```bash
python scripts/allowances.py bound 14 --to <amount>
```

See [docs/manual/allowances.md](../../docs/manual/allowances.md) — note
that a bound change is a **Supersede**, landing at the next period
boundary, so setting it before Monday costs nothing.
