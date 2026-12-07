"""Standing facts: what the goal-shaping agent may carry between
conversations (ticket 169; CONTEXT.md "Standing fact").

Only `core.change_sets.apply` calls the writers, for an approved
`standing_fact_add` or `standing_fact_retire` line, so a fact about the
person never exists without their ✅. `line_id` is the `change_set_line`
that did it, or `None` on the dry run's copy, where no line is stored yet.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

NOW = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"


@dataclass(frozen=True)
class StandingFact:
    id: int
    statement: str
    quote: str
    said_on: date
    added_by_line_id: int | None
    retired_at: str | None
    retired_by_line_id: int | None


def _fact(row: sqlite3.Row) -> StandingFact:
    return StandingFact(
        id=row["id"], statement=row["statement"], quote=row["quote"],
        said_on=date.fromisoformat(row["said_on"]), added_by_line_id=row["added_by_line_id"],
        retired_at=row["retired_at"], retired_by_line_id=row["retired_by_line_id"],
    )


def add_fact(
    conn: sqlite3.Connection, statement: str, quote: str, said_on: date, line_id: int | None
) -> int:
    if not statement.strip() or not quote.strip():
        raise ValueError("a Standing fact needs a statement and the user's quote")
    fact_id = conn.execute(
        "INSERT INTO standing_fact (statement, quote, said_on, added_by_line_id) VALUES (?, ?, ?, ?)",
        (statement.strip(), quote.strip(), said_on.isoformat(), line_id),
    ).lastrowid
    conn.commit()
    return fact_id


def get_fact(conn: sqlite3.Connection, fact_id: int) -> StandingFact:
    row = conn.execute("SELECT * FROM standing_fact WHERE id = ?", (fact_id,)).fetchone()
    if row is None:
        raise ValueError(f"Standing fact id={fact_id} does not exist")
    return _fact(row)


def is_live(conn: sqlite3.Connection, fact_id: int) -> bool:
    return conn.execute("SELECT 1 FROM standing_fact_live WHERE id = ?", (fact_id,)).fetchone() is not None


def retire_fact(conn: sqlite3.Connection, fact_id: int, line_id: int | None) -> None:
    cursor = conn.execute(
        f"UPDATE standing_fact SET retired_at = {NOW}, retired_by_line_id = ? "
        "WHERE id = ? AND retired_at IS NULL",
        (line_id, fact_id),
    )
    if cursor.rowcount == 0:
        conn.rollback()
        raise ValueError(f"Standing fact id={fact_id} is not live")
    conn.commit()


def live_facts(conn: sqlite3.Connection) -> list[StandingFact]:
    return [_fact(row) for row in conn.execute("SELECT * FROM standing_fact_live ORDER BY id")]
