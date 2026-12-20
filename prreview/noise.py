"""NOISE CONTROL: the filter between "the model said something" and "a human reads it".

Order of steps (each removed finding is logged with a reason, nothing is dropped silently):
  1. schema      - not valid JSON-shaped finding                      -> invalid_schema
  2. evidence    - file / line / quoted code must exist in the diff   -> file_not_in_diff, line_not_in_diff, quote_mismatch
  3. dedupe      - same place + similar wording: keep the stronger    -> duplicate
  4. verdict basis is taken HERE (before display limits), see verdict.py
  5. thresholds  - confidence and severity (quiet mode only)          -> low_confidence, low_severity
  6. cap         - at most N comments, most severe/confident first    -> over_cap

Rebuild exercise: exercises/02_noise_filter.py
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import ValidationError

from .diffparse import FileDiff
from .schema import SEVERITY_RANK, Dropped, Finding, RawFinding

MIN_PARTIAL_QUOTE = 6        # a quote shorter than this must match the whole line, else "x" would match anything


@dataclass
class NoiseConfig:
    hallucination_filter: bool = True      # False only for the ablation in the bench
    dedupe: bool = True
    min_confidence: float = 0.7
    min_severity: str = "medium"
    max_comments: int | None = 3
    verdict_min_confidence: float = 0.7
    name: str = "quiet"

    @classmethod
    def quiet(cls) -> NoiseConfig:
        return cls()

    @classmethod
    def verbose(cls) -> NoiseConfig:
        """Show every real finding: no thresholds, no cap. It still may not invent lines."""
        return cls(min_confidence=0.0, min_severity="low", max_comments=None, name="verbose")


@dataclass
class NoiseResult:
    kept: list[Finding] = field(default_factory=list)            # what is shown
    dropped: list[Dropped] = field(default_factory=list)
    verdict_basis: list[Finding] = field(default_factory=list)   # survivors of steps 1-3, before display limits


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _quote_matches(quote: str, line_text: str) -> bool:
    q, t = _norm(quote), _norm(line_text)
    return q == t or (len(q) >= MIN_PARTIAL_QUOTE and q in t)


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def _similar(a: Finding, b: Finding) -> bool:
    if a.file != b.file or a.side != b.side or abs(a.line - b.line) > 1:
        return False
    if a.line == b.line:
        return True
    wa, wb = _words(a.reason), _words(b.reason)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= 0.4


def _strength(f: Finding) -> tuple[int, float]:
    return SEVERITY_RANK[f.severity], f.confidence


def _check_evidence(raw: RawFinding, by_path: dict[str, FileDiff]) -> tuple[str, str, str]:
    """Returns (reason, detail, cited). reason == "" means the finding is backed by the diff."""
    fd = by_path.get(raw.file)
    if fd is None:
        return "file_not_in_diff", f"{raw.file} is not a changed file", ""
    cited = fd.cited(raw.side, raw.line)
    if cited is None:
        return "line_not_in_diff", f"{raw.side} line {raw.line} of {raw.file} was not changed", ""
    if not _quote_matches(raw.quote, cited[1:]):
        return "quote_mismatch", f"quote does not match the diff line {cited!r}", ""
    return "", "", cited


def apply_noise_control(raw_findings: list, files: list[FileDiff], cfg: NoiseConfig) -> NoiseResult:
    res = NoiseResult()
    by_path = {f.path: f for f in files}
    survivors: list[Finding] = []
    for item in raw_findings:
        try:
            raw = RawFinding.model_validate(item)
        except ValidationError as e:
            res.dropped.append(Dropped(finding=item if isinstance(item, dict) else {"value": repr(item)},
                                       reason="invalid_schema", detail=e.errors()[0]["msg"] if e.errors() else ""))
            continue
        if cfg.hallucination_filter:
            reason, detail, cited = _check_evidence(raw, by_path)
            if reason:
                res.dropped.append(Dropped(finding=raw.model_dump(), reason=reason, detail=detail))
                continue
            survivors.append(Finding(**raw.model_dump(), cited=cited, evidence_backed=True))
        else:   # ablation: nothing is checked, so "evidence_backed" only means "unchecked"
            survivors.append(Finding(**raw.model_dump(), cited="", evidence_backed=True))

    if cfg.dedupe:
        survivors.sort(key=_strength, reverse=True)
        unique: list[Finding] = []
        for f in survivors:
            twin = next((u for u in unique if _similar(u, f)), None)
            if twin is None:
                unique.append(f)
            else:
                res.dropped.append(Dropped(finding=f.model_dump(), reason="duplicate", detail=f"same as {twin.file}:{twin.line}"))
        survivors = unique
    res.verdict_basis = list(survivors)

    shown: list[Finding] = []
    for f in sorted(survivors, key=_strength, reverse=True):
        if f.confidence < cfg.min_confidence:
            res.dropped.append(Dropped(finding=f.model_dump(), reason="low_confidence", detail=f"{f.confidence} < {cfg.min_confidence}"))
        elif SEVERITY_RANK[f.severity] < SEVERITY_RANK[cfg.min_severity]:
            res.dropped.append(Dropped(finding=f.model_dump(), reason="low_severity", detail=f"{f.severity} < {cfg.min_severity}"))
        elif cfg.max_comments is not None and len(shown) >= cfg.max_comments:
            res.dropped.append(Dropped(finding=f.model_dump(), reason="over_cap", detail=f"cap is {cfg.max_comments}"))
        else:
            shown.append(f)
    res.kept = shown
    return res
