# 46 — Issue: the same phrase classifies two different ways

Status: wontfix — closed 2026-11-14 (backlog triage): the real-use watch it asked for came back near zero
Severity: low now that it is recoverable — was a silent data loss
Found by: the second and third three-week simulation runs

## What happened

`"read 5 pages before bed"` — the same words, the same fixture, the same
live Habit — logged a completion on two days of the run and returned
**zero operations** on a third.

```
2026-09-07  read 5 pages before bed  ->  ✅ Read a few pages done — streak 1
2026-09-08  read 5 pages             ->  ✅ Read a few pages done — streak 2
2026-09-09  read 5 pages before bed  ->  (no operations)
2026-09-10  read 5 pages             ->  ✅ Read a few pages done — streak 1
2026-09-11  read 5 pages before bed  ->  ✅ Read a few pages done — streak 2
```

Note the streak resetting to 1 on 09-10: the dropped day broke a run of
five.

## Already mitigated, deliberately not "fixed"

The raw text is now **held and recoverable** — the reply is
`👍 Got it — nothing logged for that. If it should have been, reply
/retry N.` So the capture is never lost, only deferred.

That mitigation is the important part and it is structural. What remains
is a *reliability* problem in a probabilistic component, and it should
not be chased with prompt tweaks until there is evidence of how often it
actually happens in real use.

⚠️ Do not "fix" this with a test asserting the model classifies this
phrase. Such a test would be flaky and would be verifying the provider,
not this codebase.

## What to actually do

1. **Watch it in real use for a week.** One drop in eight identical
   captures is a bad rate; it may also be an artefact of running fifty
   messages through one model in quick succession. Real usage is the only
   honest sample.
2. If it persists, the structural answer is a **pre-classifier name
   match**: before the model is called, check whether the message
   contains a live Habit or Allowance name. If it does and the model
   returns zero operations, that disagreement is itself the signal — ask
   rather than accept the empty answer.

That check is cheap, deterministic, and testable without a model, which
is what makes it the right shape if this needs solving.

## Related

The empty-operations path exists because of
[41](../shipped/41-improvement-a-stated-non-event-is-held-as-unclassified.md).
That ticket was right that a stated non-event deserves an answer; this is
the cost of the escape hatch it opened, and the holding behaviour is what
pays for it.

---

# Decision — 2026-09-07: keep the mitigation, do not build the guard

The structural fix proposed above — *"check whether the message contains a
live Habit or Allowance name; if it does and the model returned zero
operations, ask rather than accept"* — **does not work, and would undo
ticket 41.** Tested against the two real messages:

```
"skipped the gym today, too tired"   contains a live Habit name: True
"read 5 pages before bed"            contains a live Habit name: True
```

Both contain one. The guard fires identically on the genuine non-event
and on the lost capture, so it cannot tell them apart — and turning
*"skipped the gym today"* into *"which habit did you mean?"* is precisely
the behaviour
[41](../shipped/41-improvement-a-stated-non-event-is-held-as-unclassified.md)
exists to remove.

What actually separates the two cases is **negation**, and detecting
negation reliably is the same language problem the classifier is already
being asked to solve. A second, cruder attempt at it in `bot_ops/` would
not be more reliable than the first — it would just fail differently, and
deterministically, on a fixed list of words.

## What stands instead

The mitigation shipped in `5e4ea3d`: a zero-operation message is **held
and recoverable**, and the reply says how (`/retry N`). No capture is
lost; at worst one is deferred by a tap. That is a structural guarantee
and does not depend on the model.

## What would change this decision

Real usage, not another simulation. Specifically:

- If the inbox accumulates held non-events faster than it is worth
  clearing, the *acknowledgement wording* is the thing to revisit, not
  the classifier.
- If a real capture is dropped often enough to be annoying, the honest
  next step is a **second classifier attempt on an empty result** — ask
  the same model again, and accept the empty answer only if it repeats.
  That costs one extra call on a rare path, uses no new heuristic, and
  is testable with a stub that returns different answers in sequence.

⚠️ Do not reach for a keyword list of negations. It is the shape of fix
that looks reasonable in a diff and fails on the first sentence nobody
thought of.

---

# Closed — 2026-11-14 (backlog triage)

Step 1 above ("watch it in real use") has its answer. Live `unclassified`
rows by month: 52 in 2026-09, 6 in 2026-10, 1 in 2026-11 (to the 14th). All
59 are resolved (58 sorted by hand, 1 retried). The held-and-recoverable
mitigation is doing its job and the rate is falling, so there is nothing to
build. Reopen only if a month shows the rate climbing again.
