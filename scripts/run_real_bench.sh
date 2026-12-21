#!/usr/bin/env bash
# Runs the bench against YOUR gateway (a real model) and saves the result separately from the simulated ones.
#
#   export GATEWAY_URL=https://your-gateway.example     # no trailing path; the client adds /v1/chat/completions
#   export GATEWAY_API_KEY=...                          # export it in your shell; this script never reads a .env file and never prints the key
#   scripts/run_real_bench.sh --limit 6 --seeds 1       # 12 real calls (6 PRs x 1 seed x 2 prompts); asks before calling, or pass --yes
#
# Results: docs/results/real/bench-real-<UTC time>-l<limit>-s<seeds>.{json,md} plus a .cassette.jsonl (replies, for replay).
# They are labelled "REAL reviewer through the gateway (not simulated)" and "UNREVIEWED". Read docs/RUN-REAL.md before quoting a number.
set -euo pipefail
cd "$(dirname "$0")/.."
LIMIT=6; SEEDS=1; YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --limit) LIMIT="${2:-}"; shift 2 ;;
    --seeds) SEEDS="${2:-}"; shift 2 ;;
    --yes) YES=1; shift ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1 (use --limit N --seeds N [--yes])" >&2; exit 2 ;;
  esac
done
case "$LIMIT" in ''|*[!0-9]*|0) echo "--limit must be a positive whole number" >&2; exit 2 ;; esac
case "$SEEDS" in ''|*[!0-9]*|0) echo "--seeds must be a positive whole number" >&2; exit 2 ;; esac
missing=""
[ -n "${GATEWAY_URL:-}" ] || missing="$missing GATEWAY_URL"
[ -n "${GATEWAY_API_KEY:-}" ] || missing="$missing GATEWAY_API_KEY"
if [ -n "$missing" ]; then echo "error: set$missing in your shell first (see the header of this script)" >&2; exit 2; fi
case "$GATEWAY_URL" in http://*|https://*) ;; *) echo "error: GATEWAY_URL must start with http:// or https://" >&2; exit 2 ;; esac

PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
CALLS=$((LIMIT * SEEDS * 2))
TENANT="${REAL_TENANT:-pr-reviewer}"; FEATURE="${REAL_FEATURE:-review}"
OUTDIR="${REAL_RESULTS_DIR:-docs/results/real}"
echo "PLAN: $CALLS real calls through $GATEWAY_URL (tenant=$TENANT feature=$FEATURE): $LIMIT PRs x $SEEDS seed(s) x 2 prompts, plus at most one retry each."
echo "      Rough size: under $((CALLS * 1000)) tokens in total (estimate from docs/results/bench-mock.md). Cost = tokens x your model's price; check your gateway's own accounting."
if [ "$YES" -ne 1 ]; then
  if [ -t 0 ]; then read -r -p "Make these calls? [y/N] " ans; [ "$ans" = "y" ] || { echo "cancelled, nothing was called"; exit 2; }
  else echo "not interactive: re-run with --yes to confirm. Nothing was called." >&2; exit 2; fi
fi
mkdir -p "$OUTDIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)-l${LIMIT}-s${SEEDS}"
OUT="$OUTDIR/bench-real-$STAMP"
"$PY" -m bench.run --mode gateway --yes --limit "$LIMIT" --seeds "$SEEDS" --gateway "$GATEWAY_URL" --tenant "$TENANT" --feature "$FEATURE" \
  --name "bench-real-$STAMP" --out "$OUT" --record "$OUT.cassette.jsonl" > "$OUT.stdout.txt"
echo
echo "Saved: $OUT.md  $OUT.json  (and $OUT.cassette.jsonl)"
echo "STATUS: UNREVIEWED REAL-MODEL RESULT. Read the file, check the dropped findings, then decide what you may say. See docs/RUN-REAL.md."
