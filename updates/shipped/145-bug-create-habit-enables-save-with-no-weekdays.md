# 145 — bug: Create habit saves with no weekdays, then blames Telegram

Status: shipped on branch `create-habit-weekdays`, 2026-11-11
Found by: ticket 142's maintain-verification-skill pass, 2026-11-09 (source reading, then the create-habit journey).

`/create` enables **Create habit** when a weekly Habit has no weekdays picked.
The server refuses it (400), and the alert says "try again from Telegram
shortly". That is the wrong advice for an in-app save, and the button should
never have been enabled.

Expected: Save stays disabled until the schedule is valid, and any refusal
names the field that is wrong.

Other observations from the same pass, not yet tickets:
- Today's Gym row shows `Train →` on a day the Gym Habit is not due. It may
  be intended; decide before changing.
- `web/tests/e2e/growth-monthly.spec.ts:34` is flaky on Firefox (1 in 10 on a
  clean HEAD, 2026-11-09): a sub-pixel `toBeCloseTo(…, 0)` off by 0.65px.

## Fixed (2026-11-11)

- `createFormValidity.missingField` names the first field the server would
  refuse (no weekday picked, times per week outside 1–7, an Allowance with no
  amount). Save stays disabled, and the reason shows under it.
- `saveErrorText` shows the server's own `detail` ("Couldn't save: …"),
  never "try again from Telegram".
- Proof: 4 new or tightened specs in `web/tests/e2e/forms.spec.ts`, red
  first. Mutants caught: dropping the gate fails 3; the Telegram copy fails 1.
  The real-server `create-habit` journey passes. 6 form baselines were
  updated for the new hint line. check.sh: 4211 passed.
- **Train link on a non-due day: kept.** A Session can be trained any day
  (the ring advances on use, not on the calendar), so the link is the way in,
  not a claim that today is due. Revisit inside 147 if it should read
  differently on rest days.
- The Firefox flake in `growth-monthly.spec.ts:34` is still open; it is
  unrelated to this ticket.
