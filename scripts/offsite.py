#!/usr/bin/env python3
"""A private, scrubbed, full-history copy of `main` (ticket 157).

    scripts/offsite.sh push      copy main, scrub it, check it, push it
    scripts/offsite.sh dry-run   the same with no remote and no push, counting before and after
    scripts/offsite.sh status    the remote, its privacy and the last push (for deploy.sh doctor)

The remote is `git config lifeview.offsite`, which the user sets; with none,
`push` says it skipped. The gates run in this order, and any "no" pushes
nothing:

- D5: the remote is not `origin` (which is public), and `gh` says it is private.
- D1: only `main` is fetched, into a throwaway bare copy under the temp
  directory. No tag, no other branch. The checkout is only ever read.
- D2: the copy is rewritten (`offsite_scrub.py`), every private name in any
  case replaced by a placeholder.
- D3, D7: the copy's tip tree is `main`'s byte for byte, with every commit kept.
- D4: nothing private is left anywhere in the copy's history (`offsite_verify.py`).

It prints counts and masked paths, never a matched name.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import privacy_scan
from _offsite import Refused, git, git_dir_of, git_env, load_names, masker
from offsite_verify import verify

SCRUB = Path(__file__).with_name("offsite_scrub.py")
STATE = Path.home() / "LifeView" / "offsite.last"
HOW = "git config lifeview.offsite <private GitHub repo>"


def say(line: str) -> None:
    print(f"  {line}", flush=True)


# --- D5: the remote ------------------------------------------------------------------


def configured_remote(dev: Path) -> str | None:
    """This repository's own setting only. A global one would reach every
    sandbox a test builds, and a test would then push to the real remote."""
    return git(dev, "config", "--local", "--get", "lifeview.offsite", check=False).decode().strip() or None


def _key(url: str) -> str:
    """One spelling per repository, so origin's https and ssh forms compare equal."""
    u = url.strip().removeprefix("file://")
    if u.startswith(("/", ".", "~")):
        return "local:" + str(Path(u).expanduser().resolve())
    m = re.match(r"^(?:[a-z][a-z0-9+.-]*://)?(?:[^@/]+@)?([^/:]+)[:/](.+?)(?:\.git)?/*$", u, re.IGNORECASE)
    return f"{m[1]}/{m[2]}".lower() if m else u.lower()


def shown(url: str) -> str:
    """A remote as printed: never with a credential in it."""
    return re.sub(r"//[^/@]+@", "//", url)


