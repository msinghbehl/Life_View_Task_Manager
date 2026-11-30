"""The rewrite (ticket 157 D2), run as its own process inside the throwaway
copy that `offsite.py` made. Never run it by hand.

`git filter-repo` rewrites whatever repository it runs in, so this refuses
unless `GIT_DIR` is a bare repository under the temp directory: the real
checkout is neither. The names arrive as JSON on stdin, so they never touch
disk or the argument list, and every text blob and every commit message has
each of them, in any case, replaced by the placeholder. Binary blobs are
left alone, by filter-repo's own rule (a NUL in the first 8 KiB). Nothing is
pruned, so the copy keeps every commit.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import git_filter_repo as fr

from _offsite import scrubber


def _refuse_unless_throwaway(git_dir: Path) -> None:
    temp = Path(tempfile.gettempdir()).resolve()
    bare = subprocess.run(["git", "rev-parse", "--is-bare-repository"], cwd=git_dir,
                          capture_output=True, text=True).stdout.strip()
    if temp not in git_dir.parents or bare != "true":
        sys.exit(f"offsite_scrub: refusing: {git_dir} is not a bare repository under {temp}")


def main() -> None:
    git_dir = Path(os.environ.get("GIT_DIR") or ".").resolve()
    _refuse_unless_throwaway(git_dir)
    scrub = scrubber(frozenset(json.load(sys.stdin)))

    def on_blob(blob: fr.Blob, _metadata: dict) -> None:
        if b"\0" not in blob.data[:8192]:
            blob.data = scrub(blob.data)

    args = fr.FilteringOptions.parse_args(
        ["--force", "--quiet", "--prune-empty", "never", "--prune-degenerate", "never"])
    os.chdir(git_dir)
    fr.RepoFilter(args, blob_callback=on_blob, message_callback=scrub).run()


if __name__ == "__main__":
    main()
