# Bench results: bench-rules

- label: **rules baseline, simulated (deterministic regex rules, no model)**
- command: `python -m bench.run --mode rules --seeds 1 --name bench-rules --out docs/results/bench-rules`
- date: 2026-12-22 03:02:45  git: d60af43
- PRs: 36 (24 with a seeded bug, 12 clean), seeds per PR: 1, bootstrap resamples: 2000 (resampling whole PRs; 95% intervals in brackets)

Price config for cost (placeholder, not a quote): `{"input_per_mtok": 3.0, "output_per_mtok": 15.0}`

| configuration | bug found | verdict accuracy | comments per clean PR | precision of comments | clean PRs blocked | est. cost per PR (USD) | latency mean / p95 (ms) |
|---|---|---|---|---|---|---|---|
| quiet | 37.5% (18.2% to 57.7%) | 50.0% (33.3% to 66.7%) | 0.00 (0.00 to 0.00) | 100.0% (100.0% to 100.0%) | 0.0% (0.0% to 0.0%) | 0.0000 | 0.0 / 0.0 |
| verbose | 37.5% (18.2% to 57.7%) | 50.0% (33.3% to 66.7%) | 0.00 (0.00 to 0.00) | 100.0% (100.0% to 100.0%) | 0.0% (0.0% to 0.0%) | 0.0000 | 0.0 / 0.0 |
| quiet_no_filter | 37.5% (18.2% to 57.7%) | 50.0% (33.3% to 66.7%) | 0.00 (0.00 to 0.00) | 100.0% (100.0% to 100.0%) | 0.0% (0.0% to 0.0%) | 0.0000 | 0.0 / 0.0 |
| quiet_with_evidence | 37.5% (18.2% to 57.7%) | 50.0% (33.3% to 66.7%) | 0.00 (0.00 to 0.00) | 100.0% (100.0% to 100.0%) | 0.0% (0.0% to 0.0%) | 0.0000 | 0.0 / 0.0 |

## Paired comparisons (same PRs, second minus first)

| first | second | metric | difference | 95% interval | p (sign-flip permutation) |
|---|---|---|---|---|---|
| quiet | verbose | bug_found_rate | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | verbose | verdict_accuracy | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | verbose | comments_per_clean_pr | 0.00 | +0.00 to +0.00 | 1.0 |
| quiet | verbose | precision | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | verbose | false_block_rate | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | quiet_no_filter | bug_found_rate | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | quiet_no_filter | verdict_accuracy | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | quiet_no_filter | comments_per_clean_pr | 0.00 | +0.00 to +0.00 | 1.0 |
| quiet | quiet_no_filter | precision | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | quiet_no_filter | false_block_rate | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | quiet_with_evidence | bug_found_rate | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | quiet_with_evidence | verdict_accuracy | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | quiet_with_evidence | comments_per_clean_pr | 0.00 | +0.00 to +0.00 | 1.0 |
| quiet | quiet_with_evidence | precision | +0.0 pts | +0.0 to +0.0 | 1.0 |
| quiet | quiet_with_evidence | false_block_rate | +0.0 pts | +0.0 to +0.0 | 1.0 |

## Bug found by seeded kind (shown comments only)

| kind | quiet | quiet_with_evidence |
|---|---|---|
| hardcoded_secret | 100.0% | 100.0% |
| missing_none_check | 0.0% | 0.0% |
| mutable_default | 100.0% | 100.0% |
| off_by_one | 0.0% | 0.0% |
| resource_leak | 0.0% | 0.0% |
| sql_concat | 100.0% | 100.0% |
| swallowed_exception | 0.0% | 0.0% |
| wrong_comparison | 0.0% | 0.0% |

## Why findings were dropped (counts over all PRs and seeds)

| configuration |  |
|---|
| quiet |  |
| verbose |  |
| quiet_no_filter |  |
| quiet_with_evidence |  |

## Review quality per bug category (`quiet` configuration; 95% bootstrap interval over PRs in brackets)

| category | PRs | runs | recall | precision of its comments |
|---|---|---|---|---|
| hardcoded_secret | 3 | 3 | 100.0% (100-100) | 100.0% (100-100) |
| missing_none_check | 3 | 3 | 0.0% (0-0) | n/a (no comments) |
| mutable_default | 3 | 3 | 100.0% (100-100) | 100.0% (100-100) |
| off_by_one | 3 | 3 | 0.0% (0-0) | n/a (no comments) |
| resource_leak | 3 | 3 | 0.0% (0-0) | n/a (no comments) |
| sql_concat | 3 | 3 | 100.0% (100-100) | 100.0% (100-100) |
| swallowed_exception | 3 | 3 | 0.0% (0-0) | n/a (no comments) |
| wrong_comparison | 3 | 3 | 0.0% (0-0) | n/a (no comments) |
| **all PRs** (precision here also counts comments on clean PRs) | | | 37.5% (18-58) | 100.0% (100-100) |

Per-category precision counts only comments shown on that category's bug PRs; comments on clean PRs appear in the false-alarm line below.

False-alarm rate on the clean PRs (12 PRs, 12 runs): **0.0% (0-0)** (share of runs where the bot showed at least one comment on a PR with no bug).


The rules baseline is seven fixed regular expressions run on the added lines. It is not a model and it is not tuned on these PRs; it shows what a model has to beat. The rules and the 36 PRs were written by the same author in the same repo, so the seeded bugs look like what the rules look for: a high number on the matching kinds says the rules work as written, not that they generalise. Deterministic, so one seed is the whole result. Latency is in-process time.
