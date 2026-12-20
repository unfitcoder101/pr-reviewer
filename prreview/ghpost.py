"""Post a review as a pull-request comment. DRY RUN by default: nothing is sent unless you pass --post AND a token exists.

    python -m prreview.ghpost review.md --repo owner/name --pr 12 [--post]      # token from the GITHUB_TOKEN environment variable
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

import httpx

MAX_BODY = 60_000          # GitHub rejects comments over 65,536 characters


def post_review(markdown: str, *, repo: str, pr_number: int, token: str | None, dry_run: bool = True,
                transport: httpx.BaseTransport | None = None, api: str = "https://api.github.com") -> str:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or ".." in repo or pr_number < 1:
        return f"invalid repo or pull request number: {repo!r} #{pr_number}"
    body = markdown if len(markdown) <= MAX_BODY else markdown[:MAX_BODY] + "\n\n(truncated)"
    if dry_run or not token:
        why = "dry run" if dry_run else "dry run (no GITHUB_TOKEN)"
        return f"{why}: would post {len(body)} characters to {repo}#{pr_number}"
    try:
        r = httpx.Client(transport=transport, timeout=30).post(f"{api}/repos/{repo}/issues/{pr_number}/comments",
                                                               headers={"authorization": f"Bearer {token}", "accept": "application/vnd.github+json"},
                                                               json={"body": body})
    except httpx.HTTPError as e:
        return f"post failed: {e.__class__.__name__}"
    return f"posted: {r.json().get('html_url', '')}" if r.status_code == 201 else f"post failed: HTTP {r.status_code}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="prreview.ghpost")
    ap.add_argument("file"), ap.add_argument("--repo", required=True), ap.add_argument("--pr", type=int, required=True)
    ap.add_argument("--post", action="store_true", help="really post (needs GITHUB_TOKEN)")
    a = ap.parse_args(argv)
    print(post_review(Path(a.file).read_text(), repo=a.repo, pr_number=a.pr, token=os.environ.get("GITHUB_TOKEN"), dry_run=not a.post))
    return 0


if __name__ == "__main__":
    sys.exit(main())
