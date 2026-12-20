import pytest

from bench.metrics import PRICES, Rec, cluster_bootstrap, paired_difference, summarize


def rec(pr, is_bug, found=False, n=0, match=0, verdict=None, seed=1, config="c", pt=1000, ct=100, lat=0.01):
    verdict = verdict or ("request_changes" if is_bug else "approve")
    return Rec(pr_id=pr, seed=seed, config=config, is_bug=is_bug, verdict=verdict, n_comments=n, n_match=match, found=found,
               prompt_tokens=pt, completion_tokens=ct, latency_s=lat, retries=0, dropped={}, error=False)


def test_summary_definitions_on_a_tiny_hand_checked_set():
    recs = [rec("a", True, found=True, n=2, match=1), rec("b", True, found=False, n=1, match=0, verdict="approve"),
            rec("c", False, n=2, match=0), rec("d", False, n=0, verdict="request_changes")]
    s = summarize(recs)
    assert s["bug_found_rate"] == 0.5                      # 1 of 2 bug PRs
    assert s["verdict_accuracy"] == 0.5                    # a and c right; b and d wrong
    assert s["comments_per_clean_pr"] == 1.0               # (2 + 0) / 2
    assert s["precision"] == pytest.approx(1 / 5)          # 1 matching of 5 comments
    assert s["false_block_rate"] == 0.5                    # one of two clean PRs got request_changes
    assert s["n_bug"] == 2 and s["n_clean"] == 2


def test_undefined_metrics_are_none_not_zero():
    s = summarize([rec("a", True, found=False, n=0, verdict="approve")])
    assert s["precision"] is None and s["comments_per_clean_pr"] is None and s["false_block_rate"] is None


def test_cost_uses_the_price_config_and_tokens():
    s = summarize([rec("a", False, pt=1_000_000, ct=1_000_000)])
    assert s["cost_usd_per_pr"] == pytest.approx(PRICES["input_per_mtok"] + PRICES["output_per_mtok"])
    assert s["tokens_per_pr"] == 2_000_000


def test_latency_mean_and_p95():
    recs = [rec(f"p{i}", False, lat=i / 100) for i in range(1, 101)]
    s = summarize(recs)
    assert s["latency_ms_mean"] == pytest.approx(505.0) and s["latency_ms_p95"] == pytest.approx(950.0, abs=15)


def test_errors_count_as_wrong_verdicts_and_are_reported():
    r = rec("a", True)
    r.verdict, r.error = None, True
    s = summarize([r, rec("b", False)])
    assert s["verdict_accuracy"] == 0.5 and s["errors"] == 1


def stat_found(rs):
    bugs = [r for r in rs if r.is_bug]
    return sum(r.found for r in bugs) / len(bugs) if bugs else None


def test_bootstrap_interval_contains_the_point_and_is_deterministic():
    recs = [rec(f"p{i}", True, found=i % 4 != 0) for i in range(40)]
    point, lo, hi = cluster_bootstrap(recs, stat_found, n=500, seed=3)
    assert point == 0.75 and lo <= point <= hi and 0.6 < lo and hi < 0.9
    assert cluster_bootstrap(recs, stat_found, n=500, seed=3) == (point, lo, hi)


def test_bootstrap_resamples_whole_prs_not_individual_seeds():
    """Seeds of one PR are correlated; if we resampled records the interval would be too narrow."""
    recs = [rec(f"p{i}", True, found=i < 10, seed=s) for i in range(20) for s in range(5)]
    _, lo, hi = cluster_bootstrap(recs, stat_found, n=800, seed=1)
    naive = sorted(sum(__import__("random").Random(k).choices([r.found for r in recs], k=len(recs))) / len(recs) for k in range(800))
    assert (hi - lo) > (naive[760] - naive[20])


def test_paired_difference_detects_a_real_gain_and_reports_no_gain_as_zero():
    a = [rec(f"p{i}", True, found=i % 2 == 0, config="A") for i in range(40)]
    b = [rec(f"p{i}", True, found=True, config="B") for i in range(40)]
    d = paired_difference(a, b, stat_found, n=1000, seed=2)
    assert d["diff"] == 0.5 and d["lo"] > 0 and d["p"] < 0.01
    same = paired_difference(a, a, stat_found, n=500, seed=2)
    assert same["diff"] == 0 and same["lo"] == 0 == same["hi"] and same["p"] == 1.0


def test_paired_difference_pairs_by_pr_id():
    a = [rec("p1", True, found=True, config="A"), rec("p2", True, found=False, config="A")]
    b = [rec("p2", True, found=True, config="B"), rec("p1", True, found=True, config="B")]    # different order
    assert paired_difference(a, b, stat_found, n=100, seed=1)["diff"] == 0.5
