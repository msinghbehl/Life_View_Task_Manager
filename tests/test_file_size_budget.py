"""Runtime files stay under 300 lines, and the ones already over may
only shrink.

CLAUDE.md has said "Files < 300 lines" since phase 1, and nothing enforced
it: `bot.py` was listed at 402 lines in the 2026-09-05 stabilization notes
and had reached 600 by 2026-11-01. This is a ratchet, not a purge. Each
file over the limit is pinned at its size on the day it was recorded.
Growing it fails, and shrinking it fails too until the pin is lowered, so
every split locks in its gain. A new file over 300 fails outright.

Runtime code is root `*.py`, every top-level package (a directory with an
`__init__.py`), `scripts/`, and `web/src` minus its tests. A new package is
covered without editing this file. Test files are out of scope: a test's
length follows its fixtures, not its design.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 300

# Recorded 2026-11-01 (ticket 126, item 5), after bot.py's split.
# Lower a number when you shrink a file; delete the line once it is under LIMIT.
CEILINGS = {
    "web/src/components/today/CommitmentsByPeriod.tsx": 531,
    "core/allowance_log.py": 456,
    "api_routes/widgets/gauges.py": 437,
    "web/src/lib/gapApi.ts": 431,
    "bot_ops/classifier_prompt.py": 410,
    "core/items.py": 383,
    "bot_ops/execute_food_lookup.py": 374,
    "core/habit_log.py": 369,
    "core/habits.py": 361,
    "web/src/lib/types.ts": 359,
    "core/entries.py": 348,
    "web/src/components/area/AreaPage.tsx": 341,
    "web/src/components/forms/CreateEntityForm.tsx": 339,
    "core/food.py": 338,
    "scripts/allowances.py": 313,
    "core/sweep.py": 313,
    "core/habit_streak.py": 311,
    "api.py": 310,
    "core/economy_explain.py": 309,
    "web/src/lib/trainingApi.ts": 307,
    "scripts/goals.py": 301,
}


def runtime_files(root: Path = ROOT) -> list[Path]:
    files = list(root.glob("*.py"))
    for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        if d.name != "tests" and ((d / "__init__.py").exists() or d.name == "scripts"):
            files.extend(d.rglob("*.py"))
    web = root / "web" / "src"
    files.extend(
        p for p in web.rglob("*.ts*")
        if p.suffix in {".ts", ".tsx"} and ".test." not in p.name and ".spec." not in p.name
    )
    return sorted(files)


def budget_problems(root: Path = ROOT, ceilings: dict[str, int] = CEILINGS) -> list[str]:
    sizes = {p.relative_to(root).as_posix(): len(p.read_text().splitlines()) for p in runtime_files(root)}
    problems = []
    for path, n in sizes.items():
        ceiling = ceilings.get(path)
        if ceiling is None and n > LIMIT:
            problems.append(f"{path}: {n} lines, over the {LIMIT}-line limit. Split it.")
        elif ceiling is not None and n > ceiling:
            problems.append(f"{path}: grew to {n} lines, past its pinned {ceiling}. Split it.")
        elif ceiling is not None and n < ceiling:
            fix = "delete its CEILINGS line" if n <= LIMIT else f"lower its CEILINGS entry to {n}"
            problems.append(f"{path}: shrank to {n} lines; {fix} to lock that in.")
    problems.extend(f"{path}: in CEILINGS but gone; delete the line." for path in ceilings if path not in sizes)
    return problems


def test_no_runtime_file_outgrows_its_budget() -> None:
    problems = budget_problems()
    assert not problems, "\n".join(problems)


def test_the_budget_sees_every_runtime_layer() -> None:
    """A discovery rule that silently matched nothing would pass forever."""
    tops = {p.relative_to(ROOT).parts[0] for p in runtime_files()}
    assert {"core", "api_routes", "bot_ops", "bot_transport", "notifier_ops", "scripts", "web", "bot.py"} <= tops


def test_the_ratchet_catches_growth_and_new_big_files(tmp_path: Path) -> None:
    (tmp_path / "web" / "src").mkdir(parents=True)
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "big.py").write_text("x = 1\n" * (LIMIT + 1))
    (pkg / "pinned.py").write_text("x = 1\n" * 320)
    found = budget_problems(tmp_path, {"pkg/pinned.py": 310, "pkg/gone.py": 400})
    assert any(p.startswith("pkg/big.py: 301 lines") for p in found)
    assert any(p.startswith("pkg/pinned.py: grew to 320") for p in found)
    assert any(p.startswith("pkg/gone.py: in CEILINGS but gone") for p in found)
    assert not budget_problems(tmp_path, {"pkg/big.py": 301, "pkg/pinned.py": 320})
