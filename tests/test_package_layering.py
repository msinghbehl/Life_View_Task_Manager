"""Each package imports only the layers below it, and only `clients/`
and the wiring beside it touch the network.

Every rule has one implementation, in `core` (03: two entrypoints, one
`core`). The layers, bottom up:

- `core`: rules. Imports nothing above it, and no HTTP library.
- `bot_ops`, `notifier_ops`: pure operations over `core`. They take model
  callers and never build one, so they import no HTTP library and no
  `clients`. Neither imports the other's layer or the API's.
- `clients/`: the real Telegram and OpenRouter clients, over `core` only.
- `api_routes`: HTTP routes over `core`. Only `api_routes/deps.py`, the
  API's wiring module, builds a client.
- `bot_transport`: glues `bot_ops` and `notifier_ops` to Telegram, so it
  may use both, and `clients`.
- `api.py`, `bot.py`: the two processes, which nothing imports.

History: until 2026-11-01, `core.training.block_review`, two `api_routes` modules
and two `notifier_ops` modules imported `bot_ops.classifier` only to name
`ModelCaller`, and `bot_ops` built two live OpenRouter clients itself
(`execute_food_lookup._nutrition_model`, and `transcribe`'s default
argument), although `bot_ops` claimed to contain no network code. Ticket
126 fixed all three. The test checks every import at any depth: one
inside a function or a `TYPE_CHECKING` block still couples the packages.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENTRYPOINTS = {"api", "bot"}
NETWORK = {"httpx", "requests", "aiohttp", "socket", "urllib.request", "http.client"}
FORBIDDEN = {
    "core": {"api_routes", "bot_ops", "bot_transport", "notifier_ops", "clients", "scripts"} | ENTRYPOINTS | NETWORK,
    "bot_ops": {"api_routes", "bot_transport", "notifier_ops", "clients"} | ENTRYPOINTS | NETWORK,
    "notifier_ops": {"api_routes", "bot_transport", "bot_ops", "clients"} | ENTRYPOINTS | NETWORK,
    "clients": {"api_routes", "bot_ops", "bot_transport", "notifier_ops", "scripts"} | ENTRYPOINTS,
    "api_routes": {"bot_ops", "bot_transport", "notifier_ops", "clients"} | ENTRYPOINTS | NETWORK,
    "bot_transport": {"api_routes"} | ENTRYPOINTS,
    "scripts": {"api_routes", "bot_ops", "bot_transport", "notifier_ops", "clients"} | ENTRYPOINTS | NETWORK,
}
ALLOWED = {
    ("api_routes/deps.py", "clients"),
    ("api_routes/deps.py", "httpx"),
}


def _imported(tree: ast.AST) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append((node.lineno, node.module))
    return found


def _forbidden_match(module: str, forbidden: set[str]) -> str | None:
    """The forbidden name `module` falls under, or None. `urllib.request`
    is forbidden but `urllib.parse` is not, so match whole dotted prefixes."""
    parts = module.split(".")
    for i in range(1, len(parts) + 1):
        prefix = ".".join(parts[:i])
        if prefix in forbidden:
            return prefix
    return None


def layering_violations(root: Path = ROOT) -> list[str]:
    violations: list[str] = []
    for package, forbidden in FORBIDDEN.items():
        for file in sorted((root / package).rglob("*.py")):
            rel = file.relative_to(root).as_posix()
            for lineno, module in _imported(ast.parse(file.read_text())):
                hit = _forbidden_match(module, forbidden)
                if hit and (rel, hit) not in ALLOWED:
                    violations.append(f"{rel}:{lineno}: {package} imports {module}")
    return violations


def test_no_package_imports_across_or_up_the_layers() -> None:
    found = layering_violations()
    assert not found, (
        "Shared code belongs in core; real clients live in clients/ and are "
        "built only by the entrypoints and their wiring:\n" + "\n".join(found)
    )


def test_the_check_reaches_every_package() -> None:
    """A glob that matches nothing would pass vacuously."""
    for package in FORBIDDEN:
        assert len(list((ROOT / package).rglob("*.py"))) >= 3, package


def test_a_dotted_rule_matches_only_its_own_module() -> None:
    assert _forbidden_match("urllib.request", NETWORK) == "urllib.request"
    assert _forbidden_match("urllib.parse", NETWORK) is None
    assert _forbidden_match("httpx._client", NETWORK) == "httpx"
    assert _forbidden_match("clients.openrouter", {"clients"}) == "clients"
    assert _forbidden_match("clientsx", {"clients"}) is None