def privacy(remote: str, gh: str) -> tuple[bool, str]:
    """(True, "yes") only when `gh` answers exactly `true`. Anything else,
    including no `gh` and no network, is a no: never guess."""
    target = remote if _key(remote).startswith("local:") else _key(remote)
    try:
        result = subprocess.run([gh, "repo", "view", target, "--json", "isPrivate", "--jq", ".isPrivate"],
                                capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"gh could not run ({type(e).__name__})"
    if result.returncode != 0:
        return False, f"gh failed ({result.returncode})"
    answer = result.stdout.strip()
    return (True, "yes") if answer == "true" else (False, f"gh says isPrivate is {answer or 'empty'}")


def check_remote(dev: Path, remote: str, gh: str) -> None:
    origin = git(dev, "remote", "get-url", "origin", check=False).decode().strip()
    if origin and _key(origin) == _key(remote):
        raise Refused("lifeview.offsite is origin, which is public")
    ok, why = privacy(remote, gh)
    if not ok:
        raise Refused(f"could not confirm {shown(remote)} is private: {why}")


# --- D1, D2: the copy --------------------------------------------------------------


@dataclass(frozen=True)
class Tip:
    sha: str
    tree: str
    listing: dict[str, bytes]
    commits: int


def tip(work: Path) -> Tip:
    entries = {}
    for entry in git(work, "ls-tree", "-r", "-z", "main").split(b"\0"):
        if entry:
            meta, _, path = entry.partition(b"\t")
            entries[path.decode("utf-8", "surrogateescape")] = meta
    return Tip(sha=git(work, "rev-parse", "main").decode().strip(),
               tree=git(work, "rev-parse", "main^{tree}").decode().strip(), listing=entries,
               commits=int(git(work, "rev-list", "--count", "main")))


def copy_main(dev: Path, temp: Path) -> Path:
    work = temp / "copy.git"
    work.mkdir()
    git(work, "init", "--bare", "--quiet")
    git(work, "fetch", "--no-tags", "--quiet", str(dev), "refs/heads/main:refs/heads/main")
    return work


def scrub(work: Path, names: frozenset[str]) -> None:
    result = subprocess.run([sys.executable, str(SCRUB)], input=json.dumps(sorted(names)), text=True,
                            env=git_env(work), cwd=work, capture_output=True)
    if result.returncode != 0:
        last = (result.stderr.strip().splitlines() or ["no output"])[-1]
        raise Refused(f"the rewrite failed: {masker(names)(last)}")


# --- D3, D7, D4: what the copy holds -----------------------------------------------


def check_copy(work: Path, original: Tip, names: frozenset[str]) -> None:
    mask, now, problems = masker(names), tip(work), []
    if now.tree == original.tree:
        say("D3 the tip tree is main's, byte for byte")
    else:
        paths = set(now.listing) | set(original.listing)
        changed = sorted({mask(p) for p in paths if now.listing.get(p) != original.listing.get(p)})
        say(f"D3 the scrub would change {len(changed)} file(s) in main's current tree:")
        for path in changed:
            say(f"   {path}")
        problems.append(f"the scrub would change {len(changed)} file(s) in the current tree "
                        "(rename the word, or add a genuinely generic name to ALWAYS_FINE)")
    if now.commits == original.commits:
        say(f"D7 {now.commits} commits, as on main")
    else:
        problems.append(f"the copy has {now.commits} commits, main has {original.commits}")
    report = verify(work, names)
    for line in report.lines(detail=True):
        say(f"D4 after:  {line}")
    if report.findings:
        problems.append(f"the rewritten history still holds {report.findings} finding(s)")
    if problems:
        raise Refused("; ".join(problems) + "; nothing was pushed")


def rewritten(dev: Path, temp: Path, names: frozenset[str], count_before: bool) -> tuple[Path, Tip]:
    work = copy_main(dev, temp)
    original = tip(work)
    if count_before:
        for line in verify(work, names).lines(detail=False):
            say(f"D4 before: {line}")
    scrub(work, names)
    check_copy(work, original, names)
    return work, original


# --- the push, and the record of it ------------------------------------------------


def remote_main(git_dir: Path, remote: str) -> str:
    out = git(git_dir, "ls-remote", remote, "refs/heads/main").decode().split()
    return out[0] if out else ""


def push(work: Path, remote: str) -> str:
    """Forced, because a new name re-scrubs old commits and changes their
    hashes, but leased on what the remote held a moment ago, and `main` only."""
    lease = remote_main(work, remote)
    git(work, "push", "--quiet", f"--force-with-lease=refs/heads/main:{lease}", remote,
        "refs/heads/main:refs/heads/main")
    pushed = git(work, "rev-parse", "refs/heads/main").decode().strip()
    if remote_main(work, remote) != pushed:
        raise Refused("the remote does not hold what was pushed")
    return pushed


def write_state(path: Path, main: str, pushed: str, remote: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(f"main={main}\noffsite={pushed}\nremote={shown(remote)}\n"
                       f"at={datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}\n")
    partial.replace(path)


def read_state(path: Path) -> dict[str, str] | None:
    if not path.is_file():
        return None
    state = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
    return state if {"main", "offsite", "at"} <= set(state) else None


# --- the commands ------------------------------------------------------------------


def cmd_push(a: argparse.Namespace, gh: str) -> int:
    dev = git_dir_of(a.repo)
    remote = configured_remote(dev)
    if remote is None:
        say(f"offsite copy SKIPPED: no remote configured ({HOW})")
        return 0
    check_remote(dev, remote, gh)
    names = load_names(a.db)
    with tempfile.TemporaryDirectory(prefix="lv-offsite-") as temp:
        work, original = rewritten(dev, Path(temp), names, count_before=False)
        pushed = push(work, remote)
    write_state(a.state, original.sha, pushed, remote)
    say(f"offsite copy pushed: main {original.sha[:8]} as {pushed[:8]} to {shown(remote)}")
    return 0


def cmd_dry_run(a: argparse.Namespace, _gh: str) -> int:
    dev, names = git_dir_of(a.repo), load_names(a.db)
    with tempfile.TemporaryDirectory(prefix="lv-offsite-") as temp:
        rewritten(dev, Path(temp), names, count_before=True)
    say("dry run: every gate passed; nothing was pushed")
    return 0


def cmd_status(a: argparse.Namespace, gh: str) -> int:
    try:
        dev = git_dir_of(a.repo)
    except Refused:
        print(f"offsite:   n/a ({a.repo} is not a git repository)")
        return 0
    remote = configured_remote(dev)
    if remote is None:
        print(f"offsite:   none configured ({HOW})")
        return 0
    ok, why = privacy(remote, gh)
    print(f"offsite:   {shown(remote)} (private: yes)" if ok
          else f"WARN offsite: {shown(remote)} is not confirmed private: {why}")
    state = read_state(a.state)
    if state is None:
        print(f"offsite last: never pushed (no record at {a.state})")
        return 0
    main = git(dev, "rev-parse", "main").decode().strip()
    behind = git(dev, "rev-list", "--count", f"{state['main']}..main", check=False).decode().strip() or "?"
    where = "up to date" if behind == "0" else f"{behind} commit(s) on main not offsite yet"
    print(f"offsite last: main {state['main'][:8]} pushed as {state['offsite'][:8]} at {state['at']}; "
          f"main is {main[:8]}: {where}")
    try:
        held = remote_main(dev, remote)
    except Refused:
        print("WARN offsite: could not read the remote's main")
        return 0
    if held != state["offsite"]:
        print(f"WARN offsite: the remote's main is {held[:8] or 'missing'}, not the last push {state['offsite'][:8]}")
    return 0


COMMANDS = {"push": cmd_push, "dry-run": cmd_dry_run, "status": cmd_status}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=sorted(COMMANDS))
    parser.add_argument("--repo", type=Path, default=privacy_scan.REPO)
    parser.add_argument("--db", type=Path, default=privacy_scan.default_db())
    parser.add_argument("--state", type=Path, default=STATE)
    a = parser.parse_args(argv)
    try:
        return COMMANDS[a.command](a, os.environ.get("LV_GH", "gh"))
    except Refused as e:
        print(f"offsite: REFUSED: {e}", file=sys.stderr)
    except Exception as e:  # noqa: BLE001 -- its message could quote a blob; print where, not what
        frame = traceback.extract_tb(e.__traceback__)[-1]
        print(f"offsite: FAILED: {type(e).__name__} at {Path(frame.filename).name}:{frame.lineno}",
              file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
