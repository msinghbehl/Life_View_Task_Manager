# 129 — The load you earned opens your next Session

Status: needs-spec (decided by the user 2026-11-07: automatic)
Batch: gym ideas from openGym (128–136)
Blocked by: [128 — a Session cut short still earns a load jump](./128-bug-a-short-session-earns-a-load-jump.md)

## The gap

`core.training.sessions.open_session` freezes `slot.load` onto the new
Session's `prescribed_set`. Only the Block Review's `apply`
(`block_review_diff.apply_program_diff`) ever writes `slot.load`, and a
Block runs 4–6 weeks. So you see `12,12,12 at 135 lb — earned the jump to
145 lb` after one Session, and the next one opens at 135 lb again, for up
to six weeks. openGym pre-fills the target its rule derived.

## Decision (the user, 2026-11-07)

**Automatic.** The next Session opens at the rule's computed load and
reps. Python still computes it, so LVTM-0033 holds. Editing a Slot's load
by hand still wins. The Block Review keeps sets, reps and exercise
changes.

## Questions the spec must answer

- How "editing a Slot by hand wins" is detected without storing a derived
  number. A Slot edited after its last finished Session is a new seed.
  That likely needs an edit instant on the Slot (a migration), or a
  version row.
- What the Block Review diff proposes once loads move on their own.
- What prescription a Session gets when the last Session of that Slot
  was incomplete (128), or voided.
- The ADR amendment to LVTM-0032/0033.
