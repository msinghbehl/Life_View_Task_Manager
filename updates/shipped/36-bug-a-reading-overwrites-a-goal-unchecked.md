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
✅ Entry #14 500.00 USD → Monthly saving / Monthly saving  0.00 left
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

---

# Implementation spec

Status: ready-for-agent

## The root cause, found after the ticket was filed

The ticket guessed the classifier had "no reason to connect these". It is
worse than that: **`bot_ops/classifier_prompt.py` explicitly instructs
this behaviour**, using the exact failing phrase as its example.

```
- reading: ...
  ⚠️ A message like "$500 into savings" is BOTH an entry against a
  spending Allowance AND a reading against a savings Goal -- emit BOTH
  operations, never only one derived from the other.
```

There is no savings Goal. Told to emit one anyway, the model picked the
nearest Goal sharing the unit — a debt payoff — and set it to $500.

The model did what it was told. The prompt is the bug, and the missing
structural guard is what let the prompt's mistake reach the database.

## D1 — the discriminator is unit ambiguity, and it is already decisive

Live data:

```
POUNDS  1 measured Goal      <- "weight 213 lbs" is unambiguous
USD     2 measured Goals     <- "$500 into savings" is NOT
```

That is the whole rule. A Reading may be written unattended **iff the
unit identifies exactly one live measured Goal**. When two or more share
it, the model's pick is a guess and must be corroborated.

⚠️ Do **not** implement a "moved more than X% of the range" threshold.
The ticket floated it; reject it. It is a tuned number with no argument
behind it, it would wrongly block a legitimate large correction, and it
would wrongly *allow* this very bug on a Goal whose range happened to be
small. Ambiguity is the real signal; magnitude is a proxy for it.

## D2 — mirror the Completion pattern, do not invent a new one

`CompletionOperation` already carries `habit_id: int | None` **and**
`habit_name: str`, and the prompt already says: *"If there is no
confident match, return `habit_id`: null and keep the raw name"*.
Readings get the corroborating half of the same shape.

Add to `ReadingOperation`:

```python
goal_name: str = ""     # what the message called the Goal, as said
```

⚠️ **Default it to `""`.** There are 7 existing constructions in
`tests/` and one in `bot_ops/classifier_parse.py`; a required field
breaks all of them, and an empty name never corroborates anything, so the
default fails *closed* (asks) rather than open (writes). That is the
correct direction for a default on a guard.

Add `"goal_name"` to the reading schema in `classifier_prompt.py` and
have `_parse_reading` read it.

## D3 — the guard lives in `_execute_reading`, which now returns a Question

`bot_ops/execute_writes.py::_execute_reading` currently returns `Receipt`
unconditionally. Change it to `Receipt | Question`, exactly like
`_execute_entry` and `_execute_completion` already do.

The rule:

```
live measured Goals sharing this Goal's unit == 1   -> write
otherwise, goal_name corroborates the Goal's name  -> write
otherwise                                          -> Question
```

Name corroboration should be **loose** (case-insensitive substring either
way, or clear token overlap). Loose matching is safe here for the same
reason [34](34-spec-food-table.md) D6 gives: a failed match only produces
a question, never a wrong write. Getting it *wrong* costs one extra tap;
getting the write wrong corrupts a Goal.

The Question must name the candidates — see
[38](../backlog/38-ux-refusals-leak-row-ids-and-name-no-candidates.md),
and do not leak the goal id:

```
❓ Which Goal is this 500.00 USD reading for?
   Candidates: Clear the credit card · Total comp
```

⚠️ Put the guard in `_execute_reading`, **not** in `_parse_reading`. A
raise during parsing fails the whole message, which would discard the
Entry that was correct — the exact loss ticket 34's per-operation
`ValueError` catch was added to prevent.

## D4 — `bot_ops/execute.py` must dispatch it

`_execute_one` currently does
`result.receipts.append(_execute_reading(...))` for the non-voice branch.
Route it through the existing `_dispatch(result, ...)` helper so a
Question lands in `result.questions`. Check the **voice** branch too:
`build_voice_reading_confirmation` must not be able to propose a write
the typed path would have refused.

## D5 — fix the prompt that caused this

Rewrite the reading section of `bot_ops/classifier_prompt.py`:

- Delete the `"$500 into savings"` example. It teaches the model to
  manufacture a Goal that may not exist.
- State the actual rule: emit a Reading **only** when the message
  identifies a specific Goal from the list below — by name, or because
  exactly one Goal uses that unit. If several Goals share the unit and
  none is named, still emit the reading but set `goal_name` to what the
  user actually said, so the executor can ask.
- Keep the genuine insight the old example was reaching for — that one
  message can be both an Entry and a Reading — but express it with an
  example where the Goal is *named*.

## Tests — each proven by reintroducing the bug

1. **The reported bug.** Two live measured USD Goals. A `ReadingOperation`
   naming one, with a `goal_name` that matches neither. Assert a
   **Question** and assert `goal_reading` has **no new row**. ⚠️ Assert
   the row count, not just the return type — the bug is a write.
2. **Unambiguous unit still writes unattended.** One POUNDS Goal, a
   reading with an unrelated `goal_name` ("weight"). Assert it is
   written. This is the test that stops the fix over-blocking, and it
   must fail if the guard is applied unconditionally.
3. **Corroborated name writes to the right Goal.** Two USD Goals,
   `goal_name` matching the second. Assert the row lands on the second.
4. **The Entry survives the Question.** One message producing an Entry
   *and* an ambiguous Reading: assert the Entry is written and the
   Question is returned together.
5. **The prompt no longer teaches it.** Assert the prompt string does not
   contain the savings-Goal instruction. A string assertion on a prompt
   is legitimate here because the prompt *is* the defect.

## Out of scope

- The receipt wording for a successful Reading.
- Confirmation gating for Readings generally (LVTM-0029 is about
  creation; this ticket adds asking, not a ✅ gate).
- Any change to `core/goal_readings.py`. `add_reading` is correct — it
  was handed a Goal it had no way to question.
