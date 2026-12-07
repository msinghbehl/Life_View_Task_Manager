"""The live lists in the classifier's prompt, rendered the way ids are
typed (ticket 74 D5; CONTEXT.md "Id prefix").

⚠️ Every Habit, Allowance and Goal is shown with its prefix -- `H7`,
`A13`, `G2` -- and only an open Task is a bare number. Before this every
list read `id=7`, so "done 7" met exactly one visible 7, Habit 7, and the
model answered `H7`, although `bot_ops.ids` has always said a bare number
is an Item. A bare number in the prompt now names nothing but an Item.
Areas keep `id=`: no command names an Area by number.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from bot_ops.open_tasks import task_lines

if TYPE_CHECKING:
    from bot_ops.classifier_prompt import ClassifierContext

# Said once, above the lists, so the numeric fields keep their shape.
ID_NOTE = (
    "Ids below are written as the user types them: H = Habit, A = Allowance,\n"
    "G = Goal, and a bare number is an open Task. In \"habit_id\",\n"
    "\"allowance_ids\" and \"goal_id\" give the number alone (H7 -> 7)."
)


def render_lists(context: ClassifierContext) -> dict[str, str]:
    """Each list's prompt text, keyed by its placeholder in `build_prompt`."""
    return {
        "area_lines": "\n".join(
            f"- id={a['id']}: {a['label']} — {a['description']}" for a in context.areas
        ),
        "habit_lines": "\n".join(f"- H{h['id']}: {h['name']}" for h in context.habits)
        or "(none yet)",
        "allowance_lines": "\n".join(
            f"- A{a['id']}: {a['name']} ({a['unit']})" for a in context.allowances
        ) or "(none yet)",
        "goal_lines": "\n".join(
            f"- G{g['id']}: {g['name']} ({g['unit']}, {g['measure_kind']})"
            for g in context.measured_goals
        ) or "(none yet)",
        "food_lines": "\n".join(
            f"- {f['name']}" + (f" (also: {f['aliases']})" if f["aliases"] else "")
            for f in context.foods
        ) or "(none yet)",
        "task_lines": task_lines(context.open_tasks),
    }
