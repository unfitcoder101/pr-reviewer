"""Metrics, bootstrap intervals and paired comparisons. Pure functions, no I/O.

Every number in docs/results comes from these functions applied to saved per-PR records.
Resampling unit = the PR (all its seeds together), because repeats of one PR are not independent evidence.

Rebuild exercise: exercises/04_metrics.py
"""
from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

# PLACEHOLDER prices in USD per million tokens, used only to turn token counts into a cost estimate.
# They are not a quote from any provider: edit them to match the model you actually run.
PRICES = {"input_per_mtok": 3.0, "output_per_mtok": 15.0}


@dataclass
class Rec:
    pr_id: str
    seed: int
    config: str
    is_bug: bool
    verdict: str | None
    n_comments: int
    n_match: int                 # comments that cite the seeded bug's location
    found: bool                  # bug PR and at least one shown comment cites the bug's location
    prompt_tokens: int
    completion_tokens: int
    latency_s: float
    retries: int
    dropped: dict[str, int] = field(default_factory=dict)
    error: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def _percentile(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def _correct(r: Rec) -> bool:
    return r.verdict == ("request_changes" if r.is_bug else "approve")


def bug_found_rate(rs: list[Rec]) -> float | None:
    return _mean([float(r.found) for r in rs if r.is_bug])


def verdict_accuracy(rs: list[Rec]) -> float | None:
    return _mean([float(_correct(r)) for r in rs])


def comments_per_clean_pr(rs: list[Rec]) -> float | None:
    return _mean([float(r.n_comments) for r in rs if not r.is_bug])


def precision(rs: list[Rec]) -> float | None:
    total = sum(r.n_comments for r in rs)
    return sum(r.n_match for r in rs) / total if total else None


def false_block_rate(rs: list[Rec]) -> float | None:
    return _mean([float(r.verdict == "request_changes") for r in rs if not r.is_bug])


STATS: dict[str, Callable[[list[Rec]], float | None]] = {
    "bug_found_rate": bug_found_rate, "verdict_accuracy": verdict_accuracy, "comments_per_clean_pr": comments_per_clean_pr,
    "precision": precision, "false_block_rate": false_block_rate,
}


def summarize(rs: list[Rec]) -> dict:
    cost = [(r.prompt_tokens * PRICES["input_per_mtok"] + r.completion_tokens * PRICES["output_per_mtok"]) / 1e6 for r in rs]
    lat = [r.latency_s * 1000 for r in rs]
    out: dict = {name: fn(rs) for name, fn in STATS.items()}
    out.update(n_bug=len({r.pr_id for r in rs if r.is_bug}), n_clean=len({r.pr_id for r in rs if not r.is_bug}), n_records=len(rs),
               cost_usd_per_pr=_mean(cost), tokens_per_pr=_mean([float(r.prompt_tokens + r.completion_tokens) for r in rs]),
               latency_ms_mean=_mean(lat), latency_ms_p95=_percentile(lat, 0.95), retries_per_pr=_mean([float(r.retries) for r in rs]),
               errors=sum(r.error for r in rs))
    return out


def _by_pr(rs: list[Rec]) -> dict[str, list[Rec]]:
    g: dict[str, list[Rec]] = defaultdict(list)
    for r in rs:
        g[r.pr_id].append(r)
    return g


def cluster_bootstrap(rs: list[Rec], stat: Callable[[list[Rec]], float | None], n: int = 2000, seed: int = 0) -> tuple[float | None, float | None, float | None]:
    """(point estimate, 2.5th, 97.5th percentile) resampling whole PRs with replacement."""
    groups = list(_by_pr(rs).values())
    point = stat(rs)
    rng = random.Random(seed)
    vals: list[float] = []
    for _ in range(n):
        sample = [r for g in rng.choices(groups, k=len(groups)) for r in g]
        v = stat(sample)
        if v is not None:
            vals.append(v)
    if not vals:
        return point, None, None
    vals.sort()
    return point, vals[int(0.025 * (len(vals) - 1))], vals[int(round(0.975 * (len(vals) - 1)))]


def paired_difference(a: list[Rec], b: list[Rec], stat: Callable[[list[Rec]], float | None], n: int = 2000, seed: int = 0) -> dict:
    """stat(B) - stat(A) on the SAME PRs: bootstrap interval over PRs, and a sign-flip permutation p-value
    (under 'no difference' each PR's two configurations are interchangeable)."""
    ga, gb = _by_pr(a), _by_pr(b)
    ids = sorted(set(ga) & set(gb))
    pa, pb = stat([r for i in ids for r in ga[i]]), stat([r for i in ids for r in gb[i]])
    diff = None if pa is None or pb is None else pb - pa
    rng = random.Random(seed)
    boots: list[float] = []
    perms: list[float] = []
    for _ in range(n):
        pick = rng.choices(ids, k=len(ids))
        va, vb = stat([r for i in pick for r in ga[i]]), stat([r for i in pick for r in gb[i]])
        if va is not None and vb is not None:
            boots.append(vb - va)
        swap = [rng.random() < 0.5 for _ in ids]
        sa = [r for i, s in zip(ids, swap, strict=True) for r in (gb[i] if s else ga[i])]
        sb = [r for i, s in zip(ids, swap, strict=True) for r in (ga[i] if s else gb[i])]
        xa, xb = stat(sa), stat(sb)
        if xa is not None and xb is not None:
            perms.append(xb - xa)
    boots.sort()
    lo = boots[int(0.025 * (len(boots) - 1))] if boots else None
    hi = boots[int(round(0.975 * (len(boots) - 1)))] if boots else None
    p = None
    if diff is not None and perms:
        p = (1 + sum(abs(x) >= abs(diff) - 1e-12 for x in perms)) / (1 + len(perms))
    return {"diff": diff, "lo": lo, "hi": hi, "p": p, "n_pr": len(ids)}
