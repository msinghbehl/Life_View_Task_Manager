"""What a plain PATCH may edit, and what to say when it may not.

Split out of `api_routes/edit.py` to keep both files under the repo's
300-line convention. This module holds no route and touches no database --
it is the field taxonomy of ticket 32 expressed as data, plus the wording
of every refusal.

⚠️ D1: every refusal must name **what to do instead**. "Not editable"
alone is the failure ticket 32 exists to fix, so each message points at the
real verb (Supersede/Correct, `extend_goal`, archive-and-recreate, ...).

⚠️ `_PLAIN_FIELDS` is a **whitelist**, and deliberately so. The bucket maps
below are keyed by kind, so a blacklist let a field belonging to a
different kind match nothing, fall through every check, and reach an
`_edit_*` helper that silently ignores it -- answering `200 {"ok": true}`
for a write that never happened.
"""
from __future__ import annotations


def _validate_bucket_1_refusal(kind: str, field: str) -> str | None:
    """Return the refusal message for a Bucket 1 (versioned) field."""
    refusals: dict[str, dict[str, str]] = {
        "allowance": {
            "bound": "bound is versioned — edit it through POST /allowances/{id}/versions (Supersede, next boundary) or PATCH /allowances/{id}/versions/{version_id} (Correct, in place).",
        },
        "habit": {
            "schedule": "schedule is versioned — edit it through POST /habits/{id}/versions (Supersede, next boundary) or PATCH /habits/{id}/versions/{version_id} (Correct, in place).",
        },
        "task": {
            "due_date": "due_date is versioned — edit it through POST /tasks/{id}/due-dates (Supersede, next boundary) or PATCH /tasks/{id}/due-dates/{version_id} (Correct, in place).",
        },
    }
    return refusals.get(kind, {}).get(field)


def _validate_bucket_2_refusal(kind: str, field: str) -> str | None:
    """Return the refusal message for a Bucket 2 field."""
    refusals: dict[str, dict[str, str]] = {
        "allowance": {
            "direction": "direction is permanent — a Cap's direction defines what satisfied/unsatisfied mean, so there is no continuity to version. Archive this Allowance and create a new one.",
            "period": "period is permanent — a Cap's period defines what a period IS, so there is no continuity to version. Archive this Allowance and create a new one.",
            "unit": "unit is permanent — an Allowance's unit defines what its bound scales, so there is no continuity to version. Archive this Allowance and create a new one.",
        },
        "habit": {
            "schedule_kind": "schedule_kind is permanent — a Habit's schedule kind defines what the schedule IS, so there is no continuity to version. Archive this Habit and create a new one.",
        },
        "goal": {
            "measure_kind": "measure_kind is permanent — a Measured Goal's measure kind defines how readings combine, so there is no continuity to version. Archive this Goal and create a new one.",
            "unit": "unit is permanent — a Measured Goal's unit defines what readings scale, so there is no continuity to version. Archive this Goal and create a new one.",
        },
    }
    return refusals.get(kind, {}).get(field)


def _validate_bucket_3_refusal(kind: str, field: str) -> str | None:
    """Return the refusal message for a Bucket 3 field."""
    refusals: dict[str, dict[str, str]] = {
        "goal": {
            "target_date": "target_date is special — extend a dated Goal with core.goals.extend_goal, which records a reason and increments slip_count (capped at 3). A plain PATCH is a free, unlimited extension that deletes the punishment.",
            "kind": "kind is special — convert an open-ended Goal to dated with core.goals.convert_to_dated. The open-ended → dated transition is the one legal path; you cannot edit kind freely.",
            "achieved_at": "achieved_at is special — close a dated Goal as achieved through POST /goals/{id}/achieved (core.goals.mark_achieved), which is an explicit settlement. This is an event record, not a setting.",
            "missed_at": "missed_at is special — close a dated Goal as missed through POST /goals/{id}/missed (core.goals.mark_missed), which is an explicit settlement. This is an event record, not a setting.",
        },
        "task": {
            "status": "status is special — complete a task with core.items.complete_task or delete it with core.items.delete_item. This is an event record, not a setting.",
        },
        "allowance": {
            "archived_from": "archived_from is special — archive an Allowance through the archive path, which handles the historical record correctly. This is an event record, not a setting.",
        },
    }
    return refusals.get(kind, {}).get(field)


#: Bucket 4 — the ONLY fields a plain PATCH may write, per kind. These
#: mirror what each `_edit_*` helper below actually forwards to `core`;
#: anything absent here is refused rather than silently dropped.
_PLAIN_FIELDS: dict[str, frozenset[str]] = {
    "habit": frozenset({"name", "area_id"}),
    "allowance": frozenset({"name", "area_id"}),
    "goal": frozenset(
        {"name", "area_id", "start_value", "target_value", "review_cadence_days", "countdown"}
    ),
    "task": frozenset({"body", "area_id"}),
}

#: Which kind each non-plain field actually belongs to, so a field sent to
#: the wrong entity is told where it lives instead of a bare "unknown".
_FIELD_OWNERS: dict[str, tuple[str, ...]] = {
    "bound": ("allowance",), "direction": ("allowance",), "period": ("allowance",),
    "archived_from": ("allowance",), "schedule": ("habit",), "schedule_kind": ("habit",),
    "due_date": ("task",), "status": ("task",), "target_date": ("goal",),
    "kind": ("goal",), "achieved_at": ("goal",), "missed_at": ("goal",),
    "measure_kind": ("goal",), "unit": ("allowance", "goal"),
    "name": ("habit", "allowance", "goal"), "body": ("task",),
    "start_value": ("goal",), "target_value": ("goal",), "review_cadence_days": ("goal",),
    "countdown": ("goal",),
}


def _refusal_for(kind: str, field: str) -> str:
    """The message for any field this `kind` may not plainly edit.

    Tries each bucket's own kind-specific wording first, so a genuine
    bucket 1/2/3 refusal keeps naming the real verb (D1: every refusal must
    say what to do instead). Falls back to explaining that the field
    belongs to a different entity — which is a *different* mistake and
    deserves a different sentence.
    """
    for lookup in (
        _validate_bucket_1_refusal,
        _validate_bucket_2_refusal,
        _validate_bucket_3_refusal,
    ):
        message = lookup(kind, field)
        if message is not None:
            return message

    owners = _FIELD_OWNERS.get(field)
    if owners:
        where = " or ".join(f"{_article(owner)} {owner}" for owner in owners)
        return (
            f"{field} is not a field on {_article(kind)} {kind} — it belongs to "
            f"{where}. PATCH that entity instead."
        )
    return (
        f"{field} is not an editable field on {_article(kind)} {kind}. Editable "
        f"here: {', '.join(sorted(_PLAIN_FIELDS[kind]))}."
    )


def _article(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"

