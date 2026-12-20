"""prreview review --base A --head B | --diff-file F   [--mode quiet|verbose] [--format markdown|json]"""
from __future__ import annotations

import argparse
import hashlib
import sys
from collections.abc import Callable
from pathlib import Path

from .backends import Backend, CassetteBackend, GatewayBackend, RecordingBackend
from .context import Repo
from .engine import review_diff
from .evidence import collect_evidence
from .noise import NoiseConfig
from .render import to_json, to_markdown
from .repo import DirRepo, GitRepo, git_diff

BackendFactory = Callable[[argparse.Namespace], Backend]


def default_backend(args: argparse.Namespace) -> Backend:
    if args.cassette:
        return CassetteBackend(args.cassette)
    b: Backend = GatewayBackend(args.gateway, tenant=args.tenant)
    return RecordingBackend(b, args.record) if args.record else b


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="prreview")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("review", help="review a diff and print a verdict with few, evidence-backed comments")
    r.add_argument("--base"), r.add_argument("--head")
    r.add_argument("--diff-file", help="a unified diff instead of --base/--head")
    r.add_argument("--repo", default=".", help="local git repo (for --base/--head) or directory (for context with --diff-file)")
    r.add_argument("--title", default=""), r.add_argument("--body", default="")
    r.add_argument("--mode", choices=["quiet", "verbose"], default="quiet")
    r.add_argument("--max-comments", type=int, default=3, help="cap in quiet mode")
    r.add_argument("--format", choices=["markdown", "json"], default="markdown")
    r.add_argument("--gateway", default="http://localhost:8000", help="your LLM gateway (OpenAI-style /v1/chat/completions)")
    r.add_argument("--tenant", default="pr-review-bot")
    r.add_argument("--run-id", default=None)
    r.add_argument("--cassette", help="replay recorded replies instead of calling the gateway")
    r.add_argument("--record", help="append every reply to this cassette file")
    r.add_argument("--run-tests", action="store_true", help="DANGEROUS: execute the repo's tests before/after the change (local trusted repos only)")
    r.add_argument("--fail-on-request-changes", action="store_true", help="exit 1 when the verdict is request_changes")
    return p


def main(argv: list[str] | None = None, backend_factory: BackendFactory | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo: Repo | None = None
    evidence_text: str | None = None
    try:
        if args.diff_file:
            diff_text = Path(args.diff_file).read_text()
            repo = DirRepo(args.repo) if Path(args.repo).is_dir() and args.repo != "." else None
            if args.run_tests:
                print("--run-tests needs --base/--head; ignored with --diff-file", file=sys.stderr)
        elif args.base and args.head:
            diff_text = git_diff(args.repo, args.base, args.head)
            repo = GitRepo(args.repo, args.head)
            ev = collect_evidence(args.repo, args.base, args.head, enabled=args.run_tests)
            evidence_text = ev.to_text() if ev else None
        else:
            print("error: give --base and --head, or --diff-file", file=sys.stderr)
            return 2
    except (OSError, ValueError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    cfg = NoiseConfig.quiet() if args.mode == "quiet" else NoiseConfig.verbose()
    if args.mode == "quiet":
        cfg.max_comments = args.max_comments
    backend = (backend_factory or default_backend)(args)
    run_id = args.run_id or "pr-" + hashlib.sha256(diff_text.encode()).hexdigest()[:8]
    result = review_diff(diff_text, backend=backend, title=args.title, body=args.body, repo=repo, evidence=evidence_text, noise=cfg, run_id=run_id)
    print(to_json(result) if args.format == "json" else to_markdown(result))
    if result.verdict is None:
        return 2
    return 1 if (args.fail_on_request_changes and result.verdict == "request_changes") else 0


if __name__ == "__main__":
    sys.exit(main())
