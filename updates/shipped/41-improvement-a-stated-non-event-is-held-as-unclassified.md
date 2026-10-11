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

---

# Implementation spec — covers tickets 41 **and** 43

Status: ready-for-agent

⚠️ [43](43-ux-one-meal-produces-four-receipts.md) is specced here too:
both change how one message turns into replies, and 41 D1 is the reason
43 D1 is safe to do at all.

## D1 (41) — a classified message must always answer. **This is the bug.**

Confirmed reachable, not theoretical:

```python
handle_inbound_text(conn, "skipped the gym today", today, lambda p: '{"operations": []}')
→ unclassified_id: None
  receipts: 0  questions: 0  pending: 0
```

`bot.py::_reply_execution_result` loops over exactly those three lists, so
an empty result sends **nothing at all**. From the user's chair that is
indistinguishable from a crashed bot — the failure mode this project has
repeatedly treated as its worst, and the reason `execute.py` catches
`ValueError` per-operation in the first place.

Fix in `_reply_execution_result`: when all three lists are empty, send an
acknowledgement. Wording should make clear the message was understood and
that nothing was recorded, because for a stated non-event *nothing to
record is the correct outcome* — a miss is the absence of a completion,
and the period fold derives it without help.

```
👍 Got it — nothing to log for that.
```

⚠️ Do **not** fix this by making zero operations an `Unclassified` row.
That would put correctly-understood messages in the inbox and give the
user a `/retry` that can only ever fail again.

## D2 (41) — teach the classifier that "I didn't" is a valid, empty answer

In the simulation the message did not classify to zero operations — it
failed classification twice and was held as `Unclassified #1`, with a
reply saying it could not be made sense of and inviting a `/retry` that
will fail identically forever.

Add to `bot_ops/classifier_prompt.py`: a message that reports something
**not** done, declines, or otherwise carries no event to record is valid
and must return `{"operations": []}`. Give one example
("skipped the gym today"). Make clear this is different from a message
that cannot be understood.

⚠️ D1 is what makes this safe. Without it, teaching the model to emit
zero operations more often would produce *more* silence, not less.

## D3 (43) — one receipt per food, using the helper that already exists

`bot_ops.execute_food_writes.combine_food_receipts` already exists and
already does this. Its docstring says the immediate typed path
deliberately does not use it, "so each Entry still gets its own Telegram
message, same as every other multi-Entry capture."

Change that. The asymmetry is arbitrary from the user's side: the same
meal answers in one message by voice and in two by typing, for a reason
that only makes sense from inside the code. Four messages for "two eggs
and a banana" is the observed result.

Apply `combine_food_receipts` to the typed known-food path in
`bot_ops/execute_food.py` so one `FoodOperation` yields one `Receipt`.

⚠️ **Still two Entries in the database.** [34](../shipped/34-spec-food-table.md)
D2 governs the writes; this is presentation only. Assert the row count is
unchanged.

Full per-*meal* grouping (one receipt across several FoodOperations) is
**out of scope** — it would have to merge across operations in
`execute_operations` and would lose each `Receipt`'s `entity_table`/
`entity_id`, which the confirm path and linking depend on. Two messages
for a two-food breakfast is a large improvement on four; note the
remainder in the ticket rather than half-doing it.

## D4 (43) — the coffee inconsistency: prompt nudge only, no test

`"2 coffees today"` logged an Entry against the Caffeine cap; `"3 coffees,
bad day"` did that *and* proposed adding coffee to the food table at 2
calories. Same substance, different handling.

Add a line to the prompt: do not emit a `food` operation for something
already counted by a COUNT Allowance of the same name in the same
message.

⚠️ **Be honest that this is best-effort.** It is a nudge to a
probabilistic classifier, not a guarantee, and it must not be given a
test that asserts model behaviour — such a test would be flaky and would
be "verifying" the model rather than the code. Say so in the ticket. If
it recurs in use, the structural answer is a rule in
`bot_ops/execute_food.py`, not a stronger prompt.

## Tests — each proven by reintroducing the bug

1. **Zero operations gets a reply.** Spy on `TelegramClient.send_message`
   via `bot.py::_handle_message` with a stubbed model returning
   `{"operations": []}`; assert exactly one message is sent. ⚠️ Test
   through `bot.py`'s wiring, not by calling `_reply_execution_result`
   directly — ticket 33's lesson was that a test which hands the flag in
   by hand proves nothing about the wiring.
2. **A normal result is unaffected** — a message producing one receipt
   still sends exactly one message, not two.
3. **Zero operations does not create an `Unclassified` row.**
4. **The prompt admits the empty answer** (D2) — string assertion on the
   prompt, legitimate because the prompt is the artefact being changed.
5. **One food, one receipt** (D3), and **two Entries still written** —
   both assertions, one fixture. The second is what stops the fix
   quietly becoming "write less".
6. **A food with only one unit** (calories, no protein Allowance) still
   returns exactly one receipt and does not regress to zero.

## Out of scope

- Per-meal grouping across FoodOperations (D3).
- Any test asserting classifier behaviour for D4.
