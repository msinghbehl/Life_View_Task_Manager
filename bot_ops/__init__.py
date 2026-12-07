"""The bot's testable logic layer (phase 8, ticket 29) -- classifier,
Operations, and the execute seam. Mirrors `api_routes/`'s role for
`api.py`: everything importable and unit-testable with zero Telegram and
zero real-network calls lives here. The real long-poll loop, the real
Telegram Bot API calls, and the real OpenRouter HTTP call live in
`bot.py` instead, exactly the way `api_routes/deps.py`'s own docstring
draws that same line for `api.py`.
"""
