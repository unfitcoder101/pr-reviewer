#!/usr/bin/env bash
# Checks to run BEFORE you deploy. Never starts Docker, never calls a network service, never reads a .env file.
#   scripts/predeploy_check.sh            # everything: static checks, env vars, secret scan, ruff, mypy, tests + coverage gate 90, bench gate
#   scripts/predeploy_check.sh --quick    # static checks, env vars and secret scan only (a few seconds)
# Prints a PASS/FAIL table; exit 1 if anything failed.
set -uo pipefail
cd "$(dirname "$0")/.."
QUICK=0; [ "${1:-}" = "--quick" ] && QUICK=1
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
BIN=.venv/bin; [ -d "$BIN" ] || BIN=""
DOCKERFILE="${PREDEPLOY_DOCKERFILE:-Dockerfile}"
FAILS=0; ROWS=()
row() { # name, status, detail
  ROWS+=("$(printf '%-5s %-28s %s' "$2" "$1" "$3")"); [ "$2" = "FAIL" ] && FAILS=$((FAILS + 1)); return 0
}
run() { # name, command...
  local name="$1"; shift; local out
  if out=$("$@" 2>&1); then row "$name" PASS "$(echo "$out" | tail -1 | cut -c1-90)"; else row "$name" FAIL "$(echo "$out" | tail -3 | tr '\n' ' ' | cut -c1-160)"; fi
}

# ---- static checks
tracked_env=$(git ls-files | grep -E '(^|/)\.env' | grep -v '\.example$' || true)
if [ -z "$tracked_env" ]; then row "no .env tracked" PASS "none of the tracked files is an .env"; else row "no .env tracked" FAIL "$tracked_env"; fi
if grep -qE '^USER +[^ ]+' "$DOCKERFILE" && ! grep -qE '^USER +(root|0)$' "$DOCKERFILE"; then row "dockerfile non-root" PASS "$(grep -E '^USER' "$DOCKERFILE" | tail -1)"; else row "dockerfile non-root" FAIL "no USER line, or it is root ($DOCKERFILE)"; fi
if grep -q ':latest' "$DOCKERFILE"; then row "dockerfile pinned base" FAIL "uses :latest"; else row "dockerfile pinned base" PASS "$(grep -E '^FROM' "$DOCKERFILE" | head -1)"; fi
if grep -q 'PORT' "$DOCKERFILE"; then row "dockerfile PORT from env" PASS "PORT referenced"; else row "dockerfile PORT from env" FAIL "PORT not referenced"; fi
if grep -q 'healthCheckPath: /health' render.yaml; then row "render health check" PASS "/health"; else row "render health check" FAIL "healthCheckPath missing"; fi
if grep -qE '^\.env' .dockerignore 2>/dev/null; then row "dockerignore excludes .env" PASS ".env in .dockerignore"; else row "dockerignore excludes .env" FAIL ".dockerignore missing or lacks .env"; fi
run "env vars" "$PY" scripts/check_env_vars.py
run "secret scan" "$PY" scripts/secret_scan.py

if [ "$QUICK" -eq 0 ]; then
  run "ruff" "${BIN:+$BIN/}ruff" check .
  run "mypy" "${BIN:+$BIN/}mypy" prreview bench scripts
  run "tests + coverage >= 90" bash -c "${BIN:+$BIN/}coverage run -m pytest -q && ${BIN:+$BIN/}coverage report --fail-under=90 | tail -1"
  run "bench regression gate" "$PY" -m bench.gate --max-drop 0.03 --max-category-drop 0.15
  dirty=$(git status --porcelain --untracked-files=no -- . ':!docs/results' | wc -l | tr -d ' ')   # saved check output in docs/results may be rewritten by this very run
  if [ "$dirty" = "0" ]; then row "git tree clean" PASS "nothing uncommitted"; else row "git tree clean" FAIL "$dirty uncommitted change(s): Render deploys what is pushed, not what is on disk"; fi
fi

echo "== predeploy check =="
printf '%s\n' "${ROWS[@]}"
if [ "$FAILS" -eq 0 ]; then echo "RESULT: all checks passed"; exit 0; else echo "RESULT: $FAILS check(s) FAILED"; exit 1; fi
