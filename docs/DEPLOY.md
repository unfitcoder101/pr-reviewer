# Deploying the public demo (Render, Docker)

Status: **never deployed by me.** I did not push and did not run anything on Render. What *was* run locally: the app under uvicorn and in a local Docker container,
the post-deploy checks against both, the pre-deploy checks and a headless-Chromium check (see `docs/results/deploy-checks.txt`, `docker-verify.txt`, `browser-verify.txt`). Platform details below (free-tier sleep time, blueprint behaviour) are
from general knowledge of Render and should be checked against Render's docs when you do it.

The demo is one process (`python -m prreview.web`). By default it uses a **simulated reviewer (the deterministic rules baseline; a scripted mock is the other choice): no model, no network, no cost**. Every result is labelled `simulated`, `recorded` or `live`. It can use your llm-gateway
only for a request that carries your bearer token (see "Real model mode").

## Settings (environment variables; the same names are in `render.yaml` and `prreview/web/config.py`)

| Name | Secret | Default | What it does |
|---|---|---|---|
| `REVIEWER_BACKEND` | no | `mock` | `mock` (simulated reviewers only) or `gateway`. Gateway mode also needs the next three. |
| `GATEWAY_URL` | no | empty | Base URL of your llm-gateway, e.g. `https://your-gateway.example` (no `/v1/...`). |
| `GATEWAY_API_KEY` | **yes** | empty | The key your gateway expects. |
| `DEMO_BEARER_TOKEN` | **yes** | empty | A long random string you invent. A request with `Authorization: Bearer <it>` may use gateway mode. Public visitors cannot. |
| `ALLOWED_ORIGINS` | no | empty | Comma-separated exact origins (e.g. `https://you.github.io`) that may call the API from a browser. Empty = the demo page's own origin only. `*` is refused. |
| `MAX_DIFF_BYTES` | no | `60000` | Larger diffs get HTTP 413. |
| `MAX_DIFF_LINES` | no | `1500` | More lines gets HTTP 413. |
| `RATE_LIMIT_PER_MINUTE` | no | `10` | Per client IP, in memory (single instance only), then HTTP 429 with `Retry-After`. |
| `DAILY_REQUEST_CAP` | no | `500` | All clients together per UTC day, then HTTP 429. Caps the damage if the demo goes viral. |
| `GATEWAY_TIMEOUT_SECONDS` | no | `45` | Timeout for the call to the gateway. |
| `TRUST_PROXY` | no | `false` | `true` behind Render's proxy so the rate limit sees the real client IP (it believes the rightmost `X-Forwarded-For` entry). Leave `false` if nothing sits in front. |
| `PORT` | no | `8000` | Port to listen on. Render sets it for you; do not set it in `render.yaml`. |

## Before you deploy (on your machine)

```bash
scripts/predeploy_check.sh            # static checks, env vars vs docs, secret scan, ruff, mypy, tests + coverage 90, bench gate, clean git tree
scripts/predeploy_check.sh --quick    # only the fast static ones
```
Every row must say PASS. It never starts Docker and never reads a `.env`.

Optional local smoke test without Docker:
```bash
.venv/bin/python -m prreview.web      # http://localhost:8000 (PORT=9000 to change)
scripts/postdeploy_check.sh http://localhost:8000
```

## Deploy on Render (exact steps)

1. Push this repo to GitHub (`git push -u origin deploy-prep`, then merge to `main`, or deploy the branch). Make sure no `.env` is in it (`scripts/predeploy_check.sh` checks).
2. Render dashboard → **New +** → **Blueprint** → connect the GitHub repo → choose the branch. Render reads `render.yaml` and shows one web service, `prreview-demo` (Docker, free plan, health check `/health`).
3. Render asks for the variables declared `sync: false`: `GATEWAY_URL`, `GATEWAY_API_KEY`, `DEMO_BEARER_TOKEN`, `ALLOWED_ORIGINS`.
   - For a **mock-only public demo**: leave all four empty. Done: the demo works and can never reach a model.
   - For gateway mode, see the next section.
4. **Apply**. Render builds the Dockerfile (a few minutes the first time). When the service is "Live", note its URL (`https://prreview-demo-xxxx.onrender.com`).
5. Run the post-deploy checks from your machine:
   ```bash
   scripts/postdeploy_check.sh https://prreview-demo-xxxx.onrender.com
   ```
   Expect seven PASS rows (health, page, sample review returns findings, oversize diff refused, wrong origin refused, no secret-looking strings, rate limit returns 429).
   The last check trips the rate limit on purpose; wait a minute before running it again. A free instance that was asleep can take about a minute to answer the first request; the script waits.
6. Open the URL in a browser, pick a sample PR, press **Review**. The sample with the SQL string concatenation should come back as "request changes" with a finding on the query line; the "dropped" table shows what the filter removed.

## Real model mode (optional, costs money)

