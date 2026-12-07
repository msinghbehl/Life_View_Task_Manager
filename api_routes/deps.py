"""Request-scoped dependencies: the DB connection and "today".

⚠️ This is deliberately the one place in the whole codebase allowed to
call the real wall clock (`date.today()`) -- `core/` never does (every
`core` function that needs "today" takes it as an explicit parameter).
`api.py`/`api/` is the HTTP layer sitting above every entity module, and
a request's `today` is genuinely "the actual current date" unless a test
overrides it, which is exactly what FastAPI's dependency-injection
system is for: tests call `app.dependency_overrides[get_today] = lambda:
fixed_date` to pin it, with no monkeypatching of `datetime` anywhere.

The DB connection is opened per-request and closed on teardown -- a
single-user, single-VPS SQLite file in WAL mode tolerates this fine
(LVTM-0005), and it is what lets tests substitute a fixture-managed
temp-file connection via `app.dependency_overrides[get_conn]` without
this module knowing tests exist.

⚠️ **Deliberately does not call `core.db.connect` directly.** FastAPI (via
Starlette/anyio) dispatches sync dependencies and sync route handlers to a
worker-thread pool, and nothing guarantees any two of them -- even within
one request -- land on the *same* thread. `sqlite3.connect`'s default
`check_same_thread=True` makes a connection unusable from any thread
other than the one that created it, which `bot.py`'s single-threaded
long-poll loop never has to think about but this HTTP layer genuinely
does. `core.db.connect` has no reason to expose that knob for its other
caller, so this module opens the connection itself (mirroring
`core.db.connect`'s own WAL/row-factory/foreign-keys setup line for
line) with `check_same_thread=False`, then hands it to the unmodified
`core.db.run_migrations` -- a plain function of a connection, indifferent
to how that connection was opened.
"""
from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import httpx

from core.db import run_migrations
from core.model_caller import ModelCaller
from core.periods import today_pacific
from clients.openrouter import make_model_caller

DB_PATH_ENV_VAR = "LVTM_DB_PATH"
DEFAULT_DB_PATH = "lifeview.db"


def get_db_path() -> Path:
    return Path(os.environ.get(DB_PATH_ENV_VAR, DEFAULT_DB_PATH))


def get_conn() -> Iterator[sqlite3.Connection]:
    """One connection per request, closed on teardown. Migrations run
    once at process startup (`api.py`'s lifespan handler), not on every
    request -- re-checking `schema_version` and glob'ing `migrations/`
    on every single GET was needless I/O that also widened the window
    for lock contention between concurrent requests' own setup work.

    A generator dependency: FastAPI runs everything after the `yield` as
    teardown, regardless of whether the request raised.

    ⚠️ `busy_timeout` set explicitly (10s), mirroring `core.db.connect`'s
    own phase-6 addition -- without it, sustained write contention
    between concurrent requests surfaces as an unhandled
    `sqlite3.OperationalError: database is locked` past sqlite3's
    implicit ~5s default. `api.py` also registers an exception handler
    mapping that error to a clean 503 for whatever contention outlasts
    even this timeout."""
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    try:
        yield conn
    finally:
        conn.close()


def run_startup_migrations() -> None:
    """Called once from `api.py`'s lifespan handler, never per-request.
    Tests never call this -- they migrate their own temp-file/in-memory
    connection directly via the `conn`/`client_factory` fixtures and
    override `get_conn` entirely, so this function touches only the
    real `get_db_path()` file a live deployment actually runs against.
    """
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    try:
        run_migrations(conn)
    finally:
        conn.close()


def get_today() -> date:
    """The real wall-clock date, in Pacific -- see this module's own
    docstring for why this is the one legitimate call site in the HTTP
    layer.

    ⚠️ Was `date.today()`, the host's zone: ticket 42 moved the bot to
    `today_pacific` and ticket 56 moved the browser, and this third reader
    was missed both times. On a UTC host every request from ~4pm Pacific
    on was answered for tomorrow."""
    return today_pacific()


def get_model_caller() -> Iterator[ModelCaller]:
    """⚠️ Ticket 113's one deliberate exception to `api_routes/inbox.py`'s
    documented "today this API process makes zero model calls" (that
    docstring describes the state *before* this phase, not an
    invariant this module must also uphold). The Block Review's
    generate route is the one place this HTTP process calls an LLM
    directly, prose mode (`json_mode=False`, matching `bot.py`'s own
    `prose_model` -- this is free text, not the classifier's
    `response_format: json_object`, and an OpenAI-family fallback model
    400s outright on that combination, see
    `clients.openrouter.call_openrouter`'s own docstring).

    A request-scoped `httpx.Client`, same shape as `get_conn` --
    `generate_block_review` calls the model at most once per request,
    so there is no reason to keep a long-lived client around for this
    process. Tests override this dependency directly
    (`fastapi_app.dependency_overrides[get_model_caller]`), exactly like
    `get_conn`/`get_today`, so no real OpenRouter call is ever made from
    a test."""
    with httpx.Client() as client:
        yield make_model_caller(client, json_mode=False)
