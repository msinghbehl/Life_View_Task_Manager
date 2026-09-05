"""`api.py`'s SPA-fallback handler tells real browser navigation apart
from a genuinely-missing API route by content negotiation (`Accept`),
not by path shape.

⚠️ This test's "genuinely-missing API route" example has had to move
twice already: `/areas` (a real namespace collision -- both a React
Router page and a documented future `GET /areas` API route) until
`api_routes/areas.py` implemented it, then `/goals/overdue` until
`api_routes/goals_overdue.py` implemented it, then `/sweep/preview`
until `api_routes/sweep.py` implemented it too. Every route
`web/src/lib/gapApi.ts` once documented as `NOT_YET_ON_SERVER` is now
real, so there is no remaining genuine gap left to use as a realistic
example -- this test now points at a deliberately synthetic,
never-to-be-implemented path instead. The disambiguation logic under
test doesn't care whether the path is realistic, only that it is
genuinely unmatched and that the `Accept` header decides the response,
not path shape. Skipped entirely when `web/dist` hasn't been built,
mirroring `api.py`'s own guard (`_WEB_DIST.is_dir()`)."""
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
        response = client.get(
            "/definitely-not-a-real-route", headers={"Accept": "application/json"}
        )
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_a_html_accepting_request_to_the_same_path_gets_the_spa_shell() -> None:
    """Real browser navigation (typing the URL, a hard refresh) to the
    identical path must still resolve to the React Router page -- even
    though `/definitely-not-a-real-route` has no client-side route of
    its own either; disambiguation is purely by `Accept`, not by path
    shape."""
    with TestClient(app) as client:
        response = client.get("/definitely-not-a-real-route", headers={"Accept": "text/html"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


def test_a_client_side_route_with_no_backend_route_at_all_still_resolves_for_html() -> None:
    """`/areas/3` has no FastAPI route at all -- confirms the fallback
    still serves the SPA shell for a purely client-side path on hard
    refresh."""
    with TestClient(app) as client:
        response = client.get("/areas/3", headers={"Accept": "text/html"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
