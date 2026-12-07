"""`scripts/offsite.sh`: a private, scrubbed, full-history copy of `main`
(ticket 157), driven for real against a scratch repo, a fixture database of
invented names, a local bare repo standing in for the private remote, and a
stub `gh`. Nothing here touches the network or this checkout.

The oracle is independent of the code under test: after a push, every object
in the remote (commits, trees, blobs, tags) is read back and searched for
every planted name, case-folded.
"""
from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
OFFSITE = ROOT / "scripts" / "offsite.sh"

#: Invented. Each sits on a different surface of the scratch history.
IN_OLD_BLOB = "Zorblax Sprints"
LOWERED_IN_OLD_BLOB = "Quibbleworth Fund"
UPPERED_NON_ASCII = "Crème Zephyrine"
IN_A_MESSAGE = "Fennimore Crumble"
IN_A_TAG = "Vantablue Summit"
ON_A_SIDE_BRANCH = "Hollowmere Valley"
SPLIT_ACROSS_LINES = "Brindlewood Tonic"
NAMES = (IN_OLD_BLOB, LOWERED_IN_OLD_BLOB, UPPERED_NON_ASCII, IN_A_MESSAGE, IN_A_TAG, ON_A_SIDE_BRANCH,
         SPLIT_ACROSS_LINES)
TABLES = ("habit", "allowance", "food", "goal", "area")


def fold(text: str) -> str:
    """Case-folded, with every line break (and the quote or comment marks
    after it) and every run of spaces read as one space, so a name re-wrapped
    across two lines is still one name to the oracle."""
    joined = re.sub(r"[ \t]*\r?\n[ \t>#*/-]*", " ", unicodedata.normalize("NFKC", text))
    return re.sub(r"[ \t]+", " ", joined).casefold()


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                         check=True, capture_output=True, text=True)
    return out.stdout.strip()


def commit(repo: Path, files: dict[str, str | None], message: str) -> None:
    for rel, body in files.items():
        path = repo / rel
        if body is None:
            git(repo, "rm", "-q", rel)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        git(repo, "add", rel)
    git(repo, "commit", "-qm", message)


def make_db(path: Path, names: dict[str, list[str]]) -> Path:
    conn = sqlite3.connect(path)
    for table in TABLES:
        if table in names:
            # The real schema: an Area's name is `label`; a user-made Area is `seeded = 0`.
            col, extra = ("label", ", seeded INTEGER DEFAULT 0") if table == "area" else ("name", "")
            conn.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY AUTOINCREMENT, {col} TEXT{extra})")
            conn.executemany(f"INSERT INTO {table} ({col}) VALUES (?)", [(n,) for n in names[table]])
    conn.commit()
    conn.close()
    return path


def all_objects(git_dir: Path) -> str:
    """Every object in a repo, as one case-folded string."""
    raw = subprocess.run(["git", "--git-dir", str(git_dir), "cat-file", "--batch-all-objects", "--batch"],
                         check=True, capture_output=True).stdout
    return fold(raw.decode("utf-8", "ignore"))


