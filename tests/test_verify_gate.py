"""`scripts/verify-all`, the one gate, and what `scripts/check.sh` scans (ticket 156 D4, D5; 159 D1-D3).

verify-all runs in a throwaway copy of the repo's layout, with `check.sh` and
`run-journeys` replaced by stand-ins that record how they were called, so the
test sees the gate's own logic: which steps it runs, with which flags, that one
failure stops nothing, that journeys overlap yet print in a fixed order on their own
instances and ports, and what it prints and exits with. The real thing is run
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


def test_check_sh_hands_playwright_to_run_e2e_whole_or_quick() -> None:
    text = (ROOT / "scripts" / "check.sh").read_text()
    assert re.search(r"--e2e\)\s+step [^\n]*\n\s+scripts/run-e2e\n", text)
    assert re.search(r"--e2e-quick\)\s+step [^\n]*\n\s+scripts/run-e2e --quick\n", text)
    assert "playwright test" not in text, "check.sh must not reach around run-e2e"


STUB_RUNNER = r"""#!/bin/bash
# stand-in for run-journeys: records how it was called, and is strict about what it is given
T="$1"; shift
name="${1##* }"
echo "run $1" >> "$T/calls.log"
echo "$name ${LV_VERIFY_INSTANCE:-} ${LV_VERIFY_PORT:-}" >> "$T/envs.log"
if ! mkdir "$T/port-$LV_VERIFY_PORT" 2>/dev/null; then echo "FAIL  $name  /evidence/$name-port-shared"; exit 1; fi
if ! mkdir "$T/inst-$LV_VERIFY_INSTANCE" 2>/dev/null; then echo "FAIL  $name  /evidence/$name-instance-shared"; exit 1; fi
if [ -f "$T/barrier" ]; then
  touch "$T/in-$$"
  for _ in $(seq 1 100); do [ "$(ls "$T" | grep -c '^in-')" -ge "$(cat "$T/barrier")" ] && break; sleep 0.1; done
  if [ "$(ls "$T" | grep -c '^in-')" -lt "$(cat "$T/barrier")" ]; then echo "FAIL  $name  /evidence/$name-never-concurrent"; exit 1; fi
