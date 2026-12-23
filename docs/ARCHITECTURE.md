# Architecture

One page. Each piece has its own document or test; this page says how they fit and links instead of repeating.
Claims and their evidence: [CLAIMS.md](CLAIMS.md). Decisions: [adr/](adr). Attack surface: [THREAT-MODEL.md](THREAT-MODEL.md). Limits: [KNOWN-LIMITATIONS.md](KNOWN-LIMITATIONS.md).

## The review pipeline (`prreview/`)
`parse_diff` (diffparse.py) -> `build_context` (context.py) -> **a reviewer** -> `apply_noise_control` (noise.py) -> `decide` (verdict.py) -> result. `engine.review_diff` wires them.
The reviewer is anything with `complete(messages, run_id, request_id) -> Completion` (the `Backend` protocol in backends.py). That one seam is why the same code path serves five reviewers:

| Backend | What it is | Mode label | Where it is used |
|---|---|---|---|
| `RulesBackend` (rules.py) | seven regex rules on added lines, no model | simulated | web default, bench row "rules baseline, simulated" |
| `ScriptedMockBackend` (bench/mock.py) | scripted answers with assumed miss/false-alarm rates | simulated | the main bench, a dropdown choice in the page |
| `CassetteBackend` (backends.py) | replays saved replies, keyed by prompt hash | simulated for a mock cassette; recorded for a real one | CI gate, the recorded viewer |
| `GatewayBackend` (backends.py) | HTTP to the gateway | live | owner-only web mode, `run_real_bench.sh` |
| `RecordingBackend` | wraps any of them and saves the replies | n/a | making cassettes |

Whatever the reviewer says is untrusted: it must cite a changed line and quote it, or noise control drops it with a reason (nothing is dropped silently). The verdict is computed by code from the surviving findings, never read from the reply ([ADR 1](adr/0001-noise-control-and-verdict-by-code.md)). Untrusted text is fenced in the prompt ([sanitize.py](../prreview/sanitize.py), threat T1).

## The web demo (`prreview/web/`)
One FastAPI process: `app.py` (routes, reviewer choice, limits wiring), `limits.py` (per-IP rate, daily cap), `config.py` (every environment variable, secrets never in `repr`), `present.py` (findings with severity and a one-line why, the suppression log), `recorded.py` (the recorded file format and loader), `samples.py`, `static/index.html` (no build step, `textContent` only).
**Mode rule:** every `/review`, `/recorded/...` response has `reviewer.mode` = exactly one of `simulated`, `recorded`, `live`.
- `simulated`: no model ran. `rules` (default) or `mock`, chosen by the request's `reviewer` field.
- `recorded`: read from a file written by `bench/recorded.py` after a real run. Shows model, date and git SHA, and "UNREVIEWED" until a person sets `reviewed: true`. No such file exists yet.
- `live`: needs `REVIEWER_BACKEND=gateway`, `GATEWAY_URL`, `GATEWAY_API_KEY` **and** the request's bearer token (constant-time compare). The label is `live, via gateway, provider: <x-served-by>`: it names who answered and never calls it a "real model", because a gateway can sit in front of mock providers (that was the screenshot-5 bug).
Abuse limits, origin guard, security headers, secret-free logs: [DEPLOY.md](DEPLOY.md), claims C27-C29.

## The gateway
`GatewayBackend` makes one call, `POST /v1/chat/completions`, with `x-tenant`, `x-feature`, `x-run-id`, `x-request-id`, `x-expect: json`; it reads `x-served-by`. The gateway ([llm-gateway](https://github.com/unfitcoder101/llm-gateway)) owns routing, failover and per-tenant accounting; this project does not know any provider. Checked only against the gateway's code with mock providers ([results/gateway-contract.txt](results/gateway-contract.txt), C38, U8).

## The eval (`bench/`)
36 synthetic PRs, labels in a separate file the reviewer never receives (C13). `bench/run.py` runs every PR through the real pipeline with one reviewer, then applies each noise configuration to the **same raw output** (paired comparison). `bench/quality.py` adds per-category recall/precision and the false-alarm rate with PR-level bootstrap intervals; `bench/gate.py` replays a cassette in CI and fails on regressions. `bench/plan.py` computes what a real run would cost without calling anything; `bench/recorded.py` turns a real run into the viewer's file. Results in [results/](results), all labelled.

## What is where when you run a real model
`scripts/run_real_bench.sh --dry-run` (plan only) -> `scripts/run_real_bench.sh` (real calls, asks first) -> `docs/results/real/*.{md,json,cassette.jsonl,recorded.json}` (UNREVIEWED) -> you read them -> copy the `.recorded.json` to `docs/results/recorded/`, set `reviewed: true` -> the page shows it as `recorded`. Steps and what to check: [RUN-REAL.md](RUN-REAL.md).
