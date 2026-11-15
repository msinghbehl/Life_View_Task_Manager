#!/usr/bin/env python3
"""Read-only smoke test of a running Life View app (ticket 156 D2).

    python scripts/smoke.py http://127.0.0.1:8000

`scripts/deploy.sh ship` runs this after the restart, because `GET /health`
answers on a server whose Today or Train page is broken. A fixed list of GETs,
each of which must answer 200 with the shape the app reads from it: what
Today reads, what Growth reads, the first Program's next Card and today's
Session preview, and the SPA shell on `/` and on one client route. One line
per URL; exits 1 on the first failure, naming it.

⚠️ **It must never write.** Every request is a GET, and `GET /sessions/today`
is the preview, which opens no Session (`api_routes/training_sessions.py`).
`tests/test_smoke.py` compares the database byte for byte around a run.
Never add a probe that has a side effect, and never point a test at the live
app.

⚠️ The default fetcher shells out to `curl`, as `deploy.sh` already does.
`scripts/` may not import an HTTP library (`tests/test_package_layering.py`):
the network is touched only by `clients/` and the wiring beside it.
"""
from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.periods import today_pacific  # noqa: E402

#: (method, url, accept header) -> (HTTP status, body). Status 0 means no answer.
Fetch = Callable[[str, str, str], tuple[int, str]]

JSON = "application/json"
HTML = "text/html"
SPA_SHELL = "<!doctype html"


def curl_fetch(method: str, url: str, accept: str) -> tuple[int, str]:
    done = subprocess.run(
        ["curl", "-sS", "--max-time", "20", "-X", method, "-H", f"Accept: {accept}",
         "-w", "\n%{http_code}", url],
        capture_output=True, text=True,
    )
    if done.returncode != 0:
        return 0, done.stderr.strip()
    body, _, code = done.stdout.rpartition("\n")
    return int(code), body


def _json(body: str) -> Any:
    try:
        return json.loads(body)
    except ValueError:
        return None


def _has_keys(*keys: str) -> Callable[[str], str | None]:
    def check(body: str) -> str | None:
        data = _json(body)
        if not isinstance(data, dict):
            return "not a JSON object"
        missing = [k for k in keys if k not in data]
        return f"missing {', '.join(missing)}" if missing else None
    return check


def _is_list(body: str) -> str | None:
    return None if isinstance(_json(body), list) else "not a JSON list"


def _is_shell(body: str) -> str | None:
    return None if body.lstrip().lower().startswith(SPA_SHELL) else "not the SPA's HTML shell"


def _session_preview(body: str) -> str | None:
    data = _json(body)
    if not isinstance(data, dict) or data.get("status") not in {"open", "preview"}:
        return "status is neither open nor preview"
    return None


def _check(path: str, accept: str, shape: Callable[[str], str | None]) -> tuple[str, str, Callable[[str], str | None]]:
    return path, accept, shape


def _front_probes() -> list[tuple[str, str, Callable[[str], str | None]]]:
    today = today_pacific()
    window = f"since={today.replace(day=1)}&until={today}"
    return [
        _check("/widgets/remaining-gauge?all_areas=true", JSON, _has_keys("items")),
        _check("/widgets/filtered-list?all_areas=true&status=Open&window=today", JSON, _has_keys("items")),
        _check("/widgets/streak-panel?entity_kind=habit&all_areas=true", JSON, _has_keys("items")),
        _check(f"/economy/growth?{window}", JSON, _has_keys("since", "growth_xp")),
        _check(f"/widgets/heatmap?{window}&all_areas=true", JSON, _has_keys("items")),
    ]


def _probe(base: str, fetch: Fetch, probe: tuple[str, str, Callable[[str], str | None]], say: Callable[[str], None]) -> str | None:
    path, accept, shape = probe
    status, body = fetch("GET", f"{base}{path}", accept)
    if status != 200:
        say(f"FAIL {status} {path}" + ("" if status else f"  ({body})"))
        return None
    problem = shape(body)
    if problem:
        say(f"FAIL 200 {path}  ({problem})")
        return None
    say(f"ok   200 {path}")
    return body


def run(base: str, fetch: Fetch = curl_fetch, say: Callable[[str], None] = print) -> int:
    base = base.rstrip("/")
    for probe in _front_probes():
        if _probe(base, fetch, probe, say) is None:
            return 1
    programs = _probe(base, fetch, _check("/programs", JSON, _is_list), say)
    if programs is None:
        return 1
    rows = _json(programs)
    if rows and isinstance(rows[0], dict) and "id" in rows[0]:
        pid = rows[0]["id"]
        training = [
            _check(f"/programs/{pid}/next", JSON, _has_keys("cards", "session_open")),
            _check(f"/sessions/today?program_id={pid}", JSON, _session_preview),
        ]
        if any(_probe(base, fetch, p, say) is None for p in training):
            return 1
    else:
        say("skip     /programs/{id}/next and /sessions/today: no Program yet")
    for path in ("/", "/train"):
        if _probe(base, fetch, _check(path, HTML, _is_shell), say) is None:
            return 1
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: smoke.py BASE_URL\n")
        return 2
    return run(argv[1])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
