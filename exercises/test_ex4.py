import pytest

from exercises.ex4_metrics import bootstrap_mean_ci, rates


def r(is_bug, found=False, n=0, m=0):
    return {"is_bug": is_bug, "found": found, "n_comments": n, "n_match": m}


def test_rates_on_a_hand_checked_set():
    recs = [r(True, True, 2, 1), r(True, False, 1, 0), r(False, n=2), r(False, n=0)]
    out = rates(recs)
    assert out["bug_found_rate"] == 0.5 and out["comments_per_clean_pr"] == 1.0 and out["precision"] == pytest.approx(0.2)


def test_undefined_rates_are_none_not_zero():
    out = rates([r(True, False, 0, 0)])
    assert out["comments_per_clean_pr"] is None and out["precision"] is None and out["bug_found_rate"] == 0.0
    assert rates([r(False, n=1)])["bug_found_rate"] is None


def test_bootstrap_contains_the_mean_and_is_deterministic():
    vals = [0, 1, 1, 0, 1, 1, 1, 0, 1, 1] * 4
    mean, lo, hi = bootstrap_mean_ci(vals, n=500, seed=3)
    assert mean == 0.7 and lo <= mean <= hi and 0.5 < lo and hi < 0.9
    assert bootstrap_mean_ci(vals, n=500, seed=3) == (mean, lo, hi)


def test_a_constant_sample_has_a_zero_width_interval_and_more_data_is_tighter():
    assert bootstrap_mean_ci([1, 1, 1, 1], n=200) == (1.0, 1.0, 1.0)
    small = bootstrap_mean_ci([0, 1] * 5, n=800, seed=1)
    big = bootstrap_mean_ci([0, 1] * 50, n=800, seed=1)
    assert (big[2] - big[1]) < (small[2] - small[1])
