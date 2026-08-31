"""The JSON API's supporting package (ticket 27, phase 6).

`core/` stays ignorant of HTTP entirely; everything under this package is
the thin orchestration layer that turns query parameters into `core`
calls and `core` rows into JSON. No business rule lives here that
`core/` could have owned instead -- see each submodule's own docstring
for what it *does* legitimately own (scope resolution, empty-state
shaping, response serialization, and "today"/the DB connection as
request-scoped dependencies).

⚠️ **Named `api_routes/`, not `api/`.** PLAN.md's own target architecture
diagram draws `api.py` as a plain top-level *file*, a sibling to the
`core/` directory, not a directory itself -- and Python cannot resolve
`import api` to both a file `api.py` and a package `api/` in the same
directory at once (the package silently shadows the file entirely; the
file becomes dead, unimportable code). Rather than dropping the literal
`api.py` entrypoint PLAN.md specifies, this package is named `api_routes/`
so both coexist: `api.py` is the real, single, importable FastAPI
entrypoint (`uvicorn api:app`), and everything it composes -- one router
module per widget group, scope resolution, empty-state shaping, view CRUD
-- lives here.
"""
from __future__ import annotations
