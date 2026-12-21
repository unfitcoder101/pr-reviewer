"""Review-quality metrics: recall and precision PER BUG CATEGORY, and the false-alarm rate on the clean PRs, each with a PR-level
bootstrap interval. Pure functions over the per-PR records (same records the other bench metrics use), plus a small CLI that
replays the committed cassette (no model, no network) and saves a result with a run header.

Definitions (all for one configuration, `quiet` by default; the unit that is resampled is the PR):
  recall(category)     = share of runs on that category's bug PRs where a shown comment cites the seeded bug (medium/high severity, within +-2 lines)
  precision(category)  = right comments / all shown comments on that category's bug PRs (a comment elsewhere on the PR counts as wrong); None if no comments
  false_alarm_rate     = share of runs on the clean PRs where the bot showed at least one comment
With 2-3 PRs per category the intervals are wide on purpose: read them before reading the point estimates.

    python -m bench.quality --out docs/results/quality-mock
"""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from bench.metrics import Rec, bug_found_rate, cluster_bootstrap, precision
from bench.run import git_sha, load_bench, run_bench
from prreview.backends import CassetteBackend

ROOT = Path(__file__).resolve().parent.parent
SIM_LABEL = "simulated, mock reviewer, local machine"


def false_alarm_rate(rs: list[Rec]) -> float | None:
    clean = [r for r in rs if not r.is_bug]
    return sum(r.n_comments > 0 for r in clean) / len(clean) if clean else None


def _cell(rs: list[Rec], stat: Callable[[list[Rec]], float | None], n_boot: int) -> dict:
    v, lo, hi = cluster_bootstrap(rs, stat, n=n_boot, seed=21)
    return {"value": v, "lo": lo, "hi": hi}


def category_metrics(records: list[Rec], kinds: dict[str, str], n_boot: int = 2000, config: str = "quiet") -> dict:
    rs = [r for r in records if r.config == config]
    bugs = [r for r in rs if r.is_bug]
    clean = [r for r in rs if not r.is_bug]
    by_cat: dict[str, dict] = {}
    for kind in sorted({kinds[r.pr_id] for r in bugs}):
        sub = [r for r in bugs if kinds[r.pr_id] == kind]
        by_cat[kind] = {"n_prs": len({r.pr_id for r in sub}), "n_runs": len(sub), "n_comments": sum(r.n_comments for r in sub),
                        "recall": _cell(sub, bug_found_rate, n_boot), "precision": _cell(sub, precision, n_boot)}
    return {"config": config,
            "overall": {"recall": _cell(rs, bug_found_rate, n_boot), "precision": _cell(rs, precision, n_boot)},
            "by_category": by_cat,
            "clean": {"n_prs": len({r.pr_id for r in clean}), "n_runs": len(clean), "false_alarm_rate": _cell(clean, false_alarm_rate, n_boot)}}


def _pct(c: dict) -> str:
    if c["value"] is None:
        return "n/a (no comments)"
    if c["lo"] is None:
        return f"{c['value'] * 100:.1f}%"
    return f"{c['value'] * 100:.1f}% ({c['lo'] * 100:.0f}-{c['hi'] * 100:.0f})"


def section_markdown(q: dict) -> str:
    L = [f"## Review quality per bug category (`{q['config']}` configuration; 95% bootstrap interval over PRs in brackets)", "",
         "| category | PRs | runs | recall | precision of its comments |", "|---|---|---|---|---|"]
    for k, c in q["by_category"].items():
        L.append(f"| {k} | {c['n_prs']} | {c['n_runs']} | {_pct(c['recall'])} | {_pct(c['precision'])} |")
    o, cl = q["overall"], q["clean"]
    L += [f"| **all PRs** (precision here also counts comments on clean PRs) | | | {_pct(o['recall'])} | {_pct(o['precision'])} |", "",
          "Per-category precision counts only comments shown on that category's bug PRs; comments on clean PRs appear in the false-alarm line below.", "",
          f"False-alarm rate on the clean PRs ({cl['n_prs']} PRs, {cl['n_runs']} runs): **{_pct(cl['false_alarm_rate'])}** "
          "(share of runs where the bot showed at least one comment on a PR with no bug).", ""]
    return "\n".join(L)


def to_markdown(q: dict, meta: dict) -> str:
    head = [f"# Review quality: {meta.get('name', 'bench')}", "", f"- label: **{meta['label']}**", f"- command: `{meta['command']}`",
            f"- date: {meta['date']}  git: {meta['git_sha']}", f"- configuration: {meta['config']}, seeds per PR: {meta['seeds']}, bootstrap resamples: {meta['n_boot']}", ""]
    return "\n".join(head) + "\n" + section_markdown(q) + "\nThese numbers describe the harness and noise control under the mock reviewer's assumed behaviour, not any real model.\n"


def compute_from_cassette(cassette: str | Path, seeds: int, n_boot: int, data: str | Path = ROOT / "bench" / "data") -> dict:
    prs, labels, evidence = load_bench(data)
    res = run_bench(prs, labels, evidence, CassetteBackend(cassette), list(range(1, seeds + 1)), n_boot=1)
    q: dict = category_metrics([Rec(**r) for r in res["records"]], {k: v["kind"] for k, v in labels.items()}, n_boot=n_boot)
    return q


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bench.quality")
    ap.add_argument("--cassette", default=str(ROOT / "bench" / "cassettes" / "mock-s5.jsonl"))
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--out", required=True, help="writes <out>.json and <out>.md")
    a = ap.parse_args(argv)
    q = compute_from_cassette(a.cassette, a.seeds, a.boot)
    meta = {"name": Path(a.out).name, "label": SIM_LABEL, "command": "python -m bench.quality " + " ".join(argv if argv is not None else sys.argv[1:]),
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "git_sha": git_sha(), "config": q["config"], "seeds": a.seeds, "n_boot": a.boot,
            "source": "replay of the committed cassette (no model called)"}
    Path(a.out + ".json").write_text(json.dumps({"meta": meta, "quality": q}, indent=1) + "\n")
    Path(a.out + ".md").write_text(to_markdown(q, meta))
    print(to_markdown(q, meta))
    return 0


if __name__ == "__main__":
    sys.exit(main())
