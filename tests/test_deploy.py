"""`scripts/deploy.sh` cutover and rollback, run for real in a sandbox.

The cutover moves the live database and rewrites the launchd plists, so it
is the one script here whose bug costs data. Every path and the
`launchctl`/`curl` targets are overridable (`LV_*`), so this drives the
actual script against a sandbox dev tree, LaunchAgents dir and app, with a
real SQLite file and the real `scripts/backup.py`. Only `launchctl` is
faked, and it records its calls. macOS only (`plutil`, `PlistBuddy`).
"""
from __future__ import annotations

import os
import plistlib
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "deploy.sh"
pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="launchd tooling is macOS-only")


def test_the_script_parses() -> None:
    subprocess.run(["bash", "-n", str(SCRIPT)], check=True)


@pytest.fixture
def sandbox(tmp_path: Path) -> dict[str, Path]:
    dev, lv_home, agents = tmp_path / "dev", tmp_path / "lv", tmp_path / "agents"
    app = lv_home / "app"
    (dev / "deploy").mkdir(parents=True)
    shutil.copytree(ROOT / "deploy" / "launchd", dev / "deploy" / "launchd")
    (dev / ".env").write_text("TELEGRAM_BOT_TOKEN=fake-token\nLVTM_DB_PATH=lifeview.db\n")
    # The row lives only in the WAL, as after a killed process: a cutover
    # that moved lifeview.db without checkpointing or carrying -wal loses it.
    subprocess.run([sys.executable, "-c", (
        "import os, sqlite3, sys; c = sqlite3.connect(sys.argv[1]); "
        "c.execute('PRAGMA journal_mode = WAL'); c.execute('PRAGMA wal_autocheckpoint = 0'); "
        "c.execute('CREATE TABLE t (x INTEGER)'); c.execute('INSERT INTO t VALUES (42)'); "
        "c.commit(); os._exit(0)"), str(dev / "lifeview.db")], check=True)
    assert (dev / "lifeview.db-wal").stat().st_size > 0

    # The app as `setup` leaves it, minus the clone and the npm build.
    (app / "web" / "dist").mkdir(parents=True)
    (app / "web" / "dist" / "index.html").write_text("<!doctype html>")
    (app / ".venv" / "bin").mkdir(parents=True)
    (app / ".venv" / "bin" / "python").symlink_to(sys.executable)
    for pkg in ("scripts", "core", "migrations"):
        (app / pkg).symlink_to(ROOT / pkg)

    # What launchd has installed today: services that run the dev tree.
    agents.mkdir()
    for svc in ("api", "bot", "backup"):
        with open(agents / f"com.lifeview.{svc}.plist", "wb") as f:
            plistlib.dump({"Label": f"com.lifeview.{svc}", "WorkingDirectory": str(dev)}, f)

    fake = tmp_path / "launchctl"
    fake.write_text(f'#!/bin/bash\necho "$*" >> {tmp_path}/launchctl.log\n')
    fake.chmod(0o755)
    (tmp_path / "health").write_text("ok")
    return {"tmp": tmp_path, "dev": dev, "lv": lv_home, "app": app, "agents": agents,
            "data": lv_home / "data", "backups": tmp_path / "backups"}


def _run(sb: dict[str, Path], command: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "LV_DEV": str(sb["dev"]), "LV_HOME": str(sb["lv"]), "LV_AGENTS": str(sb["agents"]),
           "LV_BACKUPS": str(sb["backups"]), "LV_LAUNCHCTL": str(sb["tmp"] / "launchctl"),
           "LV_HEALTH_URL": f"file://{sb['tmp'] / 'health'}", "LV_HOLD_WAIT": "2"}
    result = subprocess.run(["bash", str(SCRIPT), command], env=env, capture_output=True, text=True)
    if check:
        assert result.returncode == 0, result.stderr + result.stdout
    return result


def _workdir(sb: dict[str, Path], svc: str) -> str:
    with open(sb["agents"] / f"com.lifeview.{svc}.plist", "rb") as f:
        return plistlib.load(f).get("WorkingDirectory", "")


def _row(db: Path) -> list[tuple[int]]:
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT x FROM t").fetchall()
    finally:
        conn.close()


def test_cutover_moves_the_data_and_switches_every_service(sandbox: dict[str, Path]) -> None:
    sb = sandbox
    _run(sb, "cutover")

    assert _row(sb["data"] / "lifeview.db") == [(42,)]
    assert not (sb["dev"] / "lifeview.db").exists(), "two live databases is the failure this prevents"
    env = (sb["app"] / ".env").read_text().splitlines()
    assert [line for line in env if line.startswith("LVTM_DB_PATH=")] == [f"LVTM_DB_PATH={sb['data'] / 'lifeview.db'}"]
    assert "TELEGRAM_BOT_TOKEN=fake-token" in env
    assert oct((sb["app"] / ".env").stat().st_mode & 0o777) == "0o600"
    assert _workdir(sb, "api") == _workdir(sb, "bot") == str(sb["app"])
    with open(sb["agents"] / "com.lifeview.backup.plist", "rb") as f:
        backup_args = plistlib.load(f)["ProgramArguments"]
    assert str(sb["data"] / "lifeview.db") in backup_args and str(sb["backups"]) in backup_args
    assert list(sb["backups"].iterdir()), "cutover must snapshot before it moves anything"
    calls = (sb["tmp"] / "launchctl.log").read_text().splitlines()
    assert [c.split()[0] for c in calls] == ["bootout"] * 3 + ["bootstrap"] * 3

    again = _run(sb, "cutover", check=False)
    assert again.returncode != 0 and "already cut over" in again.stderr


