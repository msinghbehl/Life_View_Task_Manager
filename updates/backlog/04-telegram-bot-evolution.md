# 04 — Telegram bot evolution

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅, [03-backend-data-architecture](./03-backend-data-architecture.md)

## Question

How does the Telegram bot change?

Specifically:
- New capture verbs needed for goals/habits (e.g. checking off a habit
  for today, logging progress toward a goal) beyond the existing
  lifecycle commands (`done`/`promote`/`delete`).
- Whether the classifier needs new logic to recognize goal/habit intents
  versus task/idea/note.
- Switching `store.py`'s writes from the Google Sheet to the new
  backend's API — is this a rewrite of `store.py`, or a new adapter
  behind the same interface Task_IQ already uses?
