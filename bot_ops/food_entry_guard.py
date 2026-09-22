"""Stopping a food's quantity from being logged twice (ticket 97).

⚠️ **The reproduced bug.** Asked to classify "5 egg whites", the model
emitted the correct `FoodOperation` **and**, in 2 of 4 trials, an
`EntryOperation(amount=5, unit=COUNT, allowance_ids=(11,))` -- 11 being
`Brushing`, which has nothing whatever to do with egg whites. It drove
the Brushing floor to -3 for the day. The mirror failure is the same
defect: "office coffee" omitted the `Coffee` count in 4 of 4 trials.

`core.food_allowances` fixes the omission by moving the decision out of
the prompt and onto the food row. This module closes the other half: once
the food row owns its links, ANY model-emitted COUNT Entry that merely
echoes a food's quantity is either a duplicate of what the link already
wrote, or an invention. Neither may be written.

⚠️ **Why an echo is not simply deleted in every case.** "2 fruits" could
legitimately produce a food op AND a real `Fruit servings` count, and a
rule that silently dropped every echo would lose it -- trading a wrong
write for a wrong *omission*, which is worse because nothing announces
it. So the two cases are separated by whether the food actually declares
the link:

  - **linked** -> drop silently. The link already wrote this exact
    Entry; a second one double-counts, and there is nothing to ask.
  - **not linked** -> a Question, never a write. This is the Brushing
    case, and CLAUDE.md's standing rule is that a refusal teaches while a
    wrong silent write is the worst outcome of the three.

⚠️ An Entry carrying a `note`, or an amount matching no food quantity, is
left completely alone -- "5 egg whites and I brushed twice" still logs
the brushing, because 2 is not 5.
"""
from __future__ import annotations

import sqlite3
from fractions import Fraction

from bot_ops.operations import EntryOperation, FoodOperation, Operation
from bot_ops.receipts import Question
from core.food import lookup_by_name_or_alias
from core.food_allowances import links_for_food
from core.units import Unit


def _food_quantities(operations: list[Operation]) -> set[Fraction]:
    quantities: set[Fraction] = set()
    for op in operations:
        if isinstance(op, FoodOperation):
            try:
                quantities.add(Fraction(op.quantity))
            except (ValueError, ZeroDivisionError):
                continue
    return quantities


def _linked_allowance_ids(conn: sqlite3.Connection, operations: list[Operation]) -> set[int]:
    """Every Allowance any food in this batch declares a link to.

    A food name that no longer resolves (or resolves ambiguously) simply
    contributes nothing -- this is a guard, and it must never be the
    thing that raises on an ambiguous food name. The food path itself
    already reports that properly."""
    linked: set[int] = set()
    for op in operations:
        if not isinstance(op, FoodOperation):
            continue
        try:
            row = lookup_by_name_or_alias(conn, op.food_name)
        except ValueError:
            continue
        if row is None:
            continue
        linked.update(int(link["allowance_id"]) for link in links_for_food(conn, row["id"]))
    return linked


def partition_echoed_entries(
    conn: sqlite3.Connection, operations: list[Operation]
) -> tuple[list[Operation], list[Question]]:
    """Split `operations` into the ones to execute and the Questions to
    ask instead, removing COUNT Entries that merely echo a food's
    quantity. Returns the list unchanged when the batch holds no food."""
    food_quantities = _food_quantities(operations)
    if not food_quantities:
        return operations, []

    linked = _linked_allowance_ids(conn, operations)
    kept: list[Operation] = []
    questions: list[Question] = []

    for op in operations:
        if not _is_bare_count_echo(op, food_quantities):
            kept.append(op)
            continue
        assert isinstance(op, EntryOperation)
        if set(op.allowance_ids) <= linked:
            # The food's own link writes this Entry. Dropping the model's
            # duplicate is not a loss -- the Entry still lands.
            continue
        questions.append(Question(_echo_question_text(conn, op), op))

    return kept, questions


def _is_bare_count_echo(op: Operation, food_quantities: set[Fraction]) -> bool:
    if not isinstance(op, EntryOperation):
        return False
    if op.unit != Unit.COUNT.value or op.note:
        return False
    if not op.allowance_ids:
        # No resolved Allowance: `_execute_entry` already asks which one.
        return False
    return Fraction(op.amount, Unit.COUNT.scale) in food_quantities


def _echo_question_text(conn: sqlite3.Connection, op: EntryOperation) -> str:
    names = []
    for allowance_id in op.allowance_ids:
        row = conn.execute(
            "SELECT name FROM allowance WHERE id = ?", (allowance_id,)
        ).fetchone()
        names.append(row["name"] if row else f"allowance {allowance_id}")
    return (
        f"❓ Skipped counting {Unit.COUNT.format(op.amount)} toward "
        f"{', '.join(names)} — that is just the quantity of the food you logged, "
        f"and {'it is' if len(names) == 1 else 'they are'} not linked to it. "
        f"If you really meant it, say so and I will log it."
    )
