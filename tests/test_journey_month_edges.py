"""The `streaks-shields-linking` journey's frozen days stay inside today's
month, whatever today is (ticket 157 D8).

It asserts "❄4" frozen days *this month*, and it used to seed today −2, −1,
+1 and +2, so on the last two and first two days of a month one of the four
fell in the neighbouring month and the journey failed for the calendar's
sake. The server reads the real clock, so the journey cannot pin a date. The
choice of days is a function of today, and this runs it for every date in
three years, leap day included.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MONTH = ROOT / ".claude" / "skills" / "verify-lifeview" / "scripts" / "month.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node, as the journeys do")
def test_four_frozen_days_inside_the_month_and_never_today() -> None:
    first, last = date(2026, 1, 1), date(2028, 12, 31)
    days = [(first + timedelta(n)).isoformat() for n in range((last - first).days + 1)]
    script = (f"import {{ frozenRanges }} from {json.dumps(MONTH.as_uri())};\n"
              f"console.log(JSON.stringify({json.dumps(days)}.map((d) => frozenRanges(d))));")
    out = subprocess.run(["node", "--input-type=module", "-e", script], check=True, capture_output=True, text=True)
    problems = []
    for today, ranges in zip(days, json.loads(out.stdout), strict=True):
        t = date.fromisoformat(today)
        frozen = []
        for a, b in ranges:
            start, end = date.fromisoformat(a), date.fromisoformat(b)
            frozen += [start + timedelta(n) for n in range((end - start).days + 1)]
        if len(set(frozen)) != 4 or t in frozen or any((d.year, d.month) != (t.year, t.month) for d in frozen):
            problems.append(today)
    assert not problems, f"{len(problems)} day(s), first {problems[:4]}"
