"""Which comments made verbose mode 'catch' bugs that quiet mode did not? Replays the cassette (no model).

    python scripts/verbose_gain.py > docs/results/verbose-gain.txt
"""
from collections import Counter

from bench.run import CONFIGS, _matches, load_bench
from prreview.backends import CassetteBackend
from prreview.context import DictRepo, build_context
from prreview.diffparse import parse_diff
from prreview.engine import finalize
from prreview.reviewer import Reviewer
from prreview.sanitize import injection_findings


def main() -> None:
    prs, labels, _ = load_bench("bench/data")
    be = CassetteBackend("bench/cassettes/mock-s5.jsonl")
    extra: Counter = Counter()
    quiet_only = bug_runs = 0
    for pr in prs:
        lab = labels[pr["id"]]
        if not lab["is_bug"]:
            continue
        files = parse_diff(pr["diff"])
        ctx = build_context(files, DictRepo(pr["files"]))
        for seed in range(1, 6):
            bug_runs += 1
            out = Reviewer(be).review(files=files, ctx=ctx, title=pr["title"], body=pr["body"], evidence=None, run_id=f"{pr['id']}-s{seed}-plain")
            raw = [*out.raw_findings, *injection_findings(files)]
            q, v = finalize(raw, files, CONFIGS["quiet"][0]), finalize(raw, files, CONFIGS["verbose"][0])
            qf, vf = any(_matches(f, lab) for f in q.findings), any(_matches(f, lab) for f in v.findings)
            if vf and not qf:
                for f in v.findings:
                    if _matches(f, lab):
                        extra[(f.severity, "confidence >= 0.7" if f.confidence >= 0.7 else "confidence < 0.7")] += 1
            quiet_only += qf and not vf
    print(f"bug runs examined: {bug_runs} (24 bug PRs x 5 seeds, replayed from bench/cassettes/mock-s5.jsonl)")
    print(f"runs where verbose caught the bug and quiet did not: {sum(extra.values())}")
    for k, n in sorted(extra.items()):
        print(f"  matching comment was severity={k[0]}, {k[1]}: {n}")
    print(f"runs where quiet caught it and verbose did not: {quiet_only}")


if __name__ == "__main__":
    main()
