"""A deterministic rules reviewer: regular expressions over the ADDED lines of a diff. No model, no network, same answer every time.

It is a `Backend` like the gateway and the mock, so its findings go through the same pipeline (a finding must cite a changed line and
quote it, noise control, verdict). It reads the numbered diff the context builder prints, the way the scripted mock does.

What it can see: one added line at a time (plus the signature on one line). It cannot follow data flow, so a rule can fire on code that is
actually safe, and it misses anything built across lines. See docs/KNOWN-LIMITATIONS.md. Seven rules:
  sql_concat, hardcoded_secret, bare_except, eval_exec, shell_true, tls_verify_off, mutable_default.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from .backends import Completion

NAME = "rules baseline"
LABEL = "simulated: rules baseline (deterministic regex rules, no model)"

_FILE_RE = re.compile(r"^=== (.+?) \((?:modified|added|deleted|renamed)\)")
_LINE_RE = re.compile(r"^\[new (\d+)\] \+(.*)$")
_DIFF_RE = re.compile(r"<<<DATA:diff:[0-9a-f]+>>>\n(.*?)\n<<<END:diff:", re.S)

_SQL = r"(?:select\s.+\sfrom|insert\s+into|update\s+\w+\s+set|delete\s+from|drop\s+table)"
_LIT = rf"""(?:"[^"\n]*\b{_SQL}[^"\n]*"|'[^'\n]*\b{_SQL}[^'\n]*')"""         # a string literal that contains SQL
_SQL_BUILT = [
    re.compile(rf"(?i){_LIT}\s*(?:\+|%)\s*\S"),                    # "SELECT ... " + x   /   "... %s" % x
    re.compile(rf"(?i)\S\s*\+\s*{_LIT}"),                         # x + " SELECT ..."
    re.compile(rf"""(?i)\bf(?:"[^"\n]*\b{_SQL}[^"\n]*\{{|'[^'\n]*\b{_SQL}[^'\n]*\{{)"""),          # f"SELECT ... {x}"
    re.compile(rf"(?i){_LIT}\s*\.format\s*\("),                   # "SELECT ...".format(x)
]
_SECRET_NAME = r"(?:password|passwd|pwd|secret|api[_-]?key|apikey|token|private[_-]?key|access[_-]?key|auth)\w*"
_SECRET_ASSIGN = re.compile(rf"""(?i)\b{_SECRET_NAME}\s*[:=]\s*(["'])([^"']{{6,}})\1""")
_SECRET_SHAPES = [re.compile(r"AKIA[0-9A-Z]{16}"), re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), re.compile(r"\bghp_[A-Za-z0-9]{30,}")]
_PLACEHOLDER = re.compile(r"(?i)^(?:<.*>|\$\{.*\}|\{\{.*\}\}|x{3,}|\*{3,}|changeme|change[-_ ]me|your[-_ ].*|example.*|placeholder|none|null|todo)$")
_MUTABLE = re.compile(r"""^\s*(?:async\s+)?def\s+\w+\s*\((?P<args>.*)\)""")
_MUTABLE_DEFAULT = re.compile(r"""\b\w+\s*(?::[^=,)]+)?=\s*(?:\[\s*\]|\{\s*\}|set\(\s*\)|list\(\s*\)|dict\(\s*\))\s*(?:,|$)""")


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    confidence: float
    reason: str
    test: Callable[[str], bool]


def _sql_built(line: str) -> bool:
    return any(p.search(line) for p in _SQL_BUILT)


def _secret(line: str) -> bool:
    if any(p.search(line) for p in _SECRET_SHAPES):
        return True
    m = _SECRET_ASSIGN.search(line)
    if m is None:
        return False
    return not _PLACEHOLDER.match(m.group(2)) and "environ" not in line and "getenv" not in line


def _mutable_default(line: str) -> bool:
    m = _MUTABLE.match(line)
    return m is not None and bool(_MUTABLE_DEFAULT.search(m.group("args") + ","))


RULES: list[Rule] = [
    Rule("sql_concat", "high", 0.9,
         "SQL text is built by joining strings with a variable, so a value containing a quote changes the query (SQL injection). "
         "Pass the value as a bound parameter instead.", _sql_built),
    Rule("hardcoded_secret", "high", 0.9,
         "A credential is written as a string literal in source. Anyone who can read the repository can use it, and rotating it needs a code change. "
         "Read it from the environment or a secret store.", _secret),
    Rule("bare_except", "medium", 0.8,
         "A bare 'except:' also catches KeyboardInterrupt and SystemExit and hides real errors. Catch the specific exception you expect.",
         lambda s: bool(re.match(r"^\s*except\s*:", s))),
    Rule("eval_exec", "high", 0.9,
         "eval/exec runs text as code. If any part of that text comes from a user or a file, the caller can run arbitrary code. "
         "Parse the data (json, ast.literal_eval) instead.", lambda s: bool(re.search(r"(?<![\w.])(?:eval|exec)\s*\(", s))),
    Rule("shell_true", "high", 0.9,
         "shell=True hands the command to a shell, so any variable in the command string can inject extra commands. Pass the arguments as a list.",
         lambda s: bool(re.search(r"\bshell\s*=\s*True\b", s))),
    Rule("tls_verify_off", "high", 0.9,
         "Certificate verification is switched off, so the connection can be read or changed by anyone on the network path. Keep verification on.",
         lambda s: bool(re.search(r"\bverify\s*=\s*False\b|_create_unverified_context|\bCERT_NONE\b|\bcheck_hostname\s*=\s*False\b", s))),
    Rule("mutable_default", "medium", 0.85,
         "A mutable default argument is created once and shared by every call, so values from one call leak into the next. Default to None and create the object inside.",
         _mutable_default),
]


def added_lines(user_text: str) -> list[tuple[str, int, str]]:
    """(file, new line number, code) for each added line in the numbered diff the context builder printed."""
    m = _DIFF_RE.search(user_text)
    out: list[tuple[str, int, str]] = []
    cur: str | None = None
    for line in (m.group(1) if m else "").splitlines():
        fm = _FILE_RE.match(line)
        if fm:
            cur = fm.group(1)
            continue
        lm = _LINE_RE.match(line)
        if lm and cur is not None:
            out.append((cur, int(lm.group(1)), lm.group(2)))
    return out


def review_lines(lines: list[tuple[str, int, str]]) -> list[dict]:
    findings = []
    for file, no, code in lines:
        if code.lstrip().startswith("#"):
            continue
        for rule in RULES:
            if rule.test(code):
                findings.append({"file": file, "line": no, "side": "new", "severity": rule.severity, "confidence": rule.confidence,
                                 "reason": f"[{rule.id}] {rule.reason}", "quote": code.strip()[:400]})
    return findings


class RulesBackend:
    """Backend whose 'model' is the rule list above. Same request in, same reply out."""

    def complete(self, messages: list[dict], *, run_id: str, request_id: str) -> Completion:
        user = messages[-1]["content"]
        content = json.dumps({"findings": review_lines(added_lines(user))})
        return Completion(content, 0, 0, served_by="rules")          # no model, so no tokens and no cost
