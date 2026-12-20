# STATE (read me first if you are continuing this work without the chat)

Project: `prreview`, a PR review bot (verdict + few evidence-backed comments) and the eval that measures its noise and accuracy.
It talks to the LLM gateway in ~/dev/llm-gateway over HTTP. Python 3.13 venv: `.venv` (uv). Local only: **never pushed, never deployed**.
Rules kept: never read .env; never call real providers; no Docker started; plain-words commits, no Co-Authored-By, no "Generated with" footer;
no fabricated numbers (every figure comes from a saved run labelled "simulated, mock reviewer").

## Done and verified (raw output: docs/results/final-verification.txt and docs/results/documented-commands via scripts/verify_docs.sh)
- Product: diff parser, schema, noise control, verdict rule, injection hardening, context builder, gateway client, cassettes, reviewer, engine, renderers, CLI.
- Evidence runner (tests before/after in temp worktrees) **off by default**, test-asserted; not a sandbox.
- Bench: 36 seeded PRs (24 bug, 12 clean), labels in a separate file (leak test), scripted mock reviewer, paired bootstrap metrics, runner, replay cassette, regression gate with baseline.
- Mock gateway server + demo (`scripts/demo.sh`), GitHub Action (dry run default), CI workflow, secret scanner, four exercises (stubs fail, reference passes: tested).
- Docs: README (results first, table generated from the saved result), ADRs 1-4, THREAT-MODEL, CLAIMS (+ test that cited tests/files exist), CONCEPTS, LEARN, LEARNING-ROADMAP, RUN-REAL.
- Last full run (cb1e646): ruff clean; mypy clean (27 files); 172 tests passed; coverage 94% (CI gate 90); bench gate passed (replay only); secret scan 0; documented commands OK; demo exit 0.
- The saved bench result was produced at f667c2b; nothing under prreview/ or bench/ changed afterwards except the cassette's sidecar metadata (checked with git diff).

## NOT verified (do not claim these)
- Anything about a real model: invention rate, recall, calibration, use of test evidence. All results assume the mock's rates (written in the result file). See docs/RUN-REAL.md to measure.
- The GitHub workflows (ci.yml, pr-review.yml) were never run on GitHub (checked only as YAML shape and safety rules in tests). actionlint was not run.
- The client against the REAL gateway: only the mock gateway and httpx MockTransport. Header names follow the gateway's README/docs.
- Test evidence on untrusted PRs (unsafe without a sandbox, by design), non-Python repos, large or multi-file PRs.
- Cost figures use placeholder prices (bench/metrics.py::PRICES); simulated latency is the mock's in-process time.

## Known quirks
- The first bench scoring rule was flawed; the old result is kept as docs/results/bench-mock-v0-any-nearby-comment.md (superseded).
- A changed prompt is a cassette miss for the gate: re-record (`python -m bench.run --mode mock --record ...`) and re-baseline (`python -m bench.gate --write-baseline`).
- `docs/results/bench-mock.json` timings change each run; the rates do not (deterministic).

## Suggested next steps
1. Run docs/RUN-REAL.md section 3 with `--limit 6 --seeds 1` against your gateway; compare drop reasons with the mock's assumptions.
2. Push to a GitHub repo and see ci.yml run; then try pr-review.yml in dry-run mode.
3. Add a judge model for claim truth (after the evidence check) and measure it; or a container sandbox for `--run-tests`.
