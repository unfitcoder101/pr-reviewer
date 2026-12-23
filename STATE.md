# STATE (read me first if you are continuing this work without the chat)

Project: `prreview`, a PR review bot (verdict + few evidence-backed comments) and the eval that measures its noise and accuracy.
It talks to the LLM gateway in ~/dev/llm-gateway over HTTP. Python 3.13 venv: `.venv` (uv). Local only: **never pushed, never deployed**. `deploy-prep` and `verify-demo` are merged to main; branch `real-demo` (this work) is not merged.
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

## Added on deploy-prep (tests in tests/test_web_*.py, test_deploy_files.py, test_postdeploy_script.py, test_run_real_script.py, test_bench_quality.py, test_action_comment_format.py)
- Web demo (prreview/web): POST /review, /health, /bench, /samples, static page. Mock by default; gateway only with DEMO_BEARER_TOKEN + REVIEWER_BACKEND/GATEWAY_URL/GATEWAY_API_KEY. Limits: bytes, lines, per-IP rate, daily cap, origin check; logs/responses secret-free.
- Response has severity, one-line why, suppression log. Bench: per-category recall/precision + false-alarm rate with bootstrap CIs (docs/results/quality-mock.*, simulated, mock reviewer, local machine); gate checks them (CI passes --max-drop 0.03 --max-category-drop 0.15).
- scripts/run_real_bench.sh + docs/RUN-REAL.md (for you to run), Dockerfile, render.yaml, docs/DEPLOY.md, scripts/predeploy_check.sh, scripts/postdeploy_check.sh (run only against a local server), docs/ACTION.md.
- Final run output: docs/results/deploy-checks.txt.

## Verified on branch verify-demo (local machine, simulated/mock; outputs in docs/results/)
- Docker: image builds, runs as uid 10001 with PORT=9123, healthy, postdeploy_check 7/7 (docker-verify.txt).
- Browser: headless Chromium via ~/pw-tools (outside the repo): 15 checks, no page/console errors, 5 screenshots (browser-verify.txt, docs/screenshots/).
- Gateway contract: llm-gateway local, mock-a/mock-b only, no .env keys; headers, x-served-by, 502, timeout, garble, public-never-reaches-gateway (gateway-contract.txt; opt-in tests RUN_LIVE_GATEWAY=1).
- Bug fixed: the gateway HTTP client was not closed after each web request. Page now refuses oversize diffs client-side with a clear message.

## Added on real-demo (local; simulated unless stated)
- Modes: every `/review` and `/recorded` response has `reviewer.mode` = simulated | recorded | live. Live label is `live, via gateway, provider: <x-served-by>`, never "real model" (the screenshot-5 bug). The page clears the old result when an error shows. C40.
- Default reviewer is `prreview/rules.py` (seven regex rules, no model, `simulated`); the scripted mock is a dropdown choice. Bench row: `docs/results/bench-rules.{json,md}` (git d60af43; finds 3 of 8 bug kinds, no comment on the 12 clean PRs; PRs and rules written by the same author). C41, C42.
- Recorded viewer + file format (`prreview/web/recorded.py`, `bench/recorded.py`); **no recorded run exists** (U12). Tested on fixtures only.
- `scripts/run_real_bench.sh --dry-run` (plan, tokens, max cost only if you pass prices; calls nothing) and a per-case `.recorded.json` from real runs. `bench/plan.py`. C44.
- Docs: ARCHITECTURE.md, KNOWN-LIMITATIONS.md (the single list), INTERVIEW.md (10 questions, resume bullets with labels, number-checked by a test), README "How it uses the gateway".
- Bug found only by the browser check: a duplicate element id made Review fail (tests missed it); fixed, with a uniqueness test. Browser check re-run: 17 of 17 passed (headless Chromium, local), screenshots refreshed.
- Docker was NOT started on this branch; `docker-verify.txt` is from 2dc8f57.
- Last run (f46c76e): 352 passed, 7 skipped; coverage 94% (gate 90); ruff and mypy clean; secret scan 0; bench gate passed (replay only).

## NOT verified (do not claim these)
- A real-model recorded run (none exists); deployment on Render; the page in Firefox/Safari/mobile; the gateway with REAL providers; run_real_bench.sh against a real model; proxy IP handling on Render (CLAIMS U6, U8-U11).
- Anything about a real model: invention rate, recall, calibration, use of test evidence. All results assume the mock's rates (written in the result file). See docs/RUN-REAL.md to measure.
- The GitHub workflows (ci.yml, pr-review.yml) were never run on GitHub (checked only as YAML shape and safety rules in tests). actionlint was not run.
- The client against REAL providers or a deployed gateway (only mock providers behind a local gateway, and httpx MockTransport). Header names were confirmed in the gateway's trace locally.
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