fi
[ "$name" = alpha ] && sleep 1
echo "$1" >> "$T/finished.log"
rmdir "$T/port-$LV_VERIFY_PORT" "$T/inst-$LV_VERIFY_INSTANCE"
if [ -f "$T/fail-$name" ]; then echo "FAIL  $name  /evidence/$name-bad"; exit 1; fi
echo "PASS  $name  /evidence/$name-ok"
"""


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
    runner.write_text(STUB_RUNNER.replace('T="$1"; shift', f'T="{tmp_path}"'))
    for script in (check, runner, repo / "scripts" / "verify-all"):
        script.chmod(0o755)
    return repo


def _gate(repo: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(repo / "scripts" / "verify-all"), *args], cwd=repo, capture_output=True, text=True, env={**os.environ, **env})


def _calls(repo: Path) -> list[str]:
    return (repo.parent / "calls.log").read_text().splitlines()


def _table(repo: Path) -> str:
    return next((repo / ".verify-runs").glob("verify-all-*.txt")).read_text()


def _rows(repo: Path) -> list[str]:
    return re.findall(r"^(?:PASS|FAIL)\s+(.+?)\s{2,}", _table(repo), re.M)


ALL = ["alpha [iPhone 13 light]", "alpha [iPhone SE dark]", "beta [iPhone 13 light]", "beta [iPhone SE dark]"]


def test_a_green_run_runs_every_step_and_writes_the_summary(mini_repo: Path) -> None:
    result = _gate(mini_repo, LV_JOURNEY_JOBS="1")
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
    assert "acceptance run" in table and "NOT an acceptance run" not in table
    assert f"summary: {summaries[0]}" in result.stdout


def test_one_failure_stops_nothing_and_fails_the_gate(mini_repo: Path) -> None:
    (mini_repo.parent / "check.fail").write_text("")
    (mini_repo.parent / "fail-beta").write_text("")
    result = _gate(mini_repo)
    assert result.returncode != 0
    assert len(_calls(mini_repo)) == 6, "a failing step must not stop the ones after it"
    table = _table(mini_repo)
    assert "verify-all: FAIL (3 of 6 steps)" in table
    assert re.search(r"FAIL\s+check\.sh --e2e", table)
    assert re.search(r"FAIL\s+journey beta \[iPhone SE dark\]", table)
    assert re.search(r"PASS\s+journey alpha \[iPhone 13 light\]", table)


def test_quick_runs_the_quick_playwright_and_says_it_is_not_an_acceptance_run(mini_repo: Path) -> None:
    result = _gate(mini_repo, "--quick")
    assert result.returncode == 0, result.stdout + result.stderr
    assert _calls(mini_repo)[0] == "check --e2e-quick"
    assert len([c for c in _calls(mini_repo) if c.startswith("run ")]) == 5, "--quick still runs every journey"
    table = _table(mini_repo)
    assert "NOT an acceptance run" in table.splitlines()[1]
    assert re.search(r"^verify-all: PASS \(6 steps\) -- NOT an acceptance run$", table, re.M)
    assert re.search(r"PASS\s+check\.sh --e2e-quick", table)


def test_a_failure_in_quick_still_fails_the_gate(mini_repo: Path) -> None:
    (mini_repo.parent / "fail-alpha").write_text("")
    assert _gate(mini_repo, "--quick").returncode != 0


@pytest.mark.parametrize("fails", [False, True])
def test_a_dead_web_server_run_e2e_named_shows_on_the_check_row_pass_or_fail(mini_repo: Path, fails: bool) -> None:
    check = mini_repo / "scripts" / "check.sh"
    check.write_text(f'#!/bin/bash\necho "E2E-WEB-SERVER-DIED: its log says: abort: Lazy deopt"\nexit {1 if fails else 0}\n')
    _gate(mini_repo)
    row = next(r for r in _table(mini_repo).splitlines() if "check.sh --e2e" in r)
    assert row.startswith("FAIL" if fails else "PASS") and "E2E-WEB-SERVER-DIED: its log says: abort: Lazy deopt" in row


def test_an_unknown_flag_is_refused_before_anything_runs(mini_repo: Path) -> None:
    result = _gate(mini_repo, "--fast")
    assert result.returncode == 2 and "usage" in result.stderr
    assert not (mini_repo.parent / "calls.log").exists()


def test_journeys_run_at_the_same_time(mini_repo: Path) -> None:
    (mini_repo.parent / "barrier").write_text("5")  # each journey waits for all five: sequential runs time out
    result = _gate(mini_repo, LV_JOURNEY_JOBS="5")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "never-concurrent" not in _table(mini_repo)


def test_the_table_keeps_journey_order_whatever_order_they_finish_in(mini_repo: Path) -> None:
    result = _gate(mini_repo, LV_JOURNEY_JOBS="5")  # alpha sleeps, so it finishes after beta
    assert result.returncode == 0, result.stdout + result.stderr
    finished = (mini_repo.parent / "finished.log").read_text().splitlines()
    assert finished[-1].endswith("alpha") and finished[0].split()[-1] != "alpha", "the stub no longer finishes out of order"
    assert _rows(mini_repo) == [
        "check.sh --e2e", *(f"journey {n}" for n in ALL), f"journey {SWEEPS_ITS_OWN_SIZES} [its own sizes both]",
    ]


def test_no_two_running_journeys_share_a_port_or_an_instance(mini_repo: Path) -> None:
    result = _gate(mini_repo, LV_JOURNEY_JOBS="2")  # 5 journeys through 2 slots: slots are reused
    assert result.returncode == 0, result.stdout + result.stderr
    assert "shared" not in _table(mini_repo)
    seen = [line.split() for line in (mini_repo.parent / "envs.log").read_text().splitlines()]
    assert len(seen) == 5
    assert {inst for _, inst, _ in seen} == {"j0", "j1"}
    assert {int(port) for _, _, port in seen} == {8765, 8766}
    assert not {8000, 5173, 4173} & {int(port) for _, _, port in seen}


@pytest.mark.parametrize("env", [{"LV_JOURNEY_PORT_BASE": "5172", "LV_JOURNEY_JOBS": "2"}, {"LV_JOURNEY_PORT_BASE": "7999"},
                                 {"LV_JOURNEY_JOBS": "0"}, {"LV_JOURNEY_JOBS": "many"}])
def test_a_port_range_that_touches_a_live_port_or_a_bad_job_count_is_refused(mini_repo: Path, env: dict[str, str]) -> None:
    result = _gate(mini_repo, **{"LV_JOURNEY_JOBS": "4", **env})
    assert result.returncode == 2, result.stdout + result.stderr
    assert not (mini_repo.parent / "calls.log").exists()
