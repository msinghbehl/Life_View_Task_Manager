"""The only code that talks to the outside world over HTTP.

`openrouter` makes every model call (classification, coaching prose,
nutrition, voice transcription), and `telegram` wraps the Bot API.
Only the entrypoints and the wiring layers that sit beside them import
this package: `bot.py`, `bot_transport/` and `api_routes/deps.py`.
`core`, `bot_ops` and `notifier_ops` receive callers built here and never
import an HTTP library themselves (`tests/test_package_layering.py`).

Split from the root-level `telegram_client.py` on 2026-11-01 (ticket 126,
item 3), which held both clients, so the API imported a file named after
Telegram to get its LLM.
"""
