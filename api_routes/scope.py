"""Scope resolution shared by every widget endpoint (ticket 27).

⚠️ **The URL carries the whole question.** A widget's scope is either a
saved view (`view_id`) or raw, ad-hoc parameters (`area_id`* / `all_areas`)
-- both resolve to the identical `core.views.Scope` through the identical
`core.views.build_scope` choke point a saved view was built from, which is
what makes an unsaved combination a fully real request with no `view` row
ever required.

Two distinct failure shapes fall out of this, and callers must not
conflate them:

- A **bad ad-hoc request** (both `all_areas=true` and `area_id`s given, or
  neither, or an `area_id` naming Unsorted/a retired/an unknown Area) is a
  genuine client error -- `ScopeError`, which routes to HTTP 400. The
  caller typed something that cannot be resolved into any Scope at all.
- A **broken saved-view reference** (`view_id` names a view that was
  deleted or never existed) is not a 400 -- the *request* is well-formed,
  it is the referenced state that is gone. This is `api.empty_state`'s
  `empty-and-broken` case: a 200 response whose body says so, with a Fix
  action, per ticket 27's "every list response says why it is empty."
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from core.views import Scope, build_scope, resolve_view_scope


class ScopeError(ValueError):
    """An ad-hoc scope request that cannot be resolved -- a 400."""


class BrokenViewError(ValueError):
    """A `view_id` that no longer resolves to anything -- `empty-and-broken`,
    not a 400: the request is well-formed, the referenced view is gone."""


@dataclass(frozen=True)
class ScopeParams:
    """The raw query parameters every widget route accepts for scope,
    before resolution. `area_id` may be repeated
    (`?area_id=1&area_id=2`)."""

    area_id: list[int] | None = None
    all_areas: bool = False
    view_id: int | None = None


def resolve_scope(conn: sqlite3.Connection, params: ScopeParams) -> Scope:
    """The one function every widget route calls to turn its query
    parameters into a `Scope`.

    Raises `BrokenViewError` for an unresolvable `view_id` (route to
    `empty-and-broken`) and `ScopeError` for any other unresolvable
    request (route to HTTP 400). `view_id`, when given, takes precedence
    over `area_id`/`all_areas` -- a caller passing both is asking "resolve
    this saved view", and the raw params are surplus, not a second,
    conflicting scope to reconcile.
    """
    if params.view_id is not None:
        try:
            return resolve_view_scope(conn, params.view_id)
        except ValueError as exc:
            raise BrokenViewError(str(exc)) from exc

    try:
        return build_scope(conn, params.area_id, params.all_areas)
    except ValueError as exc:
        raise ScopeError(str(exc)) from exc
