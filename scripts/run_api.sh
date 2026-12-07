#!/bin/bash
# Wrapper for launchd (see docs/provisioning-guide-mac.md step 6): loads
# .env into the process environment, then execs uvicorn in its place so
# launchd supervises the real process directly (not this shell).
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
source .env
set +a
exec .venv/bin/uvicorn api:app --host 127.0.0.1 --port 8000
