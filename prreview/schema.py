"""Data shapes. The reviewer's JSON is validated against RawFinding; anything else is dropped and logged."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["low", "medium", "high"]
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}


class RawFinding(BaseModel):
    """What the model must return for each problem it sees. Extra keys are ignored, missing ones are an error."""
    model_config = ConfigDict(extra="ignore")
    file: str = Field(min_length=1)
    line: int = Field(ge=1)
    side: Literal["new", "old"] = "new"          # "new": an added line; "old": a removed line
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str = Field(min_length=1, max_length=500)
    quote: str = Field(min_length=1, max_length=400)   # the code line the finding is about; checked against the diff


class Finding(RawFinding):
    """A finding that survived validation. `cited` is the exact diff line ('+code' or '-code')."""
    cited: str = ""
    evidence_backed: bool = False


class Dropped(BaseModel):
    """A finding that was removed, with the reason. Nothing is dropped silently."""
    finding: dict
    reason: str
    detail: str = ""


class Verdict(BaseModel):
    verdict: Literal["approve", "request_changes"]
    reason: str


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0


class ReviewResult(BaseModel):
    verdict: Literal["approve", "request_changes"] | None   # None only when the reviewer failed (see `error`)
    reason: str
    findings: list[Finding] = []
    dropped: list[Dropped] = []
    warnings: list[str] = []                                # e.g. prompt-injection text found in the diff
    error: str | None = None
    mode: str = "quiet"
    usage: Usage = Usage()
    evidence_used: bool = False
    evidence: str | None = None                             # what the tests said, shown to the human too
