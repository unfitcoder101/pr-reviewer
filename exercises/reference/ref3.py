"""Reference answer for exercise 3 (try the exercise first)."""


def decide(findings: list, min_confidence: float = 0.7) -> str:
    for f in findings:
        if f.get("severity") == "high" and f.get("evidence_backed") is True and f.get("confidence", 0) >= min_confidence:
            return "request_changes"
    return "approve"
