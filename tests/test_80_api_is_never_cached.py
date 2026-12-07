"""API reads are never reusable by an HTTP cache (ticket 80).

⚠️ Reported as "my iPhone shows a previous view while my Mac is current —
I completed all tasks today but the phone still shows some pending."
Every JSON response here is a fold read live from the database
(LVTM-0006), so it is stale the moment anything is logged — yet the API
said so nowhere: no `Cache-Control`, no `ETag`, no `Vary`.
"""
from __future__ import annotations

from datetime import date

import pytest

_JSON = {"Accept": "application/json"}
_BROWSER = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}


@pytest.mark.parametrize(
    "path",
    [
        "/widgets/remaining-gauge?all_areas=true",
        "/widgets/queue-count?all_areas=true",
        "/widgets/filtered-list?all_areas=true&status=all&window=today&sort=urgency",
        "/areas",
        "/health",
    ],
)
def test_every_json_read_forbids_caching(conn, client_factory, path):
    r = client_factory(today=date(2026, 9, 15)).get(path, headers=_JSON)
    assert r.status_code == 200, r.text
    assert "no-store" in r.headers.get("cache-control", "")


def test_an_error_response_is_also_uncacheable(conn, client_factory):
    """⚠️ A cached 400 is worse than a cached 200 — it would keep
    reporting a failure that has already been fixed."""
    r = client_factory().get("/economy/forgone-detail?since=nope&until=2026-09-15")
    assert r.status_code == 400
    assert "no-store" in r.headers.get("cache-control", "")


def test_the_spa_shell_stays_cacheable(conn, client_factory):
    """⚠️ The other half. The shell is hash-named build output and SHOULD
    be cached; blanket `no-store` on every response would defeat the
    precache and make every cold launch a full download."""
    r = client_factory().get("/", headers=_BROWSER)
    if r.status_code != 200 or not r.headers["content-type"].startswith("text/html"):
        pytest.skip("web/dist not built -- no shell to serve")
    assert "no-store" not in r.headers.get("cache-control", "")


def test_a_json_path_rewritten_to_the_shell_is_not_marked_no_store(conn, client_factory):
    """⚠️ `/areas` is served as the app for a browser navigation
    (ticket 77). What comes back is then the shell, not an API read, and
    must not inherit the API's `no-store` — this pins the middleware
    ordering that makes that true."""
    r = client_factory().get("/areas", headers=_BROWSER)
    if not r.headers["content-type"].startswith("text/html"):
        pytest.skip("web/dist not built -- no shell to serve")
    assert "no-store" not in r.headers.get("cache-control", "")
