# 44 — UI: an Allowance that has not started yet reports as one that does not exist

Status: ready-for-agent
Severity: low — self-resolving, but it is what the app says on the day
before daily use begins
Found by: three-week synthetic user simulation

## What happened

```
GET /widgets/remaining-gauge?area_id=1   (on 2026-09-06)
{"items": [], "empty": {"reason": "empty-and-correct",
                        "message": "No Allowances in this scope yet."}}
```

That Area has **five** live Allowances. All five have their first bound
version effective 2026-09-07, so `has_started_by` correctly excludes them
and the gauge list is correctly empty. Verified it resolves on its own:

```
2026-09-06 -> allowances visible on Today: []
2026-09-07 -> allowances visible on Today: [1 … 13]
```

## Why it is still worth fixing

The filtering is right; the **message is false**. "No Allowances in this
scope yet" states the user has not set anything up, at the exact moment
they have just finished setting thirteen of them up. The natural reading
is that the configuration did not save — which is a bug this project has
already had once, and the reason a false-reassurance message is treated
here as worse than a refusal.

`empty-and-correct` is also the wrong classification for this state.
[21](../shipped/21-empty-states-and-app-shell.md) settled the empty
states as "day one and a two-of-seven-sections page both still read as
designed rather than broken" — a *scheduled to begin* state is neither
the day-one empty nor a failure. It is a fourth thing:

```
"5 Allowances start Monday 7 Sep."
```

## Scope

`api_routes/widgets/gauges.py:114-125` already distinguishes the two
exclusion reasons — `archived_from` (in the past) and `has_started_by`
(in the future). The information needed to say "starts Monday" is
present at the filter; only the empty-state branch collapses them.

Check the same wording on the Area page, which shares the widget.
