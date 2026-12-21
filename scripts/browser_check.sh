#!/usr/bin/env bash
# Starts the demo locally (mock reviewer), runs scripts/browser_check.mjs in headless Chromium via Playwright from ~/pw-tools (PW_TOOLS to change), stops the servers.
# Also starts bench.mockgw (OUR scripted mock gateway, not the llm-gateway) and a second demo in gateway mode with a throwaway token, to check what the UI shows in that mode.
#   scripts/browser_check.sh [screenshot-dir]      default docs/screenshots
set -uo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-docs/screenshots}"; PORT="${BROWSER_CHECK_PORT:-8137}"; GWPORT=$((PORT + 2)); UIPORT=$((PORT + 1))
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
OWNER_TOKEN="$("$PY" -c 'import secrets; print(secrets.token_urlsafe(24))')"; GWKEY="$("$PY" -c 'import secrets; print(secrets.token_urlsafe(24))')"
export OWNER_TOKEN
RATE_LIMIT_PER_MINUTE=100 PORT="$PORT" "$PY" -m prreview.web >/dev/null 2>&1 & P1=$!
"$PY" -m bench.mockgw --port "$GWPORT" --profile demo >/dev/null 2>&1 & P2=$!
REVIEWER_BACKEND=gateway GATEWAY_URL="http://127.0.0.1:$GWPORT" GATEWAY_API_KEY="$GWKEY" DEMO_BEARER_TOKEN="$OWNER_TOKEN" RATE_LIMIT_PER_MINUTE=100 PORT="$UIPORT" "$PY" -m prreview.web >/dev/null 2>&1 & P3=$!
trap 'kill $P1 $P2 $P3 2>/dev/null' EXIT
for i in $(seq 40); do curl -sf "localhost:$PORT/health" >/dev/null && curl -sf "localhost:$UIPORT/health" >/dev/null && curl -sf "localhost:$GWPORT/health" >/dev/null && break; sleep 0.25; done
GATEWAY_UI_URL="http://localhost:$UIPORT" node scripts/browser_check.mjs "http://localhost:$PORT" "$OUT"
