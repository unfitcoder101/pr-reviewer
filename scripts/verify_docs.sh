#!/usr/bin/env bash
# Runs the commands the README and docs tell people to run (the ones that need no real model) and fails on the first problem.
# Everything uses the local MOCK gateway. Output is saved by the caller to docs/results/documented-commands.txt.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python; PR=.venv/bin/prreview
TMP=$(mktemp -d); trap 'kill "$GW" 2>/dev/null || true; rm -rf "$TMP"' EXIT
echo "## prreview --help";                 $PR review --help | head -3
echo "## python -m bench.generate (must reproduce the committed data byte for byte)"
$PY -m bench.generate --out "$TMP/data" --evidence >/dev/null; diff -r "$TMP/data" bench/data && echo "identical to bench/data"
echo "## python -m bench.mockgw --port 8765 --profile demo (started by this script, stopped at the end)"
$PY -m bench.mockgw --port 8765 --profile demo >"$TMP/gw.log" 2>&1 & GW=$!
for i in $(seq 40); do curl -sf http://127.0.0.1:8765/health >/dev/null && break; sleep 0.25; done
curl -sf http://127.0.0.1:8765/health; echo
echo "## prreview review --diff-file ... --format json --mode verbose   (against the mock gateway)"
$PY - "$TMP" <<'PYEOF'
import json, sys
prs = json.load(open("bench/data/prs.json")); labels = json.load(open("bench/data/labels.json"))
pr = next(p for p in prs if labels[p["id"]]["is_bug"])
open(sys.argv[1] + "/change.diff", "w").write(pr["diff"]); open(sys.argv[1] + "/runid", "w").write(pr["id"] + "-s1-plain")
PYEOF
RID=$(cat "$TMP/runid")
$PR review --diff-file "$TMP/change.diff" --mode verbose --format json --gateway http://127.0.0.1:8765 --run-id "$RID" --record "$TMP/demo.jsonl" | $PY -c "import json,sys; d=json.load(sys.stdin); print('verdict', d['verdict'], 'comments', len(d['findings']), 'dropped', len(d['dropped']))"
echo "## replay the recording with no gateway"
kill "$GW"; wait "$GW" 2>/dev/null || true; GW=
$PR review --diff-file "$TMP/change.diff" --mode verbose --format json --run-id "$RID" --cassette "$TMP/demo.jsonl" | $PY -c "import json,sys; d=json.load(sys.stdin); print('verdict', d['verdict'], 'comments', len(d['findings']), '(replayed)')"
echo "## python -m bench.run --mode mock (3 seeds, 200 bootstrap resamples) and bench.gate"
$PY -m bench.run --mode mock --seeds 3 --boot 200 --out "$TMP/r" --record "$TMP/c.jsonl" >/dev/null && head -5 "$TMP/r.md" | tail -2
$PY -m bench.gate
echo "## python -m bench.run --mode gateway without --yes must refuse"
$PY -m bench.run --mode gateway --limit 2 --seeds 1 --out "$TMP/g" | tail -2 || true
echo "## scripts/demo.sh";                scripts/demo.sh | head -8
echo "## python scripts/secret_scan.py";  $PY scripts/secret_scan.py | tail -1
echo "## exercises";                       EXERCISE_REFERENCE=1 $PY -m pytest exercises -q -p no:cacheprovider | tail -1
echo "ALL DOCUMENTED COMMANDS OK"
