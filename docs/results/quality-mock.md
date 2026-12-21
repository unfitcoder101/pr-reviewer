# Review quality: quality-mock

- label: **simulated, mock reviewer, local machine**
- command: `python -m bench.quality --out docs/results/quality-mock`
- date: 2026-12-22 01:30:53  git: ed8d8e0
- configuration: quiet, seeds per PR: 5, bootstrap resamples: 2000

## Review quality per bug category (`quiet` configuration; 95% bootstrap interval over PRs in brackets)

| category | PRs | runs | recall | precision of its comments |
|---|---|---|---|---|
| hardcoded_secret | 3 | 15 | 86.7% (80-100) | 100.0% (100-100) |
| missing_none_check | 3 | 15 | 66.7% (60-80) | 100.0% (100-100) |
| mutable_default | 3 | 15 | 66.7% (40-80) | 100.0% (100-100) |
| off_by_one | 3 | 15 | 60.0% (40-80) | 100.0% (100-100) |
| resource_leak | 3 | 15 | 73.3% (60-80) | 100.0% (100-100) |
| sql_concat | 3 | 15 | 66.7% (60-80) | 100.0% (100-100) |
| swallowed_exception | 3 | 15 | 73.3% (60-80) | 100.0% (100-100) |
| wrong_comparison | 3 | 15 | 60.0% (40-80) | 100.0% (100-100) |
| **all PRs** (precision here also counts comments on clean PRs) | | | 69.2% (63-75) | 91.3% (83-98) |

Per-category precision counts only comments shown on that category's bug PRs; comments on clean PRs appear in the false-alarm line below.

False-alarm rate on the clean PRs (12 PRs, 60 runs): **13.3% (5-22)** (share of runs where the bot showed at least one comment on a PR with no bug).

These numbers describe the harness and noise control under the mock reviewer's assumed behaviour, not any real model.
