"""`scripts/run-e2e`: which Playwright projects run, and what happens when a web server dies (ticket 159 D1, D4b).

A stand-in `npx` plays Playwright. SIGINT is reset to its default for the script under test: a pytest started
in the background has it ignored, and a bash stand-in cannot trap a signal it inherited as ignored (the real Playwright can). Each attempt follows one line of a plan: finish green, finish
red with a real failure, or hang after a server died (the 2026-11-15 shape: V8 abort in the Vite
dev server, then tests that time out). The stand-in hangs where the real thing would, so a gate
that does not stop it and rerun takes the full minute and the test fails on the clock.
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HANG = "trap 'exit 130' INT; sleep 60 & wait"
FAKE_NPX = r"""#!/bin/bash
T="__T__"
echo "npx $*" >> "$T/npx.log"
mode="$(sed -n "$(wc -l < "$T/npx.log" | tr -d ' ')p" "$T/plan")"
case "$mode" in
  pass) echo "  3 passed (1s)" ;;
  fail) echo "  1) [chromium] > growth.spec.ts:34 > a real failure"; echo "  1 failed"; exit 1 ;;
  log) echo "[WebServer] abort: Lazy deopt after a fast API call with return value is unsupported"; __HANG__ ;;
  refused) echo "Error: page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:4173/today"; __HANG__ ;;
  silent)
    python3 -m http.server "$(cat "$T/port")" --bind 127.0.0.1 >/dev/null 2>&1 & srv=$!
    sleep 3; kill $srv; __HANG__ ;;
esac
"""


@pytest.fixture
def e2e(tmp_path: Path) -> Path:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "web").mkdir()
    shutil.copy(ROOT / "scripts" / "run-e2e", tmp_path / "scripts" / "run-e2e")
    (tmp_path / "bin").mkdir()
    npx = tmp_path / "bin" / "npx"
    npx.write_text(FAKE_NPX.replace("__T__", str(tmp_path)).replace("__HANG__", HANG))
    npx.chmod(0o755)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        (tmp_path / "port").write_text(str(s.getsockname()[1]))
    return tmp_path


def _run(root: Path, plan: list[str], *args: str) -> tuple[subprocess.CompletedProcess[str], list[str], float]:
    (root / "plan").write_text("\n".join(plan) + "\n")
    env = {**os.environ, "PATH": f"{root / 'bin'}:{os.environ['PATH']}", "E2E_PROBE_MISSES": "2", "E2E_PROBE_TIMEOUT": "1", "E2E_POLL": "0.3",
           "E2E_PROBE_URLS": f"http://127.0.0.1:{(root / 'port').read_text()}/"}
    started = time.monotonic()
    result = subprocess.run([str(root / "scripts" / "run-e2e"), *args], capture_output=True, text=True, env=env, timeout=50,
                            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    return result, (root / "npx.log").read_text().splitlines(), time.monotonic() - started


def test_the_whole_run_names_no_project(e2e: Path) -> None:
    result, calls, _ = _run(e2e, ["pass"])
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls == ["npx playwright test"]


def test_quick_runs_chromium_and_mobile_and_nothing_else(e2e: Path) -> None:
    result, calls, _ = _run(e2e, ["pass"], "--quick")
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls == ["npx playwright test --project=chromium --project=mobile"]


def test_a_red_run_with_live_servers_is_a_real_failure_and_is_not_retried(e2e: Path) -> None:
    result, calls, _ = _run(e2e, ["fail", "pass"])
    assert result.returncode == 1
    assert len(calls) == 1
    assert "E2E-WEB-SERVER-DIED" not in result.stdout


@pytest.mark.parametrize("death, cause", [("log", "abort: Lazy deopt"), ("refused", "ERR_CONNECTION_REFUSED"), ("silent", "stopped answering")])
def test_a_dead_server_stops_the_run_names_itself_once_and_the_retry_can_pass(e2e: Path, death: str, cause: str) -> None:
    result, calls, took = _run(e2e, [death, "pass"], "--quick")
    assert result.returncode == 0, result.stdout + result.stderr
    assert calls == ["npx playwright test --project=chromium --project=mobile"] * 2
    named = [line for line in result.stdout.splitlines() if line.startswith("E2E-WEB-SERVER-DIED")]
    assert len(named) == 3 and cause in named[0] and "retry passed" in named[-1]
    assert took < 30, "the gate waited out the hung run instead of stopping it"


def test_a_real_failure_on_the_retry_still_fails(e2e: Path) -> None:
    result, calls, _ = _run(e2e, ["log", "fail"])
    assert result.returncode == 1
    assert len(calls) == 2


def test_a_server_that_dies_again_on_the_retry_fails_and_is_not_retried_twice(e2e: Path) -> None:
    result, calls, _ = _run(e2e, ["log", "log", "pass"])
    assert result.returncode == 1
    assert len(calls) == 2
    assert "died again on the retry" in result.stdout


def test_the_watchdog_watches_the_preview_and_only_the_preview() -> None:
    """Ticket 160 D6: :5173 is gone, so a refused :5173 is not a dead Playwright server and :4173 is."""
    script = (ROOT / "scripts" / "run-e2e").read_text()
    assert 'E2E_PROBE_URLS:-http://localhost:4173/}' in script
    assert "5173|" not in script and "|5173" not in script
    pattern = re.search(r"^REFUSED='(.*)'$", script, re.M)
    assert pattern, "REFUSED pattern missing"
    refused = re.compile(pattern.group(1))
    assert refused.search("Error: page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:4173/today")
    assert refused.search("connect ECONNREFUSED 127.0.0.1:4173")
    assert not refused.search("Error: page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:5173/today")
