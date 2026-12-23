#!/usr/bin/env bash
# Checks to run AFTER you deploy, against the public URL. Prints a PASS/FAIL table; exit 1 if anything failed.
#   scripts/postdeploy_check.sh https://your-demo.onrender.com
# It sends about RATE_LIMIT+8 small requests (the last check deliberately trips the rate limit, so your IP is limited for ~1 minute afterwards;
# wait a minute before running it again). The first request may take a minute on a free instance that was asleep (set POSTDEPLOY_HEALTH_WAIT to change).
# It never sends a token and never uses gateway mode, so it cannot cost anything.
set -uo pipefail
cd "$(dirname "$0")/.."
URL="${1:-}"
if [ -z "$URL" ]; then echo "usage: scripts/postdeploy_check.sh <demo-url>" >&2; exit 2; fi
URL="${URL%/}"
case "$URL" in http://*|https://*) ;; *) echo "usage: scripts/postdeploy_check.sh <demo-url>  (must start with http:// or https://)" >&2; exit 2 ;; esac
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
WAIT="${POSTDEPLOY_HEALTH_WAIT:-90}"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
FAILS=0; ROWS=()
row() { ROWS+=("$(printf '%-5s %-34s %s' "$2" "$1" "$3")"); [ "$2" = "FAIL" ] && FAILS=$((FAILS + 1)); return 0; }
finish() {
  echo "== postdeploy check: $URL =="; printf '%s\n' "${ROWS[@]}"
  if [ "$FAILS" -eq 0 ]; then echo "RESULT: all checks passed"; exit 0; else echo "RESULT: $FAILS check(s) FAILED"; exit 1; fi
}
jget() { "$PY" -c "import json,sys; d=json.load(open(sys.argv[1])); print($2)" "$1" 2>/dev/null; }
req() { # outfile, extra curl args...   -> prints the HTTP status; body in outfile, headers in outfile.h
  local out="$1"; shift; curl -sS -m 30 -o "$out" -D "$out.h" -w '%{http_code}' "$@" 2>/dev/null || echo 000
}

# 1. health (retries while a free instance wakes up)
code=$(curl -sS -m 10 --retry 100 --retry-delay 2 --retry-max-time "$WAIT" --retry-all-errors -o "$T/health" -w '%{http_code}' "$URL/health" 2>/dev/null || echo 000)
if [ "$code" = "200" ] && [ "$(jget "$T/health" 'd["ok"]')" = "True" ]; then row "health" PASS "GET /health 200"; else row "health" FAIL "GET /health -> $code (wrong URL, still starting, or crashed: see Render logs)"; finish; fi
MAXB=$(jget "$T/health" 'd["limits"]["max_diff_bytes"]'); RATE=$(jget "$T/health" 'd["limits"]["rate_limit_per_minute"]')

# 2. page
code=$(req "$T/page" "$URL/")
if [ "$code" = "200" ] && grep -q '<textarea' "$T/page"; then row "page" PASS "GET / serves the demo page"; else row "page" FAIL "GET / -> $code"; fi

# 3. a sample review returns findings (first request may be rate limited by an earlier run: wait once)
code=$(req "$T/samples" "$URL/samples"); SID=$(jget "$T/samples" 'd["samples"][0]["id"]')
code=$(req "$T/review" -X POST -H 'content-type: application/json' -d "{\"sample_id\": \"$SID\"}" "$URL/review")
if [ "$code" = "429" ]; then ra=$(grep -i '^retry-after' "$T/review.h" | tr -dc '0-9'); sleep "${ra:-60}"; code=$(req "$T/review" -X POST -H 'content-type: application/json' -d "{\"sample_id\": \"$SID\"}" "$URL/review"); fi
n=$(jget "$T/review" 'len(d["findings"])'); who=$(jget "$T/review" 'd["reviewer"]["backend"]'); md=$(jget "$T/review" 'd["reviewer"]["mode"]')
if [ "$code" = "200" ] && [ "${n:-0}" -ge 1 ] && [ "$who" = "rules" ] && [ "$md" = "simulated" ]; then row "sample review returns findings" PASS "$SID: $n finding(s), verdict $(jget "$T/review" 'd["verdict"]'), reviewer $who ($md)"; else row "sample review returns findings" FAIL "HTTP $code, findings=${n:-?}, reviewer=${who:-?}"; fi

# 4. oversize diff refused (a body bigger than the byte limit)
"$PY" - "$MAXB" "$T/big.json" <<'PYEOF'
import json, sys
n = int(sys.argv[1]) + 1000
diff = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,2 @@\n x\n+" + "y" * n + "\n"
open(sys.argv[2], "w").write(json.dumps({"diff": diff}))
PYEOF
code=$(req "$T/big" -X POST -H 'content-type: application/json' --data-binary "@$T/big.json" "$URL/review")
if [ "$code" = "413" ]; then row "oversize diff refused" PASS "HTTP 413 above $MAXB bytes"; else row "oversize diff refused" FAIL "HTTP $code (expected 413)"; fi

# 5. wrong origin refused
code=$(req "$T/origin" -X POST -H 'origin: https://not-allowed.invalid' -H 'content-type: application/json' -d "{\"sample_id\": \"$SID\"}" "$URL/review")
if [ "$code" = "403" ] && ! grep -qi '^access-control-allow-origin' "$T/origin.h"; then row "wrong origin refused" PASS "HTTP 403, no CORS headers"; else row "wrong origin refused" FAIL "HTTP $code (expected 403)"; fi

# 6. no secret-looking strings in anything we received
"$PY" - "$T" <<'PYEOF' > "$T/secretscan.txt"
import sys
from pathlib import Path
sys.path.insert(0, ".")
from scripts.secret_scan import PATTERNS
hits = []
for p in sorted(Path(sys.argv[1]).iterdir()):
    if p.name in ("big.json", "secretscan.txt"):
        continue
    text = p.read_text(errors="replace")
    hits += [f"{p.name}: {n}" for n, rx in PATTERNS.items() if rx.search(text)]
print("; ".join(hits))
PYEOF
if [ ! -s "$T/secretscan.txt" ] || [ "$(tr -d '[:space:]' < "$T/secretscan.txt")" = "" ]; then row "no secret-looking strings" PASS "checked bodies and headers of $(ls "$T" | grep -vc 'big.json\|secretscan') responses"; else row "no secret-looking strings" FAIL "$(cat "$T/secretscan.txt")"; fi

# 7. rate limit returns 429 (last, because it limits this IP for a minute)
tries=$((RATE + 5)); [ "$tries" -gt 60 ] && tries=60
got429=0
for i in $(seq "$tries"); do
  code=$(req "$T/rl" -X POST -H 'content-type: application/json' -d "{\"sample_id\": \"$SID\"}" "$URL/review")
  if [ "$code" = "429" ]; then got429=$i; break; fi
done
if [ "$got429" -gt 0 ] && grep -qi '^retry-after' "$T/rl.h"; then row "rate limit returns 429" PASS "429 with Retry-After on request $got429 (limit $RATE/min)"; else row "rate limit returns 429" FAIL "no 429 in $tries quick requests (limit reported as $RATE/min)"; fi
finish
