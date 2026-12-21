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
from bench.quality import category_metrics, false_alarm_rate
from bench.run import load_bench, run_bench
from prreview.backends import CassetteBackend

ROOT = Path(__file__).resolve().parent.parent
# metric -> (direction, tolerance). "higher" metrics may not fall by more than tol; "lower" may not rise by more than tol.
RULES = {"bug_found_rate": ("higher", 0.02), "verdict_accuracy": ("higher", 0.02), "precision": ("higher", 0.03),
         "comments_per_clean_pr": ("lower", 0.05), "false_block_rate": ("lower", 0.03), "false_alarm_rate": ("lower", 0.03)}
CATEGORY_DROP = 0.15       # per bug category (2-3 PRs each, so a single seed flip moves it a lot): recall and precision may not fall by more than this


def measure(cassette: str | Path, seeds: int, data: str | Path = ROOT / "bench" / "data") -> dict:
    prs, labels, evidence = load_bench(data)
    res = run_bench(prs, labels, evidence, CassetteBackend(cassette), list(range(1, seeds + 1)), n_boot=1)
    recs = [Rec(**r) for r in res["records"] if r["config"] == "quiet"]
    got: dict = {m: fn(recs) for m, fn in STATS.items()}
    got["false_alarm_rate"] = false_alarm_rate(recs)
    cats = category_metrics(recs, {k: v["kind"] for k, v in labels.items()}, n_boot=1)["by_category"]
    got["by_category"] = {k: {"recall": c["recall"]["value"], "precision": c["precision"]["value"]} for k, c in cats.items()}
    return got


def check(got: dict, baseline: dict, *, max_drop: float | None = None, max_category_drop: float = CATEGORY_DROP) -> list[str]:
    """max_drop (if given) replaces the tolerance of overall precision and recall (bug_found_rate). Metrics missing from an old baseline are skipped."""
    problems = []
    for metric, (direction, tol) in RULES.items():
        if max_drop is not None and metric in ("precision", "bug_found_rate"):
            tol = max_drop
        g, b = got.get(metric), baseline.get(metric)
        if g is None or b is None:
            continue
        if (direction == "higher" and g < b - tol) or (direction == "lower" and g > b + tol):
            problems.append(f"{metric}: {g:.3f} vs baseline {b:.3f} ({'must not fall' if direction == 'higher' else 'must not rise'} by more than {tol})")
    for kind, base_cat in (baseline.get("by_category") or {}).items():
        for m in ("recall", "precision"):
            g, b = ((got.get("by_category") or {}).get(kind) or {}).get(m), base_cat.get(m)
            if g is None or b is None:
                continue
            if g < b - max_category_drop:
                problems.append(f"category {kind} {m}: {g:.3f} vs baseline {b:.3f} (must not fall by more than {max_category_drop})")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bench.gate")
    ap.add_argument("--cassette", default=str(ROOT / "bench" / "cassettes" / "mock-s5.jsonl"))
    ap.add_argument("--baseline", default=str(ROOT / "bench" / "baseline.json"))
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--write-baseline", action="store_true")
    ap.add_argument("--max-drop", type=float, default=None, help="largest allowed fall of overall precision and recall (default: the per-metric tolerances in RULES)")
    ap.add_argument("--max-category-drop", type=float, default=CATEGORY_DROP, help="largest allowed fall of any single category's recall or precision")
    a = ap.parse_args(argv)
    got = measure(a.cassette, a.seeds)
    if a.write_baseline:
        Path(a.baseline).write_text(json.dumps(got, indent=1) + "\n")
        print(f"wrote {a.baseline}: {got}")
        return 0
    problems = check(got, json.loads(Path(a.baseline).read_text()), max_drop=a.max_drop, max_category_drop=a.max_category_drop)
    for m, v in got.items():
        if m != "by_category":
            print(f"{m}: {v:.3f}" if v is not None else f"{m}: n/a")
    for kind, c in got["by_category"].items():
        print(f"category {kind}: recall {c['recall']:.3f} precision " + ("n/a" if c["precision"] is None else f"{c['precision']:.3f}"))
    if problems:
        print("REGRESSION:\n  " + "\n  ".join(problems))
        return 1
    print("gate passed (replay only: no model was called)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
