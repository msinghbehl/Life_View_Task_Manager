"""D4 of ticket 157: read every commit and blob reachable from `main` in the
rewritten copy and say what is still in it. A finding is reported as a count
and a masked location, never as the text that matched.

Stricter than `privacy_scan`, on purpose. It reads history, not the working
tree; it folds case; it reads every text blob whatever its suffix, plus every
blob with a scanned suffix, plus every binary blob byte-wise; and it checks
paths, which the scrub cannot rewrite.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import privacy_scan
from _offsite import fold, git, masker

#: Shapes, never values.
SECRETS = {
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"),
    "telegram-token": re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),
    "api-key": re.compile(r"\bsk-(?:or-)?[A-Za-z0-9_-]{16,}"),
    "tailnet-host": re.compile(r"\b[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.ts\.net\b", re.IGNORECASE),
}
#: The exceptions, exact and narrow (ticket 157 D8). A lockfile records
#: third-party package authors, so an address there is theirs. The hosts are
#: the provisioning guides' two placeholders and a prototype's made-up one,
#: matched as exact strings.
LOCKFILES = {"package-lock.json"}
TAILNET_PLACEHOLDERS = {"vps-name.your-tailnet.ts.net", "your-mac-name.your-tailnet.ts.net", "life-view.ts.net"}


def _allowed(kind: str, match: str, path: str | None) -> bool:
    if kind == "email":
        return match.split("@", 1)[0].lower() == "noreply" or (path or "").rsplit("/", 1)[-1] in LOCKFILES
    return kind == "tailnet-host" and match in TAILNET_PLACEHOLDERS
#: A path ever committed with one of these names is a database or a secrets
#: file, whatever it holds now. `.env.example` is the documented template.
FORBIDDEN_PATH = re.compile(r"(^|/)(\.env(\.(?!example$)[^/]+)?|[^/]+\.(db|sqlite[0-9]*)([-.][^/]*)?)$")


@dataclass(frozen=True)
class Report:
    commits: int
    blobs: int
    name_blobs: int
    name_blob_paths: tuple[str, ...]
    names_in_blobs: int
    name_commits: tuple[str, ...]
    names_in_commits: int
    name_paths: tuple[str, ...]
    secrets: tuple[tuple[str, str], ...]
    forbidden_paths: tuple[str, ...]

    @property
    def findings(self) -> int:
        return (self.name_blobs + len(self.name_commits) + len(self.name_paths)
                + len(self.secrets) + len(self.forbidden_paths))

    def lines(self, detail: bool) -> list[str]:
        kinds = sorted({k for k, _ in self.secrets})
        out = [
            f"scanned {self.commits} commits and {self.blobs} blobs reachable from main",
            f"private names: {self.name_blobs} blob(s) across {len(self.name_blob_paths)} path(s), "
            f"{self.names_in_blobs} distinct; {len(self.name_commits)} commit(s), "
            f"{self.names_in_commits} distinct; {len(self.name_paths)} path name(s)",
            "secrets: " + (", ".join(f"{k} {sum(c == k for c, _ in self.secrets)}" for k in kinds) or "none"),
            f"forbidden paths ever committed: {len(self.forbidden_paths)}",
        ]
        if detail:
            out += [f"   name in blob     {p}" for p in self.name_blob_paths]
            out += [f"   name in commit   {c}" for c in self.name_commits]
            out += [f"   name in path     {p}" for p in self.name_paths]
            out += [f"   {k:<16} {where}" for k, where in self.secrets]
            out += [f"   forbidden path   {p}" for p in self.forbidden_paths]
        return out


def _contents(git_dir: Path, ids: list[str]) -> dict[str, tuple[str, bytes]]:
    """Each object's type and body, from one `cat-file --batch`."""
    raw = git(git_dir, "cat-file", "--batch", data="\n".join(ids).encode())
    out, pos = {}, 0
    while pos < len(raw):
        end = raw.index(b"\n", pos)
        sha, kind, size = raw[pos:end].decode().split()
        out[sha] = (kind, raw[end + 1:end + 1 + int(size)])
        pos = end + 1 + int(size) + 1
    return out


def _blob_paths(git_dir: Path) -> dict[str, str]:
    """Each blob's first path. The filter still lets the tip commit through,
    so callers keep only what `cat-file` says is a blob."""
    listing = git(git_dir, "rev-list", "--objects", "--filter=object:type=blob", "main").decode()
    return dict(line.partition(" ")[::2] for line in listing.splitlines())


def _paths_ever(git_dir: Path) -> set[str]:
    raw = git(git_dir, "log", "-m", "--name-only", "--no-renames", "--format=", "-z", "main")
    return {p.strip("\n") for p in raw.decode("utf-8", "surrogateescape").split("\0")} - {""}


def _secrets(text: str, path: str | None) -> list[str]:
    """The kinds of secret in `text`. `path` is None for a commit message."""
    return [k for k, rx in SECRETS.items() if any(not _allowed(k, m.group(), path) for m in rx.finditer(text))]


def _names_in(data: bytes, path: str, folded: list[str], byte_names: list[bytes]) -> set[int]:
    """Which names a blob holds. A binary blob is searched byte-wise, a text
    one (or one with a scanned suffix) after folding, and both when both apply."""
    hits: set[int] = set()
    binary = b"\0" in data[:8192]
    if binary:
        low = data.lower()
        hits |= {i for i, n in enumerate(byte_names) if n in low}
    if not binary or path.endswith(privacy_scan.TEXT_SUFFIXES):
        text = fold(data.decode("utf-8", "ignore"))
        hits |= {i for i, n in enumerate(folded) if n in text}
    return hits


def verify(git_dir: Path, names: frozenset[str]) -> Report:
    mask, folded = masker(names), [fold(n) for n in names]
    byte_names = [n.encode().lower() for n in names]
    commits = git(git_dir, "rev-list", "main").decode().split()
    listed = _blob_paths(git_dir)
    objects = _contents(git_dir, commits + list(listed))
    body = {sha: data for sha, (_kind, data) in objects.items()}
    paths = {sha: p for sha, p in listed.items() if objects[sha][0] == "blob"}
    name_blobs, blob_names, secrets = [], set(), []
    for sha, path in paths.items():
        hits = _names_in(body[sha], path, folded, byte_names)
        if hits:
            name_blobs, blob_names = name_blobs + [path], blob_names | hits
        if b"\0" not in body[sha][:8192] or path.endswith(privacy_scan.TEXT_SUFFIXES):
            secrets += [(k, mask(path)) for k in _secrets(body[sha].decode("utf-8", "ignore"), path)]
    name_commits, commit_names = [], set()
    for sha in commits:
        raw = body[sha].decode("utf-8", "ignore")
        text = fold(raw)
        hits = {i for i, n in enumerate(folded) if n in text}
        if hits:
            name_commits, commit_names = name_commits + [sha[:12]], commit_names | hits
        secrets += [(k, f"message of {sha[:12]}") for k in _secrets(raw.partition("\n\n")[2], None)]
    every_path = _paths_ever(git_dir)
    return Report(
        commits=len(commits), blobs=len(paths),
        name_blobs=len(name_blobs), name_blob_paths=tuple(sorted({mask(p) for p in name_blobs})),
        names_in_blobs=len(blob_names),
        name_commits=tuple(name_commits), names_in_commits=len(commit_names),
        name_paths=tuple(sorted(mask(p) for p in every_path if any(n in fold(p) for n in folded))),
        secrets=tuple(sorted(set(secrets))),
        forbidden_paths=tuple(sorted(mask(p) for p in every_path if FORBIDDEN_PATH.search(p))),
    )
