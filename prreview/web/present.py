"""Turn a ReviewResult into the web API's JSON: findings with severity and a one-line "why", plus a suppression log
(what the noise control removed, in plain categories). Nothing here changes what is reviewed or kept."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass

from prreview.schema import Dropped, ReviewResult

# reason code from noise.py -> (category shown to people, explanation template)
CATEGORIES: dict[str, tuple[str, str]] = {
    "file_not_in_diff": ("off_diff", "cites a file this change does not touch"),
    "line_not_in_diff": ("off_diff", "cites a line this change did not add or remove"),
    "quote_mismatch": ("quote_mismatch", "the quoted code is not what is on that line"),
    "duplicate": ("duplicate", "says the same as a stronger finding nearby"),
    "low_confidence": ("low_confidence", "confidence is below the threshold"),
    "low_severity": ("low_severity", "severity is below the quiet-mode minimum"),
    "over_cap": ("over_cap", "more findings than the comment cap; weaker ones are held back"),
    "invalid_schema": ("invalid", "not a well-formed finding"),
}


@dataclass
class SuppressionEntry:
    category: str
    reason_code: str
    explanation: str
    file: str | None = None
    line: int | None = None
    severity: str | None = None


def one_line_why(reason: str, limit: int = 160) -> str:
    text = re.sub(r"\s+", " ", reason).strip()
    if not text:
        return "no explanation given"
    first = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    return first if len(first) <= limit else first[: limit - 1].rstrip() + "…"


def suppression_log(dropped: list[Dropped]) -> list[SuppressionEntry]:
    out = []
    for d in dropped:
        category, base = CATEGORIES.get(d.reason, (d.reason, d.reason.replace("_", " ")))
        f = d.finding
        line = f.get("line")
        text = f"{base} ({d.detail})" if d.detail else base
        out.append(SuppressionEntry(category, d.reason, text, f.get("file") if isinstance(f.get("file"), str) else None,
                                    line if isinstance(line, int) else None, f.get("severity") if isinstance(f.get("severity"), str) else None))
    return out


def _clean(text: str | None, hide: list[str]) -> str | None:
    if text is None:
        return None
    for h in hide:
        if h:
            text = text.replace(h, "[hidden]")
    return text


def present(r: ReviewResult, *, reviewer: dict, hide: list[str] | None = None) -> dict:
    hide = hide or []
    entries = suppression_log(r.dropped)
    return {
        "verdict": r.verdict, "reason": r.reason, "error": _clean(r.error, hide), "mode": r.mode,
        "findings": [{"file": f.file, "line": f.line, "side": f.side, "severity": f.severity, "confidence": f.confidence,
                      "why": one_line_why(f.reason), "reason": f.reason, "cited": f.cited} for f in r.findings],
        "suppression_log": {"total": len(entries), "counts": dict(Counter(e.category for e in entries)), "entries": [asdict(e) for e in entries]},
        "warnings": r.warnings, "reviewer": reviewer,
    }
