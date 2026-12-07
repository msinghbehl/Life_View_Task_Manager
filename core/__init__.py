"""Life View Task Manager — the `core/` package.

One implementation of every rule, shared by `bot.py` and `api.py`
(LVTM-0005). Phase 1 (this package's current contents) ships only the
foundation: the SQLite store and migration runner (`db`), the `Unit`
enum (`units`), period-boundary arithmetic (`periods`), and the `Area`
table (`areas`), plus a `VACUUM INTO` backup mechanism (`backup`).

No entity beyond Area exists yet — Items, Habits, Allowances and Goals
are phases 2-4 (see PLAN.md).
"""
