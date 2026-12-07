"""The Telegram transport: turns one Telegram update into `bot_ops` and
`notifier_ops` calls, and their results back into Telegram messages.

There are three layers, and each owns one thing:

- `bot_ops/` holds the operations. They are pure and testable, and take
  a model caller. No Telegram types, and no network.
- `bot_transport/` (this package) is the glue. Every function takes an
  injected `TelegramClient` and model callers and never builds a client,
  so tests drive it with fakes. The one real call it names is voice
  transcription, `clients.openrouter.call_openrouter_audio`, handed to
  `bot_ops.transcribe`.
- `bot.py` is the process. It reads the environment, builds the real
  clients, runs the poll loop and ticks the notifier.

Split out of `bot.py` on 2026-11-01 (ticket 126, item 5), when it reached
600 lines against the 300-line convention.
"""
