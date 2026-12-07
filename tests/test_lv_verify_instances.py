"""`lv-verify` can run several instances at once, each with its own directory and port (ticket 159 D2).

Only the parts that need no server: where an instance lives, what `env` prints, and the port
claim. `up` itself builds the web app and starts uvicorn; the journeys exercise that.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

LV = Path(__file__).resolve().parent.parent / ".claude" / "skills" / "verify-lifeview" / "scripts" / "lv-verify"


def _lv(runs: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(LV), *args], capture_output=True, text=True, env={**os.environ, "LV_VERIFY_RUNS": str(runs), **env})


def test_with_no_name_the_instance_is_where_it_always_was(tmp_path: Path) -> None:
    out = _lv(tmp_path, "env", LV_VERIFY_PORT="8765").stdout
    assert f"LV_VERIFY_DB={tmp_path}/instance/state/verify.db" in out
    assert "LV_VERIFY_URL=http://127.0.0.1:8765" in out


def test_a_name_gives_its_own_directory_and_database(tmp_path: Path) -> None:
    a = _lv(tmp_path, "env", LV_VERIFY_INSTANCE="j0", LV_VERIFY_PORT="8765").stdout
    b = _lv(tmp_path, "env", LV_VERIFY_INSTANCE="j1", LV_VERIFY_PORT="8766").stdout
    assert f"{tmp_path}/instance-j0/state/verify.db" in a and f"{tmp_path}/instance-j1/state/verify.db" in b
    assert a != b


@pytest.mark.parametrize("name", ["../x", "a b", "j0/../../etc", "x;y"])
def test_a_name_that_could_leave_the_runs_directory_is_refused(tmp_path: Path, name: str) -> None:
    result = _lv(tmp_path, "env", LV_VERIFY_INSTANCE=name)
    assert result.returncode != 0 and "LV_VERIFY_INSTANCE" in result.stderr


def test_two_instances_cannot_claim_one_port(tmp_path: Path) -> None:
    assert _lv(tmp_path, "claim", LV_VERIFY_INSTANCE="j0", LV_VERIFY_PORT="8765").returncode == 0
    second = _lv(tmp_path, "claim", LV_VERIFY_INSTANCE="j1", LV_VERIFY_PORT="8765")
    assert second.returncode != 0
    assert "claimed by instance 'j0'" in second.stderr


def test_instances_on_different_ports_both_claim(tmp_path: Path) -> None:
    assert _lv(tmp_path, "claim", LV_VERIFY_INSTANCE="j0", LV_VERIFY_PORT="8765").returncode == 0
    assert _lv(tmp_path, "claim", LV_VERIFY_INSTANCE="j1", LV_VERIFY_PORT="8766").returncode == 0


def test_down_releases_the_claim_and_a_dead_owners_claim_is_taken_over(tmp_path: Path) -> None:
    assert _lv(tmp_path, "claim", LV_VERIFY_INSTANCE="j0", LV_VERIFY_PORT="8765").returncode == 0
    _lv(tmp_path, "down", LV_VERIFY_INSTANCE="j0", LV_VERIFY_PORT="8765")
    assert _lv(tmp_path, "claim", LV_VERIFY_INSTANCE="j1", LV_VERIFY_PORT="8765").returncode == 0
    (tmp_path / "ports" / "8765" / "pid").write_text("999999")  # a process that is not there
    assert _lv(tmp_path, "claim", LV_VERIFY_INSTANCE="j2", LV_VERIFY_PORT="8765").returncode == 0


def test_down_of_another_instance_leaves_a_claim_alone(tmp_path: Path) -> None:
    assert _lv(tmp_path, "claim", LV_VERIFY_INSTANCE="j0", LV_VERIFY_PORT="8765").returncode == 0
    _lv(tmp_path, "down", LV_VERIFY_INSTANCE="j1", LV_VERIFY_PORT="8765")
    assert _lv(tmp_path, "claim", LV_VERIFY_INSTANCE="j1", LV_VERIFY_PORT="8765").returncode != 0


@pytest.mark.parametrize("port", ["8000", "5173", "4173"])
def test_the_live_and_playwright_ports_are_still_refused(tmp_path: Path, port: str) -> None:
    result = _lv(tmp_path, "claim", LV_VERIFY_PORT=port)
    assert result.returncode != 0 and "belongs to the live API" in result.stderr
