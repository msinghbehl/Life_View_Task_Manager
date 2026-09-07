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
