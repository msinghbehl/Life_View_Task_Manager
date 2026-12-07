# 45 — Bug: a named weekday in a backfill resolves a day late

Status: needs-triage
Severity: medium — no data corruption, but the backfill silently does not happen
Found by: the second three-week simulation (verification run for tickets 35–44)

## What happened

On Thursday 2026-09-17:

```
"I forgot, I went to the gym on Tuesday too"
→ ⚠️ "Gym" already has a live completion on 2026-09-16
```

Tuesday was **2026-09-15**. The classifier resolved it to **09-16**, a
Wednesday, which already had a completion — so the refusal is correct and
the message is now readable (ticket 38), but the backfill the user
actually asked for never landed.

```
2026-09-15  Tuesday     <- what "Tuesday" meant
2026-09-16  Wednesday   <- what the classifier chose
2026-09-17  Thursday    <- the day the message was sent
```

## Why it matters more than a one-day slip

A backfill is the one operation whose target date is *inferred from
prose* rather than taken from the clock, so it is the one place a date
error is invisible. Here it happened to collide with an existing
completion and surface as a refusal. Had 09-16 been empty, it would have
written a completion on the wrong day, quietly: the streak would move,
the heatmap would mark the wrong cell, and the receipt — even after
ticket 40 makes it name the date — says a date the user has no strong
reason to double-check.

⚠️ Note this is *why* ticket 40 exists. The receipt now names the day it
wrote, which is what makes this catchable at all.

## Where it lives

`bot_ops/classifier_prompt.py` already instructs: *"Resolve every
relative date phrase ('friday', 'tomorrow') to an absolute ISO-8601 date
(YYYY-MM-DD)"* and supplies today's date. It does **not** supply today's
**weekday name**, so the model has to derive "what day of the week is
2026-09-17" unaided — arithmetic that language models are unreliable at,
and which nothing in the prompt makes checkable.

## Suggested fix, and the thing to be careful about

Give the model the weekday explicitly rather than asking it to compute
one: `Today is Thursday 2026-09-17.` Better still, list the last seven
days by name and date, so resolving "Tuesday" becomes a lookup instead of
a calculation.

⚠️ This is a prompt change, so it is **best-effort and must not be given
a test that asserts model output** — that would be flaky and would test
the model rather than the code. What *can* be tested is that the prompt
contains the weekday table and that the dates in it are correct for a
given `today`.

If it recurs after that, the structural answer is to resolve weekday
names in `bot_ops/classifier_parse.py` from the operation's own text
rather than trusting the model's arithmetic — but do not build that until
the cheap fix has been tried.

---

# Implementation spec

Status: ready-for-agent

## D1 — replace the arithmetic with a lookup

The prompt supplies `Today's date is 2026-09-17.` and asks the model to
*"resolve every relative date phrase"*. Deriving "which date was Tuesday"
from that requires day-of-week arithmetic, which is exactly the kind of
computation a language model does unreliably and which nothing in the
prompt makes checkable.

Give it a table instead, so resolving a weekday name is a **lookup**:

```
Today is Thursday 2026-09-17. Recent and upcoming days, for resolving
weekday names -- look the day up here, do not calculate it:
  2026-09-10 = Thursday (7 days ago)
  ...
  2026-09-15 = Tuesday (2 days ago)
  2026-09-16 = Wednesday (yesterday)
  2026-09-17 = Thursday (today)
  2026-09-18 = Friday (tomorrow)
  ...
```

Span the previous 7 days through the next 7. Backward covers backfills
("I went on Tuesday"); forward covers a Task due date ("due Friday"),
which the existing prompt already invites with its `"friday"` example.

⚠️ **A bare weekday name in the past tense means the most recent one.**
"I went to the gym on Tuesday", said on a Thursday, means 2 days ago, not
5 days ahead. State that, because the table alone is ambiguous when a
name appears twice in it.

## D2 — what is, and is not, testable here

⚠️ **Do not write a test that asserts the model resolves a date
correctly.** It would be flaky and would be verifying the provider rather
than this codebase — the same rule ticket 43 D4 established.

What *is* deterministic, and must be tested:

1. Every date in the generated table is correct for the given `today`,
   and its weekday name matches that date.
2. The table spans exactly the intended range and includes `today`,
   labelled as today.
3. The relative labels are right: `yesterday`, `tomorrow`, `N days ago`,
   `in N days`.
4. It is built from the `today` argument, never from the wall clock — so
   `build_prompt` stays a pure function of its inputs, which is what
   makes it testable at all (its own docstring says so).

Test 4 is the one that catches a lazy implementation calling
`date.today()` inside the helper. It is also ticket 42's lesson: the
whole file must not depend on when it happens to run.

## Out of scope

- Resolving weekday names in `bot_ops/classifier_parse.py` instead of
  trusting the model. That is the structural fallback the ticket names,
  and it should not be built until this cheap fix has been given a chance
  in real use.
- Prompt length. The table is ~15 short lines on a prompt that already
  carries every Habit, Allowance, Area and Goal; the classification call
  is already the only per-message model use (04 D9).

---

# Verified against the live model — 2026-09-07

The deterministic tests cover the table; this is the end-to-end check
they deliberately cannot make. Asked as if today were Thursday
2026-09-17:

```
"I forgot, I went to the gym on Tuesday too"  -> 2026-09-15   (was 09-16)
"went to the gym yesterday"                   -> 2026-09-16
"gym last Friday"                             -> 2026-09-11
```

⚠️ This is evidence, **not a test**. It is one sample from a
probabilistic component and must not be turned into an assertion — the
prompt makes the right answer a lookup rather than a calculation, which
is the most this layer can guarantee. If a wrong date is ever seen again,
the structural fallback named above (resolving weekday names in
`bot_ops/classifier_parse.py`) is the next step, and only then.
