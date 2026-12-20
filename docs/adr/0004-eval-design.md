# ADR 0004: How the eval is built so it can be trusted

**Status:** accepted

- **Labels live apart from everything the reviewer sees.** `bench/data/labels.json` vs `prs.json`; neutral titles; shuffled ids; a test captures every request.
- **A scripted mock reviewer with assumed rates**, so the harness runs without keys. Its rates are inputs written into every result file. Results are labelled "simulated, mock reviewer" and describe the mechanism, not a model.
- **Paired comparisons.** Configurations that differ only in post-processing share the same raw model output; the evidence comparison shares the mock's random draws. Differences get bootstrap intervals over PRs and a sign-flip permutation p-value.
- **PRs, not records, are the unit.** Seeds of one PR are correlated; the bootstrap resamples whole PRs.
- **The metric was fixed after the first run showed an artifact** (a "naming" nitpick near the bug counted as catching it). The first result is kept and marked superseded. Lesson: look at *which* comments created each "catch" before trusting a rate (`scripts/verbose_gain.py`).
- **CI replays a recorded cassette**: no model, no network; a prompt change is a cassette miss and must be re-recorded and re-baselined on purpose.
- **Known weakness:** "found" is a location proxy (file, within two lines, medium or high severity), not a judgement of the explanation; a real run should add a human or judge-model check of the explanation.
