# 42 — Bug: the bot dates writes from the machine's wall clock, not the Pacific boundary

Status: ready-for-agent
Severity: low today, high the first time either condition is met
Found by: code inspection during the three-week simulation

## Two defects, one root

`bot.py` derives the day with a naive `date.today()`:

- `bot.py:264` — `_handle_message`
- `bot.py:349` — `_handle_callback_query`

## D1 — the boundary is the machine's timezone, not the recorded one

[LVTM-0008](../../docs/adr/0008-period-alignment-follows-reconciliation.md)
fixes period boundaries to `America/Los_Angeles`, "fixed and recorded",
and `core/periods.py:31` holds a `PACIFIC = ZoneInfo(...)` constant for
exactly this. `date.today()` ignores it and returns the host's local
date.

**Latent right now** — the host is on `PDT`, so the two agree today. They
stop agreeing the moment the machine's timezone changes (travel with the
laptop, or a future move to the VPS the stack documents as the real
host, which will almost certainly be UTC). On a UTC host every capture
between 5pm and midnight Pacific is dated to **tomorrow**, silently
breaking streaks and marking heatmap days that had not begun.

⚠️ This makes it a **cutover-blocking** defect for the VPS migration,
even though it is invisible on the Mac.

## D2 — a confirmation tapped after midnight writes to the wrong day

`_handle_callback_query` calls `date.today()` **at tap time**, not at
propose time. A voice note captured at 23:58 and confirmed at 00:01 is
written against the following day.

This is not an exotic edge case here — ticket 33 requires *every*
voice-originated write to wait for a ✅, and late-evening logging
("gym and a bedtime routine", the last thing before bed) is precisely when
it happens. The user taps ✅ believing they are confirming what they just
said; the completion lands on a day they have not lived yet, and the
day they actually did it marks as missed.

**Fix:** capture the date when the `PendingConfirmation` is built and
carry it on the pending record, so the tap confirms the operation *as
proposed*. The operations already carry `completed_on` / `occurred_on`
for this reason; the confirm path should use those rather than re-deriving
`today`.

## Note

`date.today()` is annotated in `bot.py` as "the one legitimate wall-clock
call site for the bot", and that framing is right — the wall clock has to
be read *somewhere*. The defect is that it is read with the wrong
timezone, and read a second time at the wrong moment.

---

# Implementation spec — covers tickets 42 **and** 44

Status: ready-for-agent

⚠️ [44](44-ui-a-not-yet-started-allowance-reports-as-absent.md) is specced
here too. They are unrelated in subject but both small and touch
different files (`bot.py` vs `api_routes/`), so one pass is cheaper than
two with no risk of collision.

## D1 (42) — one Pacific "today", derived in one place

`bot.py:264` and `bot.py:349` both call naive `date.today()`.
`core/periods.py` already holds `PACIFIC = ZoneInfo("America/Los_Angeles")`
because [LVTM-0008](../../docs/adr/0008-period-alignment-follows-reconciliation.md)
fixes every boundary there.

Add to `core/periods.py`:

```python
def today_pacific() -> date
```

and use it at both call sites. **Do not add a second timezone constant**
and do not inline `ZoneInfo` in `bot.py`.

⚠️ Latent today — this host runs `PDT`, so the two agree. It stops being
latent the moment the machine's timezone differs, which the documented
VPS migration makes near-certain (a UTC host dates every capture between
5pm and midnight Pacific to *tomorrow*, breaking streaks and marking
heatmap days that have not begun). Treat it as cutover-blocking.

`bot.py`'s existing comment calling `date.today()` "the one legitimate
wall-clock call site" stays true in spirit — the wall clock must be read
somewhere. Update the comment: it is read once, and in the right zone.

## D2 (42) — a tap confirms the day it was proposed on, not the day it lands

`_handle_callback_query` derives `today` **at tap time**. Ticket 33
requires every voice-originated write to wait for a ✅, and late-evening
capture is exactly when that happens — so a voice note at 23:58 confirmed
at 00:01 is written against a day the user has not lived.

⚠️ Note what is and is not already correct, so the fix is not wider than
it needs to be. `CompletionOperation`/`EntryOperation`/`ReadingOperation`
already carry their own `completed_on`/`occurred_on`, so **their write
dates are already right**; `today` only decides backfill classification
and receipt wording for them. The genuine wrong-date write is
`bot_ops/execute_actions._confirm_done_habit`, which calls
`log_completion(conn, op.ref.id, today, today)` — both dates taken from
the tap.

Fix: carry the proposal's date on `PendingConfirmation`, and have
`_handle_callback_query` pass **that** to `confirm_operation` instead of
re-deriving it. The tap then confirms what was proposed.

⚠️ `PendingConfirmation` is constructed in several builders
(`execute_actions`, `execute_creates`, `execute_voice`, `execute_food`).
Give the new field a **default** so no builder breaks, but make the
builders that have a `today` in scope pass it. A default of `None`
meaning "fall back to today" keeps every existing test valid.

## D3 (44) — a scheduled Allowance is not an absent one

`api_routes/widgets/gauges.py:159` returns
`EMPTY_AND_CORRECT, "No Allowances in this scope yet."` whenever `items`
is empty — including when the Area has several Allowances that simply
have not started.

Verified: on 2026-09-06 the Fitness Area reports "No Allowances in this
scope yet" while holding five, all of which appear on 2026-09-07.

⚠️ **Do not add a fourth `EmptyReason`.** Ticket
[21](../shipped/21-empty-states-and-app-shell.md) settled the empty
states as one small shared component with three reasons; a scheduled
Allowance is still `EMPTY_AND_CORRECT` — nothing is broken and nothing is
a win. Only the **message** is false.

The filter at `gauges.py:114-125` already distinguishes the two exclusion
reasons. When the scope contains live, non-absorbed Allowances that were
excluded *only* by `has_started_by`, say when they begin:

```
5 Allowances start Mon 7 Sep.
```

When the scope genuinely has none, keep the existing wording. Reuse
D4's `%a %-d %b` formatting from
[40](../shipped/40-ux-a-backfill-receipt-never-names-the-day-it-wrote.md)
if convenient; do not invent a second date format.

## Tests — each proven by reintroducing the bug

1. **`today_pacific` is timezone-correct.** Freeze a UTC instant that is
   the *previous* day in Pacific and assert the Pacific date. ⚠️ Must
   fail against a naive `date.today()`.
2. **`bot.py` does not call naive `date.today()`.** Assert by source
   inspection that the module no longer contains a bare `date.today()`.
   A string assertion is legitimate here: the defect *is* which function
   is called.
3. **A confirmation tapped the next day writes the proposed day.** Build
   a `PendingConfirmation` on day N, confirm it with a tap-time of N+1,
   and assert the completion lands on N. ⚠️ Must fail against the current
   code, which uses the tap date.
4. **Existing confirmations still work** when no date is carried
   (the default) — this is what stops the fix breaking every other
   builder.
5. **The gauge names the start date** when Allowances exist but have not
   started, and does **not** claim there are none.
6. **A genuinely empty scope keeps the old wording** — the assertion that
   stops D3 becoming unconditional.

## Out of scope

- `notifier_ops`' own scheduling clock (it takes `today` explicitly).
- Any change to `EmptyReason` (D3).
