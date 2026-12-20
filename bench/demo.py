"""End-to-end demo against a local MOCK gateway: one bug PR, one clean PR, real git repos, real CLI, test evidence ON
(allowed here because these are throwaway local repos we generated ourselves).

    python -m bench.demo        (or scripts/demo.sh)
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from bench.generate import _make_repo, build_pr_set
from bench.mockgw import DEMO_PROFILE, serve
from prreview.cli import main as review_main


def _pick(prs: list[dict], labels: dict, bug: bool, kind: str | None = None) -> dict:
    return next(p for p in prs if labels[p["id"]]["is_bug"] is bug and (kind is None or labels[p["id"]]["kind"] == kind))


def main() -> int:
    prs, labels = build_pr_set(7)
    chosen = [(_pick(prs, labels, True, "off_by_one"), "a seeded bug that also breaks an existing test"), (_pick(prs, labels, False, "refactor"), "a harmless refactor")]
    print("Everything below is simulated: the 'gateway' is bench/mockgw.py and its answers come from the scripted MOCK reviewer.\n")
    with serve(port=0, profile=DEMO_PROFILE) as url:
        for n, (pr, what) in enumerate(chosen, 1):
            print(f"== PR {n}: {pr['title']} ({what})\n")
            with tempfile.TemporaryDirectory(prefix="prdemo-") as tmp:
                sc = dict(before=labels[pr["id"]]["_before"], after=pr["files"], mod=pr["title"].split()[-1])
                _make_repo(Path(tmp), sc)
                rc = review_main(["review", "--repo", tmp, "--base", "main", "--head", "change", "--gateway", url, "--tenant", "demo",
                                  "--title", pr["title"], "--run-id", f"{pr['id']}-s1-ev", "--run-tests"])
            print(f"(exit code {rc})\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
