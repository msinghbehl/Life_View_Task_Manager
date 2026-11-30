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
    fake.write_text(
        "#!/bin/bash\n"
        f'echo "$* pre-ship=$(ls {tmp_path}/backups/lifeview-pre-ship-*.db 2>/dev/null | wc -l | tr -d " ")"'
        f" >> {tmp_path}/launchctl.log\n"
    )
    fake.chmod(0o755)
    (tmp_path / "health").write_text("ok")
    return {"tmp": tmp_path, "dev": dev, "lv": lv_home, "app": app, "agents": agents,
            "data": lv_home / "data", "backups": tmp_path / "backups"}


def _run(
    sb: dict[str, Path], command: str, check: bool = True, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **(extra_env or {}), "LV_DEV": str(sb["dev"]), "LV_HOME": str(sb["lv"]), "LV_AGENTS": str(sb["agents"]),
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


# --- ship (ticket 156): snapshot before the restart, smoke after it -------------------


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                         check=True, capture_output=True, text=True)
    return out.stdout.strip()


@pytest.fixture
def shippable(sandbox: dict[str, Path]) -> dict[str, Path]:
    """A cut-over sandbox whose app is a git clone one commit behind `origin`,
    with the build and the smoke replaced by recording stand-ins (`LV_BUILD`,
    `LV_SMOKE`) the way `launchctl` is."""
    sb = sandbox
    _run(sb, "cutover")
    _git(sb["dev"], "init", "-q", "-b", "main")  # a real dev tree is a repo; ship's offsite step reads it
    origin = sb["tmp"] / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "-b", "main")
    (origin / "NOTE").write_text("1")
    _git(origin, "add", "NOTE")
    _git(origin, "commit", "-qm", "one")
    _git(sb["app"], "init", "-q", "-b", "main")
    _git(sb["app"], "remote", "add", "origin", str(origin))
    _git(sb["app"], "pull", "-q", "origin", "main")
    (origin / "NOTE").write_text("2")
    _git(origin, "commit", "-qam", "two")
    build = sb["tmp"] / "build"
    build.write_text(f'#!/bin/bash\necho built >> {sb["tmp"]}/build.log\n')
    smoke = sb["tmp"] / "smoke"
    smoke.write_text(
        "#!/bin/bash\n"
        f'echo "$1" > {sb["tmp"]}/smoke.arg\n'
        f'if [ -f {sb["tmp"]}/smoke.fail ]; then echo "FAIL 500 $1/programs/1/next"; exit 1; fi\n'
        'echo "ok   200 /programs"\n'
    )
    for script in (build, smoke):
        script.chmod(0o755)
    (sb["tmp"] / "launchctl.log").unlink()
    return {**sb, "origin": origin, "build": build, "smoke": smoke}


