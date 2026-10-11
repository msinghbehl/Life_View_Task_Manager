# Entries

An Entry is a quantity you consumed or contributed, counted against one
or more [Allowances](allowances.md). It is what makes `Remaining` move.

> Read [README.md](README.md) first if you have not.

**Normally you never touch this.** Telling the bot *"$12 on lunch"* or
*"I ate two eggs"* writes Entries for you. This is for fixing things.

```bash
python scripts/entries.py list
python scripts/entries.py list --since 2026-09-07
```

## Log one

```bash
python scripts/entries.py --date 2026-09-09 log \
    --amount 12.00 --unit USD --allowance 6 --note "lunch"
```

```
  logged entry #1: 12.00 USD on 2026-09-09 against Monthly saving
```

`--on YYYY-MM-DD` backdates it. Backfilling is expected and never
penalised — every fold here runs on honest logs, so late logging must
never cost you anything.

One Entry, one amount, one unit — but it may name several Allowances
(`--allowance 3 --allowance 6`) when one act counts against both.

## Three things it refuses, and why

**An Allowance that has not started yet:**

```
  refused: none of [6] have started as of 2026-09-06 -- nothing to log this Entry against
```

There is no bound in force, so the Entry would count toward a limit that
does not exist. ⚠️ This one is not theoretical — before it was guarded,
the Entry committed and *then* the receipt crashed, leaving a phantom row
while the bot showed you nothing at all.

**A negative amount:**

```
  refused: an Entry amount must not be negative (got -500) -- void or correct
  the original Entry instead of logging its opposite
```

A negative Entry manufactures budget out of nothing: a $50 cap with $20
spent plus a `-$30` Entry reads *$60 remaining* — above the bound it was
capping. "Log the opposite" is not one of the two legal ways to move a
closed verdict.

**Zero Allowances.** `Remaining` is a fold over Entries, so an unplaced
Entry would not queue for triage — it would make the gauge silently
wrong. An unplaced *Task* falls back to `Unsorted`; an Entry has no such
fallback, so the bot asks instead of guessing.

## Undo one

```bash
python scripts/entries.py void 1
```

Voided, not deleted. The Entry keeps its row and stops counting, and
everything re-folds — `Remaining`, the Breach verdict, the streak, the
XP and the heatmap all move together, because there is no separate ledger
to fall out of step
([LVTM-0026](../adr/0026-the-economy-is-a-fold-not-a-ledger.md)).

## Void or correct?

- **Void** — it never happened. You logged lunch twice.
- **Correct** — it happened, but differently. It was $14, not $12.

To correct, void the wrong one and log the right one. ⚠️ Never log a
negative Entry to "cancel out" a mistake: the arithmetic looks right and
the history becomes a lie, with two events recorded where one occurred.

## Getting an Allowance id

```bash
python scripts/allowances.py list
```
