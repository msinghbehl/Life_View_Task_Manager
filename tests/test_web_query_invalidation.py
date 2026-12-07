"""After a write, the web app refreshes everything, from one place.

Every read is a fold over the same logs (LVTM-0006), so any write can move
any number on any screen. Hand-typed per-mutation key lists got this wrong
repeatedly: a key matching nothing (73), lists that went stale as queries
were added, a Create form with no list at all (a new Habit stayed missing
from its Area and Today until a reload, found 2026-11-01). Since then the
single QueryClient built by `web/src/lib/queryClient.ts` invalidates every
query when any mutation settles, and nothing else names keys to refresh.
"""
from __future__ import annotations

import re
from pathlib import Path

WEB_SRC = Path(__file__).resolve().parent.parent / "web" / "src"
OWNER = "lib/queryClient.ts"
# A user-pressed "refresh now" is a read, not a write's follow-up.
ALLOWED_INVALIDATE = {OWNER, "components/shell/StaleDataBanner.tsx"}


def _sources(src: Path) -> list[tuple[str, str]]:
    return [
        (str(p.relative_to(src)), p.read_text())
        for p in sorted([*src.rglob("*.ts"), *src.rglob("*.tsx")])
    ]


def misplaced_cache_control(src: Path = WEB_SRC) -> list[str]:
    problems: list[str] = []
    for rel, text in _sources(src):
        for n, line in enumerate(text.splitlines(), start=1):
            if "new QueryClient(" in line and rel != OWNER:
                problems.append(f"{rel}:{n}: build the client with createQueryClient() from {OWNER}")
            if re.search(r"\binvalidateQueries\(", line) and rel not in ALLOWED_INVALIDATE:
                problems.append(f"{rel}:{n}: drop this -- {OWNER} already refreshes every query after every write")
    return problems


def test_one_query_client_refreshes_everything_after_a_write() -> None:
    owner = (WEB_SRC / OWNER).read_text()
    assert re.search(r"MutationCache\(\{\s*onSettled:\s*\(\)\s*=>\s*client\.invalidateQueries\(\)", owner), (
        f"{OWNER} must invalidate every query when a mutation settles"
    )
    problems = misplaced_cache_control()
    assert not problems, "\n".join(problems)
