# The GitHub Action (optional, dry run by default)

`.github/workflows/pr-review.yml` reviews each pull request with `prreview`, writes the review into the job summary, and **only posts a PR comment if you opt in**.

**Status: UNVERIFIED on GitHub.** The workflow was never run on GitHub (this repo was never pushed). What is tested locally: the YAML's safety rules, the exact comment text, and the dry-run message
(`tests/test_github_and_ci.py`, `tests/test_action_comment_format.py`). `actionlint` was not run.

## What it does, step by step
1. Triggers on `pull_request` (never `pull_request_target`, so code from forks never gets secrets or a write token).
2. Checks out the PR with full history, installs the package, runs `prreview review --base origin/<base> --head HEAD --gateway $GATEWAY_URL` and appends the Markdown to the job summary.
3. Calls `python -m prreview.ghpost review.md ...`. **Without `--post` this only prints** `dry run: would post N characters to owner/repo#N`. Nothing is sent to GitHub.

Note: even in dry run the reviewer step **calls your gateway** (and so a model, and costs money) on every PR. "Dry run" refers to posting, not to reviewing. The gateway must be reachable from GitHub's runners.

## Permissions

| Mode | Workflow `permissions:` | Why |
|---|---|---|
| Dry run (default, as committed) | `contents: read` | checkout only; the job summary needs no permission |
| Real comments | `contents: read` and `pull-requests: write` | the comment is posted with `POST /repos/{repo}/issues/{n}/comments` using the job's `GITHUB_TOKEN` |

Never add `--run-tests` to the workflow: it would run a stranger's tests on your runner (see `docs/THREAT-MODEL.md`).

## Setup, exact steps

1. Push the repo to GitHub.
2. Repository **Settings → Secrets and variables → Actions**:
   - **Variable** `PRREVIEW_GATEWAY_URL` = your gateway's base URL (public HTTPS).
   - **Secret** `PRREVIEW_GATEWAY_API_KEY` = the key your gateway expects.
3. Open a pull request from a branch **in the same repository**. (From a fork, GitHub gives the job no secrets and a read-only token: the review step cannot reach your gateway. This is deliberate.)
4. Open the run → **Summary**: the review is there, and the "Post (dry run ...)" step log says `dry run: would post ... characters to <repo>#<n>`.
5. Happy with the reviews? To post for real:
   1. In `.github/workflows/pr-review.yml` change `permissions:` to
      ```yaml
      permissions:
        contents: read
        pull-requests: write
      ```
   2. Add the repository **variable** `PRREVIEW_POST` = `true`.
   3. Open the next PR. The step now runs `... --post` and logs `posted: <comment url>`, or `post failed: HTTP <status>` (a 403 usually means the permission edit in step 1 is missing).
6. To go back to dry run: set `PRREVIEW_POST` to anything else or delete it.

## The comment it posts
Exactly what `prreview review --format markdown` prints: verdict, reason, warnings (prompt-injection text found in the diff), at most three comments each with severity, `file:line`, confidence, why and the cited diff line, and a collapsed list of dropped findings with reasons. A review that failed says "no verdict" and never approves. Comments over 60,000 characters are truncated.

## Troubleshooting
| Symptom | Cause |
|---|---|
| Review step fails with a connection error | `PRREVIEW_GATEWAY_URL` empty, wrong, or not reachable from GitHub runners; or the PR comes from a fork (no secrets) |
| `post failed: HTTP 403` | `pull-requests: write` missing from the workflow permissions |
| Log says `dry run (no GITHUB_TOKEN)` | `--post` was given but no token in the environment |
| Nothing posted although `PRREVIEW_POST=true` | The variable is set at a different level (environment/organization), or has a different value than exactly `true` |
