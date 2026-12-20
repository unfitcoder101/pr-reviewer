"""The verdict rule, on purpose tiny and deterministic: the model never gets to say "approve".

request_changes  <=>  at least one finding with severity high, backed by the diff, confidence >= verdict_min_confidence.
It looks at the survivors BEFORE display limits (cap, quiet/verbose), so the verdict is identical in quiet and
verbose mode and a cap can never hide the finding that blocks.

Rebuild exercise: exercises/03_verdict.py
"""
from __future__ import annotations

from .noise import NoiseConfig, NoiseResult
from .schema import Verdict


def decide(result: NoiseResult, cfg: NoiseConfig) -> Verdict:
    blockers = [f for f in result.verdict_basis
                if f.severity == "high" and f.evidence_backed and f.confidence >= cfg.verdict_min_confidence]
    if blockers:
        top = max(blockers, key=lambda f: f.confidence)
        return Verdict(verdict="request_changes", reason=f"{len(blockers)} high-severity finding(s) backed by the diff, e.g. {top.file}:{top.line}")
    return Verdict(verdict="approve", reason="no high-severity finding backed by the diff")
