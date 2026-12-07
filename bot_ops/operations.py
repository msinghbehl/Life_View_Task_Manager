"""The Operation types (04 D1; CONTEXT.md "Operation") -- the one shape
`bot_ops.classifier`'s output and `bot_ops.execute`'s input both share.

Five kinds, freely mixed in one list per message: `ItemOperation`,
`EntryOperation`, `CompletionOperation`, `ReadingOperation`, and
`ActionOperation` (an action on an existing row). Every field a caller
needs to act without going back to raw text lives here -- dates and
amounts are already normalised (ISO date strings, scaled integers via
`core.units.Unit`), so `bot_ops.execute` never re-parses anything.

Deliberately plain dataclasses of primitives (`str`/`int`/`bool`/`tuple`),
never a `sqlite3.Row` or a live DB reference -- this is what lets a test
construct a fixed operation list by hand (the "operations -> writes"
seam) with no classifier and no model involved at all, and what will let
`bot.py` round-trip an `ActionOperation` through a Telegram callback's
in-memory pending-confirmation store.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from bot_ops.ids import EntityRef


class OperationKind(Enum):
    """The tagged union's discriminant -- also usable by any future
    caller (bot.py's pending-confirmation store, logging) that needs to
    tell operations apart without `isinstance`."""

    ITEM = "item"
    ENTRY = "entry"
    COMPLETION = "completion"
    READING = "reading"
    ACTION = "action"
    CREATE = "create"
    FOOD = "food"
    FOOD_LOOKUP = "food_lookup"
    FREEZE = "freeze"
    TASK_CHOICE = "task_choice"


@dataclass(frozen=True)
class ItemOperation:
    """A new Item -- lands immediately (04 D10). `area_id=None` means
    the classifier abstained (LVTM-0003); `bot_ops.execute` resolves that
    to the live Unsorted Area's id, never writes `None` through."""

    item_kind: str  # core.items.Kind value: "Task" | "Idea" | "Note"
    body: str
    area_id: int | None
    due_date: str | None = None  # ISO date, or None
    # ⚠️ Ticket 74 D4: open Tasks this capture may repeat, already checked
    # against the live list. Never blocks the capture; exactly one earns
    # the receipt a "That was #7" button.
    repeat_of: tuple[int, ...] = ()
    kind: OperationKind = field(default=OperationKind.ITEM, init=False)


@dataclass(frozen=True)
class EntryOperation:
    """A new Entry -- lands immediately once `allowance_ids` is
    non-empty; an empty tuple means the classifier could not confidently
    resolve a target and `bot_ops.execute` must ask, never write
    (CONTEXT.md "Entry": there is no Unsorted-style fallback here).
    `candidate_names` carries what to ask about when `allowance_ids` is
    empty."""

    amount: int  # already scaled via core.units.Unit
    unit: str  # core.units.Unit value
    occurred_on: str  # ISO date
    allowance_ids: tuple[int, ...] = ()
    candidate_names: tuple[str, ...] = ()
    note: str | None = None
    kind: OperationKind = field(default=OperationKind.ENTRY, init=False)


@dataclass(frozen=True)
class CompletionOperation:
    """A Habit checked off by name (04 D3). `habit_id=None` means the
    live-name lookup found no confident match; `bot_ops.execute` must ask
    rather than fall through to an Item (the fall-through 04 D3 names as
    strictly worse: junk in the capture inbox, and a streak that breaks
    at midnight for something actually done)."""

    habit_id: int | None
    habit_name: str  # the name as given/matched, for the question/receipt
    completed_on: str  # ISO date
    kind: OperationKind = field(default=OperationKind.COMPLETION, init=False)


@dataclass(frozen=True)
class ReadingOperation:
    """A Reading against a Measured Goal (13 D8, née `GoalProgress`).
    Carries `amount + unit + target Goal` only -- whether the log sums or
    levels is the Goal's own property (LVTM-0011); this operation is
    identical either way. Ticket 36 adds `goal_name` as corroboration
    when multiple Goals share a unit -- if goal_name does not match the
    goal's actual name, _execute_reading asks instead of writing."""

    goal_id: int
    amount: int  # already scaled via core.units.Unit
    occurred_on: str  # ISO date
    goal_name: str = ""  # what the message called the Goal, as said (empty defaults to asking)
    note: str | None = None
    kind: OperationKind = field(default=OperationKind.READING, init=False)


class ActionVerb(Enum):
    """The verbs an `ActionOperation` may carry -- all of them wait for
    a confirming tap (04 D10). Deliberately excludes the "nudge-answer"
    verbs (`achieved`/`extend` *on a Goal the bot itself nudged about*
    per LVTM-0009's own clause) that only make sense once phase 9's
    pushes exist to answer -- there is nothing to answer yet."""

    DONE = "done"
    VOID = "void"
    PAUSE = "pause"
    EXTEND = "extend"
    PROMOTE = "promote"
    DELETE = "delete"


@dataclass(frozen=True)
class ActionOperation:
    """An action naming an existing row -- always waits for a
    confirming tap (04 D10); `bot_ops.execute.execute_operations` never
    writes one of these itself, only `confirm_operation` does.

    `argument`/`reason` are verb-specific and left as plain optional
    strings rather than one field per verb, since only `extend` (a new
    ISO `target_date` plus a required `reason`, CONTEXT.md "Extend") and
    `promote` (the target kind: "task" | "goal" | "habit") ever populate
    them.
    """

    verb: ActionVerb
    ref: EntityRef
    argument: str | None = None
    reason: str | None = None
    kind: OperationKind = field(default=OperationKind.ACTION, init=False)


class CommitmentKind(Enum):
    """What a `CreateOperation` may bring into existence (LVTM-0029).
    Deliberately excludes `Item` -- a capture already lands immediately
    and needs no gate -- and excludes `Area`, which stays web-only."""

    HABIT = "habit"
    ALLOWANCE = "allowance"
    GOAL = "goal"


@dataclass(frozen=True)
class CreateOperation:
    """A new commitment -- ⚠️ **always** waits for a confirming tap, and
    is the only operation kind for which that is true regardless of verb
    or content (LVTM-0029). `bot_ops.execute.execute_operations` never
    writes one; only `confirm_operation` does.

    Every field arrives already normalised and enum-checked by
    `bot_ops.classifier_parse` -- `amount` is scaled via `core.units.Unit`,
    `weekdays` is Mon=0..Sun=6 matching `core.habits`, and `area_id` has
    been checked against the live offerable set. ⚠️ `area_id` is a plain
    `int`, never `None`: an unplaced *capture* falls back to `Unsorted`,
    an unplaced *commitment* is refused (LVTM-0029 rule 4).

    The kind-specific fields are optional here rather than split into
    three dataclasses because `bot.py`'s pending-confirmation store round
    -trips one type, and `classifier_parse` already refuses any
    combination that does not match `commitment_kind`."""

    commitment_kind: CommitmentKind
    name: str
    area_id: int

    # Habit only -- exactly one of `weekdays` / `n_per_week` is populated.
    schedule_kind: str | None = None  # core.habits.ScheduleKind value
    weekdays: tuple[int, ...] = ()
    n_per_week: int | None = None

    # Allowance only -- all four are populated together or not at all.
    direction: str | None = None  # core.allowances.Direction value
    period: str | None = None  # core.allowances.AllowancePeriod value
    amount: int | None = None  # already scaled via core.units.Unit
    unit: str | None = None  # core.units.Unit value

    kind: OperationKind = field(default=OperationKind.CREATE, init=False)


@dataclass(frozen=True)
class FoodOperation:
    """A food capture, e.g. "I ate 2 eggs" (ticket 34). `food_name` is the
    raw name as said/typed and `quantity` a decimal string multiplier
    ("2", "0.5", "1") — deliberately NOT resolved to calories/protein here.
    Only the food table, consulted at *execute* time (never at classify
    time), can turn a quantity into an amount (D1/D3): the classifier has
    no visibility into that table and must not guess at nutrition.

    `bot_ops.execute_food` is where a name resolves to a known food row
    (writing immediately, or waiting for a voice ✅ per ticket 33's
    unchanged rule) or falls through to one OpenRouter lookup and a
    mandatory confirmation (D4/D5) when the food is unknown."""

    food_name: str
    quantity: str  # decimal string multiplier, never pre-scaled
    occurred_on: str  # ISO date
    kind: OperationKind = field(default=OperationKind.FOOD, init=False)


@dataclass(frozen=True)
class FoodLookupProposal:
    """An unknown food (D4), already looked up via exactly one OpenRouter
    call — never constructed for a food the table already knows. Carries
    everything a confirmation prompt must show verbatim (the assumed
    portion and the looked-up numbers, D5) and everything
    `bot_ops.execute_food.confirm_food_lookup` needs on a ✅ tap: write the
    Entries AND cache the food row, so it is never looked up again (D4).
    A ❌ tap writes nothing and stores nothing — there is nothing to clean
    up, since nothing was written to reach this state either.

    `calories`/`protein_mg` are the assumed PORTION's own per-unit values
    (the same shape `food.calories`/`food.protein_mg` store) — `quantity`
    still multiplies them at confirm time, exactly like a known food."""

    food_name: str
    quantity: str
    occurred_on: str
    portion: str
    calories: int
    protein_mg: int
    kind: OperationKind = field(default=OperationKind.FOOD_LOOKUP, init=False)


@dataclass(frozen=True)
class FreezeOperation:
    """Declare a whole day off, or take that declaration back
    (ticket 85; `core.day_freeze`).

    ⚠️ The **only** operation that names a DATE instead of an entity id.
    Every `ActionVerb` shape assumes an `EntityRef`, which is why freezing
    is not simply a seventh verb there: there is no row to point at, and
    bending `ref` into carrying a date would make the id convention mean
    two things.

    `freeze=False` is the undo, so "unfreeze today" needs no second
    operation type -- one shape, one confirmation path, and the prompt
    says which way it is going.
    """

    day: str  # ISO date
    freeze: bool
    reason: str | None = None
    kind: OperationKind = field(default=OperationKind.FREEZE, init=False)


@dataclass(frozen=True)
class TaskChoiceOperation:
    """"Done" said of an open Task by name, where two or more open Tasks
    fit (ticket 74 D3). Never a write: it asks, one button per Task.
    One fit becomes an `ActionOperation` instead, and none is dropped."""

    said: str
    candidates: tuple[int, ...]
    kind: OperationKind = field(default=OperationKind.TASK_CHOICE, init=False)


Operation = (
    ItemOperation
    | EntryOperation
    | CompletionOperation
    | ReadingOperation
    | ActionOperation
    | CreateOperation
    | FoodOperation
    | FreezeOperation
    | TaskChoiceOperation
)
