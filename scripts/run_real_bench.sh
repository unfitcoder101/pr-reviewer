#!/usr/bin/env bash
# Runs the bench against YOUR gateway (a real model) and saves the result separately from the simulated ones.
#
#   export GATEWAY_URL=https://your-gateway.example     # no trailing path; the client adds /v1/chat/completions
#   export GATEWAY_API_KEY=...                          # export it in your shell; this script never reads a .env file and never prints the key
#   scripts/run_real_bench.sh --limit 6 --seeds 1 --dry-run [--price-in 3 --price-out 15]   # FIRST: prints requests, tokens, max cost; calls nothing, needs no env
#   scripts/run_real_bench.sh --limit 6 --seeds 1 --model "<model name>"                   # 12 real calls (6 PRs x 1 seed x 2 prompts); asks before calling, or pass --yes
#
# Results: docs/results/real/bench-real-<UTC time>-l<limit>-s<seeds>.{json,md} plus .cassette.jsonl (raw replies) and .recorded.json
# (per-case outputs with model, date, git SHA, for the page's "recorded" viewer). All say "UNREVIEWED". Read docs/RUN-REAL.md before quoting a number.
set -euo pipefail
cd "$(dirname "$0")/.."
LIMIT=6; SEEDS=1; YES=0; DRY=0; PIN=""; POUT=""; MODEL="${REAL_MODEL:-}"
while [ $# -gt 0 ]; do
  case "$1" in
    --limit) LIMIT="${2:-}"; shift 2 ;;
    --seeds) SEEDS="${2:-}"; shift 2 ;;
    --yes) YES=1; shift ;;
    --dry-run) DRY=1; shift ;;
    --price-in) PIN="${2:-}"; shift 2 ;;
    --price-out) POUT="${2:-}"; shift 2 ;;
    --model) MODEL="${2:-}"; shift 2 ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1 (use --limit N --seeds N [--dry-run] [--price-in X --price-out Y] [--model NAME] [--yes])" >&2; exit 2 ;;
  esac
done
case "$LIMIT" in ''|*[!0-9]*|0) echo "--limit must be a positive whole number" >&2; exit 2 ;; esac
case "$SEEDS" in ''|*[!0-9]*|0) echo "--seeds must be a positive whole number" >&2; exit 2 ;; esac
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
if [ "$DRY" -eq 1 ]; then          # before any environment check: a dry run never needs, reads or prints a gateway setting
  PLAN_ARGS=(--limit "$LIMIT" --seeds "$SEEDS"); [ -z "$PIN" ] || PLAN_ARGS+=(--price-in "$PIN"); [ -z "$POUT" ] || PLAN_ARGS+=(--price-out "$POUT")
  exec "$PY" -m bench.plan "${PLAN_ARGS[@]}"
fi
missing=""
[ -n "${GATEWAY_URL:-}" ] || missing="$missing GATEWAY_URL"
[ -n "${GATEWAY_API_KEY:-}" ] || missing="$missing GATEWAY_API_KEY"
if [ -n "$missing" ]; then echo "error: set$missing in your shell first (see the header of this script)" >&2; exit 2; fi
case "$GATEWAY_URL" in http://*|https://*) ;; *) echo "error: GATEWAY_URL must start with http:// or https://" >&2; exit 2 ;; esac

CALLS=$((LIMIT * SEEDS * 2))
TENANT="${REAL_TENANT:-pr-reviewer}"; FEATURE="${REAL_FEATURE:-review}"
OUTDIR="${REAL_RESULTS_DIR:-docs/results/real}"
echo "PLAN: $CALLS real calls through $GATEWAY_URL (tenant=$TENANT feature=$FEATURE): $LIMIT PRs x $SEEDS seed(s) x 2 prompts, plus at most one retry each."
"$PY" -m bench.plan --limit "$LIMIT" --seeds "$SEEDS" | sed -e '1d' -e 's/^/      /'
echo "      (Run with --dry-run to see only this.)"
if [ "$YES" -ne 1 ]; then
  if [ -t 0 ]; then read -r -p "Make these calls? [y/N] " ans; [ "$ans" = "y" ] || { echo "cancelled, nothing was called"; exit 2; }
  else echo "not interactive: re-run with --yes to confirm. Nothing was called." >&2; exit 2; fi
fi
mkdir -p "$OUTDIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)-l${LIMIT}-s${SEEDS}"
OUT="$OUTDIR/bench-real-$STAMP"
"$PY" -m bench.run --mode gateway --yes --limit "$LIMIT" --seeds "$SEEDS" --gateway "$GATEWAY_URL" --tenant "$TENANT" --feature "$FEATURE" \
  --name "bench-real-$STAMP" --out "$OUT" --record "$OUT.cassette.jsonl" > "$OUT.stdout.txt"
"$PY" -m bench.recorded --cassette "$OUT.cassette.jsonl" --result "$OUT.json" --model "${MODEL:-not stated (see served_by in the .json)}" --out "$OUT.recorded.json" --limit "$LIMIT"
echo
echo "Saved: $OUT.md  $OUT.json  $OUT.cassette.jsonl  $OUT.recorded.json"
echo "STATUS: UNREVIEWED REAL-MODEL RESULT. Read the file, check the dropped findings, then decide what you may say. See docs/RUN-REAL.md."
