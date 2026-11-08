"""A message that is only a verb and an id never reaches the model
(ticket 74 D5).

`done 7`, `done H3`, `void E19`, `pause A5 2026-11-07`: an exact
reference leaves the model nothing to work out, only a chance to remap
it. "done 7" became Habit 7 that way. Parsed here with
`bot_ops.ids.parse_ref`, the one statement of the id grammar, into the
same `ActionOperation` the model would have produced, so it waits for
the same ✅.

Deliberately narrow. A verb whose argument is not a date (`promote 4
Habit`, `extend G2 … because …`) and any natural-language argument
(`pause A5 friday`) still go to the model, which resolves them.
"""
from __future__ import annotations

import re
from datetime import date

from bot_ops.ids import parse_ref
from bot_ops.operations import ActionOperation, ActionVerb

_VERBS = (ActionVerb.DONE, ActionVerb.VOID, ActionVerb.DELETE, ActionVerb.PAUSE)
_EXACT = re.compile(
    r"^\s*(?P<verb>" + "|".join(v.value for v in _VERBS) + r")\s+#?(?P<ref>[A-Za-z]?\d+)"
    r"(?:\s+(?P<day>\d{4}-\d{2}-\d{2}))?\s*$",
    re.IGNORECASE,
)


def parse_exact_ref(message: str) -> ActionOperation | None:
    """The operation `message` names exactly, or `None` to classify it."""
    match = _EXACT.match(message)
    if match is None:
        return None
    verb = ActionVerb(match["verb"].lower())
    day = match["day"]
    if day is not None:
        if verb is not ActionVerb.PAUSE:
            return None
        try:
            date.fromisoformat(day)
        except ValueError:
            return None
    try:
        ref = parse_ref(match["ref"])
    except ValueError:
        return None
    return ActionOperation(verb=verb, ref=ref, argument=day)
