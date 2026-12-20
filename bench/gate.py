"""Regression gate for CI: replay the recorded cassette (no model, no network) and compare the default (quiet)
configuration with a saved baseline. Fails when recall, verdict accuracy or precision drop, or when noise or false
blocks rise, by more than a small tolerance.

It checks YOUR CODE (parsing, noise control, verdict, scoring) and the prompt text: a changed prompt is a cassette miss,
which is on purpose; re-record with `python -m bench.run --mode mock --record ...` (or a real run) and re-baseline.

    python -m bench.gate                       # check
    python -m bench.gate --write-baseline      # after an intended change, from the replayed numbers
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from bench.metrics import STATS, Rec
from bench.run import load_bench, run_bench
from prreview.backends import CassetteBackend

ROOT = Path(__file__).resolve().parent.parent
# metric -> (direction, tolerance). "higher" metrics may not fall by more than tol; "lower" may not rise by more than tol.
RULES = {"bug_found_rate": ("higher", 0.02), "verdict_accuracy": ("higher", 0.02), "precision": ("higher", 0.03),
         "comments_per_clean_pr": ("lower", 0.05), "false_block_rate": ("lower", 0.03)}


def measure(cassette: str | Path, seeds: int, data: str | Path = ROOT / "bench" / "data") -> dict:
    prs, labels, evidence = load_bench(data)
    res = run_bench(prs, labels, evidence, CassetteBackend(cassette), list(range(1, seeds + 1)), n_boot=1)
    recs = [Rec(**r) for r in res["records"] if r["config"] == "quiet"]
    return {m: fn(recs) for m, fn in STATS.items()}


def check(got: dict, baseline: dict) -> list[str]:
    problems = []
    for metric, (direction, tol) in RULES.items():
        g, b = got[metric], baseline[metric]
        if g is None or b is None:
            continue
        if (direction == "higher" and g < b - tol) or (direction == "lower" and g > b + tol):
            problems.append(f"{metric}: {g:.3f} vs baseline {b:.3f} ({'must not fall' if direction == 'higher' else 'must not rise'} by more than {tol})")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bench.gate")
    ap.add_argument("--cassette", default=str(ROOT / "bench" / "cassettes" / "mock-s5.jsonl"))
    ap.add_argument("--baseline", default=str(ROOT / "bench" / "baseline.json"))
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--write-baseline", action="store_true")
    a = ap.parse_args(argv)
    got = measure(a.cassette, a.seeds)
    if a.write_baseline:
        Path(a.baseline).write_text(json.dumps(got, indent=1) + "\n")
        print(f"wrote {a.baseline}: {got}")
        return 0
    problems = check(got, json.loads(Path(a.baseline).read_text()))
    for m, v in got.items():
        print(f"{m}: {v:.3f}" if v is not None else f"{m}: n/a")
    if problems:
        print("REGRESSION:\n  " + "\n  ".join(problems))
        return 1
    print("gate passed (replay only: no model was called)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
