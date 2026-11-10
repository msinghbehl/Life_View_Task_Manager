# 145 — bug: Create habit saves with no weekdays, then blames Telegram

Status: backlog (needs-triage)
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
