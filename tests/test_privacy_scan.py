"""`scripts/privacy_scan.py` matches names in any case (ticket 157 D8).

Case-sensitive matching is how a whole class slipped through: names that the
tree used in another case, invisible to the scan, found only when the
offsite copy's case-insensitive scrub tried to change the current tree. The
script scans the repository it lives in, so each test copies it into a
scratch repo with invented names.
"""
from __future__ import annotations

import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NAME = "Glimmerbrook Stretch"
AREA = "Quillfern Studio"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "scripts").mkdir()
    shutil.copy2(ROOT / "scripts" / "privacy_scan.py", tmp_path / "scripts" / "privacy_scan.py")
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "README.md").write_text("nothing here\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "start")
    conn = sqlite3.connect(tmp_path / "names.db")
    for table in ("habit", "allowance", "food", "goal"):
        conn.execute(f"CREATE TABLE {table} (name TEXT)")
    # The real schema: an Area's name is `label`, and `seeded` marks the product's defaults.
    conn.execute("CREATE TABLE area (label TEXT, seeded INTEGER)")
    conn.executemany("INSERT INTO area VALUES (?, ?)", [(AREA, 0), ("Fitness", 1)])
    conn.executemany("INSERT INTO habit VALUES (?)", [(NAME,), ("coffee",), ("SAVINGS",)])
    conn.commit()
    conn.close()
    return tmp_path


def _scan(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(repo / "scripts" / "privacy_scan.py"),
                           "--db", str(repo / "names.db"), "--upstream", "main"],
                          capture_output=True, text=True)


def _commit(repo: Path, rel: str, body: str, message: str = "add") -> None:
    (repo / rel).write_text(body)
    _git(repo, "add", rel)
    _git(repo, "commit", "-qm", message)


def test_a_name_in_another_case_in_a_tracked_file_is_found(repo: Path) -> None:
    _commit(repo, "notes.md", f"did the {NAME.lower()} today\n")
    result = _scan(repo)
    assert result.returncode == 1 and "notes.md" in result.stdout, result.stdout


def test_a_name_in_another_case_in_an_unpushed_message_is_found(repo: Path) -> None:
    _git(repo, "checkout", "-q", "-b", "work")
    _commit(repo, "a.md", "a\n", message=f"log {NAME.upper()}")
    result = _scan(repo)
    assert result.returncode == 1 and "COMMIT MESSAGES" in result.stdout, result.stdout


def test_a_name_split_across_a_line_wrap_is_found(repo: Path) -> None:
    """Re-wrapping a paragraph or a quoted message puts a line break, and a
    `> ` or `# `, between a name's words. The scan must still see it."""
    first, second = NAME.split(" ")
    _commit(repo, "notes.md", f"> the user said they did the {first}\n> {second.lower()} again\n")
    result = _scan(repo)
    assert result.returncode == 1 and "notes.md" in result.stdout, result.stdout


def test_always_fine_holds_in_any_case(repo: Path) -> None:
    """The database spells them `coffee` and `SAVINGS`; ALWAYS_FINE spells
    them otherwise. Both are still exceptions, and so are their other cases."""
    _commit(repo, "notes.md", "Coffee, savings and COFFEE\n")
    result = _scan(repo)
    assert result.returncode == 0, result.stdout


def test_a_clean_tree_passes(repo: Path) -> None:
    assert _scan(repo).returncode == 0


def test_an_area_you_created_is_a_private_name(repo: Path) -> None:
    """An Area's name lives in `label`. Reading `name` raised, was swallowed, and Areas were never scanned."""
    _commit(repo, "notes.md", f"filed under {AREA}\n")
    result = _scan(repo)
    assert result.returncode == 1 and "notes.md" in result.stdout, result.stdout


def test_a_seeded_area_is_product_vocabulary_not_a_private_name(repo: Path) -> None:
    _commit(repo, "notes.md", "the Fitness area page\n")
    assert _scan(repo).returncode == 0


def test_a_missing_name_column_fails_rather_than_skipping_the_table(repo: Path) -> None:
    conn = sqlite3.connect(repo / "names.db")
    conn.execute("ALTER TABLE goal RENAME COLUMN name TO title")
    conn.commit()
    conn.close()
    result = _scan(repo)
    assert result.returncode != 0 and "goal" in (result.stdout + result.stderr), result.stdout + result.stderr
