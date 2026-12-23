"""Recorded runs: saved output of a real model, shown without calling anything. The file format is fixed and validated here.

No recorded file ships yet: one is made by YOU running scripts/run_real_bench.sh (it writes docs/results/real/*.recorded.json with
"reviewed": false). After you have read it, copy it to docs/results/recorded/ and set "reviewed": true. Until then the page shows it as UNREVIEWED.

Format "prreview-recorded/1" (JSON):
  {"format": "prreview-recorded/1", "run_id": str, "model": str, "date": str, "git_sha": str, "command": str, "reviewed": bool,
   "cases": [{"case_id": str, "title": str, "diff": str, "raw_reply": str, "result": <the /review JSON without "reviewer">}]}
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

FORMAT = "prreview-recorded/1"
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$")
MAX_BYTES = 5_000_000
RESULT_KEYS = ("verdict", "reason", "findings", "suppression_log", "warnings")


@dataclass
class RecordedRun:
    id: str
    model: str
    date: str
    git_sha: str
    command: str
    reviewed: bool
    cases: dict[str, dict]

    def label(self) -> str:
        return f"recorded: saved output of {self.model}, {self.date}, git {self.git_sha}" + ("" if self.reviewed else " (UNREVIEWED)")


def validate(d: object) -> str | None:
    """None if the file has the recorded format, else what is wrong."""
    if not isinstance(d, dict):
        return "not a JSON object"
    if d.get("format") != FORMAT:
        return f"format must be {FORMAT!r}"
    for k in ("run_id", "model", "date", "git_sha", "command"):
        if not isinstance(d.get(k), str) or not d[k].strip():
            return f"{k} must be a non-empty string"
    if not ID_RE.match(d["run_id"]):
        return "run_id has characters that are not allowed"
    if not isinstance(d.get("reviewed"), bool):
        return "reviewed must be true or false"
    cases = d.get("cases")
    if not isinstance(cases, list) or not cases:
        return "cases must be a non-empty list"
    seen = set()
    for i, c in enumerate(cases):
        if not isinstance(c, dict):
            return f"case {i} is not an object"
        cid = c.get("case_id")
        if not isinstance(cid, str) or not ID_RE.match(cid) or cid in seen:
            return f"case {i}: case_id missing, invalid or repeated"
        seen.add(cid)
        for k in ("title", "diff", "raw_reply"):
            if not isinstance(c.get(k), str):
                return f"case {cid}: {k} must be a string"
        r = c.get("result")
        if not isinstance(r, dict) or any(k not in r for k in RESULT_KEYS) or not isinstance(r["findings"], list):
            return f"case {cid}: result must have {', '.join(RESULT_KEYS)}"
    return None


def load_recorded(folder: Path) -> tuple[dict[str, RecordedRun], list[str]]:
    """(runs by id, problems). A bad file is reported and skipped, never served."""
    runs: dict[str, RecordedRun] = {}
    problems: list[str] = []
    for p in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            if p.stat().st_size > MAX_BYTES:
                problems.append(f"{p.name}: file is too large")
                continue
            d = json.loads(p.read_text())
        except (OSError, ValueError) as e:
            problems.append(f"{p.name}: {e.__class__.__name__}")
            continue
        bad = validate(d)
        if bad:
            problems.append(f"{p.name}: {bad}")
        elif d["run_id"] in runs:
            problems.append(f"{p.name}: run_id {d['run_id']} already loaded")
        else:
            runs[d["run_id"]] = RecordedRun(d["run_id"], d["model"], d["date"], d["git_sha"], d["command"], d["reviewed"], {c["case_id"]: c for c in d["cases"]})
    return runs, problems
