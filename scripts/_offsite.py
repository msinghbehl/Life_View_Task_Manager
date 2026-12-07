"""What the offsite copy's three steps share (ticket 157): the name list,
the one regex that scrubs it, the fold the verifier compares with, and a
`git` that can only ever reach the repository it is handed.

⚠️ The name list lives in memory only. It is read from the live database
(read-only, through `privacy_scan`), handed to the rewrite on a pipe, and
never written to a file, an argument list or the output. Everything printed
goes through `masker` first.
"""
from __future__ import annotations

import os
import re
import sqlite3
import subprocess
from collections.abc import Callable
from pathlib import Path

import privacy_scan

PLACEHOLDER = "[private]"

#: An inherited `GIT_DIR` (a ship run from a git hook, say) would aim every
#: `git -C <copy>` at the real checkout instead. Each call sets its own.
LOCATION_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
                 "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE")


class Refused(Exception):
    """A gate said no. The message is safe to print: it names no private name."""


def git_env(git_dir: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in LOCATION_VARS}
    return {**env, "GIT_DIR": str(git_dir)}


def git(git_dir: Path, *args: str, check: bool = True, data: bytes | None = None) -> bytes:
    result = subprocess.run(["git", *args], env=git_env(git_dir), cwd=git_dir, input=data, capture_output=True)
    if check and result.returncode != 0:
        raise Refused(f"git {args[0]} failed ({result.returncode})")
    return result.stdout


def git_dir_of(repo: Path) -> Path:
    env = {k: v for k, v in os.environ.items() if k not in LOCATION_VARS}
    result = subprocess.run(["git", "-C", str(repo), "rev-parse", "--absolute-git-dir"],
                            env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise Refused(f"{repo} is not a git repository")
    return Path(result.stdout.strip())


#: The verifier's comparison, the same one the scan uses. Deliberately not
#: the scrub's regex, so the check is a second opinion.
fold = privacy_scan.fold


def load_names(db: Path) -> frozenset[str]:
    """`privacy_scan`'s set, or a refusal. A missing table or an empty set
    would scrub nothing and verify clean, which is the worst outcome here."""
    if not db.is_file():
        raise Refused(f"no database at {db}; refusing to scrub without the name list")
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    finally:
        conn.close()
    missing = [t for t in privacy_scan.NAME_TABLES if t not in tables]
    if missing:
        raise Refused(f"{db} has no {', '.join(missing)} table; refusing to scrub with a partial name list")
    names = frozenset(privacy_scan.private_names(db))
    if not names:
        raise Refused(f"no private names read from {db}; refusing, since nothing would be scrubbed")
    clashing = sum(fold(n) in fold(PLACEHOLDER) or "\n" in n for n in names)
    if clashing:
        raise Refused(f"{clashing} name(s) would survive inside the placeholder {PLACEHOLDER}")
    return names


def _pattern(names: frozenset[str]) -> re.Pattern[str]:
    """Each name in any case, its words joined by any `NAME_GAP`, so a name a
    re-wrap split across two lines is scrubbed as one."""
    alternatives = sorted(names, key=len, reverse=True)
    spelled = (privacy_scan.NAME_GAP.join(re.escape(w) for w in n.split()) for n in alternatives)
    return re.compile("|".join(spelled), re.IGNORECASE)


def scrubber(names: frozenset[str]) -> Callable[[bytes], bytes]:
    """Bytes in, bytes out, every name (any case) replaced. Bytes it does not
    change come back identical, invalid UTF-8 included."""
    pattern = _pattern(names)

    def scrub(data: bytes) -> bytes:
        text = data.decode("utf-8", "surrogateescape")
        new = pattern.sub(PLACEHOLDER, text)
        return data if new == text else new.encode("utf-8", "surrogateescape")

    return scrub


def masker(names: frozenset[str]) -> Callable[[str], str]:
    """For anything printed: a path, a remote, a line of git's output."""
    pattern, folded = _pattern(names), [fold(n) for n in names]

    def mask(text: str) -> str:
        masked = pattern.sub(PLACEHOLDER, text)
        return "(withheld: holds a private name)" if any(n in fold(masked) for n in folded) else masked

    return mask