Only if you want to show a real model yourself. Visitors never trigger it.
1. In Render set `REVIEWER_BACKEND=gateway`, `GATEWAY_URL`, `GATEWAY_API_KEY`, `DEMO_BEARER_TOKEN` (a long random string).
2. Redeploy. Everyone still gets a simulated reviewer by default.
3. In the page, paste the token into **Owner token**; the request then carries `Authorization: Bearer ...` and goes to your gateway with headers `x-tenant: pr-reviewer`, `x-feature: review`.
   The response and the page show which provider answered (the gateway's `x-served-by`).
4. Rate limit and daily cap apply to your requests too. A wrong token gets 401; a right token with the gateway not configured gets 503; a gateway failure gets 502 (without the URL or key in the message).
5. Never tell anyone the real model "scores X" from this page: it is one-off reviews, not a measurement. Measurements come from `scripts/run_real_bench.sh` (see `docs/RUN-REAL.md`).

## Limits to know about

- Rate limit and daily cap are **in memory, single instance**. Two instances means double the limit; a restart or a free-tier sleep resets the counters. Fine for a demo, not for production.
- The page and API are public. The mock costs nothing, but traffic still uses your instance hours.
- `ALLOWED_ORIGINS` protects *browsers*: a script can send any `Origin` header. The real protections for scripts are the size limits, rate limit and daily cap.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Browser console: "blocked by CORS policy", or API returns 403 `this origin is not allowed` | You call the API from another site (e.g. a GitHub Pages page) whose origin is not in `ALLOWED_ORIGINS`. The demo page itself never needs it. | Set `ALLOWED_ORIGINS=https://that-site.example` (exact scheme + host, no path, no trailing slash; comma-separated for several) and redeploy. Check with `curl -i -H 'Origin: https://that-site.example' URL/health`. |
| Deploy "Live" never happens, health check fails, logs show "address already in use" or nothing listening | The app listens on the wrong **PORT**. It reads `PORT` from the environment (Render sets it). A hard-coded `PORT` in the dashboard or in `render.yaml` that differs from Render's breaks it. | Delete any `PORT` variable you added; keep the Dockerfile's `CMD ["python", "-m", "prreview.web"]`. |
| First request takes ~a minute or times out, later ones are fast | **Cold start**: the free plan sleeps after about 15 minutes without traffic and has to wake and start the container. | Wait and retry; `postdeploy_check.sh` waits up to 90 s (`POSTDEPLOY_HEALTH_WAIT`). Before showing the demo, open the URL once. A paid plan does not sleep. |
| HTTP 429 `rate limit: at most 10 reviews per minute` | Your IP made more than `RATE_LIMIT_PER_MINUTE` requests in 60 s (the post-deploy check does this on purpose). | Wait for `Retry-After` seconds. Raise `RATE_LIMIT_PER_MINUTE` if needed. If **everyone** shares one limit, `TRUST_PROXY` is `false` behind a proxy: set it to `true`. |
| HTTP 429 `daily cap of 500 reviews reached` | `DAILY_REQUEST_CAP` used up for the UTC day. | Wait for 00:00 UTC, or raise the cap. |
| Gateway mode returns 502 or the page says "the reviewer failed" | `GATEWAY_URL` wrong: it must be the base URL (`https://host`, no `/v1/chat/completions`), reachable from Render over HTTPS, no trailing typos. Or the key is wrong, or the gateway is asleep. | Test from your machine: `curl -i "$GATEWAY_URL/health"`. Fix the variable in Render, redeploy. The error shown to visitors deliberately omits the URL; the Render log shows only the error class. |
| Gateway mode returns 401 | The bearer token in the page does not equal `DEMO_BEARER_TOKEN` (or that variable is empty). | Re-enter it; no spaces. |
| Gateway mode returns 503 | The token is right but `REVIEWER_BACKEND`, `GATEWAY_URL` or `GATEWAY_API_KEY` is not set. | Set all three, redeploy. |
| HTTP 413 | The diff is over `MAX_DIFF_BYTES` / `MAX_DIFF_LINES`. | Paste a smaller diff, or raise the limits (the gateway bills by size). |
| HTTP 422 `that does not look like a unified diff` | The text lacks `diff --git` / `---`/`+++` headers and `@@` hunks. | Use `git diff` output. |
| Build fails at `COPY ... docs/results/...` | `docs/results/bench-mock.json` or `quality-mock.json` is missing from the pushed repo. | Commit them (they are tracked). |
| Page loads but `/bench` is 404 | Same files missing in the image. | Rebuild after committing them. |

## After the deploy: what you may claim

"A public demo of the PR reviewer, running a simulated rules-baseline reviewer (no model), with abuse limits, deployed at <url>, checked by `scripts/postdeploy_check.sh` on <date>." Nothing about model quality: the numbers shown by `/bench` are simulated and say so.
