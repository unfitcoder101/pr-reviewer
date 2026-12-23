"""Turn a real bench run (its cassette of replies + its result file) into the "recorded" file the demo page can show.

    python -m bench.recorded --cassette X.cassette.jsonl --result X.json --model "<model name>" --out X.recorded.json [--limit N]

Replays the saved replies (no network). One case per PR, the plain prompt, seed 1. The file says "reviewed": false until a person has read it.
Format: prreview/web/recorded.py.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from bench.run import ROOT, load_bench
from prreview.backends import Backend, CassetteBackend, CassetteMiss, Completion
from prreview.context import DictRepo
from prreview.engine import review_diff
from prreview.noise import NoiseConfig
from prreview.web.present import present
from prreview.web.recorded import FORMAT, validate


class Capture:
    """Remembers the raw replies of one case (a retry gives two)."""

    def __init__(self, inner: Backend) -> None:
        self.inner = inner
        self.replies: list[str] = []

    def complete(self, messages: list[dict], *, run_id: str, request_id: str) -> Completion:
        c = self.inner.complete(messages, run_id=run_id, request_id=request_id)
        self.replies.append(c.content)
        return c


def build_recorded(prs: list[dict], backend: Backend, *, run_id: str, model: str, date: str, git_sha: str, command: str, seed: int = 1) -> dict:
    cases = []
    for pr in prs:
        cap = Capture(backend)
        try:
            res = review_diff(pr["diff"], backend=cap, title=pr["title"], body=pr["body"], repo=DictRepo(pr["files"]), noise=NoiseConfig.quiet(),
                              run_id=f"{pr['id']}-s{seed}-plain")
        except CassetteMiss:
            continue                                      # that PR was not part of the run
        out = present(res, reviewer={})
        out.pop("reviewer")
        cases.append({"case_id": pr["id"], "title": pr["title"], "diff": pr["diff"], "raw_reply": "\n---- retry ----\n".join(cap.replies), "result": out})
    return {"format": FORMAT, "run_id": run_id, "model": model, "date": date, "git_sha": git_sha, "command": command, "reviewed": False, "cases": cases}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bench.recorded")
    ap.add_argument("--cassette", required=True), ap.add_argument("--result", required=True, help="the .json the bench run wrote (for date, SHA, command)")
    ap.add_argument("--model", required=True), ap.add_argument("--out", required=True), ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--run-id", default=None)
    a = ap.parse_args(argv)
    meta = json.loads(Path(a.result).read_text())["meta"]
    prs, _, _ = load_bench(ROOT / "bench" / "data")
    if a.limit:
        prs = prs[: a.limit]
    run_id = a.run_id or Path(a.out).name.removesuffix(".recorded.json").removesuffix(".json")
    d = build_recorded(prs, CassetteBackend(a.cassette), run_id=run_id, model=a.model, date=meta["date"], git_sha=meta["git_sha"], command=meta["command"])
    bad = validate(d)
    if bad:
        print(f"error: the recorded file would be invalid: {bad}", file=sys.stderr)
        return 1
    Path(a.out).write_text(json.dumps(d, indent=1) + "\n")
    print(f"wrote {a.out}: {len(d['cases'])} cases, reviewed=false. Read it, then see docs/RUN-REAL.md before showing it anywhere.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
