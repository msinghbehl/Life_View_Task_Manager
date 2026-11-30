"""`deploy.sh ship` makes the offsite copy after a good smoke test, and
`doctor` reports it (ticket 157 D6). Runs the real `scripts/deploy.sh` in
`test_deploy.py`'s sandbox, with the offsite step either a recording stand-in
(`LV_OFFSITE_CMD`) or, once, the real `scripts/offsite.sh` against a local
bare repo and a stub `gh`."""
from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from tests import test_deploy
from tests.test_deploy import _git, _kickstarts, _run, _ship
from tests.test_offsite import TABLES, all_objects, fold

sandbox, shippable = test_deploy.sandbox, test_deploy.shippable

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="launchd tooling is macOS-only")


def _stand_in(sb: dict[str, Path], fails: bool = False) -> dict[str, str]:
    stub = sb["tmp"] / "offsite"
    stub.write_text("#!/bin/bash\n"
                    f'echo "$*" >> {sb["tmp"]}/offsite.log\n'
                    + ('echo "  D4 after:  secrets: email 1"\necho "offsite: REFUSED: the sky fell" >&2\nexit 1\n'
                       if fails else 'echo "  offsite copy pushed"\n'))
    stub.chmod(0o755)
    return {"LV_OFFSITE": "1", "LV_OFFSITE_CMD": str(stub)}


def _offsite_calls(sb: dict[str, Path]) -> list[str]:
    log = sb["tmp"] / "offsite.log"
    return log.read_text().splitlines() if log.exists() else []


def test_a_good_ship_runs_the_offsite_copy_after_the_smoke(shippable: dict[str, Path]) -> None:
    sb = shippable
    result = _ship(sb, extra_env=_stand_in(sb))
    assert result.returncode == 0, result.stderr
    [call] = _offsite_calls(sb)
    assert call.startswith("push") and f"--repo {sb['dev']}" in call and str(sb["data"] / "lifeview.db") in call
    assert result.stdout.index("shipped") < result.stdout.index("offsite copy pushed")


def test_a_failing_smoke_never_makes_an_offsite_copy(shippable: dict[str, Path]) -> None:
    sb = shippable
    (sb["tmp"] / "smoke.fail").write_text("")
    assert _ship(sb, check=False, extra_env=_stand_in(sb)).returncode != 0
    assert _offsite_calls(sb) == []


def test_a_failed_offsite_copy_fails_the_ship_loudly_and_undoes_nothing(shippable: dict[str, Path]) -> None:
    sb = shippable
    result = _ship(sb, check=False, extra_env=_stand_in(sb, fails=True))
    new = _git(sb["app"], "rev-parse", "--short", "HEAD")
    assert result.returncode != 0
    assert f"shipped {new}, but the OFFSITE COPY FAILED: offsite: REFUSED: the sky fell" in result.stderr
    assert _git(sb["app"], "rev-parse", "HEAD") == _git(sb["origin"], "rev-parse", "HEAD"), "the ship stays"
    assert len(_kickstarts(sb)) == 2 and list(sb["backups"].glob("lifeview-pre-ship-*.db"))


def test_lv_offsite_0_skips_the_copy_and_says_so(shippable: dict[str, Path]) -> None:
    sb = shippable
    result = _ship(sb, extra_env={**_stand_in(sb), "LV_OFFSITE": "0"})
    assert "offsite copy skipped (LV_OFFSITE=0)" in result.stdout
    assert _offsite_calls(sb) == []


def test_a_ship_with_no_remote_configured_says_it_skipped(shippable: dict[str, Path]) -> None:
    result = _ship(shippable, extra_env={"LV_OFFSITE": "1"})
    assert "offsite copy SKIPPED: no remote configured" in result.stdout


def test_the_real_copy_after_a_ship_is_scrubbed_and_doctor_reports_it(shippable: dict[str, Path]) -> None:
    sb = shippable
    secret = "Plumtwizzle Rows"
    (sb["dev"] / "a.md").write_text(f"{secret}\n")
    _git(sb["dev"], "add", "a.md")
    _git(sb["dev"], "commit", "-qm", f"about {secret}")
    (sb["dev"] / "a.md").write_text("nothing\n")
    _git(sb["dev"], "commit", "-qam", "clean")
    remote = sb["tmp"] / "offsite.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    _git(sb["dev"], "config", "lifeview.offsite", str(remote))
    conn = sqlite3.connect(sb["data"] / "lifeview.db")
    for table in TABLES:
        col, extra = ("label", ", seeded INTEGER DEFAULT 0") if table == "area" else ("name", "")
        conn.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY AUTOINCREMENT, {col} TEXT{extra})")
    conn.execute("INSERT INTO habit (name) VALUES (?)", (secret,))
    conn.commit()
    conn.close()
    gh = sb["tmp"] / "gh"
    gh.write_text("#!/bin/bash\necho true\n")
    gh.chmod(0o755)
    (sb["tmp"] / "t").mkdir()
    env = {"LV_OFFSITE": "1", "LV_GH": str(gh), "TMPDIR": str(sb["tmp"] / "t")}

    result = _ship(sb, extra_env=env)
    assert "offsite copy pushed" in result.stdout, result.stdout
    assert fold(secret) not in all_objects(remote) and fold(secret) not in fold(result.stdout + result.stderr)
    assert _git(sb["dev"], "rev-parse", "main^{tree}") == subprocess.run(
        ["git", "--git-dir", str(remote), "rev-parse", "main^{tree}"],
        check=True, capture_output=True, text=True).stdout.strip()
    doctor = _run(sb, "doctor", extra_env=env).stdout
    assert "private: yes" in doctor and "up to date" in doctor, doctor
    assert (sb["lv"] / "offsite.last").exists()
