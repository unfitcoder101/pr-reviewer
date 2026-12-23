"""Run the bench: every PR x every seed x (plain, with test evidence) through the REAL reviewer code path, then apply each
noise-control configuration to the same raw model output and score it.

    python -m bench.run --mode mock   --seeds 5 --record bench/cassettes/mock-s5.jsonl --out docs/results/bench-mock
    python -m bench.run --mode replay --seeds 5 --cassette bench/cassettes/mock-s5.jsonl --out /tmp/replay   # CI: no model at all
    python -m bench.run --mode gateway --seeds 1 --gateway http://localhost:8000 ...                          # real run, see docs/RUN-REAL.md
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from bench.metrics import PRICES, STATS, Rec, cluster_bootstrap, paired_difference, summarize
from bench.mock import MockProfile, ScriptedMockBackend
from prreview.backends import Backend, CassetteBackend, Completion, GatewayBackend, RecordingBackend
from prreview.context import DictRepo, build_context
from prreview.diffparse import parse_diff
from prreview.engine import finalize, pr_text_warnings
from prreview.noise import NoiseConfig
from prreview.reviewer import Reviewer
from prreview.rules import RulesBackend
from prreview.sanitize import injection_findings
from prreview.schema import Finding

ROOT = Path(__file__).resolve().parent.parent
RULES_LABEL = "rules baseline, simulated (deterministic regex rules, no model)"
LOCATION_TOLERANCE = 2          # a comment "finds" the bug if it cites the bug's file within +-2 lines


def _cfg(**kw: object) -> NoiseConfig:
    c = NoiseConfig.quiet()
    for k, v in kw.items():
        setattr(c, k, v)
    return c


# name -> (noise config, does the reviewer get test evidence?)
CONFIGS: dict[str, tuple[NoiseConfig, bool]] = {
    "quiet": (NoiseConfig.quiet(), False),
    "verbose": (NoiseConfig.verbose(), False),
    "quiet_no_filter": (_cfg(hallucination_filter=False, name="quiet_no_filter"), False),
    "quiet_with_evidence": (_cfg(name="quiet_with_evidence"), True),
}
COMPARISONS = [("quiet", "verbose"), ("quiet", "quiet_no_filter"), ("quiet", "quiet_with_evidence")]
PAIRED_METRICS = ["bug_found_rate", "verdict_accuracy", "comments_per_clean_pr", "precision", "false_block_rate"]


class ServedByCounter:
    """Counts which provider the gateway said answered each call (x-served-by), so a result shows who really answered."""

    def __init__(self, inner: Backend) -> None:
        self.inner = inner
        self.counts: Counter[str] = Counter()

    def complete(self, messages: list[dict], *, run_id: str, request_id: str) -> Completion:
        c = self.inner.complete(messages, run_id=run_id, request_id=request_id)
        self.counts[c.served_by or "unknown"] += 1
        return c


def git_sha() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        return sha + ("+dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def load_bench(data_dir: str | Path) -> tuple[list[dict], dict[str, dict], dict[str, dict]]:
    d = Path(data_dir)
    return (json.loads((d / "prs.json").read_text()), json.loads((d / "labels.json").read_text()),
            json.loads((d / "evidence.json").read_text()))


def _matches(f: Finding, label: dict) -> bool:
    """A shown comment counts as catching the seeded bug if it cites the bug's file within +-2 lines AND is a real claim
    (medium or high severity). Without the severity rule a "consider a better name" comment on the bug's line scored as a
    catch, which inflated every configuration that shows more comments (found in the first run, see docs/results)."""
    return (bool(label["is_bug"]) and f.file == label["file"] and f.side == "new" and abs(f.line - label["line"]) <= LOCATION_TOLERANCE
            and f.severity != "low")


def run_bench(prs: list[dict], labels: dict[str, dict], evidence: dict[str, dict], backend: Backend, seeds: list[int], n_boot: int = 2000) -> dict:
    records: list[Rec] = []
    for pr in prs:
        label = labels[pr["id"]]
        files = parse_diff(pr["diff"])
        ctx = build_context(files, DictRepo(pr["files"]))
        injected = injection_findings(files)
        warnings = pr_text_warnings(pr["title"], pr["body"])
        for seed in seeds:
            for with_ev in (False, True):
                run_id = f"{pr['id']}-s{seed}-{'ev' if with_ev else 'plain'}"
                t0 = time.perf_counter()
                out = Reviewer(backend).review(files=files, ctx=ctx, title=pr["title"], body=pr["body"],
                                               evidence=evidence[pr["id"]]["text"] if with_ev else None, run_id=run_id)
                latency = time.perf_counter() - t0
                for name, (cfg, uses_ev) in CONFIGS.items():
                    if uses_ev != with_ev:
                        continue
                    if out.error:
                        records.append(Rec(pr["id"], seed, name, label["is_bug"], None, 0, 0, False, out.usage.prompt_tokens,
                                           out.usage.completion_tokens, latency, out.attempts - 1, {}, True))
                        continue
                    res = finalize([*out.raw_findings, *injected], files, cfg, usage=out.usage, warnings=warnings, evidence=evidence[pr["id"]]["text"] if with_ev else None)
                    n_match = sum(_matches(f, label) for f in res.findings)
                    records.append(Rec(pr["id"], seed, name, label["is_bug"], res.verdict, len(res.findings), n_match,
                                       bool(label["is_bug"]) and n_match > 0, out.usage.prompt_tokens, out.usage.completion_tokens,
                                       latency, out.attempts - 1, dict(Counter(d.reason for d in res.dropped))))
    by_cfg: dict[str, list[Rec]] = defaultdict(list)
    for r in records:
        by_cfg[r.config].append(r)
    summary: dict[str, dict] = {}
    for name, rs in by_cfg.items():
        s = summarize(rs)
        for m, fn in STATS.items():
            point, lo, hi = cluster_bootstrap(rs, fn, n=n_boot, seed=11)
            s[m] = {"value": point, "lo": lo, "hi": hi}
        summary[name] = s
    paired = []
    for a, b in COMPARISONS:
        for m in PAIRED_METRICS:
            paired.append({"a": a, "b": b, "metric": m, **paired_difference(by_cfg[a], by_cfg[b], STATS[m], n=n_boot, seed=13)})
    kinds = {pid: lab["kind"] for pid, lab in labels.items()}
    by_kind: dict[str, dict] = {}
    for name in ("quiet", "quiet_with_evidence"):
        groups: dict[str, list[Rec]] = defaultdict(list)
        for r in by_cfg[name]:
            if r.is_bug:
                groups[kinds[r.pr_id]].append(r)
        by_kind[name] = {k: sum(r.found for r in v) / len(v) for k, v in sorted(groups.items())}
    dropped = {name: dict(sum((Counter(r.dropped) for r in rs), Counter())) for name, rs in by_cfg.items()}
    from bench.quality import category_metrics  # imported here: bench.quality itself imports this module
    quality = category_metrics(records, kinds, n_boot=n_boot)
    return {"records": [r.to_dict() for r in records], "summary": summary, "paired": paired, "by_kind": by_kind, "dropped_reasons": dropped, "quality": quality}


def _fmt(v: float | None, pct: bool = True) -> str:
    return "n/a" if v is None else (f"{v * 100:.1f}%" if pct else f"{v:.2f}")


def _cell(m: dict, pct: bool = True) -> str:
    return f"{_fmt(m['value'], pct)} ({_fmt(m['lo'], pct)} to {_fmt(m['hi'], pct)})"


def to_markdown(res: dict, meta: dict) -> str:
    L = [f"# Bench results: {meta['name']}", ""]
    if meta["label"].startswith("REAL"):
        L += ["> **STATUS: UNREVIEWED real-model run.** Read the results and the dropped findings yourself before you quote any number (docs/RUN-REAL.md).", ""]
    L += [f"- label: **{meta['label']}**", f"- command: `{meta['command']}`", f"- date: {meta['date']}  git: {meta['git_sha']}",
         f"- PRs: {meta['n_prs']} ({meta['n_bug']} with a seeded bug, {meta['n_clean']} clean), seeds per PR: {meta['seeds']}, "
         f"bootstrap resamples: {meta['n_boot']} (resampling whole PRs; 95% intervals in brackets)", ""]
    if meta.get("served_by"):
        L += [f"- providers that answered (x-served-by, number of calls): `{json.dumps(meta['served_by'])}`", ""]
    if meta.get("mock_profile"):
        L += ["Assumed behaviour of the mock reviewer (these are inputs, not findings): `" + json.dumps(meta["mock_profile"]) + "`", ""]
    L += [f"Price config for cost (placeholder, not a quote): `{json.dumps(PRICES)}`", "",
          "| configuration | bug found | verdict accuracy | comments per clean PR | precision of comments | clean PRs blocked | est. cost per PR (USD) | latency mean / p95 (ms) |",
          "|---|---|---|---|---|---|---|---|"]
    for name, s in res["summary"].items():
        L.append(f"| {name} | {_cell(s['bug_found_rate'])} | {_cell(s['verdict_accuracy'])} | {_cell(s['comments_per_clean_pr'], False)} | {_cell(s['precision'])} "
                 f"| {_cell(s['false_block_rate'])} | {s['cost_usd_per_pr']:.4f} | {s['latency_ms_mean']:.1f} / {s['latency_ms_p95']:.1f} |")
    L += ["", "## Paired comparisons (same PRs, second minus first)", "",
          "| first | second | metric | difference | 95% interval | p (sign-flip permutation) |", "|---|---|---|---|---|---|"]
    for c in res["paired"]:
        pct = c["metric"] != "comments_per_clean_pr"
        d = _fmt(c["diff"], pct) if not pct else (f"{c['diff'] * 100:+.1f} pts" if c["diff"] is not None else "n/a")
        iv = "n/a" if c["lo"] is None else (f"{c['lo'] * 100:+.1f} to {c['hi'] * 100:+.1f}" if pct else f"{c['lo']:+.2f} to {c['hi']:+.2f}")
        L.append(f"| {c['a']} | {c['b']} | {c['metric']} | {d if not pct else d} | {iv} | {c['p'] if c['p'] is None else round(c['p'], 4)} |")
    L += ["", "## Bug found by seeded kind (shown comments only)", "", "| kind | quiet | quiet_with_evidence |", "|---|---|---|"]
    for k in res["by_kind"]["quiet"]:
        L.append(f"| {k} | {_fmt(res['by_kind']['quiet'][k])} | {_fmt(res['by_kind']['quiet_with_evidence'][k])} |")
    L += ["", "## Why findings were dropped (counts over all PRs and seeds)", "", "| configuration | " + " | ".join(sorted({r for d in res['dropped_reasons'].values() for r in d})) + " |",
          "|---|" + "---|" * len({r for d in res["dropped_reasons"].values() for r in d})]
    reasons = sorted({r for d in res["dropped_reasons"].values() for r in d})
    for name, d in res["dropped_reasons"].items():
        L.append(f"| {name} | " + " | ".join(str(d.get(r, 0)) for r in reasons) + " |")
    if res.get("quality"):
        from bench.quality import section_markdown
        L += ["", section_markdown(res["quality"])]
    L += ["", meta["caveat"], ""]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bench.run")
    ap.add_argument("--mode", choices=["mock", "replay", "rules", "gateway"], default="mock")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--data", default=str(ROOT / "bench" / "data"))
    ap.add_argument("--cassette"), ap.add_argument("--record")
    ap.add_argument("--gateway", default="http://localhost:8000"), ap.add_argument("--tenant", default="pr-review-bench"), ap.add_argument("--feature", default="pr-review")
    ap.add_argument("--out", required=True, help="writes <out>.json and <out>.md")
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--name", default=None)
    ap.add_argument("--limit", type=int, default=None, help="only the first N PRs (start small on a real run)")
    ap.add_argument("--yes", action="store_true", help="gateway mode only: confirm that you accept the planned number of real calls")
    a = ap.parse_args(argv)
    prs, labels, evidence = load_bench(a.data)
    if a.limit:
        prs = prs[: a.limit]
    seeds = list(range(1, a.seeds + 1))
    if a.mode == "gateway":
        calls = len(prs) * len(seeds) * 2          # each PR x seed is reviewed plain and with test evidence
        print(f"PLAN: {calls} gateway calls ({len(prs)} PRs x {len(seeds)} seeds x 2 prompts), plus at most one retry each. "
              "Estimate tokens with the mock result's tokens_per_pr (docs/results/bench-mock.md).")
        if not a.yes:
            print("Not calling anything. Re-run with --yes to accept this plan.")
            return 2
    profile: MockProfile | None = None
    profile_dict: dict | None = None
    counter: ServedByCounter | None = None
    if a.mode == "gateway":
        counter = ServedByCounter(GatewayBackend(a.gateway, tenant=a.tenant, feature=a.feature))
        backend: Backend = counter
        label = "REAL reviewer through the gateway (not simulated)"
    else:
        if a.mode == "rules":
            backend = RulesBackend()
            label = RULES_LABEL
        elif a.mode == "replay":
            backend = CassetteBackend(a.cassette)
            label = "simulated, mock reviewer (replayed from a recorded cassette)"
        else:
            profile = MockProfile()
            backend = ScriptedMockBackend(labels, profile)
            label = "simulated, mock reviewer"
        if a.mode == "replay" and Path(str(a.cassette) + ".meta.json").exists():
            profile_dict = json.loads(Path(str(a.cassette) + ".meta.json").read_text()).get("mock_profile")
        else:
            profile_dict = profile.to_dict() if profile else None
    if a.record:
        backend = RecordingBackend(backend, a.record)
        Path(a.record).write_text("")
    res = run_bench(prs, labels, evidence, backend, seeds, n_boot=a.boot)
    n_bug = sum(1 for lab in labels.values() if lab["is_bug"])
    meta = {"name": a.name or Path(a.out).name, "label": label, "command": "python -m bench.run " + " ".join(argv if argv is not None else sys.argv[1:]),
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "git_sha": git_sha(), "n_prs": len(prs), "n_bug": n_bug, "n_clean": len(prs) - n_bug,
            "seeds": len(seeds), "n_boot": a.boot, "mock_profile": profile_dict if a.mode != "gateway" else None,
            "served_by": dict(counter.counts) if counter else None,
            "caveat": (("The rules baseline is seven fixed regular expressions run on the added lines. It is not a model and it is not tuned on these PRs; it shows what "
                        "a model has to beat. The rules and the 36 PRs were written by the same author in the same repo, so the seeded bugs look like what the rules look for: "
                        "a high number on the matching kinds says the rules work as written, not that they generalise. Deterministic, so one seed is the whole result. "
                        "Latency is in-process time." if a.mode == "rules" else
                        "These numbers describe the harness and the noise-control mechanism under the assumed mock behaviour above. They do NOT say how any real model "
                        "reviews code. Latency is the in-process time of the mock and the pipeline, not a model's latency.") if a.mode != "gateway" else
                       "A real run: one model, one gateway, one set of 36 small synthetic PRs. Treat it as one data point.")}
    res["meta"] = meta
    Path(a.out + ".json").write_text(json.dumps(res, indent=1) + "\n")
    Path(a.out + ".md").write_text(to_markdown(res, meta))
    if a.record:
        Path(a.record + ".meta.json").write_text(json.dumps({"source": a.mode, "label": label, "mock_profile": profile_dict, "seeds": len(seeds), "git_sha": meta["git_sha"]}, indent=1) + "\n")
    print(to_markdown(res, meta))
    return 0


if __name__ == "__main__":
    sys.exit(main())
