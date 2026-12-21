#!/usr/bin/env bash
# Starts the demo locally (mock reviewer), runs scripts/browser_check.mjs in headless Chromium via Playwright from ~/pw-tools (PW_TOOLS to change), stops the server.
#   scripts/browser_check.sh [screenshot-dir]      default docs/screenshots
set -uo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-docs/screenshots}"; PORT="${BROWSER_CHECK_PORT:-8137}"
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
RATE_LIMIT_PER_MINUTE=100 PORT="$PORT" "$PY" -m prreview.web >/dev/null 2>&1 & PID=$!
trap 'kill $PID 2>/dev/null' EXIT
for i in $(seq 40); do curl -sf "localhost:$PORT/health" >/dev/null && break; sleep 0.25; done
node scripts/browser_check.mjs "http://localhost:$PORT" "$OUT"
