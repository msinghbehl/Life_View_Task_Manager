"""The e2e preview never proxies to the live app (ticket 160 D3, D1, D2).

`vite preview` inherits `server.proxy`, which forwards /health, /widgets, /views and /pinning to
127.0.0.1:8000: the live app since the 2026-11-01 cutover. Playwright previews through
`web/vite.e2e.config.ts` instead, so a request a spec forgot to mock fails rather than reading
real data. These tests resolve the configs the way Vite does and read the Playwright config, and
never send a request to :8000.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
RESOLVE = """
import {resolveConfig} from 'vite';
const c = await resolveConfig({configFile: process.argv[1], root: process.cwd(), logLevel: 'silent'}, 'serve', 'production', 'production', true);
console.log(JSON.stringify({proxy: c.preview.proxy ?? {}, plugins: c.plugins.map((p) => p.name)}));
"""

pytestmark = pytest.mark.skipif(not (WEB / "node_modules").is_dir() or not shutil.which("node"), reason="web/node_modules missing")


def _preview(config: str) -> dict:
    out = subprocess.run(["node", "--input-type=module", "-e", RESOLVE, config], cwd=WEB, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def _targets(proxy: dict) -> list[str]:
    return [v if isinstance(v, str) else v.get("target", "") for v in proxy.values()]


def test_the_default_preview_does_proxy_to_the_live_port() -> None:
    """The control: the check below is only meaningful because this config would fail it."""
    assert any(":8000" in t for t in _targets(_preview("vite.config.ts")["proxy"]))


def test_the_e2e_preview_proxies_nothing_and_refuses_unmocked_api_requests() -> None:
    resolved = _preview("vite.e2e.config.ts")
    assert _targets(resolved["proxy"]) == [], "the e2e preview must not proxy anywhere, :8000 is the live app"
    assert "e2e-refuse-unmocked-api" in resolved["plugins"]


def test_playwright_previews_through_the_e2e_config_on_one_server() -> None:
    cfg = (WEB / "playwright.config.ts").read_text()
    assert re.search(r"vite preview --config vite\.e2e\.config\.ts\b", cfg), "the preview must use the e2e config"
    assert cfg.count("webServer") >= 1 and len(re.findall(r"^\s+command:", cfg, re.M)) == 1, "one server only"
    assert "5173" not in cfg and "npm run dev" not in cfg, "no dev server"
    assert "baseURL: 'http://localhost:4173'" in cfg
    assert "reuseExistingServer: false" in cfg
    assert "npm run build" not in cfg.replace("Never `npm run build`", "")


def test_service_workers_are_blocked_everywhere_but_the_offline_spec() -> None:
    assert re.search(r"^\s+serviceWorkers: 'block',", (WEB / "playwright.config.ts").read_text(), re.M)
    allowers = [p.name for p in (WEB / "tests/e2e").glob("*.spec.ts") if "serviceWorkers: 'allow'" in p.read_text()]
    assert allowers == ["offline.spec.ts"]
