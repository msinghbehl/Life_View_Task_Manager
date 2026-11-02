"""`ModelCaller`: the one seam every LLM call site in this system is
injected through.

It lives in `core` because `core` uses it (`core.training.block_review`), and so do
`api_routes` and `notifier_ops`. When it lived in `bot_ops.classifier`,
each of those had to import the bot package to name a type. Only the
entrypoints build a real caller (`clients.openrouter.make_model_caller`);
everything else takes one as an argument and never touches a network.
`bot_ops.classifier` re-exports it, so existing `bot_ops` imports still
work.
"""
from __future__ import annotations

from collections.abc import Callable

# `call_model(prompt) -> raw response text`. A plain callable (not a
# Protocol class) is enough: tests pass a counting lambda/object, and
# `bot.py`'s real caller is a thin function wrapping an OpenRouter HTTP
# POST -- there is no state either side needs beyond "text in, text out".
ModelCaller = Callable[[str], str]
