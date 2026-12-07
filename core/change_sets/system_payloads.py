"""The payloads of the lines that change the system itself (ticket 173 D1):
filing (Areas) and the economy's base rates. An `xp_rate` is global, so one
line re-prices every entity of its event's kind."""
from __future__ import annotations

from dataclasses import dataclass

from core.change_sets.fields import Id, integer, one_of, ref, required, text
from core.economy.xp_rates import XpEvent


@dataclass(frozen=True)
class AreaCreate:
    label: str = required(text)
    description: str = required(text)


@dataclass(frozen=True)
class AreaRename:
    area_id: Id = ref(entity="area")
    label: str = required(text)


@dataclass(frozen=True)
class AreaMerge:
    area_id: Id = ref(entity="area")
    into_area_id: Id = ref(entity="area")


@dataclass(frozen=True)
class XpRateSet:
    event: XpEvent = required(one_of(XpEvent))
    xp: int = required(integer)


# Keyed by `LineKind` value; `core.change_sets.lines` owns the enum.
SYSTEM_PAYLOADS: dict[str, type] = {
    "area_create": AreaCreate,
    "area_rename": AreaRename,
    "area_merge": AreaMerge,
    "xp_rate_set": XpRateSet,
}
