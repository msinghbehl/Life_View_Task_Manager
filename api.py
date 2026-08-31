"""The FastAPI entrypoint (ticket 27; phase 6 of 10).

⚠️ **No authentication code exists anywhere in this file or anything it
imports** (LVTM-0005) -- zero public ports means there is no login route,
no session, no token, no auth middleware, and no stub for one. Reachable
only over Tailscale; see `docs/adr/0005-single-vps-sqlite-tailscale.md`.

This process serves the JSON API; serving the built static frontend from
the same process is phase 7's job (the ticket names it, but there is no
frontend build yet for this process to serve).

The bot (`bot.py`, phase 8) never calls this API over HTTP -- it writes
through the same `core/` package directly, per this project's own
`CLAUDE.md`.
"""
from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from api_routes.deps import run_startup_migrations
from api_routes.pinning import router as pinning_router
from api_routes.views import router as views_router
from api_routes.widgets.economy import router as economy_widgets_router
from api_routes.widgets.gauges import router as gauges_widgets_router
from api_routes.widgets.goals import router as goals_widgets_router
from api_routes.widgets.lists import router as lists_widgets_router


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Migrations run exactly once here, at process startup -- never
    per-request (`api_routes/deps.py::get_conn`'s own docstring)."""
    run_startup_migrations()
    yield


app = FastAPI(
    title="Life View Task Manager API",
    description="Nine fixed widget endpoints plus the view grammar (LVTM-0010).",
    lifespan=_lifespan,
)


@app.exception_handler(sqlite3.OperationalError)
async def _database_locked_handler(_request: Request, exc: sqlite3.OperationalError) -> JSONResponse:
    """Maps sustained write contention (`database is locked`, past even
    the 10s `busy_timeout` set in `core.db.connect`/`api_routes.deps`)
    to a clean, retryable 503 instead of an unhandled 500 traceback --
    a real, reproduced failure mode once the HTTP layer makes genuine
    concurrent writers routine (two tabs, several requests in flight at
    once), which never applied to `bot.py`'s single-writer long-poll
    loop."""
    return JSONResponse(
        status_code=503,
        content={
            "error": "database_busy",
            "message": "The database is busy handling another write -- retry shortly.",
            "retry": True,
        },
    )


@app.get("/health")
def health() -> dict[str, str]:
    """The one endpoint phase 7 polls to infer `unreachable` -- see
    `api/empty_state.py`'s module docstring for why `unreachable` itself
    is never a response body this API sends. A *response* from this
    route (any response) means the process is reachable; its *absence*
    (a failed `fetch`, a timeout) is what phase 7 reads as
    "unreachable, blame Tailscale"."""
    return {"status": "ok"}


app.include_router(views_router)
app.include_router(pinning_router)
app.include_router(lists_widgets_router)
app.include_router(gauges_widgets_router)
app.include_router(goals_widgets_router)
app.include_router(economy_widgets_router)
