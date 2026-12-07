"""A Change set line: its kind, its typed payload, and the parse that is the
boundary between the agent's JSON and everything else (ticket 166 D2/D3).

Each kind's payload is a frozen dataclass whose fields carry their own
parser in `metadata`, so one loop parses every kind and a field's type is
stated once. An id field may be a `LineRef` to an earlier `*_create` line.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import MISSING, dataclass, field, fields
from datetime import date
from enum import Enum, StrEnum
from typing import Any

from core.allowances import AllowancePeriod, Direction
from core.economy.xp_rates import EconomyEntityKind
from core.goal_progress import LinkedKind
from core.goals import GoalKind, MeasureKind
from core.habits import ScheduleKind
from core.units import Unit


class LineKind(StrEnum):
    GOAL_CREATE = "goal_create"
    GOAL_EDIT = "goal_edit"
    GOAL_LINK = "goal_link"
    GOAL_UNLINK = "goal_unlink"
    HABIT_CREATE = "habit_create"
    HABIT_SUPERSEDE = "habit_supersede"
    HABIT_ARCHIVE = "habit_archive"
    ALLOWANCE_CREATE = "allowance_create"
    ALLOWANCE_SUPERSEDE = "allowance_supersede"
    ALLOWANCE_ARCHIVE = "allowance_archive"
    TASK_CREATE = "task_create"
    WEIGHT_SET = "weight_set"


class ReasonSource(StrEnum):
    LOG = "log"
    CHAT = "chat"
    STANDING_FACT = "standing_fact"


# What each `*_create` kind makes, in the entity vocabulary `LinkedKind` and
# `EconomyEntityKind` share ("goal", "habit", "allowance", "task").
CREATES: Mapping[LineKind, str] = {
    LineKind.GOAL_CREATE: "goal",
    LineKind.HABIT_CREATE: "habit",
    LineKind.ALLOWANCE_CREATE: "allowance",
    LineKind.TASK_CREATE: "task",
}

WEIGHTS: Mapping[str, int] = {"light": 1, "standard": 2, "heavy": 3}


@dataclass(frozen=True)
class LineRef:
    """`{"line": N}`: the id line N created."""

    line: int


Id = int | LineRef


def _int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"expected an integer, got {value!r}")
    return value


def _text(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError(f"expected text, got {value!r}")
    return value


def _bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"expected true or false, got {value!r}")
    return value


def _date(value: Any) -> date:
    return date.fromisoformat(_text(value))


def _weekdays(value: Any) -> tuple[int, ...]:
    if not isinstance(value, list):
        raise ValueError(f"expected a list of weekdays 0-6, got {value!r}")
    return tuple(_int(v) for v in value)


def _weight(value: Any) -> int:
    if value not in WEIGHTS:
        raise ValueError(f"expected one of {sorted(WEIGHTS)}, got {value!r}")
    return WEIGHTS[value]


def _enum(enum: type[Enum]) -> Callable[[Any], Enum]:
    def parse(value: Any) -> Enum:
        try:
            return enum(value)
        except ValueError:
            allowed = ", ".join(repr(m.value) for m in enum)
            raise ValueError(f"expected one of {allowed}, got {value!r}") from None
    return parse


def _id(value: Any) -> Id:
    if isinstance(value, dict):
        if set(value) != {"line"}:
            raise ValueError(f'a reference is {{"line": N}}, got {value!r}')
        return LineRef(_int(value["line"]))
    return _int(value)


def _required(parse: Callable[[Any], Any], **meta: str) -> Any:
    return field(metadata={"parse": parse, **meta})


def _optional(parse: Callable[[Any], Any]) -> Any:
    return field(default=None, metadata={"parse": parse})


def _ref(*, entity: str = "", entity_from: str = "") -> Any:
    """An id field: `entity` names what it must point at, or `entity_from`
    names the sibling field whose enum value does."""
    return _required(_id, entity=entity, entity_from=entity_from)


@dataclass(frozen=True)
class GoalCreate:
    area_id: int = _required(_int)
    name: str = _required(_text)
    kind: GoalKind = _required(_enum(GoalKind))
    target_date: date | None = _optional(_date)
    review_cadence_days: int | None = _optional(_int)
    unit: Unit | None = _optional(_enum(Unit))
    measure_kind: MeasureKind | None = _optional(_enum(MeasureKind))
    start_value: int | None = _optional(_int)
    target_value: int | None = _optional(_int)


@dataclass(frozen=True)
class GoalEdit:
    goal_id: Id = _ref(entity="goal")
    name: str | None = _optional(_text)
    area_id: int | None = _optional(_int)
    start_value: int | None = _optional(_int)
    target_value: int | None = _optional(_int)
    review_cadence_days: int | None = _optional(_int)
    countdown: bool | None = _optional(_bool)


@dataclass(frozen=True)
class GoalLink:
    goal_id: Id = _ref(entity="goal")
    entity_kind: LinkedKind = _required(_enum(LinkedKind))
    entity_id: Id = _ref(entity_from="entity_kind")


@dataclass(frozen=True)
class HabitCreate:
    area_id: int = _required(_int)
    name: str = _required(_text)
    schedule_kind: ScheduleKind = _required(_enum(ScheduleKind))
    weekdays: tuple[int, ...] | None = _optional(_weekdays)
    n_per_week: int | None = _optional(_int)


@dataclass(frozen=True)
class HabitSupersede:
    habit_id: Id = _ref(entity="habit")
    weekdays: tuple[int, ...] | None = _optional(_weekdays)
    n_per_week: int | None = _optional(_int)


@dataclass(frozen=True)
class HabitArchive:
    habit_id: Id = _ref(entity="habit")


@dataclass(frozen=True)
class AllowanceCreate:
    area_id: int = _required(_int)
    name: str = _required(_text)
    direction: Direction = _required(_enum(Direction))
    period: AllowancePeriod = _required(_enum(AllowancePeriod))
    unit: Unit = _required(_enum(Unit))
    bound_amount: int = _required(_int)


@dataclass(frozen=True)
class AllowanceSupersede:
    allowance_id: Id = _ref(entity="allowance")
    new_amount: int = _required(_int)


@dataclass(frozen=True)
class AllowanceArchive:
    allowance_id: Id = _ref(entity="allowance")


@dataclass(frozen=True)
class TaskCreate:
    area_id: int = _required(_int)
    body: str = _required(_text)
    due_date: date | None = _optional(_date)


@dataclass(frozen=True)
class WeightSet:
    entity_kind: EconomyEntityKind = _required(_enum(EconomyEntityKind))
    entity_id: Id = _ref(entity_from="entity_kind")
    weight: int = _required(_weight)


PAYLOADS: Mapping[LineKind, type] = {
    LineKind.GOAL_CREATE: GoalCreate,
    LineKind.GOAL_EDIT: GoalEdit,
    LineKind.GOAL_LINK: GoalLink,
    LineKind.GOAL_UNLINK: GoalLink,
    LineKind.HABIT_CREATE: HabitCreate,
    LineKind.HABIT_SUPERSEDE: HabitSupersede,
    LineKind.HABIT_ARCHIVE: HabitArchive,
    LineKind.ALLOWANCE_CREATE: AllowanceCreate,
    LineKind.ALLOWANCE_SUPERSEDE: AllowanceSupersede,
    LineKind.ALLOWANCE_ARCHIVE: AllowanceArchive,
    LineKind.TASK_CREATE: TaskCreate,
    LineKind.WEIGHT_SET: WeightSet,
}


@dataclass(frozen=True)
class ParsedLine:
    position: int
    kind: LineKind
    payload: Any


def parse_line(kind: str, payload: Any) -> tuple[LineKind, Any]:
    """Parse one line's kind and payload, or raise `ValueError` naming the
    kind or field at fault."""
    try:
        line_kind = LineKind(kind)
    except ValueError:
        raise ValueError(f"unknown kind {kind!r}") from None
    if not isinstance(payload, dict):
        raise ValueError(f"payload must be an object, got {payload!r}")
    cls = PAYLOADS[line_kind]
    declared = {f.name: f for f in fields(cls)}
    unknown = sorted(set(payload) - set(declared))
    if unknown:
        raise ValueError(f"unknown field {unknown[0]!r} for {line_kind}")
    values: dict[str, Any] = {}
    for name, spec in declared.items():
        raw = payload.get(name)
        if raw is None:
            if spec.default is MISSING:
                raise ValueError(f"missing field {name!r} for {line_kind}")
            continue
        try:
            values[name] = spec.metadata["parse"](raw)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"field {name!r}: {exc}") from None
    return line_kind, cls(**values)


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