@pytest.fixture
def scratch(tmp_path: Path) -> dict[str, Path]:
    dev, remote, temp = tmp_path / "dev", tmp_path / "remote.git", tmp_path / "t"
    dev.mkdir()
    temp.mkdir()
    git(dev, "init", "-q", "-b", "main")
    git(dev, "remote", "add", "origin", "https://github.com/example-owner/public-repo.git")
    commit(dev, {
        "notes.md": f"Met {IN_OLD_BLOB} today.\n",
        "wrapped.md": "> she wrote about the {}\n> {} again\n".format(*SPLIT_ACROSS_LINES.split(" ")),
        "lower.md": f"the {LOWERED_IN_OLD_BLOB.lower()} ran low\n",
        "upper.md": f"{UPPERED_NON_ASCII.upper()}\n",
        "keep.md": "Calories and calories are a unit, not a person.\n",
        "app.py": "x = 1\n",
    }, f"add notes about {IN_A_MESSAGE}")
    git(dev, "tag", "-a", "v0", "-m", f"release {IN_A_TAG}")
    git(dev, "checkout", "-q", "-b", "side")
    commit(dev, {"side.md": f"{ON_A_SIDE_BRANCH}\n"}, "side work")
    git(dev, "checkout", "-q", "main")
    commit(dev, {"notes.md": "Met someone today.\n", "lower.md": "it ran low\n", "upper.md": "ok\n",
                 "wrapped.md": "ok\n"}, "clean up")
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    git(dev, "config", "lifeview.offsite", str(remote))
    db = make_db(tmp_path / "lifeview.db", {
        "habit": [IN_OLD_BLOB, ON_A_SIDE_BRANCH], "allowance": [LOWERED_IN_OLD_BLOB, "Calories"],
        "food": [IN_A_MESSAGE, UPPERED_NON_ASCII, SPLIT_ACROSS_LINES], "goal": [IN_A_TAG], "area": [],
    })
    gh = tmp_path / "gh"
    gh.write_text(f'#!/bin/bash\necho "$*" >> {tmp_path}/gh.log\n'
                  f'[ -f {tmp_path}/gh.fail ] && {{ echo "no network" >&2; exit 1; }}\n'
                  f'cat {tmp_path}/gh.answer 2>/dev/null || echo true\n')
    gh.chmod(0o755)
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text("")
    return {"tmp": tmp_path, "dev": dev, "remote": remote, "temp": temp, "db": db, "gh": gh,
            "state": tmp_path / "home" / "offsite.last", "gitconfig": gitconfig}


def run(sb: dict[str, Path], command: str = "push", extra_env: dict[str, str] | None = None,
        db: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "LV_GH": str(sb["gh"]), "TMPDIR": str(sb["temp"]),
           "GIT_CONFIG_GLOBAL": str(sb["gitconfig"]), "GIT_CONFIG_NOSYSTEM": "1", **(extra_env or {})}
    args = [str(OFFSITE), command, "--repo", str(sb["dev"]), "--db", str(db or sb["db"])]
    if command != "dry-run":
        args += ["--state", str(sb["state"])]
    result = subprocess.run(args, env=env, capture_output=True, text=True)
    said = fold(result.stdout + result.stderr)
    leaked = [n for n in NAMES if fold(n) in said]
    assert not leaked, f"a private name was printed ({len(leaked)} of them)"
    return result


def remote_refs(sb: dict[str, Path]) -> list[str]:
    out = git(sb["dev"], "ls-remote", "--refs", str(sb["remote"]))
    return [line.split("\t")[1] for line in out.splitlines()]


def repo_fingerprint(repo: Path) -> tuple[str, str, str]:
    objects = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch-all-objects", "--batch-check"],
                             check=True, capture_output=True, text=True).stdout
    return git(repo, "for-each-ref"), git(repo, "rev-parse", "main"), objects


def test_the_pushed_history_holds_no_private_name_and_no_tag(scratch: dict[str, Path]) -> None:
    result = run(scratch)
    assert result.returncode == 0, result.stdout + result.stderr
    pushed = all_objects(scratch["remote"])
    leaked = [n for n in NAMES if fold(n) in pushed]
    assert not leaked, f"{len(leaked)} planted name(s) reached the remote"
    assert "[private]" in pushed, "the oracle must be able to see a scrubbed object"
    assert remote_refs(scratch) == ["refs/heads/main"], "only main is pushed: no tag, no side branch"
    assert list(scratch["temp"].iterdir()) == [], "the throwaway copy must be deleted"
    assert "pushed" in result.stdout


def test_the_real_repo_is_untouched(scratch: dict[str, Path]) -> None:
    before = repo_fingerprint(scratch["dev"])
    head = git(scratch["dev"], "symbolic-ref", "HEAD")
    assert run(scratch).returncode == 0
    assert repo_fingerprint(scratch["dev"]) == before
    assert git(scratch["dev"], "symbolic-ref", "HEAD") == head
    assert git(scratch["dev"], "status", "--porcelain") == ""


