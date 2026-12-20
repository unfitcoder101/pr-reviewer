"""Exercise 2: the noise filter.

`filter_findings(findings, added, min_confidence=0.7, cap=3)` returns `(kept, dropped)`.
 * `findings`: list of dicts {file, line, severity ("low"|"medium"|"high"), confidence (0..1), reason, quote}
 * `added`: {path: {line_number: text}}, i.e. the output of exercise 1
 * `kept`: findings to show. `dropped`: list of (finding, reason) pairs. Nothing may disappear without a reason.

Apply in this order, using exactly these reason strings:
 1. "invalid"           missing keys, wrong types, confidence outside 0..1, unknown severity
 2. "line_not_in_diff"  the file is not in `added`, or that line number is not an added line
 3. "quote_mismatch"    the quote (whitespace-normalised) is not equal to, or (when 6+ characters) contained in, the line text
 4. "duplicate"         same file and same line as a stronger finding already kept (stronger = higher severity, then higher confidence)
 5. "low_confidence"    confidence < min_confidence
 6. "low_severity"      severity is "low"
 7. "over_cap"          more than `cap` findings left: keep the strongest `cap`
`kept` is ordered strongest first.
"""
import os

if os.environ.get("EXERCISE_REFERENCE"):
    from exercises.reference.ref2 import filter_findings  # noqa: F401
else:
    def filter_findings(findings: list, added: dict, min_confidence: float = 0.7, cap: int = 3) -> tuple[list, list]:
        raise NotImplementedError("write me")
