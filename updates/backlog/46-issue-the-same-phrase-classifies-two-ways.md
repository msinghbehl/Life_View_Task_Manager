# 46 — Issue: the same phrase classifies two different ways

Status: needs-triage
Severity: low now that it is recoverable — was a silent data loss
Found by: the second and third three-week simulation runs

## What happened

`"read 5 pages before bed"` — the same words, the same fixture, the same
live Habit — logged a completion on two days of the run and returned
**zero operations** on a third.

```
2026-09-07  read 5 pages before bed  ->  ✅ Read 5+ pages done — streak 1
2026-09-08  read 5 pages             ->  ✅ Read 5+ pages done — streak 2
2026-09-09  read 5 pages before bed  ->  (no operations)
2026-09-10  read 5 pages             ->  ✅ Read 5+ pages done — streak 1
2026-09-11  read 5 pages before bed  ->  ✅ Read 5+ pages done — streak 2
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
