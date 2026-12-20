#!/usr/bin/env bash
# Demo: review a bug PR and a clean PR against a local MOCK gateway. No network, no keys, no real model.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-.venv/bin/python}"; [ -x "$PY" ] || PY=python3
exec "$PY" -m bench.demo
