"""Deterministic evidence: run the repository's own tests before and after the change.

!!! DANGER: this EXECUTES the code under review. For a pull request from a stranger that is remote code
execution on your machine. So:  it is OFF by default, it only works on a local git repo you point at, and for
anything untrusted it needs a real sandbox (container/VM without network and secrets), which this tool does NOT
provide. What we do provide: a clean temp worktree per ref, an environment with no inherited secrets, a timeout.
See docs/THREAT-MODEL.md and docs/adr/0002-evidence-checks-off-by-default.md.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

PYTHON = sys.executable


@dataclass
class Evidence:
    ran: bool = False
    base_failed: list[str] = field(default_factory=list)
    head_failed: list[str] = field(default_factory=list)
    base_summary: str = ""
    head_summary: str = ""
    base_coverage: float | None = None
    head_coverage: float | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def newly_failing(self) -> list[str]:
        return [t for t in self.head_failed if t not in self.base_failed]

    @property
    def newly_passing(self) -> list[str]:
        return [t for t in self.base_failed if t not in self.head_failed]

    def to_text(self) -> str:
        lines = [f"before the change: {self.base_summary or 'not run'}", f"after the change:  {self.head_summary or 'not run'}"]
        if self.newly_failing:
            lines.append("newly failing tests after the change: " + ", ".join(self.newly_failing))
        else:
            lines.append("newly failing tests after the change: none")
        if "no tests" in (self.base_summary + self.head_summary):
            lines.append("note: no tests were found, so this says nothing about correctness")
        if self.base_coverage is not None and self.head_coverage is not None:
            lines.append(f"line+branch coverage: {self.base_coverage:.1f}% before, {self.head_coverage:.1f}% after ({self.head_coverage - self.base_coverage:+.1f})")
        lines.extend(f"note: {n}" for n in self.notes)
        return "\n".join(lines)


def _clean_env(home: str) -> dict[str, str]:
    """Only what pytest needs. Nothing from the caller's environment (tokens, keys) is passed on."""
    return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}


def _run_tests(tree: Path, home: str, timeout: int, notes: list[str], label: str) -> tuple[list[str], str, float | None]:
    env = _clean_env(home)
    have_cov = subprocess.run([PYTHON, "-m", "coverage", "--version"], capture_output=True, env=env).returncode == 0
    cmd = [PYTHON, "-m", "coverage", "run", "--branch", "-m", "pytest"] if have_cov else [PYTHON, "-m", "pytest"]
    cmd += ["-q", "--tb=no", "-rfE", "-p", "no:cacheprovider"]
    try:
        p = subprocess.run(cmd, cwd=tree, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        notes.append(f"tests {label} the change timed out after {timeout}s")
        return [], "timed out", None
    out = p.stdout + p.stderr
    failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+?)(?: - .*)?$", out, re.M)))
    if p.returncode == 5 or "no tests ran" in out:
        return failed, "no tests found", None
    summary = (re.findall(r"^(?:=+ )?(\d+ (?:passed|failed|error).*?)(?: in [\d.]+s.*)?(?: =+)?$", out, re.M) or [f"exit code {p.returncode}"])[-1]
    cov = None
    if have_cov:
        jp = Path(home) / f"cov-{label}.json"
        if subprocess.run([PYTHON, "-m", "coverage", "json", "-o", str(jp)], cwd=tree, env=env, capture_output=True).returncode == 0 and jp.exists():
            cov = float(json.loads(jp.read_text())["totals"]["percent_covered"])
    return failed, re.sub(r"\s+in\s+[\d.]+s.*$", "", summary), cov


def collect_evidence(repo: str | Path, base: str, head: str, *, enabled: bool = False, timeout: int = 120) -> Evidence | None:
    """Run the tests at `base` and `head` in temporary git worktrees. Returns None unless `enabled=True`."""
    if not enabled:
        return None
    repo = Path(repo)
    ev = Evidence(ran=True)
    with tempfile.TemporaryDirectory(prefix="prreview-") as tmp:
        trees = {"base": Path(tmp) / "base", "head": Path(tmp) / "head"}
        try:
            for name, ref in (("base", base), ("head", head)):
                subprocess.run(["git", "worktree", "add", "--detach", str(trees[name]), ref], cwd=repo, check=True, capture_output=True)
            home = str(Path(tmp) / "home")
            Path(home).mkdir()
            ev.base_failed, ev.base_summary, ev.base_coverage = _run_tests(trees["base"], home, timeout, ev.notes, "before")
            ev.head_failed, ev.head_summary, ev.head_coverage = _run_tests(trees["head"], home, timeout, ev.notes, "after")
        except subprocess.CalledProcessError as e:
            ev.notes.append(f"could not create a worktree: {(e.stderr or b'').decode(errors='replace').strip()[:200]}")
            ev.ran = False
        finally:
            for t in trees.values():
                if t.exists():
                    subprocess.run(["git", "worktree", "remove", "--force", str(t)], cwd=repo, capture_output=True)
            subprocess.run(["git", "worktree", "prune"], cwd=repo, capture_output=True)
    return ev
