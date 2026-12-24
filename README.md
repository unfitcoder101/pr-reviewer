# prreview: a PR review bot that stays quiet unless it can prove its point            

Reads a diff, asks an LLM (through your own gateway) for problems, and returns **a verdict plus a few comments, each pinned to
the exact diff lines it cites**. Anything the model says that cannot be found in the diff is dropped and logged. An eval in this
repo measures how noisy and how accurate that makes the bot.

> **Every number below is simulated.** The "reviewer" in the bench is a scripted mock with assumed miss and false-alarm rates
> (`bench/mock.py`); the PRs are 36 small synthetic ones. The results test the **harness and the noise-control mechanism**, not a real model.
> No real provider was ever called. To measure a real model, follow [docs/RUN-REAL.md](docs/RUN-REAL.md).

## 60-second quickstart (no keys, no network, no Docker)                      

```bash
uv venv -p 3.13 .venv && uv pip install -p .venv -r requirements-dev.txt -e '.[web]'      # ~20 s
.venv/bin/python -m prreview.web                                                           # then open http://localhost:8000
```
Pick a sample PR in the page and press **Review**: you get a verdict, findings with line numbers, severity and a one-line "why", and a **suppression log** of everything the filter dropped (off-diff line, duplicate, low confidence, ...).
The reviewer behind it is a **scripted mock, not a real model** (it is labelled as such in every response).
From the command line: `curl -s localhost:8000/review -H 'content-type: application/json' -d '{"sample_id": "pr-009"}' | python -m json.tool`.
Prove it works end to end: `scripts/postdeploy_check.sh http://localhost:8000` (seven PASS rows). Deploy it: [docs/DEPLOY.md](docs/DEPLOY.md). Measure a real model: [docs/RUN-REAL.md](docs/RUN-REAL.md).

## Result (simulated, mock reviewer)

<!-- results:start -->
| configuration | bug found | verdict correct | comments per clean PR | comments that are right | clean PRs wrongly blocked |
|---|---|---|---|---|---|
| quiet (default) | 69.2% (62.4-75.5) | 69.4% (61.7-77.2) | 0.13 (0.05-0.23) | 91.3% (82.3-97.3) | 5.0% (0.0-13.3) |
| verbose | 74.2% (67.4-80.8) | 69.4% (61.7-77.2) | 0.45 (0.32-0.57) | 69.4% (56.4-80.3) | 5.0% (0.0-13.3) |
| quiet, evidence check OFF | 79.2% (74.0-84.4) | 63.9% (57.2-70.0) | 0.53 (0.37-0.71) | 69.4% (56.1-80.3) | 45.0% (30.0-60.0) |
| quiet + test evidence | 74.2% (68.6-80.0) | 72.2% (65.0-79.4) | 0.13 (0.05-0.23) | 91.8% (83.3-97.5) | 5.0% (0.0-13.3) |

Same PRs, paired (second minus first, 95% interval over PRs, sign-flip permutation p):

| comparison | metric | difference | 95% interval | p |
|---|---|---|---|---|
| quiet to verbose | bug found rate | +5.00 pts | +1.82 to +8.75 | 0.040 |
| quiet to verbose | comments per clean pr | +0.32 | +0.20 to +0.40 | 0.003 |
| quiet to verbose | precision | -21.90 pts | -30.00 to -14.69 | <0.001 |
| quiet to verbose | false block rate | +0.00 pts | +0.00 to +0.00 | 1.000 |
| quiet to quiet, evidence check OFF | bug found rate | +10.00 pts | +5.00 to +15.56 | 0.004 |
| quiet to quiet, evidence check OFF | comments per clean pr | +0.40 | +0.25 to +0.54 | 0.004 |
| quiet to quiet, evidence check OFF | precision | -21.86 pts | -29.66 to -14.95 | <0.001 |
| quiet to quiet, evidence check OFF | false block rate | +40.00 pts | +26.67 to +53.33 | 0.002 |
| quiet to quiet + test evidence | bug found rate | +5.00 pts | +1.25 to +9.57 | 0.064 |
| quiet to quiet + test evidence | comments per clean pr | +0.00 | +0.00 to +0.00 | 1.000 |
| quiet to quiet + test evidence | precision | +0.53 pts | +0.09 to +1.40 | 0.064 |
| quiet to quiet + test evidence | false block rate | +0.00 pts | +0.00 to +0.00 | 1.000 |

