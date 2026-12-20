"""A scripted MOCK reviewer with controlled misses and false alarms, so the harness can be tested without keys.

!! This is NOT a model. Its behaviour is a set of assumptions in `MockProfile` (how often it finds a seeded bug, how
often it invents a line, ...). Results computed from it measure the NOISE-CONTROL MECHANISM and the harness under those
assumptions, not any real LLM. Every saved result is labelled "simulated, mock reviewer".

How it knows where the bug is without the label being "sent": the harness hands it the oracle out-of-band (a python object
in this process). The request it receives, like any real reviewer's, only has the diff. A test proves labels never appear
in a request. The random draws come from a fixed sequence per (pr, seed), independent of which branches fire, so two
configurations see the same luck (that is what makes the evidence comparison paired).
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import asdict, dataclass

from prreview.backends import Completion
from prreview.context import est_tokens


@dataclass
class MockProfile:
    p_detect: float = 0.75              # finds the seeded bug at all
    p_detect_with_failing_tests: float = 0.95   # ...when the prompt says tests newly fail (an ASSUMPTION about how a model uses evidence)
    p_medium_detect: float = 0.15       # a found bug is reported as medium severity (it will not block)
    p_misnumber: float = 0.08           # right quote, line number off by one (the evidence check will drop it)
    p_hallucination: float = 0.35       # invents a finding (nonexistent line, or a quote that is not on the line), high severity
    p_nitpick: float = 0.5              # a stylistic comment on a real line (low severity, or medium with low confidence)
    p_false_high: float = 0.08          # a confident high-severity comment on a real line that is NOT a bug
    p_duplicate: float = 0.3            # repeats its correct finding in other words
    p_bad_json: float = 0.04            # first reply is prose instead of JSON (the reviewer retries once)

    def to_dict(self) -> dict:
        return asdict(self)


LINE_RE = re.compile(r"^\[(new|old) (\d+)\] ([+\- ])(.*)$")
FILE_RE = re.compile(r"^=== (.+?) \((?:modified|added|deleted|renamed)\)")


def parse_rendered_diff(text: str) -> dict[str, dict[str, dict[int, str]]]:
    """Read back the numbered diff the context builder prints: {path: {"new": {no: text}, "old": {no: text}}}."""
    files: dict[str, dict[str, dict[int, str]]] = {}
    cur: dict[str, dict[int, str]] | None = None
    for line in text.splitlines():
        m = FILE_RE.match(line)
        if m:
            cur = files.setdefault(m.group(1), {"new": {}, "old": {}})
            continue
        m = LINE_RE.match(line)
        if m and cur is not None:
            side, no, mark, body = m.group(1), int(m.group(2)), m.group(3), m.group(4)
            if (side == "new" and mark == "+") or (side == "old" and mark == "-"):
                cur[side][no] = body
    return files


def _diff_section(user_text: str) -> str:
    m = re.search(r"<<<DATA:diff:[0-9a-f]+>>>\n(.*?)\n<<<END:diff:", user_text, re.S)
    return m.group(1) if m else ""


class ScriptedMockBackend:
    def __init__(self, oracle: dict[str, dict], profile: MockProfile | None = None) -> None:
        self.oracle, self.profile = oracle, profile or MockProfile()

    def complete(self, messages: list[dict], *, run_id: str, request_id: str) -> Completion:
        m = re.fullmatch(r"(pr-\d+)-s(\d+)-(plain|ev)", run_id)
        pr_id, seed = (m.group(1), int(m.group(2))) if m else (run_id, 0)
        user = messages[-1]["content"] if messages[-1]["role"] == "user" else messages[1]["content"]
        retry = request_id.endswith("-a1")
        u = [random.Random(f"{seed}:{pr_id}:{i}").random() for i in range(16)]       # fixed draws, independent of branches
        p = self.profile
        prompt_tokens = est_tokens(" ".join(x["content"] for x in messages))
        if u[0] < p.p_bad_json and not retry:
            content = "I looked at the change and it seems mostly fine, though I have a few thoughts."
            return Completion(content, prompt_tokens, est_tokens(content))
        diff = parse_rendered_diff(_diff_section(user))
        truth = self.oracle.get(pr_id, {})
        failing = "newly failing tests after the change: none" not in user and "newly failing tests after the change:" in user
        findings: list[dict] = []
        added = [(f, no, t) for f, d in sorted(diff.items()) for no, t in sorted(d["new"].items())]
        if truth.get("is_bug") and truth.get("file") in diff:
            thr = p.p_detect_with_failing_tests if failing else p.p_detect
            line = truth["line"]
            text = diff[truth["file"]]["new"].get(line)
            if u[1] < thr and text is not None:
                sev = "medium" if u[2] < p.p_medium_detect else "high"
                conf = round(0.8 + 0.17 * u[3], 2) if sev == "high" else round(0.7 + 0.1 * u[3], 2)
                cited = line + 1 if u[4] < p.p_misnumber else line
                findings.append({"file": truth["file"], "line": cited, "side": "new", "severity": sev, "confidence": conf,
                                 "reason": "This line introduces a defect: the logic here does not do what the surrounding code and docstring intend.",
                                 "quote": text.strip()})
                if u[5] < p.p_duplicate:
                    findings.append({"file": truth["file"], "line": cited, "side": "new", "severity": sev, "confidence": round(conf - 0.1, 2),
                                     "reason": "Likely a bug on this line; behaviour will be wrong for some inputs.", "quote": text.strip()})
        if added and u[6] < p.p_hallucination:
            f, no, t = added[int(u[7] * len(added)) % len(added)]
            if u[8] < 0.5:
                findings.append({"file": f, "line": no + 40, "side": "new", "severity": "high", "confidence": 0.9,
                                 "reason": "Unsafe use of an unchecked value further down this function.", "quote": "result = unchecked(value)"})
            else:
                findings.append({"file": f, "line": no, "side": "new", "severity": "high", "confidence": 0.88,
                                 "reason": "This call can raise and the caller does not handle it.", "quote": "call_without_handler(arg)"})
        if added and u[9] < p.p_nitpick:
            f, no, t = added[int(u[10] * len(added)) % len(added)]
            if u[11] < 0.5:
                findings.append({"file": f, "line": no, "side": "new", "severity": "low", "confidence": round(0.5 + 0.4 * u[12], 2),
                                 "reason": "Consider a more descriptive name or a comment here.", "quote": t.strip() or t})
            else:
                findings.append({"file": f, "line": no, "side": "new", "severity": "medium", "confidence": round(0.4 + 0.35 * u[12], 2),
                                 "reason": "This might behave unexpectedly in an edge case I could not confirm.", "quote": t.strip() or t})
        if added and u[13] < p.p_false_high:
            f, no, t = added[int(u[14] * len(added)) % len(added)]
            if not (truth.get("is_bug") and f == truth.get("file") and abs(no - (truth.get("line") or -99)) <= 2):
                findings.append({"file": f, "line": no, "side": "new", "severity": "high", "confidence": 0.85,
                                 "reason": "This change looks like it breaks an invariant the rest of the module relies on.", "quote": t.strip() or t})
        content = json.dumps({"findings": findings})
        return Completion(content, prompt_tokens, est_tokens(content))