def _ship(
    sb: dict[str, Path], check: bool = True, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    env = {"LV_BUILD": str(sb["build"]), "LV_SMOKE": str(sb["smoke"]), **(extra_env or {})}
    return _run(sb, "ship", check=check, extra_env=env)


def _kickstarts(sb: dict[str, Path]) -> list[str]:
    log = sb["tmp"] / "launchctl.log"
    return [c for c in log.read_text().splitlines() if c.startswith("kickstart")] if log.exists() else []


def test_ship_takes_a_labelled_snapshot_before_the_first_restart(shippable: dict[str, Path]) -> None:
    sb = shippable
    result = _ship(sb)
    new = _git(sb["app"], "rev-parse", "--short", "HEAD")
    snaps = sorted(sb["backups"].glob(f"lifeview-pre-ship-{new}-*.db"))
    assert len(snaps) == 1, list(sb["backups"].iterdir())
    assert _row(snaps[0]) == [(42,)]
    kicks = _kickstarts(sb)
    assert len(kicks) == 2 and all(k.endswith("pre-ship=1") for k in kicks), (
        f"the snapshot must exist before the first kickstart: {kicks}"
    )
    assert str(snaps[0]) in result.stdout
    assert "shipped" in result.stdout


def test_ship_dies_before_restarting_anything_when_the_snapshot_fails(shippable: dict[str, Path]) -> None:
    sb = shippable
    shutil.rmtree(sb["backups"])
    sb["backups"].write_text("a file where the backup directory should be")
    result = _ship(sb, check=False)
    assert result.returncode != 0 and "snapshot" in result.stderr, result.stderr
    assert _kickstarts(sb) == [], "a failed snapshot must not restart anything"
    assert not (sb["tmp"] / "smoke.arg").exists()
    assert _row(sb["data"] / "lifeview.db") == [(42,)]


def test_ship_smokes_the_live_app_with_the_health_urls_base(shippable: dict[str, Path]) -> None:
    sb = shippable
    _ship(sb)
    assert (sb["tmp"] / "smoke.arg").read_text().strip() == f"file://{sb['tmp']}"
    assert (sb["tmp"] / "build.log").read_text().strip() == "built"


def test_a_failing_smoke_fails_the_ship_and_names_the_url_the_old_sha_and_the_snapshot(
    shippable: dict[str, Path],
) -> None:
    sb = shippable
    before = _git(sb["app"], "rev-parse", "--short", "HEAD")
    (sb["tmp"] / "smoke.fail").write_text("")
    result = _ship(sb, check=False)
    assert result.returncode != 0
    snap = next(sb["backups"].glob("lifeview-pre-ship-*.db"))
    assert "/programs/1/next" in result.stderr, result.stderr
    assert before in result.stderr, result.stderr
    assert str(snap) in result.stderr, result.stderr
    assert "shipped" not in result.stdout


# --- doctor: the truth about backups ----------------------------------------------------


def _backup_plist(sb: dict[str, Path], hour: int = 3, minute: int = 0) -> None:
    with open(sb["agents"] / "com.lifeview.backup.plist", "wb") as f:
        plistlib.dump({"Label": "com.lifeview.backup",
                       "StartCalendarInterval": {"Hour": hour, "Minute": minute}}, f)


def _daily(sb: dict[str, Path], hours_old: float) -> Path:
    import time

    sb["backups"].mkdir(exist_ok=True)
    nightly = sb["backups"] / "lifeview-daily-20261113.db"
    nightly.write_bytes(b"x")
    stamp = time.time() - hours_old * 3600
    os.utime(nightly, (stamp, stamp))
    return nightly


def test_doctor_prints_the_backup_schedule_and_the_newest_daily(sandbox: dict[str, Path]) -> None:
    _backup_plist(sandbox)
    _daily(sandbox, hours_old=5)
    out = _run(sandbox, "doctor").stdout
    assert "daily 03:00" in out and "lifeview-daily-20261113.db" in out and "5h old" in out, out
    assert "WARN" not in out
    assert "launchd backup runs from" not in out, "backups have no WorkingDirectory; that line read as off"


def test_doctor_warns_when_the_newest_daily_is_over_26_hours_old(sandbox: dict[str, Path]) -> None:
    _backup_plist(sandbox)
    _daily(sandbox, hours_old=30)
    out = _run(sandbox, "doctor").stdout
    assert "WARN" in out and "30h old" in out, out


def test_doctor_does_not_warn_at_25_hours(sandbox: dict[str, Path]) -> None:
    _backup_plist(sandbox)
    _daily(sandbox, hours_old=25)
    assert "WARN" not in _run(sandbox, "doctor").stdout


def test_doctor_warns_when_the_backup_plist_is_missing(sandbox: dict[str, Path]) -> None:
    (sandbox["agents"] / "com.lifeview.backup.plist").unlink()
    _daily(sandbox, hours_old=1)
    out = _run(sandbox, "doctor").stdout
    assert "WARN" in out and "plist" in out, out


def test_doctor_warns_when_there_is_no_daily_at_all(sandbox: dict[str, Path]) -> None:
    _backup_plist(sandbox)
    out = _run(sandbox, "doctor").stdout
    assert "WARN" in out and "no lifeview-daily" in out, out
