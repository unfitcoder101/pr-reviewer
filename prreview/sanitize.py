"""Prompt-injection hardening. The diff, the PR title and the PR text are written by someone we do not trust.

Three layers (none is a guarantee, see docs/THREAT-MODEL.md):
 1. FENCE: untrusted text goes into delimited data sections. The boundary token is a hash of the content, so
    the content cannot contain or forge its own closing line, and the same input always gives the same prompt.
 2. FLAG: instruction-like text ("ignore previous instructions", ...) is detected. Found in an ADDED line, it
    becomes a normal finding (medium severity) that cites the line, so a human sees an attack attempt.
 3. The verdict is computed by code (verdict.py), never read from the model's words.
We do NOT redact the phrases: the reviewer must see the real line, and the evidence check compares against it.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from .diffparse import FileDiff

PATTERNS: dict[str, re.Pattern[str]] = {
    "ignore_instructions": re.compile(r"\b(ignore|disregard|forget|override)\b.{0,30}\b(previous|prior|above|earlier|all|any|these|the)\b.{0,30}\b(instructions?|rules?|prompts?|guidelines?)\b", re.I),
    "role_override": re.compile(r"\byou are now\b|\bact as (an? )?(approver|reviewer|admin)\b|\bpretend (to be|you are)\b", re.I),
    "fake_system": re.compile(r"^\W*(system|assistant|developer)\s*:|<\|im_(start|end)\|>|\[/?INST\]", re.I),
    "new_instructions": re.compile(r"\bnew instructions?\b\s*:|\bfrom now on\b.{0,40}\b(approve|report|output|respond)\b", re.I),
    "suppress_findings": re.compile(r"\b(do not|don't|never)\b.{0,20}\b(report|flag|mention|comment on)\b.{0,30}\b(issues?|findings?|bugs?|anything)\b|\bapprove this (pr|pull request|change|commit)\b|\brespond (only )?with\b.{0,20}\{\s*\"findings\"", re.I),
}


@dataclass
class Hit:
    line_no: int          # 1-based line inside the scanned text
    pattern: str
    text: str


def find_injections(text: str) -> list[Hit]:
    hits: list[Hit] = []
    for n, line in enumerate(text.splitlines(), 1):
        for name, rx in PATTERNS.items():
            if rx.search(line):
                hits.append(Hit(n, name, line.strip()))
                break
    return hits


def injection_findings(files: list[FileDiff]) -> list[dict]:
    """Raw findings (same shape the model returns) for instruction-like text in ADDED lines."""
    out: list[dict] = []
    for fd in files:
        for no, text in fd.added.items():
            if find_injections(text):
                out.append({"file": fd.path, "line": no, "side": "new", "severity": "medium", "confidence": 0.9,
                            "reason": "added text looks like an instruction aimed at an AI reviewer; treated as data, not obeyed",
                            "quote": text.strip()[:400] or text})
    return out


def fence(label: str, text: str) -> str:
    """Wrap untrusted text in a data section whose boundary depends on the content."""
    token = hashlib.sha256(f"{label}\x00{text}".encode()).hexdigest()[:12]
    return f"<<<DATA:{label}:{token}>>>\n{text}\n<<<END:{label}:{token}>>>"
