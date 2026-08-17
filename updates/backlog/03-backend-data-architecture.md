# 03 — Backend & data architecture

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅, [10-limits-and-allowances](./10-limits-and-allowances.md)

## Question

What does the new backend look like?

Specifically:
- Database choice (e.g. SQLite vs. Postgres) and hosting (same Mac as
  Task_IQ, a small cloud VM, a managed service) — given this stays
  single personal use, don't over-provision.
- API shape that both the Telegram bot and the web frontend talk to.
- Auth model for the web app — even single-user apps typically want a
  login gate if reachable outside localhost.
- Whether/how it preserves Task_IQ's ADR-0004 guarantees (soft-delete
  only, stable non-reused IDs) in the new schema.

Depends on the Domain Model ticket resolving what entities actually need
to be stored. Telegram Bot Evolution and Migration & Phased Cutover Plan
are both blocked on this one.
