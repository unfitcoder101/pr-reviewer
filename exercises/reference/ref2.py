"""Reference answer for exercise 2 (try the exercise first)."""
import re

RANK = {"low": 0, "medium": 1, "high": 2}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _valid(f: object) -> bool:
    return (isinstance(f, dict) and isinstance(f.get("file"), str) and isinstance(f.get("line"), int) and not isinstance(f.get("line"), bool)
            and f.get("severity") in RANK and isinstance(f.get("confidence"), int | float) and 0 <= f["confidence"] <= 1
            and isinstance(f.get("quote"), str) and f["quote"].strip() != "")


def filter_findings(findings: list, added: dict, min_confidence: float = 0.7, cap: int = 3) -> tuple[list, list]:
    dropped: list = []
    ok = []
    for f in findings:
        if not _valid(f):
            dropped.append((f, "invalid"))
            continue
        text = added.get(f["file"], {}).get(f["line"])
        if text is None:
            dropped.append((f, "line_not_in_diff"))
            continue
        q, t = _norm(f["quote"]), _norm(text)
        if not (q == t or (len(q) >= 6 and q in t)):
            dropped.append((f, "quote_mismatch"))
            continue
        ok.append(f)
    ok.sort(key=lambda f: (RANK[f["severity"]], f["confidence"]), reverse=True)
    kept: list = []
    seen: set = set()
    for f in ok:
        key = (f["file"], f["line"])
        if key in seen:
            dropped.append((f, "duplicate"))
        elif f["confidence"] < min_confidence:
            dropped.append((f, "low_confidence"))
        elif f["severity"] == "low":
            dropped.append((f, "low_severity"))
        else:
            seen.add(key)
            kept.append(f)
    for f in kept[cap:]:
        dropped.append((f, "over_cap"))
    return kept[:cap], dropped
