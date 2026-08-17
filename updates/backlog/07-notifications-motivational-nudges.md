# 07 — Notifications & motivational-nudge evolution

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅

## Question

What does the evolved notification system look like, beyond Task_IQ's
Digest + pre-appointment Reminders? The user mentioned wanting quotes or
short motivational videos sent to jog them into action.

Specifically:
- What triggers a nudge — a streak at risk of breaking, a goal's
  countdown crossing a threshold, a stale high-priority task, something
  else?
- Where does the motivational content come from — a curated set,
  LLM-generated, pulled from an external API?
- Does this reopen Task_IQ's ADR-0003 (explicitly rejected LLM-decided
  notification timing, to avoid notification fatigue)? If so, what
  replaces that reasoning now that streaks/goals create a stronger case
  for timely, personalized nudges?
