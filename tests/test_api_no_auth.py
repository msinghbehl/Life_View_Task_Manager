"""No authentication code exists anywhere in the FastAPI app (LVTM-0005).

Zero public ports means there is no login route, no session, no token,
and no auth middleware -- not even a stub "for later". This inspects the
live `app` object's registered routes and middleware stack directly,
rather than trusting a promise in a docstring.
"""
from __future__ import annotations

import api

_AUTH_SHAPED_WORDS = ("login", "logout", "signin", "sign-in", "session", "auth", "token", "password")


def test_no_route_path_is_auth_shaped():
    # ⚠️ Deliberately walks `api.app.openapi()["paths"]`, NOT
    # `api.app.routes` directly: a route registered via
    # `app.include_router(...)` shows up in `app.routes` as an opaque
    # `fastapi.routing._IncludedRouter` with no `.path` attribute, so
    # `getattr(route, "path", "")` silently defaults to `""` for every
    # included router and this test would only ever inspect whatever
    # routes were registered directly on `app` (in this codebase, just
    # `/health` plus FastAPI's own docs routes) -- 13 of this app's 18
    # real paths, all nine widgets plus `/views`/`/pinning`, would never
    # actually be checked. `openapi()["paths"]` is FastAPI's own
    # authoritative, fully-flattened route listing regardless of how
    # deeply nested a route's registration was, so it can't miss one the
    # way a direct `app.routes` walk silently did here.
    #
    # `/docs`, `/redoc` and `/openapi.json` (plus Swagger UI's static
    # `oauth2-redirect` helper page) are FastAPI's own auto-generated
    # interactive-docs routes -- registered unconditionally regardless of
    # whether any OAuth2 flow is actually configured (it never is here),
    # so they are excluded from this scan rather than being a false
    # "this app has auth" signal.
    _DOCS_PREFIXES = ("/docs", "/redoc", "/openapi.json")
    # ⚠️ Ticket 107c added `/sessions*` for a genuinely different noun: a
    # workout Session (`core/training/sessions.py`, migration
    # `0030_training_program_session.sql`) -- not an auth session. LVTM-0005
    # is unaffected (verified directly by the other three tests in this
    # file, none of which this training feature touches), so only the
    # single word "session" is carved out for these specific paths. Every
    # other auth-shaped word -- "login", "token", "password", etc. -- still
    # fails the scan for any path, `/sessions*` included.
    _TRAINING_SESSION_PREFIX = "/sessions"
    schema = api.app.openapi()
    paths = list(schema["paths"])
    assert len(paths) >= 13  # sanity: the real, non-docs route count this app registers
    for path in paths:
        if path.startswith(_DOCS_PREFIXES):
            continue
        lowered = path.lower()
        words = _AUTH_SHAPED_WORDS
        if lowered.startswith(_TRAINING_SESSION_PREFIX):
            words = tuple(w for w in words if w != "session")
        for word in words:
            assert word not in lowered, f"route {path!r} looks auth-shaped (matches {word!r})"


def test_no_auth_middleware_is_installed():
    middleware_names = [m.cls.__name__.lower() for m in api.app.user_middleware]
    for name in middleware_names:
        for word in ("auth", "session", "login"):
            assert word not in name, f"middleware {name!r} looks auth-shaped"


def test_no_security_scheme_registered_in_the_openapi_schema():
    schema = api.app.openapi()
    components = schema.get("components", {})
    assert "securitySchemes" not in components
    assert schema.get("security", []) == []


def test_health_route_requires_no_credentials(client_factory):
    client = client_factory()
    response = client.get("/health")
    assert response.status_code == 200
