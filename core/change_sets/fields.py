"""How a Change set payload field parses (ticket 166 D2): each field names
its parser in `metadata`, so a field's type is stated once."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Any

WEIGHTS: Mapping[str, int] = {"light": 1, "standard": 2, "heavy": 3}


@dataclass(frozen=True)
class LineRef:
    """`{"line": N}`: the id line N created."""

    line: int


Id = int | LineRef


def integer(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"expected an integer, got {value!r}")
    return value


def text(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError(f"expected text, got {value!r}")
    return value


def boolean(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"expected true or false, got {value!r}")
    return value


def iso_date(value: Any) -> date:
    return date.fromisoformat(text(value))


def weekday_list(value: Any) -> tuple[int, ...]:
    if not isinstance(value, list):
        raise ValueError(f"expected a list of weekdays 0-6, got {value!r}")
    return tuple(integer(v) for v in value)


def integer_list(value: Any) -> tuple[int, ...]:
    if not isinstance(value, list):
        raise ValueError(f"expected a list of integers, got {value!r}")
    return tuple(integer(v) for v in value)


def weight_word(value: Any) -> int:
    if value not in WEIGHTS:
        raise ValueError(f"expected one of {sorted(WEIGHTS)}, got {value!r}")
    return WEIGHTS[value]


def one_of(enum: type[Enum]) -> Callable[[Any], Enum]:
    def parse(value: Any) -> Enum:
        try:
            return enum(value)
        except ValueError:
            allowed = ", ".join(repr(m.value) for m in enum)
            raise ValueError(f"expected one of {allowed}, got {value!r}") from None
    return parse


def id_or_ref(value: Any) -> Id:
    if isinstance(value, dict):
        if set(value) != {"line"}:
            raise ValueError(f'a reference is {{"line": N}}, got {value!r}')
        return LineRef(integer(value["line"]))
    return integer(value)


def required(parse: Callable[[Any], Any], **meta: str) -> Any:
    return field(metadata={"parse": parse, **meta})


def optional(parse: Callable[[Any], Any]) -> Any:
    return field(default=None, metadata={"parse": parse})


def ref(*, entity: str = "", entity_from: str = "") -> Any:
    """An id field: `entity` names what it must point at, or `entity_from`
    names the sibling field whose enum value does."""
    return required(id_or_ref, entity=entity, entity_from=entity_from)


def optional_ref(*, entity: str) -> Any:
    """An optional id field that may also be a `{"line": N}` reference."""
    return field(default=None, metadata={"parse": id_or_ref, "entity": entity, "entity_from": ""})


def refused(why: str) -> Any:
    """A field declared only so its refusal can speak: any value, of any type,
    is refused with `why` (CLAUDE.md: a refused field is typed `Any`)."""
    def parse(value: Any) -> Any:
        raise ValueError(why)
    return field(default=None, metadata={"parse": parse, "refused": why})