def _write_and_die(db: Path, value: int) -> None:
    """Commit a row and exit without closing, as a killed process does, so
    the row is in the WAL only. A move that drops the WAL drops it."""
    subprocess.run([sys.executable, "-c", (
        "import os, sqlite3, sys; c = sqlite3.connect(sys.argv[1]); "
        "c.execute('PRAGMA wal_autocheckpoint = 0'); "
        f"c.execute('INSERT INTO t VALUES ({value})'); c.commit(); os._exit(0)"), str(db)], check=True)
    assert Path(f"{db}-wal").stat().st_size > 0


def test_rollback_restores_the_dev_tree_exactly(sandbox: dict[str, Path]) -> None:
    """Rollback has no backup step before its move (cutover does, and that
    open folds the WAL by itself), so this is where carrying the WAL counts."""
    sb = sandbox
    _run(sb, "cutover")
    _write_and_die(sb["data"] / "lifeview.db", 43)
    _run(sb, "rollback")
    assert _row(sb["dev"] / "lifeview.db") == [(42,), (43,)]
    assert not (sb["data"] / "lifeview.db").exists()
    assert _workdir(sb, "api") == _workdir(sb, "bot") == str(sb["dev"])
    ship = _run(sb, "ship", check=False)
    assert ship.returncode != 0 and "not cut over" in ship.stderr


def test_cutover_runs_after_tonights_backup_already_exists(sandbox: dict[str, Path]) -> None:
    """The first real cutover died at step 1: the 3am job had written
    today's `lifeview-daily-<date>.db`, and the cutover's own snapshot asked
    for the same name. The sandbox's backup dir used to start empty."""
    sb = sandbox
    sb["backups"].mkdir()
    from datetime import datetime
    from zoneinfo import ZoneInfo

    stamp = datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y%m%d")
    nightly = sb["backups"] / f"lifeview-daily-{stamp}.db"
    nightly.write_bytes(b"tonight's backup")
    _run(sb, "cutover")
    assert nightly.read_bytes() == b"tonight's backup"
    assert [p.name for p in sb["backups"].glob("lifeview-pre-cutover-*.db")], "cutover must still snapshot"
    assert _row(sb["data"] / "lifeview.db") == [(42,)]


def test_cutover_refuses_an_app_behind_main(sandbox: dict[str, Path]) -> None:
    """A fix on main reaches the live app only through setup's pull, so
    cutting over a stale app would ship code that is not main."""
    sb = sandbox
    for repo, note in ((sb["dev"], "main"), (sb["app"], "stale")):
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        (repo / "NOTE").write_text(note)
        subprocess.run(["git", "-C", str(repo), "add", "NOTE"], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
                        "commit", "-qm", note], check=True)
    result = _run(sb, "cutover", check=False)
    assert result.returncode != 0 and "run setup" in result.stderr
    assert _row(sb["dev"] / "lifeview.db") == [(42,)]


def test_cutover_never_overwrites_a_database_already_at_the_destination(sandbox: dict[str, Path]) -> None:
    sb = sandbox
    sb["data"].mkdir(parents=True)
    (sb["data"] / "lifeview.db").write_text("someone else's")
    result = _run(sb, "cutover", check=False)
    assert result.returncode != 0 and "refusing to overwrite" in result.stderr
    assert _row(sb["dev"] / "lifeview.db") == [(42,)], "the source must be untouched"


def test_cutover_refuses_while_something_holds_the_database(sandbox: dict[str, Path]) -> None:
    sb = sandbox
    holder = sqlite3.connect(sb["dev"] / "lifeview.db")
    try:
        holder.execute("SELECT 1").fetchall()
        result = _run(sb, "cutover", check=False)
    finally:
        holder.close()
    assert result.returncode != 0 and "still has" in result.stderr
    assert _row(sb["dev"] / "lifeview.db") == [(42,)]


def test_the_templates_keep_every_key_the_installed_plists_have() -> None:
    """A template that silently dropped KeepAlive would cut over to a
    service that never restarts. Compared against this machine's installed
    plists when they exist."""
    installed = Path.home() / "Library" / "LaunchAgents"
    for svc in ("api", "bot", "backup"):
        current = installed / f"com.lifeview.{svc}.plist"
        if not current.exists():
            pytest.skip("no installed launchd plists on this machine")
        template = (ROOT / "deploy" / "launchd" / f"com.lifeview.{svc}.plist.in").read_text()
        for token in ("@APP@", "@DATA@", "@LOGS@", "@BACKUPS@"):
            template = template.replace(token, "/x")
        with open(current, "rb") as f:
            assert set(plistlib.loads(template.encode())) >= set(plistlib.load(f)), svc
