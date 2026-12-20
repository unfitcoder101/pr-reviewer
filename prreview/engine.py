"""The whole review, in order. Each step is its own small module; this file only wires them together.

  parse diff -> build context -> (flag injections) -> ask model -> noise control -> verdict -> result
"""
from __future__ import annotations

from .backends import Backend
from .context import Repo, build_context
from .diffparse import FileDiff, parse_diff
from .noise import NoiseConfig, apply_noise_control
from .reviewer import Reviewer
from .sanitize import find_injections, injection_findings
from .schema import ReviewResult, Usage
from .verdict import decide


def finalize(raw_findings: list, files: list[FileDiff], cfg: NoiseConfig, *, usage: Usage | None = None,
             warnings: list[str] | None = None, evidence: str | None = None) -> ReviewResult:
    """Everything after the model: noise control and the verdict. The bench calls this once per configuration
    on the SAME raw model output, which is what makes its comparisons paired."""
    noise = apply_noise_control(raw_findings, files, cfg)
    v = decide(noise, cfg)
    return ReviewResult(verdict=v.verdict, reason=v.reason, findings=noise.kept, dropped=noise.dropped, warnings=warnings or [],
                        mode=cfg.name, usage=usage or Usage(), evidence_used=evidence is not None, evidence=evidence)


def pr_text_warnings(title: str, body: str) -> list[str]:
    out = []
    for label, text in (("title", title), ("description", body)):
        for h in find_injections(text):
            out.append(f"PR {label} contains instruction-like text ({h.pattern}); it was treated as data")
    return out


def review_diff(diff_text: str, *, backend: Backend, title: str = "", body: str = "", repo: Repo | None = None,
                evidence: str | None = None, noise: NoiseConfig | None = None, run_id: str = "pr", budget_tokens: int = 6000) -> ReviewResult:
    cfg = noise or NoiseConfig.quiet()
    files = parse_diff(diff_text)
    if not files:
        return ReviewResult(verdict="approve", reason="empty diff: nothing to review", mode=cfg.name)
    ctx = build_context(files, repo, budget_tokens)
    injected = injection_findings(files)
    warnings = pr_text_warnings(title, body)
    if injected:
        warnings.append(f"{len(injected)} added line(s) contain instruction-like text aimed at an AI reviewer; reported as findings, not obeyed")
    out = Reviewer(backend).review(files=files, ctx=ctx, title=title, body=body, evidence=evidence, run_id=run_id)
    if out.error:
        return ReviewResult(verdict=None, reason="the reviewer failed, so there is no verdict", error=out.error, warnings=warnings,
                            mode=cfg.name, usage=out.usage)
    return finalize([*out.raw_findings, *injected], files, cfg, usage=out.usage, warnings=warnings, evidence=evidence)
