# 41 — Improvement: telling the bot you *didn't* do something holds an Unclassified row

Status: needs-triage
Severity: low-medium — common phrasing, harmless outcome, but it trains
the user to stop talking to the bot
Found by: three-week synthetic user simulation

## What happened

```
"skipped the gym today, too tired"
→ ❓ I couldn't make sense of that (held as #1).
   It is never dropped -- reply /retry 1 to try again.
```

This was the **only** unclassified message in 47. Nothing was lost and
the inbox behaved exactly as designed. But the reply is wrong about what
happened: the bot understood the sentence perfectly well; there was
simply no Operation to emit, because *not* doing something writes
nothing.

## Why it is worth addressing

A miss is not an event, so there is genuinely nothing to record — the
period fold will mark the day unmet on its own, from the absence of a
completion. That is correct and must not change.

The problem is the response. The user gets told their message was
incomprehensible and is invited to `/retry` it, which will fail
identically forever. Repeat that a few times and the rational response is
to stop telling the bot anything that is not a clean completion — which
costs the system the honest logging that every fold in it depends on.

## Two candidate shapes

1. **Classify it as an explicit no-op** and acknowledge without writing:
   `Noted — nothing logged for Gym today.` Requires the classifier prompt
   to be able to emit "understood, no operations", distinct from
   "could not parse". ⚠️ Check whether an empty `operations` list already
   means this. Note the simulation never produced a zero-Operation
   classification, so that path is **unobserved**, not proven working —
   but by inspection it appears to reply with nothing at all (below).
2. **Leave the classification alone and fix only the wording** when the
   held text looks like a statement rather than a capture. Cheaper, but
   guessing at "looks like" is exactly the kind of tuned heuristic this
   project avoids.

Option 1 is the honest one, and it closes the zero-Operation silence at
the same time.

## Related, and probably the same fix

By inspection (not observed in the simulation): `bot.py`'s
`_reply_execution_result` loops over receipts, questions and pending
confirmations and sends a message for each — so an `ExecutionResult` with
all three empty sends **nothing**. A user who gets no reply cannot
distinguish that from a bot that crashed, the failure mode this project
has repeatedly treated as its worst.

⚠️ First step is to confirm whether that state is reachable at all: if
the classifier can return zero Operations on a successful parse, it is.
Verify before fixing.
