"""Exercise 3: the verdict rule.

`decide(findings, min_confidence=0.7)` returns "request_changes" or "approve".
Each finding is a dict with `severity`, `confidence` and `evidence_backed` (bool).
Rule: request_changes if and only if at least one finding is severity "high", evidence_backed, and has confidence >= min_confidence.
Think about why the model is never allowed to decide this itself, and why a medium finding can never block.
"""
import os

if os.environ.get("EXERCISE_REFERENCE"):
    from exercises.reference.ref3 import decide  # noqa: F401
else:
    def decide(findings: list, min_confidence: float = 0.7) -> str:
        raise NotImplementedError("write me")
