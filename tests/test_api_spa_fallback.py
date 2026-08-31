"""`api.py`'s SPA-fallback handler tells real browser navigation apart
from a genuinely-missing API route by content negotiation (`Accept`),
not by path shape -- `/areas` is a real namespace collision (both a
React Router page and a documented future `GET /areas` API route, see
`web/src/lib/gapApi.ts`), so path-based disambiguation can never work
for it. Skipped entirely when `web/dist` hasn't been built, mirroring
`api.py`'s own guard (`_WEB_DIST.is_dir()`)."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import app

_WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

pytestmark = pytest.mark.skipif(
    not _WEB_DIST.is_dir(), reason="web/dist not built -- SPA fallback isn't registered"
)


def test_a_json_accepting_request_to_an_unmatched_path_gets_a_real_404() -> None:
    """The exact bug this test guards: before this fix, ANY unmatched
    GET -- including a genuinely-missing API route -- returned a 200
    `text/html` response (the SPA shell) instead of a 404, so every
    frontend hook's own `catch` block silently treated a real gap as
    'empty' rather than a real error."""
    with TestClient(app) as client:
        response = client.get("/areas", headers={"Accept": "application/json"})
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_a_html_accepting_request_to_the_same_path_gets_the_spa_shell() -> None:
    """Real browser navigation (typing the URL, a hard refresh) to the
    identical path must still resolve to the React Router page."""
    with TestClient(app) as client:
        response = client.get("/areas", headers={"Accept": "text/html"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


def test_a_client_side_route_with_no_backend_route_at_all_still_resolves_for_html() -> None:
    """`/areas/3` has no FastAPI route at all (unlike `/areas`, which is
    also a documented future API route) -- confirms the fallback still
    serves the SPA shell for a purely client-side path on hard refresh."""
    with TestClient(app) as client:
        response = client.get("/areas/3", headers={"Accept": "text/html"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
