"""The FastAPI entrypoint (ticket 27; phase 6 of 10, static mount added
phase 7).

⚠️ **No authentication code exists anywhere in this file or anything it
imports** (LVTM-0005) -- zero public ports means there is no login route,
no session, no token, no auth middleware, and no stub for one. Reachable
only over Tailscale; see `docs/adr/0005-single-vps-sqlite-tailscale.md`.

This process serves the JSON API and, once `web/dist` has been built
(`npm run build` in `web/`), the built static frontend from that same
process on the same origin -- see `_serve_frontend_or_reraise` below. The
mount is guarded on `web/dist` existing, so this module imports (and its
tests pass) in a fresh checkout or a CI job that never runs `npm`.

The bot (`bot.py`, phase 8) never calls this API over HTTP -- it writes
through the same `core/` package directly, per this project's own
`CLAUDE.md`.
"""
from __future__ import annotations

import mimetypes
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import (
    http_exception_handler as _default_http_exception_handler,
)
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from api_routes.areas import router as areas_router
from api_routes.backfill import router as backfill_router
from api_routes.change_sets import router as change_sets_router
from api_routes.coaching import router as coaching_router
from api_routes.deps import run_startup_migrations
from api_routes.economy import router as economy_router
from api_routes.edit import router as edit_router
from api_routes.entities import router as entities_router
from api_routes.days import router as days_router
from api_routes.pauses import router as pauses_router
from api_routes.rest_days import router as rest_days_router
from api_routes.entries import router as entries_router
from api_routes.goals_overdue import router as goals_overdue_router
from api_routes.inbox import router as inbox_router
from api_routes.items import router as items_router
from api_routes.motivation import router as motivation_router
from api_routes.pinning import router as pinning_router
from api_routes.sweep import router as sweep_router
from api_routes.task_versions import router as task_versions_router
from api_routes.training_block_review import router as training_block_review_router
from api_routes.training_coverage import router as training_coverage_router
from api_routes.training_availability import router as training_availability_router
from api_routes.training_equipment import router as training_equipment_router
from api_routes.training_exercises import router as training_exercises_router
from api_routes.training_programs import router as training_programs_router
from api_routes.training_progression import router as training_progression_router
from api_routes.training_session_correction import router as training_session_correction_router
from api_routes.training_sessions import router as training_sessions_router
from api_routes.training_slots import router as training_slots_router
from api_routes.versions import router as versions_router
from api_routes.views import router as views_router
from api_routes.widgets.economy import router as economy_widgets_router
from api_routes.widgets.gauges import router as gauges_widgets_router
from api_routes.widgets.goals import router as goals_widgets_router
from api_routes.widgets.lists import router as lists_widgets_router

_WEB_DIST = Path(__file__).resolve().parent / "web" / "dist"
_INDEX_HTML = _WEB_DIST / "index.html"
# `.webmanifest` isn't in Python's stdlib `mimetypes` database on every
# platform; registering it explicitly avoids serving the manifest as
# `application/octet-stream`, which some browsers refuse for Add to Home
# Screen (ticket 28's PWA requirement).
mimetypes.add_type("application/manifest+json", ".webmanifest")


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
app.include_router(areas_router)
app.include_router(entities_router)
app.include_router(entries_router)
app.include_router(versions_router)
app.include_router(task_versions_router)
app.include_router(edit_router)
app.include_router(backfill_router)
app.include_router(motivation_router)
app.include_router(inbox_router)
app.include_router(change_sets_router)
app.include_router(items_router)
app.include_router(days_router)
app.include_router(coaching_router)
app.include_router(economy_router)
app.include_router(goals_overdue_router)
app.include_router(pauses_router)
app.include_router(rest_days_router)
app.include_router(sweep_router)
app.include_router(lists_widgets_router)
app.include_router(gauges_widgets_router)
app.include_router(goals_widgets_router)
app.include_router(economy_widgets_router)
app.include_router(training_availability_router)
app.include_router(training_exercises_router)
app.include_router(training_programs_router)
app.include_router(training_slots_router)
app.include_router(training_sessions_router)
app.include_router(training_session_correction_router)
app.include_router(training_progression_router)
app.include_router(training_equipment_router)
app.include_router(training_coverage_router)
app.include_router(training_block_review_router)


@app.middleware("http")
async def _no_store_on_api_responses(request: Request, call_next):  # type: ignore[no-untyped-def]
    """Every JSON response is a **fold read live from the database**
    (LVTM-0006), so it is stale the moment anything is logged. Nothing
    this API returns may be reused by an HTTP cache, and until now it said
    so nowhere: responses carried no `Cache-Control`, no `ETag`, no
    `Vary` — leaving every intermediary free to apply heuristic freshness
    to a number that changes all day (ticket 80).

    ⚠️ Registered BEFORE `_spa_for_html_navigation`, which makes it the
    *inner* middleware: the SPA one is outermost and may replace a JSON
    response with `index.html`, and that rewritten response is a cacheable
    shell, not an API read. Setting the header here means it travels with
    the JSON and is correctly dropped along with it.

    ⚠️ Keyed on the response's own content type, never on a path prefix.
    This API has no `/api` namespace — `/areas`, `/entries`, `/widgets/*`
    all sit at the root alongside the SPA's own routes — so a prefix rule
    would be the same hand-maintained list that produced ticket 77.

    This does **not** disable the service worker's own cache: Workbox
    writes through the Cache Storage API, which does not honour HTTP cache
    directives. That cache is deliberate offline policy and is bounded in
    `sw.ts` instead.
    """
    response = await call_next(request)
    if response.headers.get("content-type", "").startswith("application/json"):
        response.headers["Cache-Control"] = "no-store, must-revalidate"
    return response


