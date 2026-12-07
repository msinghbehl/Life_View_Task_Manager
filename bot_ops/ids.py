"""Id-prefix resolution (04 D4; CONTEXT.md "Id prefix").

A bare number names an Item; `G`/`H`/`A`/`E` prefix Goal/Habit/Allowance/
Entry, case-insensitively -- `done 4`, `done H3`, `void E19`, `pause A5`,
`extend G2`. Purely a reference convention over per-table ids: storage
is unchanged, and every table keeps its own
`INTEGER PRIMARY KEY AUTOINCREMENT`.

Pure parsing, deliberately: no DB access here at all. Whether the parsed
id actually exists is `bot_ops.execute`'s job, via the relevant `core`
module's own `get_*_or_raise` -- this module only decides *which table*
a reference names, never whether the row is real.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class EntityTable(Enum):
    """The five id spaces a reference can name (CONTEXT.md "Id prefix")."""

    ITEM = "item"
    GOAL = "goal"
    HABIT = "habit"
    ALLOWANCE = "allowance"
    ENTRY = "entry"


_PREFIX_TO_TABLE: dict[str, EntityTable] = {
    "G": EntityTable.GOAL,
    "H": EntityTable.HABIT,
    "A": EntityTable.ALLOWANCE,
    "E": EntityTable.ENTRY,
}

_BARE_NUMBER_RE = re.compile(r"^\d+$")
_PREFIXED_RE = re.compile(r"^([A-Za-z])(\d+)$")


@dataclass(frozen=True)
class EntityRef:
    """Which table a parsed reference names, and its per-table id."""

    table: EntityTable
    id: int


def parse_ref(text: str) -> EntityRef:
    """Parse one id reference. Raises `ValueError` for anything that
    isn't a bare number or a recognised single-letter prefix followed by
    digits -- an unknown prefix is refused outright, never guessed."""
    text = text.strip()
    if not text:
        raise ValueError("empty id reference")

    if _BARE_NUMBER_RE.match(text):
        return EntityRef(EntityTable.ITEM, int(text))

    match = _PREFIXED_RE.match(text)
    if match is None:
        raise ValueError(
            f"{text!r} is not a valid id reference -- expected a bare number "
            "(Item) or G/H/A/E followed by digits"
        )

    prefix, digits = match.group(1).upper(), match.group(2)
    table = _PREFIX_TO_TABLE.get(prefix)
    if table is None:
        raise ValueError(f"unknown id prefix {prefix!r} in {text!r}")
    return EntityRef(table, int(digits))


def table_id(value: object, table: EntityTable) -> int:
    """A numeric id field (`habit_id`, `allowance_ids`, `goal_id`) read
    leniently: `7`, `"7"`, or `"H7"` for a Habit field (ticket 74).

    ⚠️ The prompt lists these ids prefixed, the way the user types them,
    so the model may copy the prefix across. Accepting the RIGHT prefix
    costs nothing; a WRONG one ("A7" in `habit_id`) is refused, because it
    names a different table and guessing which was meant is the bug."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    ref = parse_ref(str(value).lstrip("#"))
    bare_number = ref.table is EntityTable.ITEM
    if ref.table is not table and not bare_number:
        raise ValueError(f"{value!r} is not a {table.value} id")
    return ref.id
