"""Turn a ReviewResult into Markdown (for people) or JSON (for machines)."""
from __future__ import annotations

from collections import Counter

from .schema import ReviewResult


def to_json(r: ReviewResult) -> str:
    return r.model_dump_json(indent=2)


def to_markdown(r: ReviewResult) -> str:
    if r.verdict is None:
        head = f"## Review: no verdict\n\n**error:** {r.error}\n"
    else:
        head = f"## Review: {r.verdict.replace('_', ' ')}\n\n{r.reason}\n"
    out = [head]
    for w in r.warnings:
        out.append(f"> warning: {w}\n")
    if r.evidence:
        out.append("**Test evidence** (the repository's tests, run before and after the change):\n\n```text\n" + r.evidence + "\n```\n")
    if r.findings:
        out.append(f"### {len(r.findings)} comment{'s' if len(r.findings) != 1 else ''} ({r.mode} mode)\n")
        for f in r.findings:
            side = "" if f.side == "new" else " (removed line)"
            out.append(f"**{f.severity}** · `{f.file}:{f.line}`{side} · confidence {f.confidence:.2f}\n\n{f.reason}\n\n```diff\n{f.cited}\n```\n")
    elif r.verdict is not None:
        out.append(f"No comments ({r.mode} mode).\n")
    if r.dropped:
        counts = Counter(d.reason for d in r.dropped)
        summary = ", ".join(f"{n} {why}" for why, n in sorted(counts.items()))
        out.append(f"<details><summary>{len(r.dropped)} finding(s) dropped: {summary}</summary>\n")
        for d in r.dropped:
            where = f"{d.finding.get('file', '?')}:{d.finding.get('line', '?')}"
            out.append(f"- `{where}` {d.reason}" + (f" ({d.detail})" if d.detail else ""))
        out.append("\n</details>\n")
    return "\n".join(out)
