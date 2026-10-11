# 76 — Gap: Forgone XP named no cause

Status: **shipped**
Reported by: the user, 2026-09-13, from real use

> *"I woke up and saw 10 in forgone XP, but I have no clue what caused
> this, since I believed that I had done and completed everything."*

## What actually caused the user's 10

```
allowance #4 "Private weekly cap"   cap · week
bound versions:  1 from 2026-09-07,  2 from 2026-09-12
entries:         1 on 2026-09-10,    1 on 2026-09-12
week Sep 6–12, clamped to Sep 7–12 (the system started Sep 7)
blend: (1×5d + 2×1d) / 6 = 7/6 = 1.17
consumed 2 > 1.17  ->  FAILED  ->  10 XP forgone
```

⚠️ **Nothing was forgotten, and nothing was broken.** The cap was raised
1 → 2 *during* the week, and a multi-day period is judged against the
**day-weighted blend** of its bounds, so the new bound never applied in
full — the effective cap for that week was 1.17, not 2. Two were logged.
That is CLAUDE.md's own rule ("a multi-day period is judged against the
day-weighted blend", and "never split the period") working exactly as
designed.

It is also, on the evidence, the single most confusing legitimate outcome
the system can produce: the user raised a limit, stayed within the raised
limit, and was still marked as breaching it. **Correct, and impossible to
work out from a bare integer.**

The timing compounded it — the week ran Sep 6–12, so the period closed
overnight and the figure appeared fully-formed the next morning, attached
to nothing.

## What was missing

`GET /economy/lost-forgone` returned two integers. `LostForgonePanel`
rendered two cards. There was **no breakdown anywhere** — not per entity,
not per day, not per reason. A figure you cannot attribute is one you
cannot act on, and Forgone is the one figure whose entire purpose is to be
acted on.

The data was never missing: `PricedEvent` has carried `entity_kind`,
`entity_id`, `on` and `xp` since the economy was built. The fold summed
them to an `int` and discarded the rest.

## ⚠️ The design decision that matters: one walk, not two

`core.economy_fold.forgone_events` is now public, and `forgone` is
**defined as its sum**:

```python
def forgone(conn, since, until, today) -> int:
    return sum(e.xp for e in forgone_events(conn, since, until, today))
```

A breakdown that re-derived its own event list would be a second
implementation of the same rule, and one that could drift from the
headline it explains — authoritative-looking and wrong. This project has
already been bitten three times by exactly that shape:
[72](./72-bug-a-dollar-entry-was-scaled-twice.md)'s two scaling
conventions, [73](./73-bug-completing-a-task-never-refreshed-the-page.md)'s
invalidation key, [66](./66-bug-the-consistency-heatmap-was-invisible.md)'s
state names. Here it is structurally impossible: the rows and the total
are the same list.

`core.economy_explain` **explains; it never decides.** Every verdict comes
from the fold. What it reconstructs is only context — which period the
event fell in, what was logged, what it was judged against. Nothing is
stored (LVTM-0006); the rows derive on every read, like the figure.

## On "a way to recover"

⚠️ **No repair is performed or offered, deliberately.**
[LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md)
forbids inferring a Correction from a Backfill, and says explicitly that
the size of a change is *not* evidence of which was meant. A "fix this"
button would have to guess, and it would guess on the one axis the ADR
names as inadmissible.

So a row states the facts the verdict was computed from and stops. Reading
*"Logged 2 against a cap of 1.17"* is what lets a human decide which of
three different situations they are in:

| If… | The act is |
|---|---|
| the Entry recorded something that did not happen | void it — the economy is a fold, so the Forgone re-folds away ([LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md)) |
| a completion happened but was never logged | **Backfill** it |
| the period was judged against the wrong bound | **Correct** the bound version |

⚠️ And for this particular 10, the answer is **none of them** — the log is
accurate and the verdict is right. Which is exactly why the panel
explains rather than offers to fix: the most common correct outcome is
"now I understand", not "let me repair that".

## The panel

Forgone expands on demand to one row per (entity, day): name, period, XP,
the arithmetic, and — when a version changed mid-period — the blend note
with its segments (`1 for 5d, 2 for 1d`). Naming the blended number alone
still leaves *"why 1.17?"* unanswered; the segments are the answer.

⚠️ **Fetched only when opened.** The fold walks every Habit, Allowance,
Goal and Task, and `Growth` already pays for that walk three times. The
breakdown is a question the user asks, not part of the page's resting
cost.

⚠️ **Lost gets no equivalent expander** — not an oversight, and not
symmetry withheld for its own sake. A Lost figure is always a streak break
on a named entity the user watched break; a second panel restating that
would be noise. Forgone is the one that points at something that silently
did *not* happen.

⚠️ **No control on a zero.** "What caused this?" over `0 XP` promises an
answer and then shows an empty list.

⚠️ **No `--bad`** on the panel except a genuine load failure. Forgone is a
counterfactual, not a scolding
([LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md):
structure punishes, the economy rewards).

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| Report the **latest** bound instead of the blend | `cap of 2` where `1.17` was required |
| Drop the creation-day clamp | 9 failures |
| Suppress the mid-period note | 2 failures |
| Drift the headline filter (`< until`, `since <`) | the window-edge reconciliation, **both edges** |
| Fetch the detail eagerly | the on-demand test |
| Offer the control on a zero | the zero test |

⚠️ **One of my own tests failed to fail first.** The original
reconciliation test put its event in the middle of the window, so flipping
the headline's filter from `<= until` to `< until` changed neither side
and it passed — a drift guard guarding nothing. Rewritten to pin the
window edge exactly on the event's date, parametrised over both edges, and
asserting the total is non-zero so it cannot be two zeroes agreeing.

- 2956 Python tests pass (19 new), ruff clean, `tsc --noEmit` clean.
- 45/45 e2e across `growth`/`today`/`forms`/`accessibility` (4 new).
- Confirmed live: `GET /economy/forgone-detail` returns the user's real
  row with its blend note.
