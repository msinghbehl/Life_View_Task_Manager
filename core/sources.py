"""The `Source` enum: which surface wrote an event row (ticket 58).

Every event row in this system is byte-identical no matter who produced
it — a `habit_completion` written by Telegram, by the web UI, and by
`scripts/habits.py` were indistinguishable. `source` records the surface,
so "am I actually capturing by voice or always typing?" has an answer, and
so a surface that writes something *wrong* — as the classifier did in
ticket 36 — can have its other rows found and checked.

⚠️ **Nothing folds over `source`.** It is queryable metadata, never an
input. It is deliberately absent from every fold, which is also why
LVTM-0024's versioning test leaves it a plain column: `mark(day) =
satisfied ÷ required` does not read it, so it cannot erase or re-price
history, and a row written before migration 0023 carries `NULL` honestly.

⚠️ **Three members, not four.** An earlier draft proposed a `notifier`
value; `notifier_ops/` writes no event rows at all, and CONTEXT.md's rule
is to enforce fixed enums at the boundary — an unreachable member is an
off-list value waiting to happen. If the notifier ever does write an
event, add it here *and* to the CHECK constraint in a new migration.
"""
from __future__ import annotations

from enum import Enum


class Source(Enum):
    """The surface that wrote a row.

    `BOT` is Telegram capture — typed or voice, classified or confirmed.
    `WEB` is any write arriving through `api_routes/`, including the
    Inbox's manual sort: the *text* came from Telegram, but the row is
    the web UI's write, and `source` answers who wrote the row.
    `SCRIPT` is the `scripts/` CLI, which is a real third surface with
    no receipt and no UI.
    """

    BOT = "bot"
    WEB = "web"
    SCRIPT = "script"
