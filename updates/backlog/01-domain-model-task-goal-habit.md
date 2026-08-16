# 01 — Domain model: Task vs. To-do vs. Goal vs. Habit/Streak

Status: ready-for-human
Type: wayfinder:grilling

## Question

What precisely distinguishes a **Task**, a **long-standing To-do**, a
**Goal**, and a **Habit/Streak** in this system?

Specifically:
- Does a Goal have its own entity with a target date and an
  auto-computed "days remaining" counter, or is it a Task with special
  fields?
- What makes something a Habit/Streak — a recurring daily/weekly
  commitment tracked as consecutive completions? How is a streak defined
  to break (miss one day = reset to zero? grace period? do weekly habits
  skip weekends?)?
- How do these relate to Task_IQ's existing `Type` enum (Task/Idea/Note)
  — does it carry forward, get extended, or get replaced?
- Does "long-standing to-do" need to be its own type, or is it just a
  Task without a due date?

This decision is foundational: the Categorization ticket, Backend & Data
Architecture ticket, Web UI & Views ticket, and Telegram Bot Evolution
ticket are all blocked on it.
