# 36 — Bug: one sentence silently rewrites a measured Goal's progress

Status: ready-for-agent
Severity: **critical** — data integrity, and the wrong result looks like success
Found by: three-week synthetic user simulation

## What happened

A single typed message during the simulation:

```
put $500 into savings
```

produced two writes and this reply:

```
✅ Entry #14 500.00 USD → Savings / Savings  0.00 left
📈 Clear the credit card: 500.00 USD (99% to target)
```

The Entry is correct. The **Reading is not**. A deposit into a savings
Allowance was also classified as a Reading against an unrelated
debt-payoff Goal, setting that Goal's current value to $500 — on a Goal
descending from a five-figure starting balance to zero. The Goal now
reads **99% complete**.

Confirmed in the database:

```
id  goal                   amount  occurred_on
3   Clear the credit card   50000  2026-09-18
```

## Why this is the dangerous kind of wrong

- It is **plausible on its face**. `📈 … 99% to target` reads as a win,
  not an error. Nothing about the receipt suggests anything went wrong.
- It **corrupts a fold, not a row**. Per
  [LVTM-0011](../../docs/adr/0011-measured-goals-fold-a-reading-log.md) a
  measured Goal's current value *is* the Reading log, so this one row
  restates the Goal's entire present state — on the Goal block, the Area
  page and the Growth view simultaneously.
- It is **written immediately, with no gate**. Tickets 33 and
  [LVTM-0029](../../docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)
  put a ✅ in front of voice writes and creations. A typed Reading has
  neither, so the model's guess is committed on its own say-so.

## Two independent defects

**D1 — nothing sanity-checks a Reading against its Goal.** A Goal
descending from a five-figure balance to 0 accepted a reading two orders
of magnitude below its start value, in one step, without comment. A
Reading that moves a Goal by an implausible fraction of its total range
in a single message is the strongest available signal that the
classifier mis-targeted it.

**D2 — the classifier had no reason to connect these at all.** The only
link between *"put $500 into savings"* and a loan-payoff Goal is that
both are USD and both are Financial. Unit-and-Area is evidently enough
to target a Reading today; it should not be.

## The decision this needs

Which of three, or a combination:

1. **Gate a Reading behind ✅ when it moves a Goal by more than some
   fraction of its range.** Consistent with LVTM-0029's existing shape —
   propose, don't write. ⚠️ Must not become a tuned threshold nobody can
   justify; the argument has to be stated.
2. **Require an explicit Goal reference** for a Reading whose Goal was
   not named in the message. *"weight 180 lbs"* works because exactly one
   Goal is measured in POUNDS; two USD Goals are ambiguous and should ask.
3. **Refuse a Reading that would move a descending Goal toward its
   target by more than one step**, and ask instead.

Option 2 is likely the smallest correct fix and needs no threshold at
all: the real defect is that an ambiguous target was resolved silently
rather than asked about, which is the same rule
`_execute_entry` already enforces for Entries ("never write an Entry
against zero Allowances — ask instead of guessing", 04 D2). A Reading
deserves the mirror of that rule.

## Regression test it owes

Two USD-measured Goals in one Area, plus a message naming neither. Assert
a **Question**, not a Reading. Prove it by deleting the guard and
watching a Reading appear.
