> SUPERSEDED. First bench run (git 7d89ec2), kept as a record of a metric flaw: it counted ANY comment within 2 lines of the seeded bug as
> "bug found", including low-severity nitpicks. Verbose and no-filter then showed 79.2% bug found while the mock only detects 75% by construction.
> The metric now requires severity medium or high (bench/run.py::_matches). Same requests, same cassette; only the scoring changed.

# Bench results: bench-mock

- label: **simulated, mock reviewer**
- command: `python -m bench.run --mode mock --seeds 5 --record bench/cassettes/mock-s5.jsonl --out docs/results/bench-mock`
- date: 2026-12-21 03:27:09  git: 7d89ec2
- PRs: 36 (24 with a seeded bug, 12 clean), seeds per PR: 5, bootstrap resamples: 2000 (resampling whole PRs; 95% intervals in brackets)

Assumed behaviour of the mock reviewer (these are inputs, not findings): `{"p_detect": 0.75, "p_detect_with_failing_tests": 0.95, "p_medium_detect": 0.15, "p_misnumber": 0.08, "p_hallucination": 0.35, "p_nitpick": 0.5, "p_false_high": 0.08, "p_duplicate": 0.3, "p_bad_json": 0.04}`

Price config for cost (placeholder, not a quote): `{"input_per_mtok": 3.0, "output_per_mtok": 15.0}`

| configuration | bug found | verdict accuracy | comments per clean PR | precision of comments | clean PRs blocked | est. cost per PR (USD) | latency mean / p95 (ms) |
|---|---|---|---|---|---|---|---|
| quiet | 69.2% (62.4% to 75.5%) | 69.4% (61.7% to 77.2%) | 0.13 (0.05 to 0.23) | 91.3% (82.3% to 97.3%) | 5.0% (0.0% to 13.3%) | 0.0031 | 0.2 / 0.2 |
| verbose | 79.2% (73.1% to 84.8%) | 69.4% (61.7% to 77.2%) | 0.45 (0.32 to 0.57) | 79.1% (65.3% to 89.8%) | 5.0% (0.0% to 13.3%) | 0.0031 | 0.2 / 0.2 |
| quiet_no_filter | 79.2% (74.0% to 84.4%) | 63.9% (57.2% to 70.0%) | 0.53 (0.37 to 0.71) | 69.4% (56.1% to 80.3%) | 45.0% (30.0% to 60.0%) | 0.0031 | 0.2 / 0.2 |
| quiet_with_evidence | 74.2% (68.6% to 80.0%) | 72.2% (65.0% to 79.4%) | 0.13 (0.05 to 0.23) | 91.8% (83.3% to 97.5%) | 5.0% (0.0% to 13.3%) | 0.0034 | 0.2 / 0.2 |

## Paired comparisons (same PRs, second minus first)

| first | second | metric | difference | 95% interval | p (sign-flip permutation) |
|---|---|---|---|---|---|
| quiet | verbose | bug_found_rate | +10.0 pts | +5.0 to +15.5 | 0.001 |
| quiet | verbose | verdict_accuracy | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | verbose | comments_per_clean_pr | 0.32 | +0.20 to +0.40 | 0.0035 |
| quiet | verbose | precision | -12.2 pts | -20.1 to -5.6 | 0.012 |
| quiet | verbose | false_block_rate | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | quiet_no_filter | bug_found_rate | +10.0 pts | +5.0 to +15.6 | 0.004 |
| quiet | quiet_no_filter | verdict_accuracy | -5.6 pts | -16.1 to +3.9 | 0.3338 |
| quiet | quiet_no_filter | comments_per_clean_pr | 0.40 | +0.25 to +0.54 | 0.0045 |
| quiet | quiet_no_filter | precision | -21.9 pts | -29.7 to -15.0 | 0.0005 |
| quiet | quiet_no_filter | false_block_rate | +40.0 pts | +26.7 to +53.3 | 0.002 |
| quiet | quiet_with_evidence | bug_found_rate | +5.0 pts | +1.3 to +9.6 | 0.064 |
| quiet | quiet_with_evidence | verdict_accuracy | +2.8 pts | +0.6 to +5.0 | 0.064 |
| quiet | quiet_with_evidence | comments_per_clean_pr | 0.00 | +0.00 to +0.00 | 1.0 |
| quiet | quiet_with_evidence | precision | +0.5 pts | +0.1 to +1.4 | 0.064 |
| quiet | quiet_with_evidence | false_block_rate | +0.0 pts | +0.0 to +0.0 | 1.0 |

## Bug found by seeded kind (shown comments only)

| kind | quiet | quiet_with_evidence |
|---|---|---|
| hardcoded_secret | 86.7% | 86.7% |
| missing_none_check | 66.7% | 66.7% |
| mutable_default | 66.7% | 66.7% |
| off_by_one | 60.0% | 86.7% |
| resource_leak | 73.3% | 73.3% |
| sql_concat | 66.7% | 66.7% |
| swallowed_exception | 73.3% | 73.3% |
| wrong_comparison | 60.0% | 73.3% |

## Why findings were dropped (counts over all PRs and seeds)

| configuration | duplicate | invalid_schema | line_not_in_diff | low_confidence | low_severity | quote_mismatch |
|---|---|---|---|---|---|---|
| quiet | 49 | 2 | 35 | 30 | 12 | 27 |
| verbose | 49 | 2 | 35 | 0 | 0 | 27 |
| quiet_no_filter | 64 | 2 | 0 | 25 | 12 | 0 |
| quiet_with_evidence | 52 | 2 | 35 | 28 | 12 | 27 |

These numbers describe the harness and the noise-control mechanism under the assumed mock behaviour above. They do NOT say how any real model reviews code. Latency is the in-process time of the mock and the pipeline, not a model's latency.
