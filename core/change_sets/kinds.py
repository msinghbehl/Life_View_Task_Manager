"""Each line kind's payload fields, described for the agent (ticket 168 D5).

Generated from the payload dataclasses in `core.change_sets.lines`, so the
description cannot drift from what `parse_line` accepts. A field whose
parser is not described here raises, rather than being described wrongly.
"""
from __future__ import annotations

import types
from dataclasses import MISSING, Field, fields
from datetime import date
from enum import Enum
from typing import Any, Union, get_args, get_origin, get_type_hints

from core.change_sets import fields as parsers
from core.change_sets.fields import WEIGHTS
from core.change_sets.lines import PAYLOADS, LineKind

_PRIMITIVES: dict[Any, str] = {int: "integer", str: "string", bool: "boolean", date: "date"}


def _without_none(hint: Any) -> Any:
    """`X | None` as `X`; anything else unchanged."""
    if get_origin(hint) in (Union, types.UnionType):
        args = [arg for arg in get_args(hint) if arg is not type(None)]
        if len(args) == 1:
            return args[0]
    return hint


def _describe(spec: Field, hint: Any) -> dict[str, Any]:
    described: dict[str, Any] = {
        "name": spec.name, "required": spec.default is MISSING, "reference": False,
    }
    parse = spec.metadata["parse"]
    hint = _without_none(hint)
    if "refused" in spec.metadata:
        return {**described, "type": "any", "refused": spec.metadata["refused"]}
    if parse is parsers.id_or_ref:
        refers_to = spec.metadata["entity"] or f"the kind named by {spec.metadata['entity_from']!r}"
        return {**described, "type": "integer", "reference": True, "refers_to": refers_to,
                "or": '{"line": N}: the id made by earlier *_create line N'}
    if parse is parsers.weight_word:
        return {**described, "type": "string", "enum": list(WEIGHTS)}
    if isinstance(hint, type) and issubclass(hint, Enum):
        return {**described, "type": "string", "enum": [member.value for member in hint]}
    if parse is parsers.weekday_list:
        return {**described, "type": "array", "items": "integer 0-6, Monday=0"}
    if parse is parsers.integer_list:
        return {**described, "type": "array", "items": "integer"}
    if hint in _PRIMITIVES:
        return {**described, "type": _PRIMITIVES[hint]}
    raise TypeError(f"no description for field {spec.name!r} of type {hint!r}")


def line_kinds() -> dict[str, dict[str, Any]]:
    """`{kind: {"fields": [...]}}` for every `LineKind`."""
    described = {}
    for kind in LineKind:
        cls = PAYLOADS[kind]
        hints = get_type_hints(cls)
        described[kind.value] = {"fields": [_describe(spec, hints[spec.name]) for spec in fields(cls)]}
    return described
