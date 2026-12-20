"""Build what the reviewer sees, within a token budget.

Priority when space runs out:  1. the numbered diff (always)  2. changed functions  3. tests that import the
changed module  4. nearby lines for non-Python files. Token count is the usual rough estimate (chars / 4).

The diff is rendered with explicit numbers on every line so the model can cite them:
    [new 12] +added code        [old 7] -removed code        [new 11]  unchanged context
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Protocol

from .diffparse import FileDiff

NEARBY = 8            # lines of context around a change when we cannot find a function
MAX_FN_LINES = 60


def est_tokens(s: str) -> int:
    return -(-len(s) // 4)


class Repo(Protocol):
    def read(self, path: str) -> str | None: ...
    def files(self) -> list[str]: ...


class DictRepo:
    """In-memory repo (used by tests and the bench)."""
    def __init__(self, files: dict[str, str]) -> None:
        self._f = files

    def read(self, path: str) -> str | None:
        return self._f.get(path)

    def files(self) -> list[str]:
        return sorted(self._f)


@dataclass
class Context:
    diff_text: str
    sections: list[str] = field(default_factory=list)
    truncated: bool = False


def render_diff(files: list[FileDiff]) -> str:
    out: list[str] = []
    for fd in files:
        head = f"=== {fd.path} ({fd.status})" + (f" renamed from {fd.old_path}" if fd.status == "renamed" and fd.old_path != fd.new_path else "")
        out.append(head)
        if fd.is_binary:
            out.append("(binary file, not shown)")
        for h in fd.hunks:
            out.append(f"@@ {h.header}".rstrip())
            for ln in h.lines:
                if ln.kind == "add":
                    out.append(f"[new {ln.new_no}] +{ln.text}")
                elif ln.kind == "del":
                    out.append(f"[old {ln.old_no}] -{ln.text}")
                else:
                    out.append(f"[new {ln.new_no}]  {ln.text}")
    return "\n".join(out)


def _numbered(lines: list[str], start: int) -> str:
    return "\n".join(f"{start + i:>4}| {t}" for i, t in enumerate(lines))


def _changed_functions(source: str, changed: set[int]) -> list[tuple[int, int, str]]:
    """(start, end, name) of the innermost def that contains each changed line. Empty if the file does not parse."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    spans: dict[tuple[int, int], str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            start, end = node.lineno, node.end_lineno or node.lineno
            inner = [n for n in ast.walk(node) if n is not node and isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
                     and any(n.lineno <= c <= (n.end_lineno or n.lineno) for c in changed)]
            if any(start <= c <= end for c in changed) and not inner:
                spans[(start, end)] = node.name
    return [(s, e, n) for (s, e), n in sorted(spans.items())]


def _module_names(path: str) -> set[str]:
    stem = path.rsplit("/", 1)[-1].removesuffix(".py")
    dotted = path.removesuffix(".py").replace("/", ".")
    return {stem, dotted}


def build_context(files: list[FileDiff], repo: Repo | None, budget_tokens: int = 6000) -> Context:
    ctx = Context(diff_text=render_diff(files))
    if repo is None:
        return ctx
    budget = budget_tokens - est_tokens(ctx.diff_text)
    candidates: list[str] = []
    py_changed: list[str] = []
    for fd in files:
        if fd.is_binary or fd.status == "deleted":
            continue
        src = repo.read(fd.path)
        if src is None:
            continue
        lines = src.splitlines()
        changed = set(fd.added)
        spans = _changed_functions(src, changed) if fd.path.endswith(".py") else []
        if fd.path.endswith(".py"):
            py_changed.append(fd.path)
        if spans:
            for s, e, name in spans:
                e = min(e, s + MAX_FN_LINES - 1)
                candidates.append(f"--- function {name} in {fd.path} (current version, unchanged lines included)\n{_numbered(lines[s - 1:e], s)}")
        elif changed:
            lo, hi = max(1, min(changed) - NEARBY), min(len(lines), max(changed) + NEARBY)
            candidates.append(f"--- lines {lo}-{hi} of {fd.path} (current version)\n{_numbered(lines[lo - 1:hi], lo)}")
    for tp in repo.files():
        base = tp.rsplit("/", 1)[-1]
        if not (base.startswith("test_") or base.endswith("_test.py")) or tp in {f.path for f in files}:
            continue
        body = repo.read(tp) or ""
        names = {n for p in py_changed for n in _module_names(p)}
        if any(re.search(rf"\b(import|from)\s+{re.escape(n)}\b", body) for n in names):
            excerpt = "\n".join(body.splitlines()[:40])
            candidates.append(f"--- test file {tp} (imports a changed module)\n{excerpt}")
    for c in candidates:
        cost = est_tokens(c)
        if cost > budget:
            ctx.truncated = True
            continue
        ctx.sections.append(c)
        budget -= cost
    return ctx
