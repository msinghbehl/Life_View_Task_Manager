# 60 — Bug: the economy priced today as a failure before today was over

Status: shipped 2026-09-08
Severity: **high** — charged XP for days the user had not yet lived
Reported by: the user — *"I completed everything yesterday but it still shows some XP lost"*

## What happened

Growth showed `lost = -18 XP` on the morning of 09-08, for five daily
Habits that were **all completed on 09-07**. Verified: every daily
commitment was met that day. Asked as of 09-07, the same fold returned 0.

The losses were streak breaks dated 09-08 — the day still in progress.

## Cause

`core.economy_fold._fold_everything` sets
`period_fold_horizon = today + timedelta(days=1)`, so a period that
**closes today** is inside the walk and gets judged. Every unmet one was
priced as `FAILED` and charged `streak_break_loss`.

This is [37](37-ux-the-streak-receipt-is-always-one-short.md)'s
open-period problem in the economy, where it costs XP rather than merely
reading oddly.

## D1 — the fix is asymmetric, and that is the point

Losses and forgone events dated today are excluded. **Earns are not.**

- A **met** period's verdict cannot change — you did it — so it earns
  immediately. That is also what makes the receipt's level-up line
  possible at all.
- An **unmet** period is not a failure until midnight. You still might.

⚠️ The horizon itself is unchanged. Moving it to `today` would have
suppressed the losses *and* delayed every earn by a day, silently
breaking the level-up receipt.

## Tests — both directions, mutation-proven

- Pricing today reintroduces the bug (the reported case fails).
- **Never charging makes breaking a streak free**, which would quietly
  delete [LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md)'s
  whole penalty — the second test catches that over-correction.
- A completion today still earns immediately.

⚠️ No test covered this in either direction before; 2893 tests passed
against the broken behaviour.
