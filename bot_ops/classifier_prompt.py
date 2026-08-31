"""Runtime prompt construction (04 D1/D9; LVTM-0003): loading the live
Area/Habit/Allowance/measured-Goal lists fresh from the database, and
formatting them into the classifier's own prompt text. Split out of
`bot_ops.classifier` purely to keep each file under this project's
~300-line convention -- the seam is "building the prompt" vs.
"orchestrating a call and parsing its response", not an ownership
boundary of any kind.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from bot_ops.operations import ActionVerb
from core.areas import list_live_areas
from core.units import Unit


@dataclass(frozen=True)
class ClassifierContext:
    """The live lookups a prompt is built from, and the same lookups
    `bot_ops.classifier_parse` validates a model's ids against -- loaded
    once per `classify_message` call so both halves see one consistent
    snapshot."""

    areas: list[sqlite3.Row]  # excludes Unsorted -- never offered as a choice
    habits: list[sqlite3.Row]
    allowances: list[sqlite3.Row]
    measured_goals: list[sqlite3.Row]


def load_context(conn: sqlite3.Connection) -> ClassifierContext:
    """Read the live Area/Habit/Allowance/measured-Goal lists fresh from
    the database -- called at the top of every `classify_message`, never
    cached across calls, which is the entire mechanism behind "a newly
    added Area/Habit works with no restart" (LVTM-0003, 04 D3)."""
    areas = [row for row in list_live_areas(conn) if not row["is_unsorted"]]
    habits = conn.execute("SELECT id, name FROM habit_live ORDER BY id").fetchall()
    allowances = conn.execute("SELECT id, name, unit FROM allowance_live ORDER BY id").fetchall()
    measured_goals = conn.execute(
        "SELECT id, name, unit, measure_kind FROM goal_live "
        "WHERE measure_kind IS NOT NULL ORDER BY id"
    ).fetchall()
    return ClassifierContext(areas=areas, habits=habits, allowances=allowances, measured_goals=measured_goals)


def build_prompt(context: ClassifierContext, message: str, today: date) -> str:
    """Pure string formatting -- no DB access, so prompt *content* is
    testable independent of prompt *loading* (`load_context`)."""
    area_lines = "\n".join(f"- id={a['id']}: {a['label']} — {a['description']}" for a in context.areas)
    habit_lines = "\n".join(f"- id={h['id']}: {h['name']}" for h in context.habits) or "(none yet)"
    allowance_lines = (
        "\n".join(f"- id={a['id']}: {a['name']} ({a['unit']})" for a in context.allowances) or "(none yet)"
    )
    goal_lines = (
        "\n".join(f"- id={g['id']}: {g['name']} ({g['unit']}, {g['measure_kind']})" for g in context.measured_goals)
        or "(none yet)"
    )

    return f"""You are the capture classifier for a personal task/habit/goal manager.
Today's date is {today.isoformat()}. Resolve every relative date phrase
("friday", "tomorrow") to an absolute ISO-8601 date (YYYY-MM-DD).

A message may contain several distinct things at once -- split it into a
list of Operations, one per distinct thing that happened. Reply with ONLY
a single JSON object of the shape:

{{"operations": [ ... ]}}

Each element has a "type" field, one of "item", "entry", "completion",
"reading", "action":

- item: {{"type": "item", "item_kind": "Task"|"Idea"|"Note", "body": str,
  "area_id": int or null, "due_date": "YYYY-MM-DD" or null}}
  Pick "area_id" from the live Area list below. If you cannot confidently
  place it in any of them, you MAY ABSTAIN by returning "area_id": null --
  never guess, and never invent an id.

- entry: {{"type": "entry", "amount": "12.00" (decimal string, never
  scaled), "unit": one of {[u.value for u in Unit]}, "occurred_on":
  "YYYY-MM-DD", "allowance_ids": [int, ...], "candidate_names": [str, ...],
  "note": str or null}}
  Resolve "allowance_ids" against the live Allowance list below. If the
  message genuinely names several Allowances, include all of them. If you
  cannot confidently resolve to specific existing Allowances, return an
  EMPTY "allowance_ids" list and put the unit-matching Allowance names you
  considered into "candidate_names" instead -- never guess, and an Entry
  must never be written against nothing.

- completion: {{"type": "completion", "habit_id": int or null,
  "habit_name": str, "completed_on": "YYYY-MM-DD"}}
  Match "habit_id" against the live Habit list below by name. If there is
  no confident match, return "habit_id": null and keep the raw name in
  "habit_name" -- never fall through to an Item.

- reading: {{"type": "reading", "goal_id": int, "amount": "182" (decimal
  string), "occurred_on": "YYYY-MM-DD", "note": str or null}}
  "goal_id" must be one of the live Measured Goals below.
  ⚠️ A message like "$500 into savings" is BOTH an entry against a
  spending Allowance AND a reading against a savings Goal -- emit BOTH
  operations, never only one derived from the other.

- action: {{"type": "action", "verb": one of
  {[v.value for v in ActionVerb]}, "ref": a bare number for an Item or a
  G/H/A/E-prefixed id (e.g. "H3", "E19"), "argument": str or null,
  "reason": str or null}}
  Use this only when the message explicitly references an EXISTING id.

Live Areas (never offer "Unsorted" -- abstain with null instead):
{area_lines}

Live Habits:
{habit_lines}

Live Allowances:
{allowance_lines}

Live Measured Goals:
{goal_lines}

Message: {message!r}
"""
