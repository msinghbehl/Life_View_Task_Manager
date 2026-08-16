# 08 — Migration & phased cutover plan

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [03-backend-data-architecture](./03-backend-data-architecture.md)

## Question

What are the concrete phases of the cutover from Task_IQ to Life View
Task Manager?

Specifically:
- Phase sequence (e.g. Phase 1: backend + bot ported, running in
  parallel/shadow mode; Phase 2: web UI live for read/management;
  Phase 3: Task_IQ's Sheet retired as source of truth).
- How existing Sheet rows migrate into the new database — one-time
  script, mapping the fixed columns (ID, Timestamp, Type, Title,
  Category, Priority, Due Date, Status, Raw Message, Calendar Event ID)
  to the new schema.
- What "trust threshold" has to be met at each phase before advancing
  (e.g. N days of shadow-mode parity) before Task_IQ is fully retired
  or archived.