*simulated, mock reviewer. 36 synthetic PRs (24 with one seeded bug, 12 clean) x 5 seeds, git `f667c2b`. Generated from `docs/results/bench-mock.json` by `scripts/build_readme_tables.py`. Intervals resample whole PRs. The mock reviewer's behaviour is an assumption (see the result file), so these numbers test the mechanism, not any real model.*
<!-- results:end -->

How to read it, and what it does and does not show:

- **The evidence check is the big lever, under the assumption that the reviewer invents findings.** With it off, clean PRs get wrongly blocked
  far more often because invented high-severity findings count. The size of that gap comes from the mock's *assumed* invention rate
  (`p_hallucination` in the result file); a real model's rate is unknown until you run it. What is mechanism, not assumption: a finding that
  cites an unchanged line or misquotes the line is dropped by construction (counts under "Why findings were dropped" in `docs/results/bench-mock.md`).
- **Quiet vs verbose** changes comments, not the verdict (the verdict rule ignores display limits). Verbose "finds" a little more because
  vague medium-severity, low-confidence comments happen to land on the bug's line: every one of its extra catches was of that kind, and quiet
  never caught anything verbose missed (`docs/results/verbose-gain.txt`). It pays for it in precision and noise.
- **Test evidence** helps only where an existing test breaks (`off_by_one`, `wrong_comparison`) and does nothing where tests still pass; the overall gain
  has a wide interval. The mock's *response* to evidence is an assumption (`p_detect_with_failing_tests`), so this checks the plumbing, not that real models use evidence well.
- A first run counted any comment near the bug as "found", which flattered verbose and no-filter; the metric was fixed and the old result is kept as
  `docs/results/bench-mock-v0-any-nearby-comment.md`.

### Per bug category and false alarms (simulated, mock reviewer)

<!-- quality:start -->
| bug category | PRs | recall | precision of its comments |
|---|---|---|---|
| hardcoded_secret | 3 | 86.7% (80-100) | 100.0% (100-100) |
| missing_none_check | 3 | 66.7% (60-80) | 100.0% (100-100) |
| mutable_default | 3 | 66.7% (40-80) | 100.0% (100-100) |
| off_by_one | 3 | 60.0% (40-80) | 100.0% (100-100) |
| resource_leak | 3 | 73.3% (60-80) | 100.0% (100-100) |
| sql_concat | 3 | 66.7% (60-80) | 100.0% (100-100) |
| swallowed_exception | 3 | 73.3% (60-80) | 100.0% (100-100) |
| wrong_comparison | 3 | 60.0% (40-80) | 100.0% (100-100) |
| all PRs | 36 | 69.2% (63-75) | 91.3% (83-98) (includes comments on clean PRs) |

False-alarm rate on the 12 clean PRs (share of runs with at least one comment): **13.3% (5-22)**.

*simulated, mock reviewer, local machine. `quiet` configuration, 5 seeds, git `ed8d8e0`, 95% bootstrap intervals over PRs (3 PRs per category: wide on purpose). Generated from `docs/results/quality-mock.json` by `scripts/build_readme_tables.py`.*
<!-- quality:end -->

Recall = share of runs on that category's bug PRs where a shown medium/high comment cites the seeded bug. Precision = right comments / shown comments on those PRs. False alarm = a clean PR got any comment.
The CI gate fails if overall recall or precision falls by more than 3 points, any category's by more than 15 points, or the false-alarm rate rises by more than 3 points (`python -m bench.gate --max-drop 0.03 --max-category-drop 0.15`).

