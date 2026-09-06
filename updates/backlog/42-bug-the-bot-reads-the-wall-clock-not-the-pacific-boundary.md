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
("gym and a bowl of salad", the last thing before bed) is precisely when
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
