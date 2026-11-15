"""`scripts/verify-all`, the one gate, and what `scripts/check.sh` scans (ticket 156 D4, D5).

verify-all runs in a throwaway copy of the repo's layout, with `check.sh` and
`run-journeys` replaced by stand-ins that record how they were called, so the
test sees the gate's own logic: which steps it runs, with which flags, that one
failure stops nothing, and what it prints and exits with. The real thing is run
end to end by hand, and its summary file is cited in the ticket.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_journey_flags import SWEEPS_ITS_OWN_SIZES

ROOT = Path(__file__).resolve().parent.parent
GATE = ROOT / "scripts" / "verify-all"
SKILL = Path(".claude") / "skills" / "verify-lifeview"


def test_the_gate_is_executable_and_parses() -> None:
    assert os.access(GATE, os.X_OK)
    subprocess.run(["bash", "-n", str(GATE)], check=True)


def test_check_sh_scans_only_commit_messages_not_yet_on_main() -> None:
    text = (ROOT / "scripts" / "check.sh").read_text()
    assert re.search(r"privacy_scan\.py .*--upstream main", text)


@pytest.fixture
def mini_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy(GATE, repo / "scripts" / "verify-all")
    journeys = repo / SKILL / "journeys"
    (repo / SKILL / "scripts").mkdir(parents=True)
    journeys.mkdir(parents=True)
    for name in ("alpha", "beta", SWEEPS_ITS_OWN_SIZES):
        (journeys / f"{name}.mjs").write_text("")
    check = repo / "scripts" / "check.sh"
    check.write_text(f'#!/bin/bash\necho "check $*" >> {tmp_path}/calls.log\n[ -f {tmp_path}/check.fail ] && exit 1\nexit 0\n')
    runner = repo / SKILL / "scripts" / "run-journeys"
    runner.write_text(
        "#!/bin/bash\n"
        f'echo "run $1" >> {tmp_path}/calls.log\n'
        'name="${1##* }"\n'
        f'if [ -f {tmp_path}/fail-$name ]; then echo "FAIL  $name  /evidence/$name-bad"; exit 1; fi\n'
        'echo "PASS  $name  /evidence/$name-ok"\n'
    )
    for script in (check, runner, repo / "scripts" / "verify-all"):
        script.chmod(0o755)
    return repo


def _gate(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(repo / "scripts" / "verify-all")], cwd=repo, capture_output=True, text=True)


def _calls(repo: Path) -> list[str]:
    return (repo.parent / "calls.log").read_text().splitlines()


def test_a_green_run_runs_every_step_and_writes_the_summary(mini_repo: Path) -> None:
    result = _gate(mini_repo)
    assert result.returncode == 0, result.stdout + result.stderr
    assert _calls(mini_repo) == [
        "check --e2e",
        "run LV_DEVICE='iPhone 13' LV_SCHEME=light alpha",
        "run LV_DEVICE='iPhone SE' LV_SCHEME=dark alpha",
        "run LV_DEVICE='iPhone 13' LV_SCHEME=light beta",
        "run LV_DEVICE='iPhone SE' LV_SCHEME=dark beta",
        f"run {SWEEPS_ITS_OWN_SIZES}",
    ]
    summaries = list((mini_repo / ".verify-runs").glob("verify-all-*.txt"))
    assert len(summaries) == 1
    table = summaries[0].read_text()
    assert table.count("PASS") >= 7 and "FAIL" not in table.replace("verify-all: PASS", "")
    assert "verify-all: PASS (6 steps)" in table
    assert "/evidence/alpha-ok" in table
    assert f"summary: {summaries[0]}" in result.stdout


def test_one_failure_stops_nothing_and_fails_the_gate(mini_repo: Path) -> None:
    (mini_repo.parent / "check.fail").write_text("")
    (mini_repo.parent / "fail-beta").write_text("")
    result = _gate(mini_repo)
    assert result.returncode != 0
    assert len(_calls(mini_repo)) == 6, "a failing step must not stop the ones after it"
    table = next((mini_repo / ".verify-runs").glob("verify-all-*.txt")).read_text()
    assert "verify-all: FAIL (3 of 6 steps)" in table
    assert re.search(r"FAIL\s+check\.sh --e2e", table)
    assert re.search(r"FAIL\s+journey beta \[iPhone SE dark\]", table)
    assert re.search(r"PASS\s+journey alpha \[iPhone 13 light\]", table)