def test_a_stray_git_dir_cannot_aim_the_rewrite_at_the_real_repo(scratch: dict[str, Path]) -> None:
    """A ship run from inside a git hook inherits GIT_DIR. Every git call
    must still land on the throwaway copy, never on the checkout."""
    before = repo_fingerprint(scratch["dev"])
    result = run(scratch, extra_env={"GIT_DIR": str(scratch["dev"] / ".git")})
    assert result.returncode == 0, result.stdout + result.stderr
    assert repo_fingerprint(scratch["dev"]) == before
    assert IN_OLD_BLOB.casefold() not in all_objects(scratch["remote"])


def test_the_scrub_refuses_a_git_dir_that_is_not_a_throwaway_copy(scratch: dict[str, Path]) -> None:
    before = repo_fingerprint(scratch["dev"])
    env = {**os.environ, "GIT_DIR": str(scratch["dev"] / ".git"), "TMPDIR": str(scratch["temp"])}
    result = subprocess.run([str(ROOT / ".venv" / "bin" / "python"), str(ROOT / "scripts" / "offsite_scrub.py")],
                            input='["Zorblax Sprints"]', env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "refusing" in result.stderr
    assert repo_fingerprint(scratch["dev"]) == before


def test_a_restore_from_the_copy_is_main_with_its_whole_history(scratch: dict[str, Path]) -> None:
    """D3 and D7: the tip is the real code, and nothing was pruned."""
    assert run(scratch).returncode == 0
    restored = scratch["tmp"] / "restored"
    subprocess.run(["git", "clone", "-q", str(scratch["remote"]), str(restored)], check=True)
    assert git(restored, "rev-parse", "HEAD^{tree}") == git(scratch["dev"], "rev-parse", "main^{tree}")
    assert git(restored, "rev-list", "--count", "HEAD") == git(scratch["dev"], "rev-list", "--count", "main")
    assert (restored / "keep.md").read_text() == "Calories and calories are a unit, not a person.\n"


def test_a_name_split_across_lines_in_the_current_tree_is_refused(scratch: dict[str, Path]) -> None:
    first, second = IN_OLD_BLOB.split(" ")
    commit(scratch["dev"], {"src/wrapped.py": f"# {first}\n# {second}\n"}, "a wrapped comment")
    result = run(scratch)
    assert result.returncode != 0 and "src/wrapped.py" in result.stdout
    assert remote_refs(scratch) == []


def test_a_name_in_the_current_tree_is_refused_and_only_paths_are_named(scratch: dict[str, Path]) -> None:
    commit(scratch["dev"], {"src/generic.py": f"# {IN_OLD_BLOB.lower()}\n"}, "a generic word")
    result = run(scratch)
    assert result.returncode != 0
    assert "src/generic.py" in result.stdout + result.stderr
    assert "REFUSED" in result.stderr
    assert remote_refs(scratch) == []


SECRETS = {
    "email": ("contact.md", "write to someone" + "@" + "mailhost.com\n"),
    "telegram-token": ("bot.md", "token " + "1234567890" + ":" + "A" * 35 + "\n"),
    "api-key": ("key.md", "OPENROUTER_API_KEY=" + "sk-" + "or-" + "v1-" + "b" * 40 + "\n"),
    "tailnet-host": ("serve.md", "https://box-one." + "tailabc" + ".ts" + ".net\n"),
    "database": ("data/old.db", "SQLite format 3\n"),
    "sqlite": ("x.sqlite3", "SQLite format 3\n"),
    "env": (".env", "TELEGRAM_BOT_TOKEN=x\n"),
}


@pytest.mark.parametrize("kind", sorted(SECRETS))
def test_a_secret_anywhere_in_history_is_refused(scratch: dict[str, Path], kind: str) -> None:
    """Planted in an old commit and gone from the tip, so only a scan of the
    whole history can see it."""
    rel, body = SECRETS[kind]
    commit(scratch["dev"], {rel: body}, "plant")
    commit(scratch["dev"], {rel: None}, "remove")
    result = run(scratch)
    assert result.returncode != 0, result.stdout
    assert "REFUSED" in result.stderr
    assert remote_refs(scratch) == []


def test_a_secret_in_an_old_commit_message_is_refused(scratch: dict[str, Path]) -> None:
    commit(scratch["dev"], {"a.md": "a\n"}, "from someone" + "@" + "mailhost.com")
    commit(scratch["dev"], {"a.md": "b\n"}, "later")
    result = run(scratch)
    assert result.returncode != 0 and remote_refs(scratch) == []


def test_a_name_in_an_old_path_is_refused_and_the_path_is_masked(scratch: dict[str, Path]) -> None:
    """The scrub rewrites contents, never paths, so only the check can stop this."""
    commit(scratch["dev"], {f"notes/{IN_OLD_BLOB}.md": "x\n"}, "plant")
    commit(scratch["dev"], {f"notes/{IN_OLD_BLOB}.md": None}, "remove")
    result = run(scratch)
    assert result.returncode != 0 and "notes/[private].md" in result.stdout
    assert remote_refs(scratch) == []


def test_a_name_in_an_old_binary_blob_is_refused(scratch: dict[str, Path]) -> None:
    """Binary blobs are not rewritten (filter-repo's rule), so they are checked byte-wise."""
    (scratch["dev"] / "blob.bin").write_bytes(b"\0\x01" + IN_OLD_BLOB.upper().encode())
    git(scratch["dev"], "add", "blob.bin")
    git(scratch["dev"], "commit", "-qm", "plant")
    commit(scratch["dev"], {"blob.bin": None}, "remove")
    result = run(scratch)
    assert result.returncode != 0 and "blob.bin" in result.stdout
    assert remote_refs(scratch) == []


def test_documented_placeholders_and_noreply_pass(scratch: dict[str, Path]) -> None:
    commit(scratch["dev"], {"docs.md": "https://your-mac-name.your-tailnet.ts.net\n"},
           "docs\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
    assert run(scratch).returncode == 0


AUTHOR = "isaac" + "@" + "pkgauthor.example.org"


@pytest.mark.parametrize(("rel", "allowed"), [
    ("web/package-lock.json", True),
    ("package-lock.json", True),
    ("web/package.json", False),
    ("web/package-lock.json.bak", False),
])
def test_an_email_is_allowed_only_inside_a_lockfile(scratch: dict[str, Path], rel: str, allowed: bool) -> None:
    """A lockfile records third-party package authors. Anywhere else an
    address is somebody's, and is refused."""
    commit(scratch["dev"], {rel: f'{{"author": "{AUTHOR}"}}\n'}, "plant")
    commit(scratch["dev"], {rel: None}, "remove")
    result = run(scratch)
    assert (result.returncode == 0) is allowed, result.stdout + result.stderr
    assert (remote_refs(scratch) == ["refs/heads/main"]) is allowed


@pytest.mark.parametrize(("host", "allowed"), [
    ("life-view.ts.net", True),
    ("life-views" + ".ts.net", False),
    ("my.life-view" + ".ts.net", False),
    ("LIFE-VIEW" + ".ts.net", False),
])
def test_only_the_exact_placeholder_tailnet_host_is_allowed(scratch: dict[str, Path], host: str, allowed: bool) -> None:
    commit(scratch["dev"], {"proto.html": f"<a href=\"https://{host}/\">app</a>\n"}, "plant")
    commit(scratch["dev"], {"proto.html": None}, "remove")
    result = run(scratch)
    assert (result.returncode == 0) is allowed, result.stdout + result.stderr


@pytest.mark.parametrize("remote", [
    "https://github.com/example-owner/public-repo.git",
    "git" + "@github.com:example-owner/public-repo.git",  # split: whole, it is an email to D4
    "https://github.com/Example-Owner/public-repo",
])
def test_origin_is_refused_before_gh_is_asked(scratch: dict[str, Path], remote: str) -> None:
    git(scratch["dev"], "config", "lifeview.offsite", remote)
    result = run(scratch)
    assert result.returncode != 0 and "origin" in result.stderr
    assert not (scratch["tmp"] / "gh.log").exists()


@pytest.mark.parametrize("gh", ["says false", "fails", "is missing"])
def test_a_remote_not_confirmed_private_is_refused(scratch: dict[str, Path], gh: str) -> None:
    extra = {}
    if gh == "says false":
        (scratch["tmp"] / "gh.answer").write_text("false\n")
    elif gh == "fails":
        (scratch["tmp"] / "gh.fail").write_text("")
    else:
        extra = {"LV_GH": str(scratch["tmp"] / "no-such-gh")}
    result = run(scratch, extra_env=extra)
    assert result.returncode != 0 and "private" in result.stderr
    assert remote_refs(scratch) == []


def test_no_remote_configured_skips_and_says_so(scratch: dict[str, Path]) -> None:
    git(scratch["dev"], "config", "--unset", "lifeview.offsite")
    result = run(scratch)
    assert result.returncode == 0 and "SKIPPED" in result.stdout
    assert not scratch["state"].exists()


@pytest.mark.parametrize("db", ["missing", "no goal table", "no names"])
def test_an_incomplete_name_list_is_refused(scratch: dict[str, Path], db: str) -> None:
    """Ticket 121's second lesson: a list that silently omits a table gives
    a clean result for the wrong reason."""
    path = scratch["tmp"] / f"{db}.db"
    if db == "no goal table":
        make_db(path, {"habit": [IN_OLD_BLOB], "allowance": [], "food": [], "area": []})
    elif db == "no names":
        make_db(path, {t: [] for t in TABLES})
    result = run(scratch, db=path)
    assert result.returncode != 0 and "REFUSED" in result.stderr
    assert remote_refs(scratch) == []


def test_a_dry_run_counts_before_and_after_and_pushes_nothing(scratch: dict[str, Path]) -> None:
    result = run(scratch, "dry-run")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "before" in result.stdout and "after" in result.stdout
    assert remote_refs(scratch) == []
    assert not (scratch["tmp"] / "gh.log").exists()


def reachable_objects(git_dir: Path) -> str:
    """Every object reachable from main, case-folded: what a clone receives."""
    listing = subprocess.run(["git", "--git-dir", str(git_dir), "rev-list", "--objects", "main"],
                             check=True, capture_output=True, text=True).stdout
    ids = "\n".join(line.split(" ")[0] for line in listing.splitlines())
    raw = subprocess.run(["git", "--git-dir", str(git_dir), "cat-file", "--batch"], input=ids.encode(),
                         check=True, capture_output=True).stdout
    return fold(raw.decode("utf-8", "ignore"))


def test_a_new_name_rescrubs_old_history_and_the_push_replaces_the_copy(scratch: dict[str, Path]) -> None:
    """A name added to the database later re-scrubs commits already pushed,
    so their hashes change and the push must be a forced one."""
    assert run(scratch).returncode == 0
    first = git(scratch["dev"], "ls-remote", str(scratch["remote"]), "refs/heads/main")
    later = make_db(scratch["tmp"] / "later.db", {
        "habit": [IN_OLD_BLOB, ON_A_SIDE_BRANCH, "Met someone"], "allowance": [LOWERED_IN_OLD_BLOB],
        "food": [IN_A_MESSAGE, UPPERED_NON_ASCII], "goal": [IN_A_TAG], "area": [],
    })
    commit(scratch["dev"], {"notes.md": "Met nobody.\n"}, "tip no longer says it")
    result = run(scratch, db=later)
    assert result.returncode == 0, result.stdout + result.stderr
    assert git(scratch["dev"], "ls-remote", str(scratch["remote"]), "refs/heads/main") != first
    assert "met someone" in all_objects(scratch["remote"]), "the first push did hold it"
    assert "met someone" not in reachable_objects(scratch["remote"])


def test_status_reports_the_remote_its_privacy_and_the_last_push(scratch: dict[str, Path]) -> None:
    assert run(scratch).returncode == 0
    main = git(scratch["dev"], "rev-parse", "--short", "main")
    out = run(scratch, "status").stdout
    assert "private: yes" in out and main in out and "up to date" in out, out
    commit(scratch["dev"], {"a.md": "a\n"}, "one more")
    out = run(scratch, "status").stdout
    assert "1 commit(s) on main not offsite yet" in out, out