if _WEB_DIST.is_dir():

    # FastAPI's own browsable surfaces genuinely belong to the API and
    # must keep answering a browser navigation with their own content.
    _API_OWNED_PATHS = frozenset({"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"})

    @app.middleware("http")
    async def _spa_for_html_navigation(request: Request, call_next):  # type: ignore[no-untyped-def]
        """Serve the app when a **browser navigation** would otherwise be
        answered with JSON (ticket 77).

        ⚠️ The handler below already disambiguates the SPA from the API by
        `Accept`, exactly as this module's own note describes — but it is
        an *exception* handler, so it only ever runs when *no route
        matched*. `/areas` **matches**: it is both a React Router page and
        a real `GET /areas` API route. So a hard refresh on `/areas`
        returned the raw Area list as JSON, and refreshing again returned
        it again, because the collision is deterministic, not flaky. The
        user reached the app again only by navigating from the root, where
        React Router handles `/areas` client-side and the server is never
        asked.

        This completes that same content negotiation for the case where a
        route *did* match: a request that explicitly asked for `text/html`
        must never be handed JSON.

        ⚠️ Keyed on the **response** being JSON, not on a list of
        colliding paths. A hand-maintained list is a tripwire — it is
        correct until someone adds a route, and nothing fails when they
        do. `/areas` is the only collision today; this rule needs no edit
        when it stops being.

        ⚠️ Non-browser clients are untouched: `curl` sends `*/*` and
        `apiClient.ts` sends `Accept: application/json`, neither of which
        contains `text/html`. Only a real navigation is affected.
        """
        response = await call_next(request)
        if (
            request.method in ("GET", "HEAD")
            and "text/html" in request.headers.get("accept", "")
            and response.headers.get("content-type", "").startswith("application/json")
            and request.url.path not in _API_OWNED_PATHS
            and _INDEX_HTML.is_file()
        ):
            return FileResponse(_INDEX_HTML)
        return response

    @app.exception_handler(StarletteHTTPException)
    async def _serve_frontend_or_reraise(
        request: Request, exc: StarletteHTTPException
    ) -> Response:
        """Serves the built frontend for any request none of the routers
        above claimed, instead of a `Mount("/", StaticFiles(...))`.

        ⚠️ A wildcard `Mount` at `"/"` was tried first and reverted: it is
        matched in router *registration order*, so it would sit ahead of
        any route added to `app.router.routes` after this module is
        imported -- exactly what `tests/test_api_lock_contention.py` does,
        appending a throwaway `@app.get(...)` test route at runtime and
        removing it afterward. A `Mount("/")` registered at import time
        would silently swallow that route (and any future one) before
        Starlette's router ever reached it. An **exception handler** only
        ever runs after routing has already failed to match anything
        real, so it can never shadow a route, dynamic or otherwise --
        the same pattern this file already uses for
        `sqlite3.OperationalError` above.

        Only fires when NO route matched at all -- checked via
        `request.scope["route"] is None`, which Starlette only ever
        leaves set once a route's `.matches()` actually succeeded.
        ⚠️ This is deliberately NOT just "status code 404": `views.py`'s
        own `GET /views/{id}` raises a genuine `HTTPException(404)` for a
        deleted view from *inside a matched route*, and that must stay a
        plain JSON 404 -- `request.scope["route"]` is already set to that
        route by the time its handler's exception reaches here, so this
        check tells the two 404s apart without inspecting `exc.detail`
        text. Only ever serves a file for a `GET`/`HEAD` on an unmatched
        path.

        Two cases, told apart by content negotiation, not path shape:
        1. The path matches a real file under `web/dist`
           (`/manifest.webmanifest`, `/sw.js`, `/assets/*.js`), confined
           with `is_relative_to` against path traversal -- served
           unconditionally, since a browser's own asset requests for CSS/
           JS/images never carry `Accept: text/html`.
        2. The path doesn't match a file, but the request's `Accept`
           header actually wants HTML -- real browser navigation (typing
           a URL, a hard refresh, a deep link) always sends
           `Accept: text/html, ...`. This is what lets React Router's own
           client-side paths (`/growth`, `/areas/3`, a deep-linked
           `/create?from=...`) resolve on a hard refresh.

        ⚠️ **Review-fix**: an earlier version served `index.html` for
        *any* unmatched GET/HEAD regardless of what the request actually
        wanted, which meant a genuinely-missing API route (e.g. one of
        the `NOT_YET_ON_SERVER` gaps `apiClient.ts` once documented --
        `GET /areas`, `/goals/overdue`, `/coaching-notes`, ...) silently
        returned a 200 `text/html` response instead of a 404, undetected
        by every hook because each one's own broad `catch` block happened
        to treat that as "empty" rather than a real error. `/areas` is a
        genuine namespace collision -- it is BOTH a React Router page and
        a documented future `GET /areas` API route -- so path shape alone
        can never disambiguate it; `apiClient.ts`'s `request()` now sends
        an explicit `Accept: application/json` on every API call, which
        this handler checks for here.
        """
        route_matched = request.scope.get("route") is not None
        if (
            exc.status_code == 404
            and not route_matched
            and request.method in ("GET", "HEAD")
        ):
            candidate = (_WEB_DIST / request.url.path.lstrip("/")).resolve()
            if candidate.is_file() and candidate.is_relative_to(_WEB_DIST):
                return FileResponse(candidate)
            wants_html = "text/html" in request.headers.get("accept", "")
            if wants_html and _INDEX_HTML.is_file():
                return FileResponse(_INDEX_HTML)

        return await _default_http_exception_handler(request, exc)
