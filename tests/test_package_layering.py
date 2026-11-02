"""`core` imports no outer package, and the three outer packages never
import each other.

Every rule has one implementation, in `core` (03: two entrypoints, one
`core`). `bot_ops`, `notifier_ops` and `api_routes` are three separate
callers of it, and the bot does not call the API. Until 2026-11-01,
`core.block_review`, two `api_routes` modules and two `notifier_ops`
modules all imported `bot_ops.classifier`, only to name `ModelCaller`, a
type alias. So importing a `core` module loaded the bot's classifier.
The alias now lives in `core.model_caller`.

Only the entrypoints (`api.py`, `bot.py`, `telegram_client.py`) wire real
clients, and `api_routes.deps` is the API's wiring module, so its
`telegram_client` import is allowed. `ALLOWED` names the one other
exception, which is a known breach. The test checks every import, at
any depth: one inside a function or a `TYPE_CHECKING` block still couples
the packages.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENTRYPOINTS = {"api", "bot", "telegram_client"}
OUTER = {"api_routes", "bot_ops", "bot_transport", "notifier_ops"}
FORBIDDEN = {
    "core": OUTER | ENTRYPOINTS | {"scripts"},
    "api_routes": (OUTER - {"api_routes"}) | {"api", "bot"},
    "bot_ops": (OUTER - {"bot_ops"}) | ENTRYPOINTS,
    "notifier_ops": (OUTER - {"notifier_ops"}) | ENTRYPOINTS,
    # The bot's transport glues bot_ops and notifier_ops to Telegram, so
    # it is the one outer package allowed to use the other two.
    "bot_transport": {"api_routes", "api", "bot"},
    "scripts": OUTER | ENTRYPOINTS,
}
ALLOWED = {
    ("api_routes/deps.py", "telegram_client"),
    # ⚠️ A known breach, not a design: `_nutrition_model` builds a real
    # httpx client inside bot_ops when OPENROUTER_FOOD_MODEL is set, which
    # telegram_client.py's own docstring says bot_ops never does. The fix is
    # for bot.py to build the food caller and pass it down. Delete this line
    # when that lands.
    ("bot_ops/execute_food_lookup.py", "telegram_client"),
}


def _imported_roots(tree: ast.AST) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name.split(".")[0]) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append((node.lineno, node.module.split(".")[0]))
    return found


def layering_violations(root: Path = ROOT) -> list[str]:
    violations: list[str] = []
    for package, forbidden in FORBIDDEN.items():
        for file in sorted((root / package).rglob("*.py")):
            rel = file.relative_to(root).as_posix()
            for lineno, imported in _imported_roots(ast.parse(file.read_text())):
                if imported in forbidden and (rel, imported) not in ALLOWED:
                    violations.append(f"{rel}:{lineno}: {package} imports {imported}")
    return violations


def test_no_package_imports_across_or_up_the_layers() -> None:
    found = layering_violations()
    assert not found, (
        "Shared code belongs in core; only the entrypoints wire real clients:\n"
        + "\n".join(found)
    )


def test_the_check_reaches_every_package() -> None:
    """A glob that matches nothing would pass vacuously."""
    for package in FORBIDDEN:
        assert len(list((ROOT / package).rglob("*.py"))) >= 3, package
