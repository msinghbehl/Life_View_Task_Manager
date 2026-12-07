"""References between the lines of one Change set (ticket 166 D3): an id
field written `{"line": N}` means the id line N's `*_create` makes."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import fields
from typing import Any

from core.change_sets.fields import LineRef
from core.change_sets.lines import CREATES, ParsedLine


def references(payload: Any) -> Iterable[tuple[str, LineRef, str]]:
    """Each `(field, ref, entity it must name)` in a payload."""
    for spec in fields(payload):
        value = getattr(payload, spec.name)
        if isinstance(value, LineRef):
            entity = spec.metadata["entity"] or getattr(payload, spec.metadata["entity_from"]).value
            yield spec.name, value, entity


def reference_problem(lines: Iterable[ParsedLine]) -> tuple[int, str] | None:
    """The first line whose reference is not to an earlier `*_create` line
    making the entity the field needs, as `(position, message)`."""
    kinds = {}
    for line in lines:
        for name, ref, entity in references(line.payload):
            target = kinds.get(ref.line)
            if ref.line >= line.position or CREATES.get(target) != entity:
                return line.position, (
                    f"field {name!r}: line {ref.line} is not an earlier {entity}_create line"
                )
        kinds[line.position] = line.kind
    return None
