# Known limitations

The one list. Each item names where the evidence or the detail lives, so nothing is explained twice. "UNVERIFIED" ids are in [CLAIMS.md](CLAIMS.md).

## Nothing about a real model has been measured
- No real provider was ever called by this project (U1, U5, U8, U9). The recorded-run viewer and the real-run script exist and are tested against fixtures and a local mock gateway; no recorded run exists. How to measure: [RUN-REAL.md](RUN-REAL.md).
- Every bench number is `simulated`. The mock's miss and false-alarm rates are assumptions written in the result file; the rules baseline is seven fixed patterns ([results/bench-rules.md](results/bench-rules.md)).

## The default reviewer (rules baseline)
- It reads one added line at a time (the `def` line for mutable defaults). It cannot follow data flow, so it can flag safe code (a SQL string built from a constant) and misses anything spread over lines. Tests for look-alikes: `tests/test_rules.py`.
- It does not look for five of the eight bug kinds in the bench (wrong comparison, off-by-one, resource leak, missing None check, swallowed exception such as `except Exception: pass`). Its 0 false alarms on the 12 clean PRs is a property of those PRs, which the same author wrote; it says nothing about real code.

## The eval
- 36 small synthetic Python PRs, one seeded bug each, three per category: intervals are wide on purpose. "Found" means a medium/high comment cites the bug's line within two lines, a proxy for a correct explanation. Detail: README "Eval design", ADR 4, C13-C18.
- The evidence check proves a comment points at real changed code, not that its claim is true (C2, ADR 1).
- Cost uses placeholder prices; simulated latency is in-process time (`bench/metrics.py::PRICES`). `bench.plan` gives a worst case only when you pass your own prices.

## Safety and deployment
- Prompt injection: fencing and flagging reduce it; a model that obeys injected text can still stay silent about a real bug (T1).
- Running a PR's tests (`--run-tests`) executes its code; it is off by default and not a sandbox (T4, ADR 2, U4).
- The web limits are in memory, single instance, reset on restart; `ALLOWED_ORIGINS` protects browsers, not scripts. Client IP behind Render's proxy is reasoned, not observed (U10). Not deployed (U6).
- Checked locally: Docker image (verified at an earlier commit, not rebuilt on this branch, see [results/docker-verify.txt](results/docker-verify.txt)), headless Chromium only (Firefox, Safari, mobile untested, U11). The GitHub workflows never ran on GitHub (U3).

## Scope
Python-aware context only (`ast`); other languages get nearby lines. Test evidence runs pytest only. Single-file-sized PRs; large or multi-file PRs untested (U2).
