"""The four empty-state shapes (ticket 27) -- every list-shaped widget
response says *why* it is empty, never a bare `[]`.

```
empty-and-correct     nothing here, and that is fine
empty-and-complete     a WIN -- e.g. a drained inbox
empty-and-broken      a genuine fetch/query failure; carries a Fix action
unreachable           must name Tailscale; carries a Retry action
```

⚠️ **`unreachable` is never a response body this API sends.** In a real
deployment, "unreachable" means the request never arrived here at all --
Tailscale is down, so the client's `fetch` itself fails before any FastAPI
route runs. There is no HTTP response for this API to construct, because
there is no request for it to see. `unreachable` is therefore a
*client-side* inference phase 7 makes from a failed `fetch`/timeout, not
a JSON shape this module builds -- see `/health` below, whose sole job is
to give phase 7 something to poll: its absence of a response (not its
body) is the "unreachable, blame Tailscale" signal. Building a fake
`unreachable` response body here would be inventing a message this
process can, by construction, never actually deliver.

The other three are real, and reachable in this order of construction:

- `empty-and-correct` and `empty-and-complete` are both legitimate,
  successful outcomes of a query that returned nothing -- which one
  applies is a **per-widget judgment call** (a queue-shaped widget
  reading zero as a win vs. a configuration-shaped widget reading zero as
  neutral), decided by each widget module, not here.
- `empty-and-broken` is for a genuine fetch failure this layer catches
  before it becomes an unhandled 500 -- in this phase, that is a
  `view_id` naming a saved view that no longer exists (deleted, or never
  existed): a broken reference is a fact worth surfacing distinctly from
  "this Area has nothing in it", and it is reachable without needing to
  fake a database-level failure. See `api/scope.py`'s `BrokenViewError`.
"""
from __future__ import annotations

from enum import Enum
from typing import Any


class EmptyReason(str, Enum):
    EMPTY_AND_CORRECT = "empty-and-correct"
    EMPTY_AND_COMPLETE = "empty-and-complete"
    EMPTY_AND_BROKEN = "empty-and-broken"


def empty_state(
    reason: EmptyReason, message: str, *, fix_action: str | None = None
) -> dict[str, Any]:
    """The one shape every empty envelope uses -- a plain dict (not a
    Pydantic model) so every widget module can embed it identically
    without importing FastAPI/Pydantic machinery just for this."""
    body: dict[str, Any] = {"reason": reason.value, "message": message}
    if fix_action is not None:
        body["fix_action"] = fix_action
    return body


def broken_view_state(detail: str) -> dict[str, Any]:
    """The one `empty-and-broken` trigger this phase wires up: a
    `view_id` query parameter naming a saved view that cannot be
    resolved (deleted or never existed)."""
    return empty_state(
        EmptyReason.EMPTY_AND_BROKEN,
        f"Could not load this saved view: {detail}",
        fix_action="Pick a different saved view, or clear it to browse ad-hoc.",
    )


def list_envelope(items: list[Any], empty: dict[str, Any] | None) -> dict[str, Any]:
    """The shared response shape for every list-shaped widget: `items` is
    always present (empty or not); `empty` is `None` whenever `items` is
    non-empty, and one of the three real reasons above otherwise."""
    return {"items": items, "empty": empty if not items else None}