## What is simulated and what is real

| Thing | Status | Evidence |
|---|---|---|
| The reviewer in every saved result and in the demo's default mode | **simulated**: a scripted mock with assumed miss and false-alarm rates | `bench/mock.py`, result files say "simulated, mock reviewer" |
| Bench numbers (bug found, precision, false alarms, per category) | **simulated**; they test the harness and the noise control, not a model | `docs/results/` |
| Diff parser, noise control, verdict rule, injection fencing | **real code**, unit-tested | `docs/CLAIMS.md` C1-C9 |
| Web API limits (size, per-IP rate, daily cap, origin check), bearer-gated gateway mode, secret-free logs | **real code**, tested with an in-process client and against a local uvicorn server | `tests/test_web_app.py`, `tests/test_postdeploy_script.py` |
| Gateway client (headers, timeout, `x-served-by`) | real code. Verified against the **llm-gateway running locally with mock providers only** (headers arrive, `x-served-by` read, 502/timeout/junk handled cleanly). **Never against a real provider or a deployed gateway** | `docs/results/gateway-contract.txt`, CLAIMS C38, U8 |
| Any number about a real model | **none exists**; `scripts/run_real_bench.sh` is how you would get one | [docs/RUN-REAL.md](docs/RUN-REAL.md) |
| Docker image | **built and run locally** (non-root, non-default PORT, health check, 7/7 post-deploy checks), simulated mock reviewer | `docs/results/docker-verify.txt` |
| Demo page in a browser | **headless Chromium only** (15 checks, 5 screenshots). Firefox, Safari/WebKit, mobile and Render-over-HTTPS **not tested** | `docs/results/browser-verify.txt`, `docs/screenshots/` |
| Deployment on Render | **not done**; files exist, checks were run only against local servers and a local container | [docs/DEPLOY.md](docs/DEPLOY.md) |
| GitHub Action | written and checked as YAML; **never run on GitHub**; dry run by default | [docs/ACTION.md](docs/ACTION.md) |
| Cost and latency in results | placeholder prices; in-process timings of the mock | `bench/metrics.py::PRICES` |

## Demo (one command, no keys, no network)

```bash
scripts/demo.sh        # a bug PR and a clean PR, real git repos, real CLI, a local MOCK gateway
```
Real output, excerpted (the answers come from the scripted mock, not a model):
```text
== PR 1: Update billing (a seeded bug that also breaks an existing test)
## Review: request changes
1 high-severity finding(s) backed by the diff, e.g. billing.py:4
Test evidence (the repository's tests, run before and after the change):
  before the change: 3 passed
  after the change:  1 failed, 2 passed
  newly failing tests after the change: test_billing.py::test_total
### 1 comment (quiet mode)
**high** · billing.py:4 · confidence 0.85   |   +    for i in range(len(prices) - 1):
3 finding(s) dropped: 1 duplicate, 1 low_severity, 1 quote_mismatch

== PR 2: Update batch (a harmless refactor)
## Review: approve
No comments (quiet mode).      2 finding(s) dropped: 1 low_confidence, 1 quote_mismatch
```

## The public demo (web)            

```mermaid
flowchart LR
    B["browser<br/>static page, no build"] -->|"POST /review"| A
    X["curl / scripts"] --> A
    subgraph A["one FastAPI process (Docker, non-root)"]
      L["origin check, rate limit per IP,<br/>daily cap, size limits"] --> Q["review pipeline<br/>parse, fence, noise control, verdict"]
      Q --> S["suppression log + severity + why"]
    end
    Q -->|"default"| M["scripted MOCK reviewer<br/>(no network)"]
    Q -->|"only with the owner's bearer token<br/>and REVIEWER_BACKEND=gateway"| G["your llm-gateway<br/>x-tenant: pr-reviewer, x-feature: review"]
    G --> P["provider (x-served-by shown in the UI)"]
```
Endpoints: `POST /review` (diff or `sample_id` in, findings + verdict + suppression log out), `GET /health`, `GET /bench` (the saved simulated results), `GET /samples`, `GET /`.
Public visitors always get the mock. Gateway mode needs three server settings **and** a request carrying `DEMO_BEARER_TOKEN`; otherwise 401/503. Limits are per instance and in memory (a restart resets them); see [docs/DEPLOY.md](docs/DEPLOY.md) for every setting.

