# 72 — Bug: a dollar Entry was scaled twice, storing $33 as $3,300

Status: **shipped**
Reported by: the user, 2026-09-12, from real use

> *"I was trying to add $33 to dining out today in the webUI, and when I
> hit enter it saved as 3300 dollars as entry 213. I tried to void it and
> re-enter in the webUI as $33.00 and it still shows up as 3300 in entry
> 214."*

## What was stored

```
entry 213   330000 USD   -> Eating out spend   (voided by the user)
entry 214   330000 USD   -> Eating out spend
```

`330000` is **$3,300.00**. `$33.00` is `3300`
([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)). The
amount was scaled by 100 twice.

⚠️ **Re-typing it as `33.00` reproduced it exactly**, which is the
detail that identifies the bug rather than a typo: `33` and `33.00` both
`parseAmount` to `3300`, and `3300` then scales again to `330000`. Any
spelling of the same money produced the same wrong number, so there was
nothing the user could have typed to get it right.

## Root cause: the API has two amount conventions, and nothing said so

Both halves were individually correct and individually documented. Each
file documented *its own* convention and neither knew about the other:

| Route | Wire value | Server does | Documented in |
|---|---|---|---|
| `POST /entries` | human decimal `"33"` | `Unit.parse` → scales | `api_routes/entries.py` docstring |
| `POST /entities` | human decimal `"33"` | `Unit.parse` → scales | `api_routes/entities.py` |
| `POST /allowances/{id}/versions` | scaled int `"3300"` | `_parse_scaled_int` → no scaling | `_parse_scaled_int` docstring |
| `PATCH …/versions/{id}` | scaled int `"3300"` | `_parse_scaled_int` → no scaling | same |

`SupersedeSheet` and `CorrectSheet` pre-scale with `parseAmount` and hit
the bottom two routes — **correct**. `LogEntrySheet` pre-scaled the same
way and hit the top one — **wrong by exactly 100×**.

⚠️ **TypeScript could not help.** Both conventions are `amount: string`,
so the two are indistinguishable to the compiler and the wrong choice is
silent. This is the same shape as ticket 66's `HeatmapDay.state`, typed
as the UI's `MarkState` while the server sent its own names: a type that
is *satisfied* by the mistake certifies it instead of catching it.

## The fix

`LogEntrySheet` sends the **raw typed text**; `parseAmount` stays as the
client-side *validator* it already was in `handleSubmit`, and is no
longer what goes over the wire. The server was right — it owns the one
implementation of scaling, which is also what makes the bot and the web
UI agree.

The recurrence guard is a table in `gapApi.ts` naming **all four**
payloads and which convention each takes, placed where the client
actually chooses. A future third amount-carrying route has to pick one of
the two and say which, rather than guessing from a neighbour.

## ⚠️ Two separate testing failures found here

**1. The regression test had to read the request body.** The e2e suite
mocks the API with `page.route`, so a mock will happily accept `330000`
and return `{id: 1}` — asserting on the *response* could never fail.
Only the request body carries the bug. The test reads `postData()` and
then applies the server's own rule to it (USD × 100), asserting the cents
that would really be stored — so it fails both for a client that
over-scales and for a contract change that moves the scaling.

Mutation-proven: restoring `String(parseAmount(...))` gives
`Expected: 3300 · Received: 330000`, the user's exact number.

**2. Two existing `LogEntrySheet` e2e tests had been silently broken for
days.** `DEFAULT_GAUGE_ITEM` is `period: 'week'`, and ticket 57's
`CommitmentsByPeriod` opens only the `day` group — so `.gauge-row__add`
was inside a collapsed section and never clickable. Both tests timed out
rather than failing loudly, and the suite had not been run since the
cadence regrouping shipped. Fixed with a `day`-cadence USD fixture.

That is the more uncomfortable finding: **the tests that would have
covered this form were already dead**, and a green Python suite (2928
passing) said nothing about it, because the bug lived entirely on the
client side of a contract.

## Live data

Backed up (`lifeview-20260912-114454-pre-dining-fix.db`), voided 214, and
re-logged $33 as entry 215 (`3300`). `Eating out spend` is a **weekly** cap
and now reads **$54.00 of $100.00** — $21 on the 10th plus this $33.
Entry 213 was already voided by the user.

## Verified

- 2928 Python tests pass, ruff clean, `tsc --noEmit` clean.
- 7/7 `forms.spec.ts` e2e pass, including the two that had been dead.
- Mutation test reproduces `330000` on revert.
