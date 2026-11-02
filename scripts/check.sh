#!/bin/bash
# Every automated check this repo has, in one command -- the same one CI runs
# (.github/workflows/check.yml).
#
#   scripts/check.sh            lint + types + all pytest + web build check (~3 min)
#   scripts/check.sh --e2e      also the Playwright suite (MSW-mocked; slow, darwin snapshots)
#
# ⚠️ Ticket 78: the e2e suite sat at 29 failures long enough for three real
# bugs to ship behind it, and until 2026-11-01 ruff had never been run at
# all -- 8 violations, and a timezone rule the config assumed was on. A check
# nothing runs is not a check.
#
# Never builds into web/dist: the live launchd API serves that directory out
# of this checkout. `tsc -b` type-checks without touching it.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-.venv/bin/python}"
step() { printf '\n== %s\n' "$*"; }

step "ruff (lint, incl. DTZ timezone and T20 print rules)"
"$PYTHON" -m ruff check .

step "pytest (unit, API, contract, property checks)"
"$PYTHON" -m pytest -q -p no:cacheprovider

step "web: tsc"
(cd web && npx tsc -b)

step "web: oxlint"
(cd web && npx oxlint)

if db="$("$PYTHON" scripts/privacy_scan.py --print-db)"; then
  step "privacy scan (reads private names from $db)"
  "$PYTHON" scripts/privacy_scan.py --db "$db"
else
  step "privacy scan skipped: no database at $db (CI has none -- run it locally before pushing)"
fi

if [ "${1:-}" = "--e2e" ]; then
  step "web: Playwright e2e"
  (cd web && npx playwright test)
fi

printf '\nall checks passed\n'
