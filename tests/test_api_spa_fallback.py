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


_BROWSER = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


class TestTheAreasNamespaceCollision:
    """⚠️ `/areas` is BOTH a React Router page and a real `GET /areas` API
    route, and the docstring above has said so since phase 7. What was
    missed is that the disambiguation lived in an **exception handler**,
    which only ever runs when *no route matched* — and `/areas` matches.

    So a hard refresh on `/areas` rendered the raw Area list as JSON, and
    refreshing again rendered it again: the collision is deterministic,
    not flaky. It only *looked* intermittent because reaching `/areas` by
    tapping through from the root never asks the server at all — React
    Router handles it client-side (ticket 77).
    """

    def test_a_browser_refresh_on_areas_gets_the_app_not_the_area_list(self) -> None:
        with TestClient(app) as client:
            r = client.get("/areas", headers=_BROWSER)
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/html")
        assert "<!doctype html" in r.text.lower()

    def test_the_same_path_still_serves_json_to_the_app_itself(self) -> None:
        """⚠️ The other half, and the one a careless fix breaks. The SPA
        fetches this very path for its Area names; serving it HTML would
        trade a broken refresh for a broken app."""
        with TestClient(app) as client:
            r = client.get("/areas", headers={"Accept": "application/json"})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("application/json")
        assert isinstance(r.json(), list)

    def test_a_client_sending_no_accept_header_still_gets_json(self) -> None:
        """`curl` and most scripts send `*/*`. Only a request that
        explicitly asks for HTML is redirected to the app."""
        with TestClient(app) as client:
            r = client.get("/areas", headers={"Accept": "*/*"})
        assert r.headers["content-type"].startswith("application/json")

    @pytest.mark.parametrize("path", ["/", "/growth", "/inbox", "/areas/1", "/curate/sweep"])
    def test_every_other_client_route_still_serves_the_app(self, path: str) -> None:
        """Guards against over-correcting: the fix must not disturb the
        routes that already worked, which reach the app through the
        unmatched-404 handler rather than through the middleware."""
        with TestClient(app) as client:
            r = client.get(path, headers=_BROWSER)
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/html")

    @pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
    def test_the_apis_own_browsable_surfaces_are_not_swallowed(self, path: str) -> None:
        """⚠️ `/openapi.json` answers a browser navigation with JSON *by
        definition*, and a rule keyed purely on "JSON + wants HTML" would
        eat it. `/docs` serves its own HTML and must not be replaced by
        the app shell."""
        with TestClient(app) as client:
            r = client.get(path, headers=_BROWSER)
        assert r.status_code == 200
        if path == "/openapi.json":
            assert r.headers["content-type"].startswith("application/json")
        else:
            assert "swagger" in r.text.lower() or "redoc" in r.text.lower()

    def test_a_post_is_never_rewritten_into_the_app(self) -> None:
        """Only GET/HEAD navigate. A form-ish POST that happened to carry
        an HTML `Accept` must still get its real API response, or a failed
        write would be reported as a page."""
        with TestClient(app) as client:
            r = client.post("/entries", json={"allowance_ids": []}, headers=_BROWSER)
        # 422 from Pydantic, 400 from the route's own guard -- either is a
        # real API answer. What matters is that it is not a page.
        assert r.status_code in (400, 422)
        assert r.headers["content-type"].startswith("application/json")