## How it works

```mermaid
flowchart LR
    D["diff<br/>(git refs or file)"] --> P["diff parser<br/>files, hunks, line numbers"]
    P --> C["context builder<br/>changed functions, tests, token budget"]
    P --> I["injection scan<br/>instruction-like text"]
    C --> R["reviewer<br/>fenced data prompt, JSON, one retry"]
    R -->|"HTTP"| G["your LLM gateway<br/>x-tenant, x-feature: pr-review, x-run-id, x-request-id"]
    E["test evidence<br/>OFF by default, local repos only"] -.-> R
    R --> N["noise control<br/>schema, evidence, dedupe, thresholds, cap"]
    I --> N
    N --> V["verdict rule<br/>(code, not the model)"]
    N --> O["comments with exact diff lines<br/>+ log of every dropped finding"]
    V --> O
```
1. **Parse** the diff into files, hunks and numbered lines (`prreview/diffparse.py`).
2. **Context**: the numbered diff, the changed Python functions (via `ast`), tests that import the changed module, within a token budget (`context.py`).
3. **Ask** the gateway for `{"findings": [...]}`; invalid JSON gets exactly one retry (`reviewer.py`, `backends.py`). The diff, PR title and description sit in fenced data sections (`sanitize.py`).
4. **Noise control** (`noise.py`): schema check, then each finding must cite a changed line and quote it correctly, then dedupe, then confidence and severity thresholds, then a cap.
5. **Verdict** (`verdict.py`): `request_changes` only if a high-severity, evidence-backed, confident finding survives. Otherwise `approve`.

| why a finding was dropped | meaning |
|---|---|
| `invalid_schema` | not the required JSON shape |
| `file_not_in_diff`, `line_not_in_diff` | the cited file or line was not changed in this PR (hallucination filter) |
| `quote_mismatch` | the quoted code is not what the diff has on that line |
| `duplicate` | same place, same complaint; the stronger one is kept |
| `low_confidence`, `low_severity` | below the quiet-mode thresholds (verbose mode keeps them) |
| `over_cap` | more than N comments (default 3); the most severe and confident are kept |

## Use it          

```bash
uv venv -p 3.13 .venv && uv pip install -p .venv -r requirements-dev.txt -e .
.venv/bin/prreview review --base main --head my-branch                   # quiet mode, gateway at http://localhost:8000
.venv/bin/prreview review --diff-file change.diff --mode verbose --format json
.venv/bin/prreview review --diff-file change.diff --run-id demo-1 --record demo.jsonl     # with a gateway running: saves each reply
.venv/bin/prreview review --diff-file change.diff --run-id demo-1 --cassette demo.jsonl   # replays it, no gateway (a changed prompt or run id is a miss)
```
Gateway: any OpenAI-style `POST /v1/chat/completions`. The client sends `x-tenant`, `x-feature: pr-review`, `x-run-id`, `x-request-id` and `x-expect: json`;
if the gateway needs a key, put it in the `GATEWAY_API_KEY` environment variable (never on the command line, never in a file).
Exit codes: 0 reviewed, 1 request_changes with `--fail-on-request-changes`, 2 the reviewer failed (no verdict, never a silent approve).

Reproduce the results (all mock, no keys):
```bash
python -m bench.generate --out bench/data --evidence                          # the 36 seeded PRs (labels in a separate file)
python -m bench.run --mode mock --seeds 5 --record bench/cassettes/mock-s5.jsonl --out docs/results/bench-mock
python -m bench.gate                                                          # replay-only regression gate (what CI runs)
python -m bench.mockgw --port 8765 --profile demo                             # the local mock gateway used by the demo
```

