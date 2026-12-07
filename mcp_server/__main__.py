"""`python -m mcp_server`: serve the agent's tools over stdio (ticket 168)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import httpx

from mcp_server.config import load_config
from mcp_server.protocol import Server, serve
from mcp_server.tools import TOOLS, Tools

INSTRUCTIONS = Path(__file__).with_name("instructions.md")
TIMEOUT_SECONDS = 30.0


def main() -> int:
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(name)s: %(message)s")
    try:
        config = load_config()
    except ValueError as exc:
        logging.getLogger("mcp_server").error("%s", exc)
        return 2
    with httpx.Client(base_url=config.api_url, timeout=TIMEOUT_SECONDS) as client:
        tools = Tools(client, web_url=config.web_url)
        server = Server(instructions=INSTRUCTIONS.read_text(), tools=TOOLS, call_tool=tools.call)
        serve(server, sys.stdin, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
