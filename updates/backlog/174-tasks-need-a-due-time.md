# 174 — A Task can be given a due time and a reminder lead

Status: needs-triage
Found 2026-12-07 by the 173 implementer.

## Why

A `Reminder` push (LVTM-0015) only fires for a Task with `item.due_time`
(`notifier_ops/reminder.py::due_reminder_rows` skips `due_time IS NULL`), and
nothing writes `due_time` except Snooze, which needs a reminder to have fired
first. `reminder_lead_minutes` (migration 0015, "web-UI settable") has no
writer at all. So no Task can ever get a Reminder today.

## Scope (to be specced)

- One core writer for `due_time` + `reminder_lead_minutes` used by the web
  Task form, the bot (if a due time is said in capture), and a Change set line
  (`task_reminder`, dropped from 173 for this reason).
- Decide whether `reminder.py`'s "plain SQL in this module" rule moves to the
  new writer.