## Eval design (why you can trust the harness more than the numbers)
- **Labels never reach the reviewer.** Ground truth is in `bench/data/labels.json`; the PR data has only id, title, body, diff and files. Titles are all `Update <module>`; ids are shuffled. A test captures every request and proves no label field or kind name appears.
- **Paired comparisons.** Every configuration sees the same PRs and (for the mock) the same random draws; differences get bootstrap intervals over PRs and a sign-flip permutation p-value. Repeats of one PR are never treated as independent.
- **Gate in CI uses replay only:** a recorded cassette is re-scored against a baseline; a changed prompt is a loud cassette miss, not a silent pass.
- Bugs: off-by-one, wrong comparison, missing None check, swallowed exception, SQL concatenation, hard-coded secret, mutable default, resource leak. Clean: rename, refactor, docstring, formatting, safe dependency bump. Only some bugs break an existing test, on purpose.

## Security model (details: [docs/THREAT-MODEL.md](docs/THREAT-MODEL.md))
- The diff and PR text are **untrusted**: fenced with a content-derived boundary, instruction-like text is flagged and (when added) reported as a finding, and the verdict is computed by code so the model cannot approve anything.
- **Running a PR's tests is off by default** (`--run-tests`). It executes the PR's code; for strangers' PRs that is remote code execution and needs a real sandbox this repo does not provide. The GitHub Action never uses it.
- The GitHub Action is a **dry run** unless you set `PRREVIEW_POST=true`; it uses `pull_request`, never `pull_request_target`, with read-only permissions.
- The web demo never uses the gateway unless the request carries the owner's bearer token; errors shown to visitors omit the gateway URL and keys; logs never contain diffs, tokens or keys (a redaction filter backs this up).
- Secrets: the gateway key is read only from `GATEWAY_API_KEY`; `.env` files are never read or committed; `scripts/secret_scan.py` runs in CI.

## Known limitations
- **Nothing here was measured on a real model.** The mock's miss and false-alarm rates are assumptions; the real ones are unknown until you run [docs/RUN-REAL.md](docs/RUN-REAL.md).
- 36 small synthetic Python PRs with one bug each. Real PRs are larger, touch many files, and have subtler bugs; the effect sizes will not carry over.
- "Found" means a medium/high comment cites the bug's file within two lines. A comment can land there for the wrong reason (this inflates verbose and no-filter a little); it is a proxy, not a judgement of the explanation.
- The evidence check proves a comment points at real changed code, not that the claim is true. A wrong but well-quoted comment passes.
- A model that obeys an injected instruction can stay silent about a real bug; the tool flags the injected text but cannot force a finding.
- Python-aware context only (`ast`); other languages get nearby lines. Test evidence runs pytest only.
- The GitHub Action, the CI workflow, `render.yaml` and the Dockerfile were written and unit-checked (YAML shape, safety rules, text inspection) but **not run on GitHub and not deployed** (the Docker image was built and run locally, see above); the repo was never pushed.
- The web demo's rate limit and daily cap live in memory: single instance only, reset on restart. `ALLOWED_ORIGINS` protects browsers, not scripts.
- On a pasted diff the demo's mock cannot find real bugs (it only knows the seeded ones in the sample PRs); it can only show the filter working on its scripted noise.
- The cost figures use placeholder prices (`bench/metrics.py::PRICES`); latency in simulated runs is the in-process time of the mock, not a model's.

## Learn, rebuild, verify
[docs/CONCEPTS.md](docs/CONCEPTS.md) · [LEARN.md](LEARN.md) · [docs/LEARNING-ROADMAP.md](docs/LEARNING-ROADMAP.md) · [exercises/README.md](exercises/README.md) (rebuild the diff parser, noise filter, verdict rule and metrics) · [docs/CLAIMS.md](docs/CLAIMS.md) (every claim mapped to a test or a saved result) · [docs/adr/](docs/adr) · [STATE.md](STATE.md)
